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
class ExpenseCategory:
    id: str
    name: str


@dataclass(frozen=True)
class ExpenseRecord:
    id: str
    category_name: str
    expense_date: str
    amount_minor: int
    payment_method: str
    description: str


class ExpenseService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def list_categories(self) -> list[ExpenseCategory]:
        rows = self._db.conn.execute(
            "SELECT id, name FROM expense_categories ORDER BY name ASC"
        ).fetchall()
        return [ExpenseCategory(id=str(r["id"]), name=str(r["name"])) for r in rows]

    def list_expenses(self, *, actor: UserAccount, limit: int = 100) -> list[ExpenseRecord]:
        require_permission(actor, PermissionCode.EXPENSES_VIEW)
        rows = self._db.conn.execute(
            """
            SELECT e.*, c.name AS category_name
            FROM expenses e
            INNER JOIN expense_categories c ON c.id = e.category_id
            ORDER BY e.expense_date DESC, e.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            ExpenseRecord(
                id=str(r["id"]),
                category_name=str(r["category_name"]),
                expense_date=str(r["expense_date"]),
                amount_minor=int(r["amount_minor"]),
                payment_method=str(r["payment_method"]),
                description=str(r["description"]),
            )
            for r in rows
        ]

    def create_expense(
        self,
        *,
        actor: UserAccount,
        category_id: str,
        amount_minor: int,
        description: str,
        payment_method: str = "CASH",
        expense_date: date | None = None,
    ) -> ExpenseRecord:
        require_permission(actor, PermissionCode.EXPENSES_CREATE)
        if amount_minor <= 0:
            raise ValidationError("Expense amount must be positive.")
        if len(description.strip()) < 2:
            raise ValidationError("Expense description is required.")

        exp_date = (expense_date or date.today()).isoformat()
        now_iso = datetime.now(UTC).isoformat()
        exp_id = str(uuid.uuid4())

        with self._db.transaction() as conn:
            cat = conn.execute(
                "SELECT name FROM expense_categories WHERE id = ?", (category_id,)
            ).fetchone()
            if cat is None:
                raise NotFoundError("Expense category not found.")

            conn.execute(
                """
                INSERT INTO expenses (
                    id, category_id, expense_date, amount_minor, payment_method,
                    description, created_by, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    exp_id,
                    category_id,
                    exp_date,
                    amount_minor,
                    payment_method,
                    description.strip(),
                    actor.id,
                    now_iso,
                ),
            )
            post_journal_entry(
                conn,
                entry_date=exp_date,
                reference_type="EXPENSE",
                reference_id=exp_id,
                description=f"Expense ({cat['name']}): {description.strip()}",
                lines=[
                    JournalLineInput(
                        account_code=AccountCode.OPERATING_EXPENSES, debit_minor=amount_minor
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
                action="expenses.created",
                entity_type="expense",
                entity_id=exp_id,
                user_id=actor.id,
                after={"category": cat["name"], "amount_minor": amount_minor},
            )
        return self.list_expenses(actor=actor, limit=1)[0]
