import sqlite3
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from medcoz.core.exceptions import BusinessRuleError, ValidationError


class AccountCode:
    CASH = "1000"
    BANK = "1010"
    ACCOUNTS_RECEIVABLE = "1100"
    INVENTORY = "1200"
    ACCOUNTS_PAYABLE = "2000"
    OWNER_EQUITY = "3000"
    SALES_REVENUE = "4000"
    SALES_RETURNS = "4010"
    COGS = "5000"
    OPERATING_EXPENSES = "5100"
    INVENTORY_LOSS = "5200"

    @classmethod
    def cash_or_bank(cls, payment_method: str) -> str:
        return cls.CASH if payment_method == "CASH" else cls.BANK


@dataclass(frozen=True)
class JournalLineInput:
    account_code: str
    debit_minor: int = 0
    credit_minor: int = 0


def post_journal_entry(
    conn: sqlite3.Connection,
    *,
    entry_date: str,
    reference_type: str,
    description: str,
    lines: list[JournalLineInput],
    reference_id: str | None = None,
    is_reversal: bool = False,
    created_by: str | None = None,
) -> str:
    """Post a balanced double-entry journal (Total Debits == Total Credits)."""
    active = [ln for ln in lines if ln.debit_minor > 0 or ln.credit_minor > 0]
    if len(active) < 2:
        raise BusinessRuleError(
            "A journal entry must have at least two non-zero lines.",
            code="INVALID_JOURNAL_ENTRY",
        )

    total_debits = 0
    total_credits = 0
    for ln in active:
        if ln.debit_minor < 0 or ln.credit_minor < 0:
            raise ValidationError("Journal line amounts cannot be negative.")
        if ln.debit_minor > 0 and ln.credit_minor > 0:
            raise ValidationError("A journal line cannot have both debit and credit.")
        total_debits += ln.debit_minor
        total_credits += ln.credit_minor

    if total_debits <= 0 or total_debits != total_credits:
        raise BusinessRuleError(
            f"Unbalanced journal: debits ({total_debits}) != credits ({total_credits}).",
            code="UNBALANCED_JOURNAL",
        )

    entry_id = str(uuid.uuid4())
    now_iso = datetime.now(UTC).isoformat()

    conn.execute(
        """
        INSERT INTO journal_entries (
            id, entry_date, reference_type, reference_id,
            description, is_reversal, created_by, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            entry_id,
            entry_date,
            reference_type,
            reference_id,
            description,
            1 if is_reversal else 0,
            created_by,
            now_iso,
        ),
    )

    for ln in active:
        conn.execute(
            """
            INSERT INTO journal_lines (
                id, journal_entry_id, account_code, debit_minor, credit_minor
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (str(uuid.uuid4()), entry_id, ln.account_code, ln.debit_minor, ln.credit_minor),
        )

    return entry_id
