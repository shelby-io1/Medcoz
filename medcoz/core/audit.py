import json
import sqlite3
import uuid
from collections.abc import Mapping
from datetime import UTC, datetime

_SENSITIVE_KEYS = frozenset(
    {"password", "new_password", "current_password", "password_hash", "pin", "secret"}
)


def _sanitize(data: Mapping[str, object] | None) -> str | None:
    if data is None:
        return None
    clean = {k: v for k, v in data.items() if k.lower() not in _SENSITIVE_KEYS}
    return json.dumps(clean, ensure_ascii=False)


def record_audit_log(
    conn: sqlite3.Connection,
    *,
    action: str,
    entity_type: str,
    entity_id: str | None = None,
    user_id: str | None = None,
    before: Mapping[str, object] | None = None,
    after: Mapping[str, object] | None = None,
) -> None:
    """Insert an immutable audit trail record inside the active transaction."""
    conn.execute(
        """
        INSERT INTO audit_logs (id, user_id, action, entity_type, entity_id,
                                before_json, after_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            str(uuid.uuid4()),
            user_id,
            action,
            entity_type,
            entity_id,
            _sanitize(before),
            _sanitize(after),
            datetime.now(UTC).isoformat(),
        ),
    )
