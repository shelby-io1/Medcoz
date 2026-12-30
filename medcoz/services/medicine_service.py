import re
import uuid
from dataclasses import dataclass
from datetime import UTC, date, datetime

from medcoz.core.audit import record_audit_log
from medcoz.core.database import DatabaseManager
from medcoz.core.exceptions import ConflictError, NotFoundError, ValidationError
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import UserAccount, require_permission

DOSAGE_FORMS = [
    "Tablet",
    "Capsule",
    "Syrup",
    "Suspension",
    "Injection",
    "Cream",
    "Ointment",
    "Drops",
    "Inhaler",
    "Sachet",
    "Powder",
    "Other",
]


@dataclass(frozen=True)
class Medicine:
    id: str
    brand_name: str
    generic_name: str
    strength: str
    dosage_form: str
    category: str | None
    manufacturer: str | None
    barcode: str | None
    reorder_level: int
    requires_prescription: bool
    is_active: bool
    available_stock: int
    earliest_expiry: str | None
    selling_price_minor: int | None

    @property
    def display_name(self) -> str:
        if self.strength:
            return f"{self.brand_name} {self.strength} ({self.dosage_form})"
        return f"{self.brand_name} ({self.dosage_form})"


class MedicineService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    @staticmethod
    def build_dedupe_key(
        brand_name: str, generic_name: str, strength: str, dosage_form: str
    ) -> str:
        def norm(s: str) -> str:
            return re.sub(r"\s+", " ", s.strip().lower())

        return f"{norm(brand_name)}|{norm(generic_name)}|{norm(strength)}|{norm(dosage_form)}"

    def _row_to_med(self, row: object) -> Medicine:
        r = dict(row)  # type: ignore[call-overload]
        return Medicine(
            id=str(r["id"]),
            brand_name=str(r["brand_name"]),
            generic_name=str(r["generic_name"]),
            strength=str(r["strength"] or ""),
            dosage_form=str(r["dosage_form"] or "Tablet"),
            category=r["category"],
            manufacturer=r["manufacturer"],
            barcode=r["barcode"],
            reorder_level=int(r["reorder_level"]),
            requires_prescription=bool(r["requires_prescription"]),
            is_active=bool(r["is_active"]),
            available_stock=int(r["available_stock"] or 0),
            earliest_expiry=r["earliest_expiry"],
            selling_price_minor=r["selling_price_minor"],
        )

    def search_medicines(
        self, *, actor: UserAccount, query: str = "", limit: int = 200
    ) -> list[Medicine]:
        require_permission(actor, PermissionCode.MEDICINES_VIEW)
        today = date.today().isoformat()
        q = query.strip().lower()
        where = "WHERE m.is_active = 1"
        params: list[object] = [today, today, today]
        if q:
            like = f"%{q}%"
            where += (
                " AND (LOWER(m.brand_name) LIKE ? OR LOWER(m.generic_name) LIKE ? "
                "OR LOWER(m.strength) LIKE ? OR LOWER(COALESCE(m.barcode, '')) = ?)"
            )
            params.extend([like, like, like, q])
        params.append(limit)

        rows = self._db.conn.execute(
            f"""
            SELECT
                m.*,
                COALESCE((
                    SELECT SUM(b.quantity_available) FROM medicine_batches b
                    WHERE b.medicine_id = m.id AND b.quantity_available > 0 AND b.expiry_date > ?
                ), 0) AS available_stock,
                (
                    SELECT MIN(b.expiry_date) FROM medicine_batches b
                    WHERE b.medicine_id = m.id AND b.quantity_available > 0 AND b.expiry_date > ?
                ) AS earliest_expiry,
                (
                    SELECT b.selling_price_minor FROM medicine_batches b
                    WHERE b.medicine_id = m.id AND b.quantity_available > 0 AND b.expiry_date > ?
                    ORDER BY b.expiry_date ASC, b.created_at ASC
                    LIMIT 1
                ) AS selling_price_minor
            FROM medicines m
            {where}
            ORDER BY m.brand_name ASC
            LIMIT ?
            """,
            params,
        ).fetchall()
        return [self._row_to_med(r) for r in rows]

    def find_by_barcode(self, *, actor: UserAccount, barcode: str) -> Medicine | None:
        require_permission(actor, PermissionCode.MEDICINES_VIEW)
        clean = barcode.strip()
        if not clean:
            return None
        today = date.today().isoformat()
        row = self._db.conn.execute(
            """
            SELECT
                m.*,
                COALESCE((
                    SELECT SUM(b.quantity_available) FROM medicine_batches b
                    WHERE b.medicine_id = m.id AND b.quantity_available > 0 AND b.expiry_date > ?
                ), 0) AS available_stock,
                (
                    SELECT MIN(b.expiry_date) FROM medicine_batches b
                    WHERE b.medicine_id = m.id AND b.quantity_available > 0 AND b.expiry_date > ?
                ) AS earliest_expiry,
                (
                    SELECT b.selling_price_minor FROM medicine_batches b
                    WHERE b.medicine_id = m.id AND b.quantity_available > 0 AND b.expiry_date > ?
                    ORDER BY b.expiry_date ASC, b.created_at ASC
                    LIMIT 1
                ) AS selling_price_minor
            FROM medicines m
            WHERE m.barcode = ? AND m.is_active = 1
            LIMIT 1
            """,
            (today, today, today, clean),
        ).fetchone()
        return self._row_to_med(row) if row is not None else None

    def create_medicine(
        self,
        *,
        actor: UserAccount,
        brand_name: str,
        generic_name: str,
        strength: str = "",
        dosage_form: str = "Tablet",
        category: str | None = None,
        manufacturer: str | None = None,
        barcode: str | None = None,
        reorder_level: int = 10,
        requires_prescription: bool = False,
    ) -> Medicine:
        require_permission(actor, PermissionCode.MEDICINES_CREATE)
        if len(brand_name.strip()) < 2 or len(generic_name.strip()) < 2:
            raise ValidationError("Brand name and generic name must be at least 2 characters.")
        if reorder_level < 0:
            raise ValidationError("Reorder level cannot be negative.")

        clean_barcode = barcode.strip() if barcode and barcode.strip() else None
        dedupe_key = self.build_dedupe_key(brand_name, generic_name, strength, dosage_form)

        if self._db.conn.execute(
            "SELECT 1 FROM medicines WHERE dedupe_key = ?", (dedupe_key,)
        ).fetchone():
            raise ConflictError(
                "A medicine with the same brand, generic, strength, and dosage form already exists."
            )
        if clean_barcode and self._db.conn.execute(
            "SELECT 1 FROM medicines WHERE barcode = ?", (clean_barcode,)
        ).fetchone():
            raise ConflictError("This barcode is already assigned to another medicine.")

        med_id = str(uuid.uuid4())
        now_iso = datetime.now(UTC).isoformat()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO medicines (
                    id, brand_name, generic_name, strength, dosage_form,
                    category, manufacturer, barcode, reorder_level,
                    requires_prescription, is_active, dedupe_key, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?, ?)
                """,
                (
                    med_id,
                    brand_name.strip(),
                    generic_name.strip(),
                    strength.strip(),
                    dosage_form.strip() or "Tablet",
                    category.strip() if category and category.strip() else None,
                    manufacturer.strip() if manufacturer and manufacturer.strip() else None,
                    clean_barcode,
                    reorder_level,
                    1 if requires_prescription else 0,
                    dedupe_key,
                    now_iso,
                    now_iso,
                ),
            )
            record_audit_log(
                conn,
                action="medicines.created",
                entity_type="medicine",
                entity_id=med_id,
                user_id=actor.id,
                after={"brand_name": brand_name.strip(), "generic_name": generic_name.strip()},
            )

        found = [m for m in self.search_medicines(actor=actor) if m.id == med_id]
        if not found:
            raise NotFoundError("Created medicine could not be retrieved.")
        return found[0]

    def update_medicine(
        self,
        *,
        actor: UserAccount,
        medicine_id: str,
        brand_name: str,
        generic_name: str,
        strength: str = "",
        dosage_form: str = "Tablet",
        category: str | None = None,
        manufacturer: str | None = None,
        barcode: str | None = None,
        reorder_level: int = 10,
        requires_prescription: bool = False,
    ) -> Medicine:
        require_permission(actor, PermissionCode.MEDICINES_UPDATE)
        if not self._db.conn.execute(
            "SELECT 1 FROM medicines WHERE id = ?", (medicine_id,)
        ).fetchone():
            raise NotFoundError("Medicine not found.")

        clean_barcode = barcode.strip() if barcode and barcode.strip() else None
        dedupe_key = self.build_dedupe_key(brand_name, generic_name, strength, dosage_form)
        if self._db.conn.execute(
            "SELECT 1 FROM medicines WHERE dedupe_key = ? AND id != ?", (dedupe_key, medicine_id)
        ).fetchone():
            raise ConflictError("Another medicine already exists with these exact details.")

        with self._db.transaction() as conn:
            conn.execute(
                """
                UPDATE medicines
                SET brand_name=?, generic_name=?, strength=?, dosage_form=?,
                    category=?, manufacturer=?, barcode=?, reorder_level=?,
                    requires_prescription=?, dedupe_key=?, updated_at=?
                WHERE id=?
                """,
                (
                    brand_name.strip(),
                    generic_name.strip(),
                    strength.strip(),
                    dosage_form.strip() or "Tablet",
                    category.strip() if category and category.strip() else None,
                    manufacturer.strip() if manufacturer and manufacturer.strip() else None,
                    clean_barcode,
                    reorder_level,
                    1 if requires_prescription else 0,
                    dedupe_key,
                    datetime.now(UTC).isoformat(),
                    medicine_id,
                ),
            )
            record_audit_log(
                conn,
                action="medicines.updated",
                entity_type="medicine",
                entity_id=medicine_id,
                user_id=actor.id,
                after={"brand_name": brand_name.strip(), "reorder_level": reorder_level},
            )
        found = [m for m in self.search_medicines(actor=actor) if m.id == medicine_id]
        return found[0]
