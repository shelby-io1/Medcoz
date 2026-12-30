import re
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from medcoz.core.audit import record_audit_log
from medcoz.core.database import DatabaseManager
from medcoz.core.exceptions import BusinessRuleError, NotFoundError, ValidationError
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import UserAccount, require_permission

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True)
class MedicineBatch:
    id: str
    medicine_id: str
    medicine_name: str
    batch_number: str
    expiry_date: str
    purchase_cost_minor: int
    selling_price_minor: int
    quantity_available: int


@dataclass(frozen=True)
class FefoAllocation:
    batch_id: str
    batch_number: str
    expiry_date: str
    quantity: int
    unit_cost_minor: int
    unit_selling_price_minor: int

    @property
    def total_cost_minor(self) -> int:
        return self.quantity * self.unit_cost_minor


@dataclass(frozen=True)
class StockMovement:
    id: str
    medicine_name: str
    batch_number: str
    movement_type: str
    quantity_delta: int
    unit_cost_minor: int
    notes: str | None
    created_at: str


class InventoryService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def add_or_update_batch_in_txn(
        conn: sqlite3.Connection,
        *,
        actor: UserAccount,
        medicine_id: str,
        batch_number: str,
        expiry_date: str,
        purchase_cost_minor: int,
        selling_price_minor: int,
        quantity: int,
        movement_type: str,
        supplier_id: str | None = None,
        reference_type: str | None = None,
        reference_id: str | None = None,
        notes: str | None = None,
    ) -> str:
        clean_batch = batch_number.strip().upper()
        if not clean_batch:
            raise ValidationError("Batch number is required.")
        if quantity <= 0:
            raise ValidationError("Quantity must be greater than zero.")
        if purchase_cost_minor < 0 or selling_price_minor < 0:
            raise ValidationError("Cost and selling price cannot be negative.")
        if not _ISO_DATE_RE.match(expiry_date):
            raise ValidationError("Expiry date must be YYYY-MM-DD.")

        now_iso = datetime.now(UTC).isoformat()
        existing = conn.execute(
            "SELECT * FROM medicine_batches WHERE medicine_id = ? AND batch_number = ?",
            (medicine_id, clean_batch),
        ).fetchone()

        if existing is not None:
            batch_id = str(existing["id"])
            conn.execute(
                """
                UPDATE medicine_batches
                SET quantity_available = quantity_available + ?,
                    purchase_cost_minor = ?, selling_price_minor = ?,
                    expiry_date = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    quantity,
                    purchase_cost_minor,
                    selling_price_minor,
                    expiry_date,
                    now_iso,
                    batch_id,
                ),
            )
        else:
            batch_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO medicine_batches (
                    id, medicine_id, supplier_id, batch_number, expiry_date,
                    purchase_cost_minor, selling_price_minor, quantity_available,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    batch_id,
                    medicine_id,
                    supplier_id,
                    clean_batch,
                    expiry_date,
                    purchase_cost_minor,
                    selling_price_minor,
                    quantity,
                    now_iso,
                    now_iso,
                ),
            )

        conn.execute(
            """
            INSERT INTO stock_movements (
                id, medicine_id, batch_id, movement_type, quantity_delta,
                unit_cost_minor, reference_type, reference_id, notes,
                created_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                medicine_id,
                batch_id,
                movement_type,
                quantity,
                purchase_cost_minor,
                reference_type,
                reference_id,
                notes,
                actor.id,
                now_iso,
            ),
        )
        record_audit_log(
            conn,
            action="inventory.batch_added",
            entity_type="medicine_batch",
            entity_id=batch_id,
            user_id=actor.id,
            after={"batch_number": clean_batch, "quantity": quantity, "expiry_date": expiry_date},
        )
        return batch_id

    def add_batch(
        self,
        *,
        actor: UserAccount,
        medicine_id: str,
        batch_number: str,
        expiry_date: str,
        purchase_cost_minor: int,
        selling_price_minor: int,
        quantity: int,
        notes: str | None = None,
    ) -> str:
        require_permission(actor, PermissionCode.INVENTORY_ADJUST)
        with self._db.transaction() as conn:
            return self.add_or_update_batch_in_txn(
                conn,
                actor=actor,
                medicine_id=medicine_id,
                batch_number=batch_number,
                expiry_date=expiry_date,
                purchase_cost_minor=purchase_cost_minor,
                selling_price_minor=selling_price_minor,
                quantity=quantity,
                movement_type="ADJUSTMENT_IN",
                notes=notes or "Direct stock batch entry",
            )

    @staticmethod
    def allocate_fefo_in_txn(
        conn: sqlite3.Connection,
        *,
        actor: UserAccount,
        medicine_id: str,
        requested_quantity: int,
        reference_type: str,
        reference_id: str,
        as_of_date: date | None = None,
    ) -> list[FefoAllocation]:
        """First Expiry, First Out allocator skipping expired stock atomically."""
        if requested_quantity <= 0:
            raise ValidationError("Requested quantity must be positive.")

        today_iso = (as_of_date or date.today()).isoformat()
        rows = conn.execute(
            """
            SELECT * FROM medicine_batches
            WHERE medicine_id = ? AND quantity_available > 0 AND expiry_date > ?
            ORDER BY expiry_date ASC, created_at ASC
            """,
            (medicine_id, today_iso),
        ).fetchall()

        total_eligible = sum(int(r["quantity_available"]) for r in rows)
        if total_eligible < requested_quantity:
            exp_row = conn.execute(
                """
                SELECT COALESCE(SUM(quantity_available), 0) AS exp_qty
                FROM medicine_batches
                WHERE medicine_id = ? AND quantity_available > 0 AND expiry_date <= ?
                """,
                (medicine_id, today_iso),
            ).fetchone()
            if exp_row and int(exp_row["exp_qty"]) > 0 and total_eligible == 0:
                raise BusinessRuleError(
                    "Only expired stock remains for this medicine. Cannot sell expired stock.",
                    code="EXPIRED_STOCK_ONLY",
                )
            raise BusinessRuleError(
                f"Insufficient non-expired stock. Requested {requested_quantity}, "
                f"available {total_eligible}.",
                code="INSUFFICIENT_STOCK",
            )

        remaining = requested_quantity
        allocations: list[FefoAllocation] = []
        now_iso = datetime.now(UTC).isoformat()

        for row in rows:
            if remaining == 0:
                break
            avail = int(row["quantity_available"])
            take = min(remaining, avail)
            batch_id = str(row["id"])
            unit_cost = int(row["purchase_cost_minor"])

            conn.execute(
                "UPDATE medicine_batches SET quantity_available = ?, updated_at = ? WHERE id = ?",
                (avail - take, now_iso, batch_id),
            )
            conn.execute(
                """
                INSERT INTO stock_movements (
                    id, medicine_id, batch_id, movement_type, quantity_delta,
                    unit_cost_minor, reference_type, reference_id, created_by, created_at
                ) VALUES (?, ?, ?, 'SALE', ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    medicine_id,
                    batch_id,
                    -take,
                    unit_cost,
                    reference_type,
                    reference_id,
                    actor.id,
                    now_iso,
                ),
            )
            allocations.append(
                FefoAllocation(
                    batch_id=batch_id,
                    batch_number=str(row["batch_number"]),
                    expiry_date=str(row["expiry_date"]),
                    quantity=take,
                    unit_cost_minor=unit_cost,
                    unit_selling_price_minor=int(row["selling_price_minor"]),
                )
            )
            remaining -= take

        return allocations

    def adjust_batch_stock(
        self,
        *,
        actor: UserAccount,
        batch_id: str,
        quantity_delta: int,
        movement_type: str,
        notes: str,
    ) -> None:
        require_permission(actor, PermissionCode.INVENTORY_ADJUST)
        if movement_type not in {"ADJUSTMENT_IN", "ADJUSTMENT_OUT", "DAMAGED", "EXPIRED"}:
            raise ValidationError(f"Invalid movement type: {movement_type}")
        if quantity_delta == 0:
            raise ValidationError("Adjustment quantity cannot be zero.")

        with self._db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM medicine_batches WHERE id = ?", (batch_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("Batch not found.")
            curr = int(row["quantity_available"])
            new_qty = curr + quantity_delta
            if new_qty < 0:
                raise BusinessRuleError(f"Cannot reduce stock below zero (current: {curr}).")

            now_iso = datetime.now(UTC).isoformat()
            conn.execute(
                "UPDATE medicine_batches SET quantity_available = ?, updated_at = ? WHERE id = ?",
                (new_qty, now_iso, batch_id),
            )
            conn.execute(
                """
                INSERT INTO stock_movements (
                    id, medicine_id, batch_id, movement_type, quantity_delta,
                    unit_cost_minor, reference_type, notes, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'STOCK_ADJUSTMENT', ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    row["medicine_id"],
                    batch_id,
                    movement_type,
                    quantity_delta,
                    row["purchase_cost_minor"],
                    notes.strip(),
                    actor.id,
                    now_iso,
                ),
            )
            record_audit_log(
                conn,
                action="inventory.adjusted",
                entity_type="medicine_batch",
                entity_id=batch_id,
                user_id=actor.id,
                before={"quantity": curr},
                after={"quantity": new_qty, "type": movement_type, "notes": notes.strip()},
            )

    def list_batches(
        self, *, actor: UserAccount, only_with_stock: bool = True
    ) -> list[MedicineBatch]:
        require_permission(actor, PermissionCode.INVENTORY_VIEW)
        where = "WHERE b.quantity_available > 0" if only_with_stock else ""
        rows = self._db.conn.execute(
            f"""
            SELECT b.*, (m.brand_name || ' ' || m.strength) AS medicine_name
            FROM medicine_batches b
            INNER JOIN medicines m ON m.id = b.medicine_id
            {where}
            ORDER BY b.expiry_date ASC, b.created_at ASC
            """
        ).fetchall()
        return [
            MedicineBatch(
                id=str(r["id"]),
                medicine_id=str(r["medicine_id"]),
                medicine_name=str(r["medicine_name"]).strip(),
                batch_number=str(r["batch_number"]),
                expiry_date=str(r["expiry_date"]),
                purchase_cost_minor=int(r["purchase_cost_minor"]),
                selling_price_minor=int(r["selling_price_minor"]),
                quantity_available=int(r["quantity_available"]),
            )
            for r in rows
        ]

    def list_expiring_batches(
        self, *, actor: UserAccount, within_days: int = 60, as_of_date: date | None = None
    ) -> list[MedicineBatch]:
        require_permission(actor, PermissionCode.INVENTORY_VIEW)
        cutoff = ((as_of_date or date.today()) + timedelta(days=within_days)).isoformat()
        rows = self._db.conn.execute(
            """
            SELECT b.*, (m.brand_name || ' ' || m.strength) AS medicine_name
            FROM medicine_batches b
            INNER JOIN medicines m ON m.id = b.medicine_id
            WHERE b.quantity_available > 0 AND b.expiry_date <= ?
            ORDER BY b.expiry_date ASC
            """,
            (cutoff,),
        ).fetchall()
        return [
            MedicineBatch(
                id=str(r["id"]),
                medicine_id=str(r["medicine_id"]),
                medicine_name=str(r["medicine_name"]).strip(),
                batch_number=str(r["batch_number"]),
                expiry_date=str(r["expiry_date"]),
                purchase_cost_minor=int(r["purchase_cost_minor"]),
                selling_price_minor=int(r["selling_price_minor"]),
                quantity_available=int(r["quantity_available"]),
            )
            for r in rows
        ]

    def list_movements(self, *, actor: UserAccount, limit: int = 100) -> list[StockMovement]:
        require_permission(actor, PermissionCode.INVENTORY_VIEW)
        rows = self._db.conn.execute(
            """
            SELECT sm.*, (m.brand_name || ' ' || m.strength) AS medicine_name, b.batch_number
            FROM stock_movements sm
            INNER JOIN medicines m ON m.id = sm.medicine_id
            INNER JOIN medicine_batches b ON b.id = sm.batch_id
            ORDER BY sm.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            StockMovement(
                id=str(r["id"]),
                medicine_name=str(r["medicine_name"]).strip(),
                batch_number=str(r["batch_number"]),
                movement_type=str(r["movement_type"]),
                quantity_delta=int(r["quantity_delta"]),
                unit_cost_minor=int(r["unit_cost_minor"]),
                notes=r["notes"],
                created_at=str(r["created_at"]),
            )
            for r in rows
        ]
