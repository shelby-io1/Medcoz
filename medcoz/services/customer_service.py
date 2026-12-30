import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from medcoz.core.accounting import AccountCode, JournalLineInput, post_journal_entry
from medcoz.core.audit import record_audit_log
from medcoz.core.database import DatabaseManager
from medcoz.core.exceptions import NotFoundError, ValidationError
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import UserAccount, require_permission


@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    phone: str | None
    address: str | None
    credit_limit_minor: int
    outstanding_minor: int


class CustomerService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_customers(self, *, actor: UserAccount, query: str = "") -> list[Customer]:
        require_permission(actor, PermissionCode.CUSTOMERS_VIEW)
        q = query.strip().lower()
        where = "WHERE c.is_active = 1"
        params: list[object] = []
        if q:
            like = f"%{q}%"
            where += " AND (LOWER(c.name) LIKE ? OR LOWER(COALESCE(c.phone, '')) LIKE ?)"
            params.extend([like, like])

        rows = self._db.conn.execute(
            f"""
            SELECT c.*,
                COALESCE((
                    SELECT SUM(l.debit_minor - l.credit_minor)
                    FROM customer_ledger l WHERE l.customer_id = c.id
                ), 0) AS outstanding_minor
            FROM customers c
            {where}
            ORDER BY c.name ASC
            """,
            params,
        ).fetchall()
        return [
            Customer(
                id=str(r["id"]),
                name=str(r["name"]),
                phone=r["phone"],
                address=r["address"],
                credit_limit_minor=int(r["credit_limit_minor"]),
                outstanding_minor=int(r["outstanding_minor"]),
            )
            for r in rows
        ]

    def create_customer(
        self,
        *,
        actor: UserAccount,
        name: str,
        phone: str | None = None,
        address: str | None = None,
        credit_limit_minor: int = 0,
    ) -> Customer:
        require_permission(actor, PermissionCode.CUSTOMERS_MANAGE)
        if len(name.strip()) < 2:
            raise ValidationError("Customer name must be at least 2 characters.")
        if credit_limit_minor < 0:
            raise ValidationError("Credit limit cannot be negative.")

        cust_id = str(uuid.uuid4())
        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO customers (
                    id, name, phone, address, credit_limit_minor, is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    cust_id,
                    name.strip(),
                    phone.strip() if phone else None,
                    address.strip() if address else None,
                    credit_limit_minor,
                    now_iso,
                    now_iso,
                ),
            )
            record_audit_log(
                conn,
                action="customers.created",
                entity_type="customer",
                entity_id=cust_id,
                user_id=actor.id,
                after={"name": name.strip(), "credit_limit_minor": credit_limit_minor},
            )
        return Customer(
            id=cust_id,
            name=name.strip(),
            phone=phone.strip() if phone else None,
            address=address.strip() if address else None,
            credit_limit_minor=credit_limit_minor,
            outstanding_minor=0,
        )

    def record_payment(
        self,
        *,
        actor: UserAccount,
        customer_id: str,
        amount_minor: int,
        payment_method: str = "CASH",
        notes: str | None = None,
    ) -> None:
        require_permission(actor, PermissionCode.PAYMENTS_RECORD)
        if amount_minor <= 0:
            raise ValidationError("Payment amount must be positive.")

        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            cust = conn.execute(
                "SELECT name FROM customers WHERE id = ?", (customer_id,)
            ).fetchone()
            if cust is None:
                raise NotFoundError("Customer not found.")

            ledger_id = str(uuid.uuid4())
            conn.execute(
                """
                INSERT INTO customer_ledger (
                    id, customer_id, entry_type, debit_minor, credit_minor,
                    notes, created_by, created_at
                ) VALUES (?, ?, 'PAYMENT', 0, ?, ?, ?, ?)
                """,
                (
                    ledger_id,
                    customer_id,
                    amount_minor,
                    notes.strip() if notes and notes.strip() else "Customer payment",
                    actor.id,
                    now_iso,
                ),
            )
            post_journal_entry(
                conn,
                entry_date=date.today().isoformat(),
                reference_type="CUSTOMER_PAYMENT",
                reference_id=ledger_id,
                description=f"Payment received from {cust['name']}",
                lines=[
                    JournalLineInput(
                        account_code=AccountCode.cash_or_bank(payment_method),
                        debit_minor=amount_minor,
                    ),
                    JournalLineInput(
                        account_code=AccountCode.ACCOUNTS_RECEIVABLE, credit_minor=amount_minor
                    ),
                ],
                created_by=actor.id,
            )
            record_audit_log(
                conn,
                action="customers.payment_recorded",
                entity_type="customer",
                entity_id=customer_id,
                user_id=actor.id,
                after={"amount_minor": amount_minor, "payment_method": payment_method},
            )
