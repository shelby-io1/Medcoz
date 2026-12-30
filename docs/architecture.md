# System Architecture — Pharmacy Manager (100% Offline)

## 1. Standalone Offline Architecture

```text
Flutter Mobile Application (Android / iOS)
  ├── Presentation Layer (Feature Screens + Riverpod State Providers)
  ├── Domain / Service Layer (Auth, RBAC Guard, FEFO Allocator, Sales/POS,
  │                           Purchases, Ledgers, Double-Entry Accounting, Reports)
  ├── Core Layer (Money minor-units, PBKDF2 PasswordHasher, AuditLogger, PDF/Backup)
  └── Persistence Layer (SQLite via sqflite — WAL mode, PRAGMA foreign_keys = ON,
                         ACID transactions, CHECK & UNIQUE constraints)
```

## 2. Architectural Guarantees

1. **Zero Internet Dependency:** Every operation — login, POS billing, FEFO stock deduction, purchase posting, ledger updates, accounting journals, PDF receipts, and reports — runs locally on the device.
2. **ACID Transactions:** Critical workflows (sales, returns, purchases, payments, stock adjustments) execute inside `db.transaction((txn) async { ... })` so partial failures roll back cleanly.
3. **Exact Monetary Math:** All prices, totals, payments, COGS, and journal lines are stored as `INTEGER` minor units (`100 = 1.00 PKR`) wrapped in the `Money` value object.
4. **Local Multi-User RBAC:** Every service method checks the active user's `PermissionCode` set before mutating data and writes an immutable entry to `audit_logs`.
5. **Local Backup & Restore:** Users with `backup.manage` permission can export a consistent snapshot of `pharmacy_manager.db` to device storage or share it externally, and restore from a verified backup file.
