import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from medcoz.core.accounting import AccountCode, JournalLineInput, post_journal_entry
from medcoz.core.audit import record_audit_log
from medcoz.core.database import DatabaseManager
from medcoz.core.exceptions import ConflictError, NotFoundError, ValidationError
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import UserAccount, require_permission
from medcoz.services.inventory_service import InventoryService
from medcoz.services.sales_service import next_sequence_number


@dataclass(frozen=True)
class Supplier:
    id: str
    name: str
    contact_person: str | None
    phone: str | None
    payable_minor: int


@dataclass(frozen=True)
class PurchaseItemInput:
    medicine_id: str
    batch_number: str
    expiry_date: str
    quantity: int
    unit_cost_minor: int
    selling_price_minor: int


@dataclass(frozen=True)
class PurchaseRecord:
    id: str
    purchase_number: str
    supplier_name: str
    supplier_invoice_no: str | None
    purchase_date: str
    total_minor: int
    amount_paid_minor: int
    outstanding_minor: int


class PurchaseService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_suppliers(self, *, actor: UserAccount, query: str = "") -> list[Supplier]:
        require_permission(actor, PermissionCode.SUPPLIERS_VIEW)
        q = query.strip().lower()
        where = "WHERE s.is_active = 1"
        params: list[object] = []
        if q:
            like = f"%{q}%"
            where += " AND (LOWER(s.name) LIKE ? OR LOWER(COALESCE(s.phone, '')) LIKE ?)"
            params.extend([like, like])

        rows = self._db.conn.execute(
            f"""
            SELECT s.*,
                COALESCE((
                    SELECT SUM(l.credit_minor - l.debit_minor)
                    FROM supplier_ledger l WHERE l.supplier_id = s.id
                ), 0) AS payable_minor
            FROM suppliers s
            {where}
            ORDER BY s.name ASC
            """,
            params,
        ).fetchall()
        return [
            Supplier(
                id=str(r["id"]),
                name=str(r["name"]),
                contact_person=r["contact_person"],
                phone=r["phone"],
                payable_minor=int(r["payable_minor"]),
            )
            for r in rows
        ]

    def create_supplier(
        self,
        *,
        actor: UserAccount,
        name: str,
        contact_person: str | None = None,
        phone: str | None = None,
        address: str | None = None,
    ) -> Supplier:
        require_permission(actor, PermissionCode.SUPPLIERS_MANAGE)
        clean = name.strip()
        if len(clean) < 2:
            raise ValidationError("Supplier name must be at least 2 characters.")
        if self._db.conn.execute(
            "SELECT 1 FROM suppliers WHERE LOWER(name) = ?", (clean.lower(),)
        ).fetchone():
            raise ConflictError("A supplier with this name already exists.")

        sup_id = str(uuid.uuid4())
        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO suppliers (
                    id, name, contact_person, phone, address, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    sup_id,
                    clean,
                    contact_person.strip() if contact_person else None,
                    phone.strip() if phone else None,
                    address.strip() if address else None,
                    now_iso,
                    now_iso,
                ),
            )
            record_audit_log(
                conn,
                action="suppliers.created",
                entity_type="supplier",
                entity_id=sup_id,
                user_id=actor.id,
                after={"name": clean},
            )
        return Supplier(
            id=sup_id,
            name=clean,
            contact_person=contact_person.strip() if contact_person else None,
            phone=phone.strip() if phone else None,
            payable_minor=0,
        )

    def record_supplier_payment(
        self,
        *,
        actor: UserAccount,
        supplier_id: str,
        amount_minor: int,
        payment_method: str = "CASH",
        notes: str | None = None,
    ) -> None:
        require_permission(actor, PermissionCode.PAYMENTS_RECORD)
        if amount_minor <= 0:
            raise ValidationError("Payment amount must be positive.")

        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            sup = conn.execute(
                "SELECT name FROM suppliers WHERE id = ?", (supplier_id,)
            ).fetchone()
            if sup is None:
                raise NotFoundError("Supplier not found.")
            ledger_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO supplier_ledger (
                    id, supplier_id, entry_type, debit_minor, credit_minor,
                    notes, created_by, created_at
                ) VALUES (?, ?, 'PAYMENT', ?, 0, ?, ?, ?)
                """,
                (
                    ledger_id,
                    supplier_id,
                    amount_minor,
                    notes.strip() if notes and notes.strip() else "Supplier payment",
                    actor.id,
                    now_iso,
                ),
            )
            post_journal_entry(
                conn,
                entry_date=date.today().isoformat(),
                reference_type="SUPPLIER_PAYMENT",
                reference_id=ledger_id,
                description=f"Payment paid to {sup['name']}",
                lines=[
                    JournalLineInput(
                        account_code=AccountCode.ACCOUNTS_PAYABLE, debit_minor=amount_minor
                    ),
                    JournalLineInput(
                        account_code=AccountCode.cash_or_bank(payment_method),
                        credit_minor=amount_minor,
                    ),
                ],
                created_by=actor.id,
            )
            record_audit_log(
                conn,
                action="suppliers.payment_recorded",
                entity_type="supplier",
                entity_id=supplier_id,
                user_id=actor.id,
                after={"amount_minor": amount_minor},
            )

    def create_purchase(
        self,
        *,
        actor: UserAccount,
        supplier_id: str,
        items: list[PurchaseItemInput],
        amount_paid_minor: int = 0,
        payment_method: str = "CASH",
        supplier_invoice_no: str | None = None,
        purchase_date: date | None = None,
    ) -> PurchaseRecord:
        require_permission(actor, PermissionCode.PURCHASES_CREATE)
        if not items:
            raise ValidationError("Purchase must include at least one medicine.")
        total = sum(i.quantity * i.unit_cost_minor for i in items)
        if amount_paid_minor < 0 or amount_paid_minor > total:
            raise ValidationError("Amount paid must be between 0 and purchase total.")

        outstanding = total - amount_paid_minor
        tx_date = purchase_date or date.today()
        date_iso = tx_date.isoformat()
        now_iso = datetime.now(UTC).isoformat()
        purchase_id = str(uuid.uuid4())

        with self._db.transaction() as conn:
            sup = conn.execute(
                "SELECT name FROM suppliers WHERE id = ? AND is_active = 1", (supplier_id,)
            ).fetchone()
            if sup is None:
                raise NotFoundError("Supplier not found.")
            pur_no = next_sequence_number(conn, prefix="PUR", year=tx_date.year)

            conn.execute(
                """
                INSERT INTO purchases (
                    id, purchase_number, supplier_id, supplier_invoice_no, purchase_date,
                    total_minor, amount_paid_minor, outstanding_minor, status,
                    created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'POSTED', ?, ?)
                """,
                (
                    purchase_id,
                    pur_no,
                    supplier_id,
                    supplier_invoice_no.strip() if supplier_invoice_no else None,
                    date_iso,
                    total,
                    amount_paid_minor,
                    outstanding,
                    actor.id,
                    now_iso,
                ),
            )

            for item in items:
                batch_id = InventoryService.add_or_update_batch_in_txn(
                    conn,
                    actor=actor,
                    medicine_id=item.medicine_id,
                    supplier_id=supplier_id,
                    batch_number=item.batch_number,
                    expiry_date=item.expiry_date,
                    purchase_cost_minor=item.unit_cost_minor,
                    selling_price_minor=item.selling_price_minor,
                    quantity=item.quantity,
                    movement_type="PURCHASE",
                    reference_type="PURCHASE",
                    reference_id=purchase_id,
                    notes=f"Purchase {pur_no}",
                )
                conn.execute(
                    """
                    INSERT INTO purchase_items (
                        id, purchase_id, medicine_id, batch_id, quantity,
                        unit_cost_minor, selling_price_minor, line_total_minor
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        purchase_id,
                        item.medicine_id,
                        batch_id,
                        item.quantity,
                        item.unit_cost_minor,
                        item.selling_price_minor,
                        item.quantity * item.unit_cost_minor,
                    ),
                )

            if outstanding > 0:
                conn.execute(
                    """
                    INSERT INTO supplier_ledger (
                        id, supplier_id, entry_type, debit_minor, credit_minor,
                        reference_id, notes, created_by, created_at
                    ) VALUES (?, ?, 'PURCHASE', 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        supplier_id,
                        outstanding,
                        purchase_id,
                        f"Purchase {pur_no}",
                        actor.id,
                        now_iso,
                    ),
                )

            if total > 0:
                lines = [
                    JournalLineInput(account_code=AccountCode.INVENTORY, debit_minor=total)
                ]
                if amount_paid_minor > 0:
                    lines.append(
                        JournalLineInput(
                            account_code=AccountCode.cash_or_bank(payment_method),
                            credit_minor=amount_paid_minor,
                        )
                    )
                if outstanding > 0:
                    lines.append(
                        JournalLineInput(
                            account_code=AccountCode.ACCOUNTS_PAYABLE,
                            credit_minor=outstanding,
                        )
                    )
                post_journal_entry(
                    conn,
                    entry_date=date_iso,
                    reference_type="PURCHASE",
                    reference_id=purchase_id,
                    description=f"Purchase {pur_no} from {sup['name']}",
                    lines=lines,
                    created_by=actor.id,
                )

            record_audit_log(
                conn,
                action="purchases.created",
                entity_type="purchase",
                entity_id=purchase_id,
                user_id=actor.id,
                after={"purchase_number": pur_no, "total_minor": total},
            )

        return self.list_purchases(actor=actor, limit=1)[0]

    def list_purchases(self, *, actor: UserAccount, limit: int = 100) -> list[PurchaseRecord]:
        require_permission(actor, PermissionCode.PURCHASES_VIEW)
        rows = self._db.conn.execute(
            """
            SELECT p.*, s.name AS supplier_name
            FROM purchases p
            INNER JOIN suppliers s ON s.id = p.supplier_id
            ORDER BY p.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            PurchaseRecord(
                id=str(r["id"]),
                purchase_number=str(r["purchase_number"]),
                supplier_name=str(r["supplier_name"]),
                supplier_invoice_no=r["supplier_invoice_no"],
                purchase_date=str(r["purchase_date"]),
                total_minor=int(r["total_minor"]),
                amount_paid_minor=int(r["amount_paid_minor"]),
                outstanding_minor=int(r["outstanding_minor"]),
            )
            for r in rows
        ]
