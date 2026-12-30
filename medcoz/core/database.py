import os
import shutil
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from medcoz.core.exceptions import NotFoundError, ValidationError

_SQLITE_HEADER = b"SQLite format 3\x00"


def default_db_path() -> Path:
    """Return %LOCALAPPDATA%\\Medcoz\\medcoz.db on Windows (or ~/.medcoz/medcoz.db)."""
    local_app = os.environ.get("LOCALAPPDATA")
    base = Path(local_app) / "Medcoz" if local_app else Path.home() / ".medcoz"
    base.mkdir(parents=True, exist_ok=True)
    return base / "medcoz.db"


class DatabaseManager:
    """Manages the local 100% offline SQLite database with ACID transactions."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.is_memory = str(db_path) == ":memory:"
        self.db_path = Path(":memory:") if self.is_memory else Path(db_path or default_db_path())
        if not self.is_memory:
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = self._open_connection()
        self.initialize_schema()

    def _open_connection(self) -> sqlite3.Connection:
        target = ":memory:" if self.is_memory else str(self.db_path)
        conn = sqlite3.connect(target, isolation_level=None, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        if not self.is_memory:
            conn.execute("PRAGMA journal_mode = WAL")
        return conn

    @property
    def conn(self) -> sqlite3.Connection:
        return self._conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute statements atomically; roll back on any exception."""
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield self._conn
            self._conn.execute("COMMIT")
        except Exception:
            self._conn.execute("ROLLBACK")
            raise

    def close(self) -> None:
        self._conn.close()

    def export_backup(self, destination_path: str | Path) -> Path:
        """Flush WAL and copy a consistent SQLite backup snapshot."""
        if self.is_memory:
            raise ValidationError("Cannot export backup for an in-memory database.")
        self._conn.execute("PRAGMA wal_checkpoint(FULL)")
        dest = Path(destination_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.db_path, dest)
        return dest

    def restore_backup(self, source_path: str | Path) -> None:
        """Verify SQLite header and atomically restore from a backup file."""
        if self.is_memory:
            raise ValidationError("Cannot restore backup into an in-memory database.")
        src = Path(source_path)
        if not src.exists():
            raise NotFoundError("Backup file not found.")
        with src.open("rb") as fh:
            header = fh.read(16)
        if header != _SQLITE_HEADER:
            raise ValidationError("Selected file is not a valid SQLite database backup.")

        self._conn.close()
        for suffix in ("-wal", "-shm"):
            sidecar = Path(f"{self.db_path}{suffix}")
            if sidecar.exists():
                sidecar.unlink()
        shutil.copy2(src, self.db_path)
        self._conn = self._open_connection()

    def initialize_schema(self) -> None:
        """Create normalized tables, constraints, indexes, and seed accounts/categories."""
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS pharmacy_profile (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                license_number TEXT,
                phone TEXT,
                address TEXT,
                currency_code TEXT NOT NULL DEFAULT 'PKR',
                invoice_prefix TEXT NOT NULL DEFAULT 'INV',
                low_stock_default INTEGER NOT NULL DEFAULT 10,
                expiry_alert_days INTEGER NOT NULL DEFAULT 60,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                username TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                phone TEXT,
                password_hash TEXT NOT NULL,
                role_code TEXT NOT NULL CHECK (
                    role_code IN ('OWNER','MANAGER','PHARMACIST','CASHIER','ACCOUNTANT')
                ),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                last_login_at TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id TEXT PRIMARY KEY,
                user_id TEXT,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT,
                before_json TEXT,
                after_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
            );
            CREATE INDEX IF NOT EXISTS ix_audit_logs_created ON audit_logs(created_at DESC);

            CREATE TABLE IF NOT EXISTS medicines (
                id TEXT PRIMARY KEY,
                brand_name TEXT NOT NULL,
                generic_name TEXT NOT NULL,
                strength TEXT NOT NULL DEFAULT '',
                dosage_form TEXT NOT NULL DEFAULT 'Tablet',
                category TEXT,
                manufacturer TEXT,
                barcode TEXT UNIQUE,
                reorder_level INTEGER NOT NULL DEFAULT 10 CHECK (reorder_level >= 0),
                requires_prescription INTEGER NOT NULL DEFAULT 0 CHECK (
                    requires_prescription IN (0, 1)
                ),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                dedupe_key TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS ix_medicines_brand ON medicines(brand_name);
            CREATE INDEX IF NOT EXISTS ix_medicines_barcode ON medicines(barcode);

            CREATE TABLE IF NOT EXISTS customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                phone TEXT,
                address TEXT,
                credit_limit_minor INTEGER NOT NULL DEFAULT 0 CHECK (credit_limit_minor >= 0),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS suppliers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                contact_person TEXT,
                phone TEXT,
                address TEXT,
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS medicine_batches (
                id TEXT PRIMARY KEY,
                medicine_id TEXT NOT NULL,
                supplier_id TEXT,
                batch_number TEXT NOT NULL,
                expiry_date TEXT NOT NULL,
                purchase_cost_minor INTEGER NOT NULL CHECK (purchase_cost_minor >= 0),
                selling_price_minor INTEGER NOT NULL CHECK (selling_price_minor >= 0),
                quantity_available INTEGER NOT NULL DEFAULT 0 CHECK (quantity_available >= 0),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                UNIQUE (medicine_id, batch_number),
                FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE RESTRICT,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE SET NULL
            );
            CREATE INDEX IF NOT EXISTS ix_batches_fefo
                ON medicine_batches(medicine_id, expiry_date ASC, quantity_available);

            CREATE TABLE IF NOT EXISTS stock_movements (
                id TEXT PRIMARY KEY,
                medicine_id TEXT NOT NULL,
                batch_id TEXT NOT NULL,
                movement_type TEXT NOT NULL CHECK (
                    movement_type IN (
                        'PURCHASE','SALE','SALE_RETURN','PURCHASE_RETURN',
                        'ADJUSTMENT_IN','ADJUSTMENT_OUT','DAMAGED','EXPIRED','SALE_VOID'
                    )
                ),
                quantity_delta INTEGER NOT NULL,
                unit_cost_minor INTEGER NOT NULL CHECK (unit_cost_minor >= 0),
                reference_type TEXT,
                reference_id TEXT,
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE RESTRICT,
                FOREIGN KEY (batch_id) REFERENCES medicine_batches(id) ON DELETE RESTRICT,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS invoice_sequences (
                seq_key TEXT PRIMARY KEY,
                last_number INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS sales (
                id TEXT PRIMARY KEY,
                invoice_number TEXT NOT NULL UNIQUE,
                customer_id TEXT,
                sale_date TEXT NOT NULL,
                subtotal_minor INTEGER NOT NULL CHECK (subtotal_minor >= 0),
                discount_minor INTEGER NOT NULL DEFAULT 0 CHECK (discount_minor >= 0),
                total_minor INTEGER NOT NULL CHECK (total_minor >= 0),
                amount_paid_minor INTEGER NOT NULL DEFAULT 0 CHECK (amount_paid_minor >= 0),
                outstanding_minor INTEGER NOT NULL DEFAULT 0 CHECK (outstanding_minor >= 0),
                cogs_minor INTEGER NOT NULL DEFAULT 0 CHECK (cogs_minor >= 0),
                status TEXT NOT NULL DEFAULT 'COMPLETED' CHECK (
                    status IN ('COMPLETED','PARTIAL_RETURN','RETURNED','VOIDED')
                ),
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS sale_items (
                id TEXT PRIMARY KEY,
                sale_id TEXT NOT NULL,
                medicine_id TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                returned_quantity INTEGER NOT NULL DEFAULT 0 CHECK (returned_quantity >= 0),
                unit_price_minor INTEGER NOT NULL CHECK (unit_price_minor >= 0),
                line_total_minor INTEGER NOT NULL CHECK (line_total_minor >= 0),
                FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE RESTRICT,
                FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS sale_item_allocations (
                id TEXT PRIMARY KEY,
                sale_item_id TEXT NOT NULL,
                batch_id TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                unit_cost_minor INTEGER NOT NULL CHECK (unit_cost_minor >= 0),
                FOREIGN KEY (sale_item_id) REFERENCES sale_items(id) ON DELETE RESTRICT,
                FOREIGN KEY (batch_id) REFERENCES medicine_batches(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS sale_payments (
                id TEXT PRIMARY KEY,
                sale_id TEXT NOT NULL,
                amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                payment_method TEXT NOT NULL CHECK (payment_method IN ('CASH','BANK','CARD')),
                paid_at TEXT NOT NULL,
                received_by TEXT,
                FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE RESTRICT,
                FOREIGN KEY (received_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS sales_returns (
                id TEXT PRIMARY KEY,
                sale_id TEXT NOT NULL,
                return_number TEXT NOT NULL UNIQUE,
                reason TEXT NOT NULL,
                refund_minor INTEGER NOT NULL CHECK (refund_minor >= 0),
                restocked INTEGER NOT NULL DEFAULT 0 CHECK (restocked IN (0, 1)),
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE RESTRICT,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS purchases (
                id TEXT PRIMARY KEY,
                purchase_number TEXT NOT NULL UNIQUE,
                supplier_id TEXT NOT NULL,
                supplier_invoice_no TEXT,
                purchase_date TEXT NOT NULL,
                total_minor INTEGER NOT NULL CHECK (total_minor >= 0),
                amount_paid_minor INTEGER NOT NULL DEFAULT 0 CHECK (amount_paid_minor >= 0),
                outstanding_minor INTEGER NOT NULL DEFAULT 0 CHECK (outstanding_minor >= 0),
                status TEXT NOT NULL DEFAULT 'POSTED',
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE RESTRICT,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS purchase_items (
                id TEXT PRIMARY KEY,
                purchase_id TEXT NOT NULL,
                medicine_id TEXT NOT NULL,
                batch_id TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                unit_cost_minor INTEGER NOT NULL CHECK (unit_cost_minor >= 0),
                selling_price_minor INTEGER NOT NULL CHECK (selling_price_minor >= 0),
                line_total_minor INTEGER NOT NULL CHECK (line_total_minor >= 0),
                FOREIGN KEY (purchase_id) REFERENCES purchases(id) ON DELETE RESTRICT,
                FOREIGN KEY (medicine_id) REFERENCES medicines(id) ON DELETE RESTRICT,
                FOREIGN KEY (batch_id) REFERENCES medicine_batches(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS customer_ledger (
                id TEXT PRIMARY KEY,
                customer_id TEXT NOT NULL,
                entry_type TEXT NOT NULL,
                debit_minor INTEGER NOT NULL DEFAULT 0 CHECK (debit_minor >= 0),
                credit_minor INTEGER NOT NULL DEFAULT 0 CHECK (credit_minor >= 0),
                reference_id TEXT,
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE RESTRICT,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS supplier_ledger (
                id TEXT PRIMARY KEY,
                supplier_id TEXT NOT NULL,
                entry_type TEXT NOT NULL,
                debit_minor INTEGER NOT NULL DEFAULT 0 CHECK (debit_minor >= 0),
                credit_minor INTEGER NOT NULL DEFAULT 0 CHECK (credit_minor >= 0),
                reference_id TEXT,
                notes TEXT,
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (supplier_id) REFERENCES suppliers(id) ON DELETE RESTRICT,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS expense_categories (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS expenses (
                id TEXT PRIMARY KEY,
                category_id TEXT NOT NULL,
                expense_date TEXT NOT NULL,
                amount_minor INTEGER NOT NULL CHECK (amount_minor > 0),
                payment_method TEXT NOT NULL CHECK (payment_method IN ('CASH','BANK','CARD')),
                description TEXT NOT NULL,
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (category_id) REFERENCES expense_categories(id) ON DELETE RESTRICT,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS chart_of_accounts (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL UNIQUE,
                account_type TEXT NOT NULL CHECK (
                    account_type IN ('ASSET','LIABILITY','EQUITY','REVENUE','EXPENSE')
                )
            );

            CREATE TABLE IF NOT EXISTS journal_entries (
                id TEXT PRIMARY KEY,
                entry_date TEXT NOT NULL,
                reference_type TEXT NOT NULL,
                reference_id TEXT,
                description TEXT NOT NULL,
                is_reversal INTEGER NOT NULL DEFAULT 0 CHECK (is_reversal IN (0, 1)),
                created_by TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS journal_lines (
                id TEXT PRIMARY KEY,
                journal_entry_id TEXT NOT NULL,
                account_code TEXT NOT NULL,
                debit_minor INTEGER NOT NULL DEFAULT 0 CHECK (debit_minor >= 0),
                credit_minor INTEGER NOT NULL DEFAULT 0 CHECK (credit_minor >= 0),
                CHECK (debit_minor > 0 OR credit_minor > 0),
                FOREIGN KEY (journal_entry_id) REFERENCES journal_entries(id) ON DELETE RESTRICT,
                FOREIGN KEY (account_code) REFERENCES chart_of_accounts(code) ON DELETE RESTRICT
            );
            """
        )

        # Seed default Chart of Accounts & Expense Categories idempotently
        accounts = [
            ("1000", "Cash in Hand", "ASSET"),
            ("1010", "Bank Account", "ASSET"),
            ("1100", "Accounts Receivable (Customers)", "ASSET"),
            ("1200", "Medicine Inventory", "ASSET"),
            ("2000", "Accounts Payable (Suppliers)", "LIABILITY"),
            ("3000", "Owner Equity", "EQUITY"),
            ("4000", "Sales Revenue", "REVENUE"),
            ("4010", "Sales Returns & Allowances", "REVENUE"),
            ("5000", "Cost of Goods Sold (COGS)", "EXPENSE"),
            ("5100", "Operating Expenses", "EXPENSE"),
            ("5200", "Inventory Shrinkage / Expiry Loss", "EXPENSE"),
        ]
        self._conn.executemany(
            "INSERT OR IGNORE INTO chart_of_accounts (code, name, account_type) VALUES (?, ?, ?)",
            accounts,
        )

        now_iso = datetime.now(UTC).isoformat()
        categories = [
            ("exp-rent", "Rent", now_iso),
            ("exp-electricity", "Electricity & Utilities", now_iso),
            ("exp-salaries", "Staff Salaries", now_iso),
            ("exp-internet", "Internet & Phone", now_iso),
            ("exp-transport", "Transportation", now_iso),
            ("exp-maintenance", "Maintenance", now_iso),
            ("exp-other", "Other Operating Expense", now_iso),
        ]
        self._conn.executemany(
            "INSERT OR IGNORE INTO expense_categories (id, name, created_at) VALUES (?, ?, ?)",
            categories,
        )
