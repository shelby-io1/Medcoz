# Security Architecture — Pharmacy Manager

## 1. Authentication

- **Password Hashing:** Argon2id (`argon2-cffi`, `time_cost=3`, `memory_cost=65536 KiB`, `parallelism=4`). Automatic transparent rehash on login when parameters upgrade. Plaintext passwords are never stored or logged.
- **Access Tokens:** Short-lived JWT (`ACCESS_TOKEN_EXPIRE_MINUTES=15`) signed with `JWT_SECRET_KEY`. Every authenticated request validates both JWT integrity/expiry AND active `user_sessions` / `users` / `pharmacies` records in the database so logout and deactivation take effect immediately.
- **Rotating Refresh Tokens:** 48-byte cryptographically random opaque tokens stored strictly as SHA-256 hashes in `refresh_tokens`. Each refresh rotates to a new token and marks the prior token `used_at`. Presenting a previously used or revoked refresh token triggers **reuse detection**, immediately revoking the entire `user_sessions` record and all its tokens.
- **Login Rate Limiting:** Sliding-window failed-attempt limiter (`LOGIN_RATE_LIMIT_MAX_ATTEMPTS=5` within `LOGIN_RATE_LIMIT_WINDOW_SECONDS=300`) returning HTTP `429`.
- **Password Reset:** Single-use 30-minute hashed tokens (`password_reset_tokens`). Confirming a reset revokes all active user sessions.

## 2. Authorization (RBAC) & Tenant Isolation

- **Default Roles:** `OWNER`, `MANAGER`, `PHARMACIST`, `CASHIER`, `ACCOUNTANT` seeded per pharmacy.
- **Granular Permissions:** Enforced on the FastAPI backend via `require_permissions(...)` dependencies. Frontend UI hiding is never relied upon for security.
- **Pharmacy Isolation:** Every pharmacy-owned record includes `pharmacy_id` and every query/mutation scopes strictly to `auth.pharmacy.id`. Cross-pharmacy ID lookups return `404`.

## 3. Audit Logging & Redaction

- Sensitive operations (`auth.login_*`, `auth.session_revoked.*`, `auth.password_reset_*`, `users.created`, `users.updated`, `pharmacy.*`, and upcoming financial/inventory events) are written to immutable `audit_logs` with `correlation_id`, `pharmacy_id`, `user_id`, `ip_address`, and before/after snapshots.
- `record_audit_log()` strips sensitive keys (`password`, `password_hash`, `token`, `refresh_token`, `access_token`, `reset_token`, `secret`) before persistence.
