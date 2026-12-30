# Project Audit — Pharmacy Manager

**Audit Date:** 2026-12-29  
**Workspace:** `c:\Users\Shahid Zahoor Khan\Downloads\OpenCode\Medcoz`  
**Audit Status:** Greenfield Repository (No prior source code)

---

## 1. Existing Project Structure

Inspection of the workspace revealed:

```text
Medcoz/
└── WhatsApp Video 2026-12-27 at 8.00.53 PM.mp4   (6.01 MB — preserved, untouched)
```

- **Git status:** Not initialized as a Git repository (`.git` directory absent).
- **Frontend (`mobile/`):** Not present.
- **Backend (`backend/`):** Not present.
- **Database / Migrations:** Not present.
- **Infrastructure / CI/CD:** Not present.
- **Documentation:** Not present.

## 2. Local Environment & Toolchain Audit

| Tool | Status | Details / Notes |
| --- | --- | --- |
| Python | Available | Python 3.14.4 (`C:\Python314`), `pip 26.0.1` |
| Git | Available | `git version 2.54.0.windows.1` |
| Flutter SDK | Not in PATH | Mobile codebase will be fully scaffolded and implemented per Flutter/Dart/Riverpod/GoRouter/Dio/Freezed architecture. Local `flutter analyze` / `flutter test` verification requires Flutter SDK installation. |
| Docker / Compose | Not in PATH | Full Dockerfiles and Dev/Staging/Prod Compose files will be created; container execution requires Docker Desktop / Docker Engine. |
| PostgreSQL (`psql`) | Not in PATH | Alembic migrations, PostgreSQL-specific types (`UUID`, `NUMERIC`, `TIMESTAMPTZ`, `SELECT FOR UPDATE`), and PostgreSQL integration test harness will be implemented. Running live PostgreSQL integration tests requires a reachable PostgreSQL instance (`TEST_DATABASE_URL`). |

## 3. Current Implementation Status

- **Implemented features:** None (greenfield initialization required).
- **Existing dependencies:** None.
- **Existing authentication & authorization:** None.
- **Existing bugs / duplicated code:** None.

## 4. Architectural Decisions & Potential Conflicts

1. **Python Version Alignment (3.12 target vs 3.14 local):**
   - Production Dockerfiles and CI workflows will target **Python 3.12** (`python:3.12-slim`) for long-term stability.
   - Dependencies in `backend/requirements.txt` and `backend/pyproject.toml` will use modern versions compatible with Python 3.12+ (including local Python 3.14).
2. **Single Pharmacy Deployment with Multi-Tenant Data Isolation:**
   - Although deployed for a single independent pharmacy initially, every pharmacy-owned table will carry a non-null `pharmacy_id` FK and composite unique constraints `(pharmacy_id, ...)` to guarantee strict pharmacy-level isolation.
3. **Batch-Level Inventory & FEFO Concurrency:**
   - Inventory quantities will **never** be stored as an authoritative column on `medicines`. Stock is derived from `medicine_batches` and reconciled against `stock_movements`.
   - Sales allocations will use PostgreSQL row-level locking (`SELECT ... FOR UPDATE`) ordered by earliest non-expired `expiry_date` (FEFO) inside a single database transaction.
4. **Online-Only Architecture & Idempotency:**
   - The Flutter app will never access PostgreSQL directly and will disable financial mutations when connectivity is unavailable.
   - Mutating financial endpoints (sales, payments, returns) will require/support `Idempotency-Key` headers backed by the `idempotency_keys` table with request payload hash verification.
5. **Immutable Financial Records & Double-Entry Accounting:**
   - Posted sales, purchases, expenses, ledgers, and journal entries are immutable.
   - Corrections occur strictly via controlled return or reversal entries where `SUM(debits) == SUM(credits)`.
6. **Preservation of Existing User File:**
   - `WhatsApp Video 2026-12-27 at 8.00.53 PM.mp4` will be preserved untouched and excluded from Git commits via `.gitignore` (`*.mp4`).

## 5. Missing Modules

All modules defined in the Master Development Prompt must be built from scratch:

- **Core Foundation:** Project layout, FastAPI app, PostgreSQL + SQLAlchemy 2.x + Alembic, Flutter app shell, Docker, CI/CD.
- **Auth & RBAC:** Pharmacies, users, roles (`OWNER`, `MANAGER`, `PHARMACIST`, `CASHIER`, `ACCOUNTANT`), granular permission codes, Argon2id hashing, JWT access tokens, rotating refresh tokens, session revocation, rate limiting.
- **Medicines:** Categories, manufacturers, units, medicines, alternatives, barcode lookup, fast POS search.
- **Inventory:** Batches, stock movements, FEFO allocator, stock adjustments with approval workflow, low-stock & expiry alerts, valuation.
- **Sales & POS:** Sequential concurrency-safe invoice numbering, FEFO allocation, discounts/taxes, cash/bank/card/partial/credit payments, returns, reversals, PDF receipts.
- **Purchases:** Suppliers, draft/posted purchase lifecycle, batch creation/updates, supplier payments, purchase returns.
- **Customers & Suppliers:** Profiles, credit limits, immutable ledgers, payment allocations, statements.
- **Accounting & Expenses:** Chart of accounts, double-entry journal entries, COGS from batch allocations, gross/net profit, operating expenses.
- **Dashboard, Reports & Notifications:** KPI dashboard, 16 backend reports, PDF/Excel export, FCM/notification preferences & background checks, audit logging, backup/recovery.
- **Mobile UI (Flutter):** All feature modules wired end-to-end to the FastAPI REST API.

## 6. Security Baseline Requirements

- Argon2id password hashing (`argon2-cffi` / `pwdlib`).
- Short-lived JWT access tokens + hashed, rotating, revocable refresh tokens in PostgreSQL.
- Backend permission enforcement on every protected endpoint via FastAPI dependencies.
- Strict `pharmacy_id` scoping on all queries and cross-entity validations.
- Parameterized SQLAlchemy queries (no raw string interpolation).
- Rate limiting on auth endpoints, strict CORS configuration, no stack trace leakage.
- Comprehensive immutable `audit_logs` without logging secrets/tokens.

## 7. Phased Implementation Plan

| Phase | Scope | Validation Criteria |
| --- | --- | --- |
| **Phase 1** | Project Foundation (Repo, FastAPI, Alembic, Flutter scaffold, Docker, CI, Docs) | Backend boots, `/health` & `/api/v1/health` pass pytest, Ruff & Mypy clean |
| **Phase 2** | Authentication, Users, Pharmacy Setup & RBAC | Login, refresh rotation, logout/revocation, RBAC permission tests pass |
| **Phase 3** | Medicine Management | CRUD, duplicate validation, search, barcode lookup tests pass |
| **Phase 4** | Inventory Engine (Batches, Movements, FEFO, Adjustments, Alerts) | FEFO allocation, expiry rejection, concurrency & adjustment approval tests pass |
| **Phase 5** | Sales & POS Engine | Atomic sale workflow, idempotency, invoice numbering, payments, returns, voids pass |
| **Phase 6** | Purchase Management & Suppliers | Draft/post purchase, batch creation, supplier ledger/payments, purchase returns pass |
| **Phase 7** | Accounting, Customers & Expenses | Double-entry balancing, COGS, gross/net profit, customer ledger, expenses pass |
| **Phase 8** | Flutter Mobile Application Integration | All screens wired to live backend APIs, connectivity guard, secure token refresh |
| **Phase 9** | Dashboard, Reporting & Notifications | All 16 reports, exports, scheduled alerts, FCM interface |
| **Phase 10** | Production Hardening | Security audit, PostgreSQL concurrency tests, backup/restore scripts, deployment docs |
