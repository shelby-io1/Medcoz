# Medcoz — Offline Windows Desktop Pharmacy Management System

**Medcoz** is a 100% offline Windows desktop application for pharmacy point-of-sale (POS), FEFO batch inventory control, customer/supplier credit ledgers, operating expenses, and automated double-entry accounting.

Built with **Python 3.12+**, **PySide6 (Qt 6)**, **SQLite**, **Argon2id**, **ReportLab**, and **OpenPyXL**.

---

## Key Features

### 1. Native Desktop Experience
- **Full-Screen Setup & Sign-In:** Branded split-panel first-run wizard and staff sign-in screen with inline validation and Argon2id authentication.
- **Grouped Collapsible NavigationRail:** Organized into **Operations**, **Catalog & Partners**, and **Finance & Admin** with monochrome `QPainter` vector icons and a one-click collapse/expand toggle.
- **Consistent Clinical Theme:** Cohesive palette, centered tables with tooltips, branded `MedcozModalDialog` sheets, monetary `QDoubleValidator` inputs, and inline empty-state guidance on fresh setups.

### 2. Role-Scoped Dashboards & RBAC
- **5 Built-In Roles:** `OWNER`, `MANAGER`, `PHARMACIST`, `CASHIER`, and `ACCOUNTANT`.
- **Tailored Dashboards:** Each role gets a dashboard scoped strictly to its responsibilities—profit margins and payables are never exposed to roles without financial access.
- **Zero Blank Screens:** Sidebar sections and page tabs automatically adapt to each role's permissions.
- **Staff Management & Audit Trail:** Owners can create, edit, reset passwords for, and activate/deactivate staff accounts; Managers and Accountants get read-only visibility into Staff & Audit Logs.

### 3. Point of Sale (POS), Invoices & 80mm PDF Receipts
- **Fast Counter Billing:** Search by brand, generic, strength, or USB barcode scanner (press Enter on a barcode to add directly to cart).
- **Automatic FEFO Allocation:** Always dispenses earliest-expiring valid batches first and blocks expired stock automatically.
- **Discounts & Partial/Credit Sales:** Supports cash, bank, and card payments, invoice discounts, and customer credit limits.
- **Sequential Invoices & Void Reversals:** Generates `INV-YYYY-000001` invoice numbers. Voiding requires a confirmation summary and reason, atomically restoring batch quantities and reversing accounting entries.
- **80mm Thermal PDF Receipts:** Exports clean printable receipts with itemized lines, **Subtotal**, **Discount**, **Total**, **Paid**, and **Balance Due**.

### 4. Batch-Level Inventory & Purchases
- **Medicines Catalog:** Duplicate-safe brand/generic/strength/form records, reorder levels, barcodes, and prescription (`Rx`) flags.
- **Inventory & Batches:** Separate tabs for **Active Batches**, **Expiring / Expired**, and **Stock Movements**, plus manual stock adjustments (`DAMAGED`, `EXPIRED`, `ADJUSTMENT_IN`, `ADJUSTMENT_OUT`).
- **Purchases & Stock Intake:** Atomic supplier purchase posting that creates batches, updates inventory value, and tracks supplier payables.

### 5. Double-Entry Accounting, Reports & Backups
- **Exact Integer Arithmetic:** All monetary amounts are stored in minor units (e.g., `PKR` paisa) to avoid floating-point rounding errors.
- **Balanced General Ledger:** Every sale, void, purchase, payment, and expense posts balanced double-entry journal lines (`Total Debits == Total Credits`).
- **Financial Reports:** Date-filtered **Profit & Loss (P&L)**, **Trial Balance**, and one-click **Excel (`.xlsx`)** export.
- **Offline Backup & Restore:** One-click local SQLite `.db` export and restore.

---

## Roles & Access Matrix

| Role | Dashboard Scope | Visible Sidebar Tabs | Staff & Settings |
|---|---|---|---|
| **OWNER** | Executive Dashboard (Sales, Cash, Net Profit, Inventory, AR/AP, Alerts, 7-day Sales & Profit chart, Recent Sales + Watchlist) | All 10 tabs | Full CRUD (Add, Edit, Reset Password, Activate/Deactivate) + Audit Logs |
| **MANAGER** | Operations Dashboard (Sales, Cash, Expenses, Inventory, AR/AP, Alerts, 7-day Net Sales chart, Recent Sales + Watchlist) | Dashboard, Sales & POS, Inventory, Purchases, Medicines, Customers, Suppliers, Expenses, Reports & Backup *(Backup/Restore only)*, Staff & Settings | Read-only (Staff & Roles + Audit Logs) |
| **PHARMACIST** | Pharmacy & Inventory Desk (Low Stock, Expiring Batches, Sales, Cash, Watchlist-first + Recent Sales) | Dashboard, Sales & POS, Inventory, Medicines, Customers | Hidden |
| **CASHIER** | Counter & POS Desk (Sales, Cash, Receivables, Low Stock, full-width Recent Sales) | Dashboard, Sales & POS, Inventory *(view)*, Medicines *(view)*, Customers *(view + receive payment)* | Hidden |
| **ACCOUNTANT** | Finance & Accounting Dashboard (Sales, Cash, Net/Gross Profit, Expenses, Inventory Value, AR/AP, 7-day Sales & Profit chart, Recent Sales) | Dashboard, Sales & POS *(Sales History only)*, Purchases *(view)*, Customers, Suppliers, Expenses, Reports & Backup, Staff & Settings | Read-only (Staff & Roles + Audit Logs) |

---

## Requirements

- **OS:** Windows 10 / 11 (64-bit)
- **Python:** 3.12 or higher
- **Core Dependencies:**
  - `PySide6 >= 6.7.0, < 7.0.0`
  - `argon2-cffi >= 23.1.0, < 26.0.0`
  - `reportlab >= 4.2.0, < 6.0.0`
  - `openpyxl >= 3.1.5, < 4.0.0`

---

## Installation & Running Locally

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/shelby-io1/Medcoz.git
   cd Medcoz
   ```

2. **Create and activate a virtual environment (recommended):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

4. **Run Medcoz:**
   ```powershell
   python -m medcoz.main
   ```

---

## Quick Start Guide

1. **Initial Setup:** On first launch, complete the **Initial Pharmacy Setup** screen with your pharmacy name, currency (default `PKR`), and **Owner** credentials.
2. **Add Medicines:** Go to **Medicines → + Add Medicine** to build your catalog (use **Edit Selected** or double-click any row to edit).
3. **Add Suppliers:** Go to **Suppliers → + Add Supplier** to register your distributors.
4. **Add Stock:** Record stock intake via **Purchases → + New Purchase** (or enter opening stock directly via **Inventory → + Add Batch**).
5. **Start Selling:** Open **Sales & POS**, scan a barcode or search a medicine, adjust quantities, apply any discount, and click **Complete Sale (`F9`)**.
6. **Back Up Regularly:** Go to **Reports & Backup → Backup DB** to save a local backup copy of your SQLite database.

### POS Keyboard Shortcuts

| Shortcut | Action |
|---|---|
| `F2` | Focus barcode / medicine search |
| `+` / `=` | Increase selected cart item quantity |
| `-` | Decrease selected cart item quantity |
| `Delete` | Remove selected item from cart |
| `F9` or `Ctrl+Enter` | Complete sale & generate invoice |

---

## Project Structure

```text
Medcoz/
├── medcoz/
│   ├── main.py                        # Desktop entry point & session launcher
│   ├── core/
│   │   ├── accounting.py              # Double-entry chart of accounts & journal posting
│   │   ├── audit.py                   # Immutable audit logging with secret redaction
│   │   ├── database.py                # SQLite schema, WAL mode, transactions & backups
│   │   ├── exceptions.py              # Typed domain errors (Validation, Forbidden, etc.)
│   │   ├── money.py                   # Exact integer minor-unit Money arithmetic
│   │   ├── permissions.py             # Roles, PermissionCode enum & plain-English messages
│   │   └── security.py                # Argon2id password hashing & verification
│   ├── services/
│   │   ├── auth_service.py            # Bootstrap, login, staff CRUD & audit queries
│   │   ├── customer_service.py        # Customers, credit limits & payment receipts
│   │   ├── expense_service.py         # Operating expense categories & entries
│   │   ├── inventory_service.py       # FEFO batch management, expiry & movements
│   │   ├── medicine_service.py        # Medicine catalog & barcode lookup
│   │   ├── purchase_service.py        # Suppliers, stock intake & supplier payouts
│   │   ├── report_service.py          # KPIs, trends, P&L, Trial Balance, PDF & Excel
│   │   └── sales_service.py           # FEFO checkout, invoices & void reversals
│   └── ui/
│       ├── dialogs.py                 # Full-screen Setup & Staff Sign-In screens
│       ├── icons.py                   # Monochrome QPainter vector icons
│       ├── logo.py                    # Shooting Plus vector logo & app icon
│       ├── main_window.py             # Collapsible NavigationRail & page routing
│       ├── theme.py                   # Application QSS stylesheet & crisp indicators
│       ├── widgets.py                 # Shared tables, validators, date pickers & modals
│       └── pages/
│           ├── dashboard_page.py              # Role-scoped dashboards & native charts
│           ├── pos_page.py                    # POS billing & Sales History
│           ├── inventory_page.py              # Batches, Expiring & Stock Movements
│           ├── catalog_and_partners_pages.py  # Medicines, Purchases, Customers, Suppliers, Expenses
│           └── reports_and_settings_page.py   # Reports/Backup & Staff/Audit Logs
├── tests/
│   └── test_medcoz_desktop.py         # End-to-end service, FEFO, accounting & RBAC tests
├── scripts/
│   └── build_exe.ps1                  # PyInstaller standalone Windows build script
├── docs/
│   ├── architecture.md
│   ├── backup-and-recovery.md
│   └── security.md
├── pyproject.toml
└── requirements.txt
```

---

## Data Storage & Security

- **Local Database Path:** `%LOCALAPPDATA%\Medcoz\medcoz.db`
- **SQLite Integrity:** Runs in `WAL` mode with `PRAGMA foreign_keys = ON`, `CHECK` constraints, and atomic transactions.
- **Password Security:** Passwords are hashed with **Argon2id** (`argon2-cffi`) and automatically redacted from all audit log payloads.
- **RBAC Enforcement:** Permissions are enforced in both the UI layer and every service method (`require_permission`).

---

## Development, Testing & Packaging

### Run Linting, Type Checking & Tests
```powershell
python -m ruff check medcoz tests
python -m mypy medcoz
python -m pytest -v
```

### Build Standalone Windows Executable (`Medcoz.exe`)
```powershell
.\scripts\build_exe.ps1
```

---

## Additional Documentation

- [Architecture Overview](docs/architecture.md)
- [Security Model](docs/security.md)
- [Backup & Recovery Guide](docs/backup-and-recovery.md)
