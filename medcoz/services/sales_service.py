import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from medcoz.core.accounting import AccountCode, JournalLineInput, post_journal_entry
from medcoz.core.audit import record_audit_log
from medcoz.core.database import DatabaseManager
from medcoz.core.exceptions import BusinessRuleError, NotFoundError, ValidationError
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import UserAccount, require_permission
from medcoz.services.inventory_service import InventoryService


@dataclass(frozen=True)
class CartItemInput:
    medicine_id: str
    medicine_name: str
    quantity: int
    unit_price_minor: int


@dataclass(frozen=True)
class SaleRecord:
    id: str
    invoice_number: str
    customer_id: str | None
    customer_name: str | None
    sale_date: str
    subtotal_minor: int
    discount_minor: int
    total_minor: int
    amount_paid_minor: int
    outstanding_minor: int
    cogs_minor: int
    status: str


@dataclass(frozen=True)
class SaleItemRecord:
    id: str
    medicine_id: str
    medicine_name: str
    quantity: int
    returned_quantity: int
    unit_price_minor: int
    line_total_minor: int


def next_sequence_number(conn: sqlite3.Connection, *, prefix: str, year: int) -> str:
    seq_key = f"{prefix}-{year}"
    row = conn.execute(
        "SELECT last_number FROM invoice_sequences WHERE seq_key = ?", (seq_key,)
    ).fetchone()
    next_num = 1 if row is None else int(row["last_number"]) + 1
    if row is None:
        conn.execute(
            "INSERT INTO invoice_sequences (seq_key, last_number) VALUES (?, ?)",
            (seq_key, next_num),
        )
    else:
        conn.execute(
            "UPDATE invoice_sequences SET last_number = ? WHERE seq_key = ?",
            (next_num, seq_key),
        )
    return f"{prefix}-{year}-{next_num:06d}"


class SalesService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def create_sale(
        self,
        *,
        actor: UserAccount,
        items: list[CartItemInput],
        amount_paid_minor: int,
        payment_method: str = "CASH",
        customer_id: str | None = None,
        discount_minor: int = 0,
        notes: str | None = None,
        sale_date: date | None = None,
    ) -> SaleRecord:
        require_permission(actor, PermissionCode.SALES_CREATE)
        if not items:
            raise ValidationError("Cart cannot be empty.")
        if discount_minor < 0 or amount_paid_minor < 0:
            raise ValidationError("Discount and payment cannot be negative.")
        if payment_method not in {"CASH", "BANK", "CARD"}:
            raise ValidationError(f"Invalid payment method: {payment_method}")

        subtotal = sum(i.quantity * i.unit_price_minor for i in items)
        if discount_minor > subtotal:
            raise ValidationError("Discount cannot exceed subtotal.")
        total = subtotal - discount_minor
        if amount_paid_minor > total:
            raise ValidationError("Amount paid cannot exceed invoice total.")

        outstanding = total - amount_paid_minor
        if outstanding > 0 and not customer_id:
            raise BusinessRuleError(
                "A customer must be selected for partial or credit sales.",
                code="CUSTOMER_REQUIRED",
            )

        tx_date = sale_date or date.today()
        date_iso = tx_date.isoformat()
        now_iso = datetime.now(UTC).isoformat()
        sale_id = str(uuid.uuid4())

        with self._db.transaction() as conn:
            if outstanding > 0 and customer_id:
                cust = conn.execute(
                    "SELECT * FROM customers WHERE id = ? AND is_active = 1", (customer_id,)
                ).fetchone()
                if cust is None:
                    raise NotFoundError("Selected customer not found.")
                limit_minor = int(cust["credit_limit_minor"])
                if limit_minor > 0:
                    bal_row = conn.execute(
                        "SELECT COALESCE(SUM(debit_minor - credit_minor), 0) AS bal "
                        "FROM customer_ledger WHERE customer_id = ?",
                        (customer_id,),
                    ).fetchone()
                    if int(bal_row["bal"]) + outstanding > limit_minor:
                        raise BusinessRuleError(
                            "Sale exceeds customer credit limit.", code="CREDIT_LIMIT_EXCEEDED"
                        )

            prof = conn.execute("SELECT invoice_prefix FROM pharmacy_profile LIMIT 1").fetchone()
            prefix = str(prof["invoice_prefix"]) if prof else "INV"
            invoice_no = next_sequence_number(conn, prefix=prefix, year=tx_date.year)

            conn.execute(
                """
                INSERT INTO sales (
                    id, invoice_number, customer_id, sale_date, subtotal_minor,
                    discount_minor, total_minor, amount_paid_minor, outstanding_minor,
                    cogs_minor, status, notes, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, 'COMPLETED', ?, ?, ?)
                """,
                (
                    sale_id,
                    invoice_no,
                    customer_id,
                    date_iso,
                    subtotal,
                    discount_minor,
                    total,
                    amount_paid_minor,
                    outstanding,
                    notes.strip() if notes else None,
                    actor.id,
                    now_iso,
                ),
            )

            total_cogs = 0
            for item in items:
                sale_item_id = str(uuid.uuid4())
                conn.execute(
                    """
                    INSERT INTO sale_items (
                        id, sale_id, medicine_id, quantity, returned_quantity,
                        unit_price_minor, line_total_minor
                    ) VALUES (?, ?, ?, ?, 0, ?, ?)
                    """,
                    (
                        sale_item_id,
                        sale_id,
                        item.medicine_id,
                        item.quantity,
                        item.unit_price_minor,
                        item.quantity * item.unit_price_minor,
                    ),
                )
                allocs = InventoryService.allocate_fefo_in_txn(
                    conn,
                    actor=actor,
                    medicine_id=item.medicine_id,
                    requested_quantity=item.quantity,
                    reference_type="SALE",
                    reference_id=sale_id,
                    as_of_date=tx_date,
                )
                for alloc in allocs:
                    total_cogs += alloc.total_cost_minor
                    conn.execute(
                        """
                        INSERT INTO sale_item_allocations (
                            id, sale_item_id, batch_id, quantity, unit_cost_minor
                        ) VALUES (?, ?, ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            sale_item_id,
                            alloc.batch_id,
                            alloc.quantity,
                            alloc.unit_cost_minor,
                        ),
                    )

            conn.execute("UPDATE sales SET cogs_minor = ? WHERE id = ?", (total_cogs, sale_id))

            if amount_paid_minor > 0:
                conn.execute(
                    """
                    INSERT INTO sale_payments (
                        id, sale_id, amount_minor, payment_method, paid_at, received_by
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        sale_id,
                        amount_paid_minor,
                        payment_method,
                        now_iso,
                        actor.id,
                    ),
                )

            if outstanding > 0 and customer_id:
                conn.execute(
                    """
                    INSERT INTO customer_ledger (
                        id, customer_id, entry_type, debit_minor, credit_minor,
                        reference_id, notes, created_by, created_at
                    ) VALUES (?, ?, 'SALE_CREDIT', ?, 0, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        customer_id,
                        outstanding,
                        sale_id,
                        f"Invoice {invoice_no}",
                        actor.id,
                        now_iso,
                    ),
                )

            if total > 0:
                rev_lines: list[JournalLineInput] = []
                if amount_paid_minor > 0:
                    rev_lines.append(
                        JournalLineInput(
                            account_code=AccountCode.cash_or_bank(payment_method),
                            debit_minor=amount_paid_minor,
                        )
                    )
                if outstanding > 0:
                    rev_lines.append(
                        JournalLineInput(
                            account_code=AccountCode.ACCOUNTS_RECEIVABLE,
                            debit_minor=outstanding,
                        )
                    )
                rev_lines.append(
                    JournalLineInput(account_code=AccountCode.SALES_REVENUE, credit_minor=total)
                )
                post_journal_entry(
                    conn,
                    entry_date=date_iso,
                    reference_type="SALE",
                    reference_id=sale_id,
                    description=f"Sale Invoice {invoice_no}",
                    lines=rev_lines,
                    created_by=actor.id,
                )

            if total_cogs > 0:
                post_journal_entry(
                    conn,
                    entry_date=date_iso,
                    reference_type="SALE_COGS",
                    reference_id=sale_id,
                    description=f"COGS for {invoice_no}",
                    lines=[
                        JournalLineInput(account_code=AccountCode.COGS, debit_minor=total_cogs),
                        JournalLineInput(
                            account_code=AccountCode.INVENTORY, credit_minor=total_cogs
                        ),
                    ],
                    created_by=actor.id,
                )

            record_audit_log(
                conn,
                action="sales.created",
                entity_type="sale",
                entity_id=sale_id,
                user_id=actor.id,
                after={
                    "invoice_number": invoice_no,
                    "total_minor": total,
                    "cogs_minor": total_cogs,
                },
            )

        rec = self.get_sale(actor=actor, sale_id=sale_id)
        assert rec is not None
        return rec

    def void_sale(self, *, actor: UserAccount, sale_id: str, reason: str) -> SaleRecord:
        require_permission(actor, PermissionCode.SALES_VOID)
        if len(reason.strip()) < 2:
            raise ValidationError("Void reason is required.")

        with self._db.transaction() as conn:
            sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
            if sale is None:
                raise NotFoundError("Sale not found.")
            if sale["status"] != "COMPLETED":
                raise BusinessRuleError("Only completed sales without returns can be voided.")

            now_iso = datetime.now(UTC).isoformat()
            date_iso = date.today().isoformat()
            items = conn.execute(
                "SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,)
            ).fetchall()
            for item in items:
                allocs = conn.execute(
                    "SELECT * FROM sale_item_allocations WHERE sale_item_id = ?", (item["id"],)
                ).fetchall()
                for alloc in allocs:
                    qty = int(alloc["quantity"])
                    conn.execute(
                        "UPDATE medicine_batches SET quantity_available = quantity_available + ?, "
                        "updated_at = ? WHERE id = ?",
                        (qty, now_iso, alloc["batch_id"]),
                    )
                    conn.execute(
                        """
                        INSERT INTO stock_movements (
                            id, medicine_id, batch_id, movement_type, quantity_delta,
                            unit_cost_minor, reference_type, reference_id, notes,
                            created_by, created_at
                        ) VALUES (?, ?, ?, 'SALE_VOID', ?, ?, 'SALE_VOID', ?, ?, ?, ?)
                        """,
                        (
                            str(uuid.uuid4()),
                            item["medicine_id"],
                            alloc["batch_id"],
                            qty,
                            alloc["unit_cost_minor"],
                            sale_id,
                            reason.strip(),
                            actor.id,
                            now_iso,
                        ),
                    )

            outstanding = int(sale["outstanding_minor"])
            paid = int(sale["amount_paid_minor"])
            total = int(sale["total_minor"])
            cogs = int(sale["cogs_minor"])
            if outstanding > 0 and sale["customer_id"]:
                conn.execute(
                    """
                    INSERT INTO customer_ledger (
                        id, customer_id, entry_type, debit_minor, credit_minor,
                        reference_id, notes, created_by, created_at
                    ) VALUES (?, ?, 'VOID_REVERSAL', 0, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        sale["customer_id"],
                        outstanding,
                        sale_id,
                        f"Void {sale['invoice_number']}: {reason.strip()}",
                        actor.id,
                        now_iso,
                    ),
                )

            conn.execute(
                "UPDATE sales SET status = 'VOIDED', outstanding_minor = 0 WHERE id = ?",
                (sale_id,),
            )
            if total > 0:
                lines = [
                    JournalLineInput(account_code=AccountCode.SALES_REVENUE, debit_minor=total)
                ]
                if paid > 0:
                    lines.append(JournalLineInput(account_code=AccountCode.CASH, credit_minor=paid))
                if outstanding > 0:
                    lines.append(
                        JournalLineInput(
                            account_code=AccountCode.ACCOUNTS_RECEIVABLE,
                            credit_minor=outstanding,
                        )
                    )
                post_journal_entry(
                    conn,
                    entry_date=date_iso,
                    reference_type="SALE_VOID",
                    reference_id=sale_id,
                    description=f"Void {sale['invoice_number']}",
                    lines=lines,
                    is_reversal=True,
                    created_by=actor.id,
                )
            if cogs > 0:
                post_journal_entry(
                    conn,
                    entry_date=date_iso,
                    reference_type="SALE_VOID_COGS",
                    reference_id=sale_id,
                    description=f"Void COGS {sale['invoice_number']}",
                    lines=[
                        JournalLineInput(account_code=AccountCode.INVENTORY, debit_minor=cogs),
                        JournalLineInput(account_code=AccountCode.COGS, credit_minor=cogs),
                    ],
                    is_reversal=True,
                    created_by=actor.id,
                )
            record_audit_log(
                conn,
                action="sales.voided",
                entity_type="sale",
                entity_id=sale_id,
                user_id=actor.id,
                after={"invoice_number": sale["invoice_number"], "reason": reason.strip()},
            )

        rec = self.get_sale(actor=actor, sale_id=sale_id)
        assert rec is not None
        return rec

    def list_sales(self, *, actor: UserAccount, limit: int = 100) -> list[SaleRecord]:
        require_permission(actor, PermissionCode.SALES_VIEW)
        rows = self._db.conn.execute(
            """
            SELECT s.*, c.name AS customer_name
            FROM sales s
            LEFT JOIN customers c ON c.id = s.customer_id
            ORDER BY s.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            SaleRecord(
                id=str(r["id"]),
                invoice_number=str(r["invoice_number"]),
                customer_id=r["customer_id"],
                customer_name=r["customer_name"],
                sale_date=str(r["sale_date"]),
                subtotal_minor=int(r["subtotal_minor"]),
                discount_minor=int(r["discount_minor"]),
                total_minor=int(r["total_minor"]),
                amount_paid_minor=int(r["amount_paid_minor"]),
                outstanding_minor=int(r["outstanding_minor"]),
                cogs_minor=int(r["cogs_minor"]),
                status=str(r["status"]),
            )
            for r in rows
        ]

    def get_sale(self, *, actor: UserAccount, sale_id: str) -> SaleRecord | None:
        require_permission(actor, PermissionCode.SALES_VIEW)
        r = self._db.conn.execute(
            """
            SELECT s.*, c.name AS customer_name
            FROM sales s
            LEFT JOIN customers c ON c.id = s.customer_id
            WHERE s.id = ?
            """,
            (sale_id,),
        ).fetchone()
        if r is None:
            return None
        return SaleRecord(
            id=str(r["id"]),
            invoice_number=str(r["invoice_number"]),
            customer_id=r["customer_id"],
            customer_name=r["customer_name"],
            sale_date=str(r["sale_date"]),
            subtotal_minor=int(r["subtotal_minor"]),
            discount_minor=int(r["discount_minor"]),
            total_minor=int(r["total_minor"]),
            amount_paid_minor=int(r["amount_paid_minor"]),
            outstanding_minor=int(r["outstanding_minor"]),
            cogs_minor=int(r["cogs_minor"]),
            status=str(r["status"]),
        )

    def get_sale_items(self, *, actor: UserAccount, sale_id: str) -> list[SaleItemRecord]:
        require_permission(actor, PermissionCode.SALES_VIEW)
        rows = self._db.conn.execute(
            """
            SELECT si.*, (m.brand_name || ' ' || m.strength) AS medicine_name
            FROM sale_items si
            INNER JOIN medicines m ON m.id = si.medicine_id
            WHERE si.sale_id = ?
            """,
            (sale_id,),
        ).fetchall()
        return [
            SaleItemRecord(
                id=str(r["id"]),
                medicine_id=str(r["medicine_id"]),
                medicine_name=str(r["medicine_name"]).strip(),
                quantity=int(r["quantity"]),
                returned_quantity=int(r["returned_quantity"]),
                unit_price_minor=int(r["unit_price_minor"]),
                line_total_minor=int(r["line_total_minor"]),
            )
            for r in rows
        ]
