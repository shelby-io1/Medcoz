import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from medcoz.core.audit import record_audit_log
from medcoz.core.database import DatabaseManager
from medcoz.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from medcoz.core.permissions import (
    DEFAULT_ROLE_PERMISSIONS,
    PermissionCode,
    RoleCode,
    permission_denied_message,
)
from medcoz.core.security import hash_password, verify_password


@dataclass(frozen=True)
class PharmacyProfile:
    id: str
    name: str
    license_number: str | None
    phone: str | None
    address: str | None
    currency_code: str
    invoice_prefix: str
    low_stock_default: int
    expiry_alert_days: int


@dataclass(frozen=True)
class UserAccount:
    id: str
    username: str
    full_name: str
    phone: str | None
    role_code: RoleCode
    is_active: bool
    last_login_at: str | None

    @property
    def permissions(self) -> frozenset[PermissionCode]:
        return DEFAULT_ROLE_PERMISSIONS[self.role_code]

    def has_permission(self, code: PermissionCode) -> bool:
        return code in self.permissions


def require_permission(actor: UserAccount, code: PermissionCode) -> None:
    if not actor.is_active:
        raise UnauthorizedError("Your account is inactive.")
    if not actor.has_permission(code):
        raise ForbiddenError(permission_denied_message(code))


class AuthService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def is_initialized(self) -> bool:
        p = self._db.conn.execute("SELECT 1 FROM pharmacy_profile LIMIT 1").fetchone()
        u = self._db.conn.execute("SELECT 1 FROM users LIMIT 1").fetchone()
        return p is not None and u is not None

    def get_pharmacy(self) -> PharmacyProfile | None:
        row = self._db.conn.execute("SELECT * FROM pharmacy_profile LIMIT 1").fetchone()
        if row is None:
            return None
        return PharmacyProfile(
            id=row["id"],
            name=row["name"],
            license_number=row["license_number"],
            phone=row["phone"],
            address=row["address"],
            currency_code=row["currency_code"],
            invoice_prefix=row["invoice_prefix"],
            low_stock_default=row["low_stock_default"],
            expiry_alert_days=row["expiry_alert_days"],
        )

    def _row_to_user(self, row: object) -> UserAccount:
        r = dict(row)  # type: ignore[call-overload]
        return UserAccount(
            id=str(r["id"]),
            username=str(r["username"]),
            full_name=str(r["full_name"]),
            phone=r["phone"],
            role_code=RoleCode(str(r["role_code"])),
            is_active=bool(r["is_active"]),
            last_login_at=r["last_login_at"],
        )

    def bootstrap_pharmacy(
        self,
        *,
        pharmacy_name: str,
        owner_full_name: str,
        owner_username: str,
        owner_password: str,
        license_number: str | None = None,
        phone: str | None = None,
        address: str | None = None,
        currency_code: str = "PKR",
    ) -> tuple[PharmacyProfile, UserAccount]:
        if len(pharmacy_name.strip()) < 2:
            raise ValidationError("Pharmacy name must be at least 2 characters.")
        if len(owner_username.strip()) < 3:
            raise ValidationError("Username must be at least 3 characters.")
        if len(owner_password) < 6:
            raise ValidationError("Password must be at least 6 characters.")
        if self.is_initialized():
            raise ConflictError("Medcoz is already initialized on this computer.")

        now_iso = datetime.now(UTC).isoformat()
        pharmacy_id = str(uuid.uuid4())
        owner_id = str(uuid.uuid4())
        clean_user = owner_username.strip().lower()

        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO pharmacy_profile (
                    id, name, license_number, phone, address, currency_code,
                    invoice_prefix, low_stock_default, expiry_alert_days,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'INV', 10, 60, ?, ?)
                """,
                (
                    pharmacy_id,
                    pharmacy_name.strip(),
                    license_number.strip() if license_number else None,
                    phone.strip() if phone else None,
                    address.strip() if address else None,
                    currency_code.strip().upper(),
                    now_iso,
                    now_iso,
                ),
            )
            conn.execute(
                """
                INSERT INTO users (
                    id, username, full_name, phone, password_hash, role_code,
                    is_active, last_login_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    owner_id,
                    clean_user,
                    owner_full_name.strip(),
                    phone.strip() if phone else None,
                    hash_password(owner_password),
                    RoleCode.OWNER.value,
                    now_iso,
                    now_iso,
                    now_iso,
                ),
            )
            record_audit_log(
                conn,
                action="pharmacy.bootstrapped",
                entity_type="pharmacy_profile",
                entity_id=pharmacy_id,
                user_id=owner_id,
                after={"pharmacy_name": pharmacy_name.strip(), "owner": clean_user},
            )

        pharmacy = self.get_pharmacy()
        assert pharmacy is not None
        owner = self.get_user_by_id(owner_id)
        assert owner is not None
        return pharmacy, owner

    def login(self, *, username: str, password: str) -> UserAccount:
        clean = username.strip().lower()
        row = self._db.conn.execute(
            "SELECT * FROM users WHERE username = ? LIMIT 1", (clean,)
        ).fetchone()
        if row is None:
            with self._db.transaction() as conn:
                record_audit_log(
                    conn,
                    action="auth.login_failed",
                    entity_type="user",
                    after={"username": clean, "reason": "not_found"},
                )
            raise UnauthorizedError("Invalid username or password.")

        if not row["is_active"]:
            raise UnauthorizedError("This user account has been deactivated.")

        if not verify_password(password, row["password_hash"]):
            with self._db.transaction() as conn:
                record_audit_log(
                    conn,
                    action="auth.login_failed",
                    entity_type="user",
                    entity_id=row["id"],
                    user_id=row["id"],
                    after={"reason": "invalid_password"},
                )
            raise UnauthorizedError("Invalid username or password.")

        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE users SET last_login_at = ?, updated_at = ? WHERE id = ?",
                (now_iso, now_iso, row["id"]),
            )
            record_audit_log(
                conn,
                action="auth.login_succeeded",
                entity_type="user",
                entity_id=row["id"],
                user_id=row["id"],
            )
        user = self.get_user_by_id(row["id"])
        assert user is not None
        return user

    def get_user_by_id(self, user_id: str) -> UserAccount | None:
        row = self._db.conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        return self._row_to_user(row) if row is not None else None

    def list_users(self, actor: UserAccount) -> list[UserAccount]:
        if not actor.is_active:
            raise UnauthorizedError("Your account is inactive.")
        if not (
            actor.has_permission(PermissionCode.USERS_VIEW)
            or actor.has_permission(PermissionCode.USERS_MANAGE)
        ):
            raise ForbiddenError(permission_denied_message(PermissionCode.USERS_VIEW))
        rows = self._db.conn.execute("SELECT * FROM users ORDER BY created_at ASC").fetchall()
        return [self._row_to_user(r) for r in rows]

    def create_user(
        self,
        *,
        actor: UserAccount,
        username: str,
        full_name: str,
        password: str,
        role_code: RoleCode,
        phone: str | None = None,
    ) -> UserAccount:
        require_permission(actor, PermissionCode.USERS_MANAGE)
        clean = username.strip().lower()
        if len(clean) < 3 or len(full_name.strip()) < 2 or len(password) < 6:
            raise ValidationError("Provide valid username (3+), full name (2+), and password (6+).")

        dup = self._db.conn.execute("SELECT 1 FROM users WHERE username = ?", (clean,)).fetchone()
        if dup is not None:
            raise ConflictError(f"Username '{clean}' already exists.")

        user_id = str(uuid.uuid4())
        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO users (
                    id, username, full_name, phone, password_hash, role_code,
                    is_active, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    user_id,
                    clean,
                    full_name.strip(),
                    phone.strip() if phone else None,
                    hash_password(password),
                    role_code.value,
                    now_iso,
                    now_iso,
                ),
            )
            record_audit_log(
                conn,
                action="users.created",
                entity_type="user",
                entity_id=user_id,
                user_id=actor.id,
                after={"username": clean, "role_code": role_code.value},
            )
        user = self.get_user_by_id(user_id)
        assert user is not None
        return user

    def set_user_active(
        self, *, actor: UserAccount, target_user_id: str, is_active: bool
    ) -> UserAccount:
        require_permission(actor, PermissionCode.USERS_MANAGE)
        if target_user_id == actor.id and not is_active:
            raise BusinessRuleError("You cannot deactivate your own account.")
        target = self.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User not found.")

        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE users SET is_active = ?, updated_at = ? WHERE id = ?",
                (1 if is_active else 0, datetime.now(UTC).isoformat(), target_user_id),
            )
            record_audit_log(
                conn,
                action="users.updated",
                entity_type="user",
                entity_id=target_user_id,
                user_id=actor.id,
                before={"is_active": target.is_active},
                after={"is_active": is_active},
            )
        updated = self.get_user_by_id(target_user_id)
        assert updated is not None
        return updated

    def update_user(
        self,
        *,
        actor: UserAccount,
        target_user_id: str,
        username: str,
        full_name: str,
        role_code: RoleCode,
        phone: str | None = None,
        new_password: str | None = None,
    ) -> UserAccount:
        require_permission(actor, PermissionCode.USERS_MANAGE)
        target = self.get_user_by_id(target_user_id)
        if target is None:
            raise NotFoundError("User not found.")

        clean_user = username.strip().lower()
        clean_name = full_name.strip()
        clean_phone = phone.strip() if phone and phone.strip() else None
        if len(clean_user) < 3 or len(clean_name) < 2:
            raise ValidationError("Provide valid username (3+) and full name (2+).")

        if target_user_id == actor.id and role_code != target.role_code:
            raise BusinessRuleError("You cannot change your own role.")

        dup = self._db.conn.execute(
            "SELECT 1 FROM users WHERE username = ? AND id != ?",
            (clean_user, target_user_id),
        ).fetchone()
        if dup is not None:
            raise ConflictError(f"Username '{clean_user}' already exists.")

        password_changed = bool(new_password)
        if password_changed and len(new_password or "") < 6:
            raise ValidationError("New password must be at least 6 characters.")

        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            if password_changed:
                conn.execute(
                    """
                    UPDATE users
                    SET username = ?, full_name = ?, phone = ?, role_code = ?,
                        password_hash = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        clean_user,
                        clean_name,
                        clean_phone,
                        role_code.value,
                        hash_password(new_password or ""),
                        now_iso,
                        target_user_id,
                    ),
                )
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET username = ?, full_name = ?, phone = ?, role_code = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        clean_user,
                        clean_name,
                        clean_phone,
                        role_code.value,
                        now_iso,
                        target_user_id,
                    ),
                )
            record_audit_log(
                conn,
                action="users.updated",
                entity_type="user",
                entity_id=target_user_id,
                user_id=actor.id,
                before={
                    "username": target.username,
                    "full_name": target.full_name,
                    "phone": target.phone,
                    "role_code": target.role_code.value,
                },
                after={
                    "username": clean_user,
                    "full_name": clean_name,
                    "phone": clean_phone,
                    "role_code": role_code.value,
                    "password_changed": password_changed,
                },
            )
        updated = self.get_user_by_id(target_user_id)
        assert updated is not None
        return updated

    def list_audit_logs(self, actor: UserAccount, limit: int = 100) -> list[dict[str, object]]:
        require_permission(actor, PermissionCode.AUDIT_VIEW)
        rows = self._db.conn.execute(
            """
            SELECT a.*, COALESCE(u.username, 'system') AS username
            FROM audit_logs a
            LEFT JOIN users u ON u.id = a.user_id
            ORDER BY a.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]
