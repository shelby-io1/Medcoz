from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from medcoz.core.exceptions import AppError
from medcoz.core.money import Money
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import PharmacyProfile, UserAccount
from medcoz.services.inventory_service import InventoryService, MedicineBatch
from medcoz.services.medicine_service import MedicineService
from medcoz.ui.widgets import (
    MedcozModalDialog,
    make_empty_hint,
    make_expiry_date_edit,
    make_money_validator,
    make_table,
    numeric_cell,
    text_cell,
)


class InventoryPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        medicine_service: MedicineService,
        inventory_service: InventoryService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._meds = medicine_service
        self._inv = inventory_service
        self._batches: list[MedicineBatch] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Inventory & Batch Management (FEFO)")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()

        if self._actor.has_permission(PermissionCode.INVENTORY_ADJUST):
            add_btn = QPushButton("+ Add Batch")
            add_btn.setProperty("class", "primary")
            add_btn.clicked.connect(self._open_add_batch)
            adj_btn = QPushButton("Adjust Selected Batch")
            adj_btn.setProperty("class", "secondary")
            adj_btn.clicked.connect(self._open_adjust_batch)
            hdr.addWidget(adj_btn)
            hdr.addWidget(add_btn)

        root.addLayout(hdr)

        self.tabs = QTabWidget()
        self.batch_table = make_table(
            ["Medicine", "Batch #", "Expiry", "Qty", "Unit Cost", "Selling Price"],
            stretch_cols=(0,),
        )
        self.exp_table = make_table(
            ["Medicine", "Batch #", "Expiry", "Qty", "Unit Cost", "Selling Price"],
            stretch_cols=(0,),
        )
        self.mov_table = make_table(
            ["Date", "Medicine", "Batch #", "Type", "Delta", "Notes"],
            stretch_cols=(1, 5),
        )

        batch_tab, self.batch_empty_hint = self._wrap_tab(
            self.batch_table,
            "No stock batches yet. Click + Add Batch or post a Purchase to add inventory.",
        )
        exp_tab, self.exp_empty_hint = self._wrap_tab(
            self.exp_table,
            "No expiring or expired batches within the alert window.",
        )
        mov_tab, self.mov_empty_hint = self._wrap_tab(
            self.mov_table,
            "No stock movements recorded yet.",
        )

        self.tabs.addTab(batch_tab, "Active Batches")
        self.tabs.addTab(exp_tab, "Expiring / Expired")
        self.tabs.addTab(mov_tab, "Stock Movements")
        root.addWidget(self.tabs)

    @staticmethod
    def _wrap_tab(table: QTableWidget, hint_text: str) -> tuple[QWidget, QLabel]:
        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(0, 8, 0, 0)
        lay.setSpacing(8)
        hint = make_empty_hint(hint_text)
        lay.addWidget(hint)
        lay.addWidget(table)
        return container, hint

    def refresh_data(self) -> None:
        curr = self._pharmacy.currency_code
        self._batches = self._inv.list_batches(actor=self._actor)
        self._fill_batch_table(self.batch_table, self._batches, curr)
        self.batch_empty_hint.setVisible(len(self._batches) == 0)

        exp = self._inv.list_expiring_batches(
            actor=self._actor, within_days=self._pharmacy.expiry_alert_days
        )
        self._fill_batch_table(self.exp_table, exp, curr)
        self.exp_empty_hint.setVisible(len(exp) == 0)

        moves = self._inv.list_movements(actor=self._actor, limit=120)
        self.mov_table.setRowCount(len(moves))
        self.mov_empty_hint.setVisible(len(moves) == 0)
        for i, m in enumerate(moves):
            self.mov_table.setItem(i, 0, text_cell(m.created_at[:10]))
            self.mov_table.setItem(i, 1, text_cell(m.medicine_name))
            self.mov_table.setItem(i, 2, text_cell(m.batch_number))
            self.mov_table.setItem(i, 3, text_cell(m.movement_type))
            delta_txt = f"+{m.quantity_delta}" if m.quantity_delta > 0 else str(m.quantity_delta)
            self.mov_table.setItem(i, 4, numeric_cell(delta_txt))
            self.mov_table.setItem(i, 5, text_cell(m.notes or ""))

    @staticmethod
    def _fill_batch_table(table: QTableWidget, items: list[MedicineBatch], curr: str) -> None:
        table.setRowCount(len(items))
        for i, b in enumerate(items):
            table.setItem(i, 0, text_cell(b.medicine_name))
            table.setItem(i, 1, text_cell(b.batch_number))
            table.setItem(i, 2, text_cell(b.expiry_date))
            table.setItem(i, 3, numeric_cell(str(b.quantity_available)))
            table.setItem(i, 4, numeric_cell(Money(b.purchase_cost_minor).format(curr)))
            table.setItem(i, 5, numeric_cell(Money(b.selling_price_minor).format(curr)))

    def _open_add_batch(self) -> None:
        meds = self._meds.search_medicines(actor=self._actor)
        if not meds:
            QMessageBox.information(
                self, "Add Medicine First", "Add a medicine in Medicines Catalog first."
            )
            return

        dlg = MedcozModalDialog(
            self,
            title="Add Stock Batch",
            subtitle="Record an incoming batch with expiry date, cost, and selling price.",
            icon_name="inventory",
        )
        form = dlg.create_form()
        med_combo = QComboBox()
        for m in meds:
            med_combo.addItem(m.display_name, m.id)
        batch_in = QLineEdit()
        batch_in.setMaxLength(40)
        batch_in.setPlaceholderText("e.g. BATCH-2026-01")
        exp_in = make_expiry_date_edit(default_days=365)
        qty_in = QSpinBox()
        qty_in.setRange(1, 100000)
        qty_in.setValue(20)
        cost_in = QLineEdit("10.00")
        cost_in.setValidator(make_money_validator(cost_in))
        sell_in = QLineEdit("15.00")
        sell_in.setValidator(make_money_validator(sell_in))

        form.addRow("Medicine *:", med_combo)
        form.addRow("Batch Number *:", batch_in)
        form.addRow("Expiry Date *:", exp_in)
        form.addRow("Quantity *:", qty_in)
        form.addRow("Unit Purchase Cost *:", cost_in)
        form.addRow("Unit Selling Price *:", sell_in)

        def _save() -> None:
            try:
                self._inv.add_batch(
                    actor=self._actor,
                    medicine_id=str(med_combo.currentData()),
                    batch_number=batch_in.text(),
                    expiry_date=exp_in.date().toString("yyyy-MM-dd"),
                    purchase_cost_minor=Money.parse(cost_in.text()).minor_units,
                    selling_price_minor=Money.parse(sell_in.text()).minor_units,
                    quantity=qty_in.value(),
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Error", exc.message)

        dlg.set_actions("Save Batch", _save)
        if dlg.exec():
            self.refresh_data()

    def _open_adjust_batch(self) -> None:
        row = self.batch_table.currentRow()
        if row < 0 or row >= len(self._batches):
            QMessageBox.information(self, "Select Batch", "Select a batch row first.")
            return
        b = self._batches[row]
        dlg = MedcozModalDialog(
            self,
            title=f"Adjust Stock — {b.batch_number}",
            subtitle=f"{b.medicine_name} • Current available: {b.quantity_available} units",
            icon_name="inventory",
        )
        form = dlg.create_form()
        type_combo = QComboBox()
        type_combo.addItems(["DAMAGED", "EXPIRED", "ADJUSTMENT_OUT", "ADJUSTMENT_IN"])
        qty_in = QSpinBox()
        qty_in.setRange(1, 100000)
        notes_in = QLineEdit()
        notes_in.setMaxLength(160)
        notes_in.setPlaceholderText("Reason for stock adjustment")
        form.addRow("Adjustment Type:", type_combo)
        form.addRow("Quantity:", qty_in)
        form.addRow("Reason:", notes_in)

        def _apply() -> None:
            try:
                mtype = type_combo.currentText()
                delta = qty_in.value() if mtype == "ADJUSTMENT_IN" else -qty_in.value()
                self._inv.adjust_batch_stock(
                    actor=self._actor,
                    batch_id=b.id,
                    quantity_delta=delta,
                    movement_type=mtype,
                    notes=notes_in.text() or mtype,
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Error", exc.message)

        dlg.set_actions("Apply Adjustment", _apply)
        if dlg.exec():
            self.refresh_data()
