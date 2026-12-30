from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from medcoz.core.exceptions import AppError
from medcoz.core.money import Money
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import PharmacyProfile, UserAccount
from medcoz.services.customer_service import Customer, CustomerService
from medcoz.services.expense_service import ExpenseService
from medcoz.services.medicine_service import DOSAGE_FORMS, Medicine, MedicineService
from medcoz.services.purchase_service import PurchaseItemInput, PurchaseService, Supplier
from medcoz.ui.widgets import (
    MedcozModalDialog,
    make_empty_hint,
    make_expiry_date_edit,
    make_money_input,
    make_money_validator,
    make_table,
    numeric_cell,
    text_cell,
)


class MedicinesPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        medicine_service: MedicineService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._meds = medicine_service
        self._items: list[Medicine] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Medicines Catalog")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()
        if self._actor.has_permission(PermissionCode.MEDICINES_UPDATE):
            edit_btn = QPushButton("Edit Selected")
            edit_btn.setProperty("class", "secondary")
            edit_btn.clicked.connect(self._edit_selected)
            hdr.addWidget(edit_btn)
        if self._actor.has_permission(PermissionCode.MEDICINES_CREATE):
            add_btn = QPushButton("+ Add Medicine")
            add_btn.setProperty("class", "primary")
            add_btn.clicked.connect(lambda: self._open_dialog(None))
            hdr.addWidget(add_btn)
        root.addLayout(hdr)

        self.search = QLineEdit()
        self.search.setPlaceholderText("Search brand, generic, strength, or barcode...")
        self.search.textChanged.connect(self.refresh_data)
        root.addWidget(self.search)

        self.empty_hint = make_empty_hint(
            "No medicines yet. Click + Add Medicine to build your catalog."
        )
        root.addWidget(self.empty_hint)

        self.table = make_table(
            ["Brand", "Generic", "Strength", "Form", "Barcode", "Stock", "Reorder"],
            stretch_cols=(0, 1),
        )
        if self._actor.has_permission(PermissionCode.MEDICINES_UPDATE):
            self.table.cellDoubleClicked.connect(
                lambda r, _c: self._open_dialog(self._items[r]) if r < len(self._items) else None
            )
        root.addWidget(self.table)

    def _edit_selected(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._items):
            QMessageBox.information(self, "Select Medicine", "Select a medicine row first.")
            return
        self._open_dialog(self._items[row])

    def refresh_data(self) -> None:
        self._items = self._meds.search_medicines(actor=self._actor, query=self.search.text())
        self.table.setRowCount(len(self._items))
        if not self._items:
            if self.search.text().strip():
                self.empty_hint.setText("No medicines match your search.")
            else:
                self.empty_hint.setText(
                    "No medicines yet. Click + Add Medicine to build your catalog."
                )
            self.empty_hint.setVisible(True)
        else:
            self.empty_hint.setVisible(False)
        for i, m in enumerate(self._items):
            self.table.setItem(i, 0, text_cell(m.brand_name))
            self.table.setItem(i, 1, text_cell(m.generic_name))
            self.table.setItem(i, 2, text_cell(m.strength))
            self.table.setItem(i, 3, text_cell(m.dosage_form))
            self.table.setItem(i, 4, text_cell(m.barcode or ""))
            self.table.setItem(i, 5, numeric_cell(str(m.available_stock)))
            self.table.setItem(i, 6, numeric_cell(str(m.reorder_level)))

    def _open_dialog(self, existing: Medicine | None) -> None:
        dlg = MedcozModalDialog(
            self,
            title="Edit Medicine" if existing else "Add Medicine",
            subtitle="Configure catalog details, barcode, and low-stock alert level.",
            icon_name="medicines",
            min_width=480,
        )
        form = dlg.create_form()
        brand = QLineEdit(existing.brand_name if existing else "")
        brand.setMaxLength(120)
        brand.setPlaceholderText("e.g. Panadol Extra")
        generic = QLineEdit(existing.generic_name if existing else "")
        generic.setMaxLength(120)
        generic.setPlaceholderText("e.g. Paracetamol + Caffeine")
        strength = QLineEdit(existing.strength if existing else "")
        strength.setMaxLength(60)
        strength.setPlaceholderText("e.g. 500mg")
        form_combo = QComboBox()
        form_combo.addItems(DOSAGE_FORMS)
        if existing and existing.dosage_form in DOSAGE_FORMS:
            form_combo.setCurrentText(existing.dosage_form)
        barcode = QLineEdit(existing.barcode or "" if existing else "")
        barcode.setMaxLength(60)
        barcode.setPlaceholderText("Scan or type barcode")
        reorder = QSpinBox()
        reorder.setRange(0, 10000)
        reorder.setValue(existing.reorder_level if existing else 10)
        rx = QCheckBox("Prescription Required (Rx)")
        rx.setChecked(existing.requires_prescription if existing else False)

        form.addRow("Brand Name *:", brand)
        form.addRow("Generic Name *:", generic)
        form.addRow("Strength:", strength)
        form.addRow("Dosage Form:", form_combo)
        form.addRow("Barcode:", barcode)
        form.addRow("Reorder Level:", reorder)
        form.addRow("", rx)

        def _save() -> None:
            try:
                if existing:
                    self._meds.update_medicine(
                        actor=self._actor,
                        medicine_id=existing.id,
                        brand_name=brand.text(),
                        generic_name=generic.text(),
                        strength=strength.text(),
                        dosage_form=form_combo.currentText(),
                        barcode=barcode.text(),
                        reorder_level=reorder.value(),
                        requires_prescription=rx.isChecked(),
                    )
                else:
                    self._meds.create_medicine(
                        actor=self._actor,
                        brand_name=brand.text(),
                        generic_name=generic.text(),
                        strength=strength.text(),
                        dosage_form=form_combo.currentText(),
                        barcode=barcode.text(),
                        reorder_level=reorder.value(),
                        requires_prescription=rx.isChecked(),
                    )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Validation", exc.message)

        dlg.set_actions("Save Medicine", _save)
        if dlg.exec():
            self.refresh_data()


class PurchasesPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        medicine_service: MedicineService,
        purchase_service: PurchaseService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._meds = medicine_service
        self._purchases = purchase_service

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Purchases & Stock Intake")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()
        if self._actor.has_permission(PermissionCode.PURCHASES_CREATE):
            btn = QPushButton("+ New Purchase")
            btn.setProperty("class", "primary")
            btn.clicked.connect(self._open_new_purchase)
            hdr.addWidget(btn)
        root.addLayout(hdr)

        self.empty_hint = make_empty_hint(
            "No purchases recorded yet. "
            "Add a Supplier and Medicine first, then click + New Purchase."
        )
        root.addWidget(self.empty_hint)

        self.table = make_table(
            ["Purchase #", "Date", "Supplier", "Ref #", "Total", "Paid", "Due"],
            stretch_cols=(2,),
        )
        root.addWidget(self.table)

    def refresh_data(self) -> None:
        curr = self._pharmacy.currency_code
        rows = self._purchases.list_purchases(actor=self._actor)
        self.table.setRowCount(len(rows))
        self.empty_hint.setVisible(len(rows) == 0)
        for i, p in enumerate(rows):
            self.table.setItem(i, 0, text_cell(p.purchase_number))
            self.table.setItem(i, 1, text_cell(p.purchase_date))
            self.table.setItem(i, 2, text_cell(p.supplier_name))
            self.table.setItem(i, 3, text_cell(p.supplier_invoice_no or ""))
            self.table.setItem(i, 4, numeric_cell(Money(p.total_minor).format(curr)))
            self.table.setItem(i, 5, numeric_cell(Money(p.amount_paid_minor).format(curr)))
            self.table.setItem(i, 6, numeric_cell(Money(p.outstanding_minor).format(curr)))

    def _open_new_purchase(self) -> None:
        suppliers = self._purchases.list_suppliers(actor=self._actor)
        meds = self._meds.search_medicines(actor=self._actor)
        if not suppliers or not meds:
            QMessageBox.information(
                self, "Setup Needed", "Add at least one Supplier and one Medicine first."
            )
            return

        dlg = MedcozModalDialog(
            self,
            title="Post New Purchase",
            subtitle="Add one or more medicine batches and update supplier payables atomically.",
            icon_name="purchases",
            min_width=700,
        )
        lay = dlg.body_layout

        hdr_form = dlg.create_form()
        sup_c = QComboBox()
        for s in suppliers:
            sup_c.addItem(s.name, s.id)
        ref_in = QLineEdit()
        ref_in.setMaxLength(60)
        ref_in.setPlaceholderText("Optional supplier invoice reference")
        hdr_form.addRow("Supplier *:", sup_c)
        hdr_form.addRow("Supplier Invoice #:", ref_in)

        # Item builder row
        item_form = dlg.create_form()
        med_c = QComboBox()
        for m in meds:
            med_c.addItem(m.display_name, m.id)
        batch_in = QLineEdit()
        batch_in.setMaxLength(40)
        batch_in.setPlaceholderText("e.g. BATCH-2026-01")
        exp_in = make_expiry_date_edit(default_days=365)
        qty_in = QSpinBox()
        qty_in.setRange(1, 100000)
        qty_in.setValue(30)
        cost_in = QLineEdit("10.00")
        cost_in.setMaxLength(12)
        cost_in.setValidator(make_money_validator(cost_in))
        sell_in = QLineEdit("15.00")
        sell_in.setMaxLength(12)
        sell_in.setValidator(make_money_validator(sell_in))

        item_form.addRow("Medicine *:", med_c)
        item_form.addRow("Batch Number *:", batch_in)
        item_form.addRow("Expiry Date *:", exp_in)
        item_form.addRow("Quantity *:", qty_in)
        item_form.addRow("Unit Cost *:", cost_in)
        item_form.addRow("Unit Selling Price *:", sell_in)

        line_items: list[tuple[str, PurchaseItemInput]] = []
        items_table = make_table(
            ["Medicine", "Batch #", "Expiry", "Qty", "Cost", "Line Total"],
            stretch_cols=(0,),
        )
        items_table.setMinimumHeight(140)
        total_lbl = QLabel(f"Purchase Total: {Money(0).format(self._pharmacy.currency_code)}")
        total_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F4C45;")

        def _refresh_lines() -> None:
            curr = self._pharmacy.currency_code
            items_table.setRowCount(len(line_items))
            grand = 0
            for idx, (m_name, inp) in enumerate(line_items):
                line_total = inp.quantity * inp.unit_cost_minor
                grand += line_total
                items_table.setItem(idx, 0, text_cell(m_name))
                items_table.setItem(idx, 1, text_cell(inp.batch_number))
                items_table.setItem(idx, 2, text_cell(inp.expiry_date))
                items_table.setItem(idx, 3, numeric_cell(str(inp.quantity)))
                items_table.setItem(idx, 4, numeric_cell(Money(inp.unit_cost_minor).format(curr)))
                items_table.setItem(idx, 5, numeric_cell(Money(line_total).format(curr)))
            total_lbl.setText(f"Purchase Total: {Money(grand).format(curr)}")

        def _add_line() -> None:
            try:
                batch_txt = batch_in.text().strip().upper()
                if not batch_txt:
                    QMessageBox.warning(dlg, "Validation", "Enter a batch number.")
                    return
                inp = PurchaseItemInput(
                    medicine_id=str(med_c.currentData()),
                    batch_number=batch_txt,
                    expiry_date=exp_in.date().toString("yyyy-MM-dd"),
                    quantity=qty_in.value(),
                    unit_cost_minor=Money.parse(cost_in.text()).minor_units,
                    selling_price_minor=Money.parse(sell_in.text()).minor_units,
                )
                line_items.append((med_c.currentText(), inp))
                batch_in.clear()
                _refresh_lines()
            except AppError as exc:
                QMessageBox.warning(dlg, "Validation", exc.message)

        def _remove_line() -> None:
            row = items_table.currentRow()
            if 0 <= row < len(line_items):
                line_items.pop(row)
                _refresh_lines()

        line_btns = QHBoxLayout()
        add_line_btn = QPushButton("+ Add Item to Purchase")
        add_line_btn.setProperty("class", "secondary")
        add_line_btn.clicked.connect(_add_line)
        rem_line_btn = QPushButton("Remove Selected")
        rem_line_btn.setProperty("class", "danger")
        rem_line_btn.clicked.connect(_remove_line)
        line_btns.addWidget(add_line_btn)
        line_btns.addWidget(rem_line_btn)
        line_btns.addStretch()
        lay.addLayout(line_btns)

        lay.addWidget(items_table)

        pay_row = QHBoxLayout()
        paid_in = QLineEdit("0")
        paid_in.setMaxLength(12)
        paid_in.setValidator(make_money_validator(paid_in))
        pay_row.addWidget(total_lbl)
        pay_row.addStretch()
        pay_row.addWidget(QLabel("Amount Paid Now:"))
        pay_row.addWidget(paid_in)
        lay.addLayout(pay_row)

        def _save() -> None:
            try:
                # Convenience: if user filled fields and clicked Post directly with empty table
                if not line_items and batch_in.text().strip():
                    _add_line()
                if not line_items:
                    QMessageBox.warning(
                        dlg, "Validation", "Add at least one medicine item to the purchase."
                    )
                    return
                self._purchases.create_purchase(
                    actor=self._actor,
                    supplier_id=str(sup_c.currentData()),
                    supplier_invoice_no=ref_in.text() or None,
                    items=[inp for _name, inp in line_items],
                    amount_paid_minor=Money.parse(paid_in.text() or "0").minor_units,
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Purchase Error", exc.message)

        dlg.set_actions("Post Purchase", _save)
        if dlg.exec():
            self.refresh_data()


class CustomersPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        customer_service: CustomerService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._customers = customer_service
        self._items: list[Customer] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Customers & Credit Ledger")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()
        if self._actor.has_permission(PermissionCode.PAYMENTS_RECORD):
            pay_btn = QPushButton("Receive Payment")
            pay_btn.setProperty("class", "secondary")
            pay_btn.clicked.connect(self._receive_payment)
            hdr.addWidget(pay_btn)
        if self._actor.has_permission(PermissionCode.CUSTOMERS_MANAGE):
            add_btn = QPushButton("+ Add Customer")
            add_btn.setProperty("class", "primary")
            add_btn.clicked.connect(self._add_customer)
            hdr.addWidget(add_btn)
        root.addLayout(hdr)

        self.empty_hint = make_empty_hint(
            "No customers yet. Click + Add Customer to track credit balances and payments."
        )
        root.addWidget(self.empty_hint)

        self.table = make_table(
            ["Name", "Phone", "Credit Limit", "Outstanding Balance"],
            stretch_cols=(0,),
        )
        root.addWidget(self.table)

    def refresh_data(self) -> None:
        curr = self._pharmacy.currency_code
        self._items = self._customers.list_customers(actor=self._actor)
        self.table.setRowCount(len(self._items))
        self.empty_hint.setVisible(len(self._items) == 0)
        for i, c in enumerate(self._items):
            self.table.setItem(i, 0, text_cell(c.name))
            self.table.setItem(i, 1, text_cell(c.phone or ""))
            lim = (
                Money(c.credit_limit_minor).format(curr)
                if c.credit_limit_minor > 0
                else "Unlimited"
            )
            self.table.setItem(i, 2, numeric_cell(lim))
            self.table.setItem(i, 3, numeric_cell(Money(c.outstanding_minor).format(curr)))

    def _add_customer(self) -> None:
        dlg = MedcozModalDialog(
            self,
            title="Add Customer",
            subtitle="Create a customer profile for credit sales and payment ledgers.",
            icon_name="customers",
        )
        form = dlg.create_form()
        name_in = QLineEdit()
        name_in.setMaxLength(120)
        name_in.setPlaceholderText("Customer full name")
        phone_in = QLineEdit()
        phone_in.setMaxLength(40)
        phone_in.setPlaceholderText("e.g. 0300-1234567")
        lim_in = QLineEdit("0")
        lim_in.setMaxLength(12)
        lim_in.setValidator(make_money_validator(lim_in))
        form.addRow("Name *:", name_in)
        form.addRow("Phone:", phone_in)
        form.addRow("Credit Limit (0 = Unlimited):", lim_in)

        def _save() -> None:
            try:
                self._customers.create_customer(
                    actor=self._actor,
                    name=name_in.text(),
                    phone=phone_in.text() or None,
                    credit_limit_minor=Money.parse(lim_in.text() or "0").minor_units,
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Error", exc.message)

        dlg.set_actions("Save Customer", _save)
        if dlg.exec():
            self.refresh_data()

    def _receive_payment(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._items):
            QMessageBox.information(self, "Select Customer", "Select a customer row first.")
            return
        c = self._items[row]
        curr = self._pharmacy.currency_code
        dlg = MedcozModalDialog(
            self,
            title=f"Receive Payment — {c.name}",
            subtitle=f"Outstanding balance: {Money(c.outstanding_minor).format(curr)}",
            icon_name="customers",
        )
        form = dlg.create_form()
        default_amt = f"{c.outstanding_minor / 100:.2f}" if c.outstanding_minor > 0 else ""
        amt_in = make_money_input(default_amt, placeholder="Amount received")
        method_c = QComboBox()
        method_c.addItems(["CASH", "BANK", "CARD"])
        notes_in = QLineEdit()
        notes_in.setMaxLength(160)
        notes_in.setPlaceholderText("Optional reference or note")

        form.addRow("Amount Received *:", amt_in)
        form.addRow("Payment Method:", method_c)
        form.addRow("Notes:", notes_in)

        def _save() -> None:
            try:
                self._customers.record_payment(
                    actor=self._actor,
                    customer_id=c.id,
                    amount_minor=Money.parse(amt_in.text()).minor_units,
                    payment_method=method_c.currentText(),
                    notes=notes_in.text() or None,
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Payment Error", exc.message)

        dlg.set_actions("Record Payment", _save)
        if dlg.exec():
            self.refresh_data()


class SuppliersPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        purchase_service: PurchaseService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._purchases = purchase_service
        self._items: list[Supplier] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Suppliers & Payables")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()
        if self._actor.has_permission(PermissionCode.PAYMENTS_RECORD):
            pay_btn = QPushButton("Pay Supplier")
            pay_btn.setProperty("class", "secondary")
            pay_btn.clicked.connect(self._pay_supplier)
            hdr.addWidget(pay_btn)
        if self._actor.has_permission(PermissionCode.SUPPLIERS_MANAGE):
            add_btn = QPushButton("+ Add Supplier")
            add_btn.setProperty("class", "primary")
            add_btn.clicked.connect(self._add_supplier)
            hdr.addWidget(add_btn)
        root.addLayout(hdr)

        self.empty_hint = make_empty_hint(
            "No suppliers yet. Click + Add Supplier before recording stock purchases."
        )
        root.addWidget(self.empty_hint)

        self.table = make_table(
            ["Supplier", "Contact Person", "Phone", "Payable Balance"],
            stretch_cols=(0, 1),
        )
        root.addWidget(self.table)

    def refresh_data(self) -> None:
        curr = self._pharmacy.currency_code
        self._items = self._purchases.list_suppliers(actor=self._actor)
        self.table.setRowCount(len(self._items))
        self.empty_hint.setVisible(len(self._items) == 0)
        for i, s in enumerate(self._items):
            self.table.setItem(i, 0, text_cell(s.name))
            self.table.setItem(i, 1, text_cell(s.contact_person or ""))
            self.table.setItem(i, 2, text_cell(s.phone or ""))
            self.table.setItem(i, 3, numeric_cell(Money(s.payable_minor).format(curr)))

    def _add_supplier(self) -> None:
        dlg = MedcozModalDialog(
            self,
            title="Add Supplier",
            subtitle="Register a distributor or wholesaler for purchase orders and payables.",
            icon_name="suppliers",
        )
        form = dlg.create_form()
        name_in = QLineEdit()
        name_in.setMaxLength(120)
        name_in.setPlaceholderText("Company or distributor name")
        contact_in = QLineEdit()
        contact_in.setMaxLength(120)
        contact_in.setPlaceholderText("Primary representative")
        phone_in = QLineEdit()
        phone_in.setMaxLength(40)
        phone_in.setPlaceholderText("e.g. 0300-1234567")
        form.addRow("Supplier Name *:", name_in)
        form.addRow("Contact Person:", contact_in)
        form.addRow("Phone:", phone_in)

        def _save() -> None:
            try:
                self._purchases.create_supplier(
                    actor=self._actor,
                    name=name_in.text(),
                    contact_person=contact_in.text() or None,
                    phone=phone_in.text() or None,
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Error", exc.message)

        dlg.set_actions("Save Supplier", _save)
        if dlg.exec():
            self.refresh_data()

    def _pay_supplier(self) -> None:
        row = self.table.currentRow()
        if row < 0 or row >= len(self._items):
            QMessageBox.information(self, "Select Supplier", "Select a supplier row first.")
            return
        s = self._items[row]
        curr = self._pharmacy.currency_code
        dlg = MedcozModalDialog(
            self,
            title=f"Pay Supplier — {s.name}",
            subtitle=f"Current payable balance: {Money(s.payable_minor).format(curr)}",
            icon_name="suppliers",
        )
        form = dlg.create_form()
        default_amt = f"{s.payable_minor / 100:.2f}" if s.payable_minor > 0 else ""
        amt_in = make_money_input(default_amt, placeholder="Amount paid")
        method_c = QComboBox()
        method_c.addItems(["CASH", "BANK", "CARD"])
        notes_in = QLineEdit()
        notes_in.setMaxLength(160)
        notes_in.setPlaceholderText("Optional reference or note")

        form.addRow("Amount Paid *:", amt_in)
        form.addRow("Payment Method:", method_c)
        form.addRow("Notes:", notes_in)

        def _save() -> None:
            try:
                self._purchases.record_supplier_payment(
                    actor=self._actor,
                    supplier_id=s.id,
                    amount_minor=Money.parse(amt_in.text()).minor_units,
                    payment_method=method_c.currentText(),
                    notes=notes_in.text() or None,
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Payment Error", exc.message)

        dlg.set_actions("Record Payment", _save)
        if dlg.exec():
            self.refresh_data()


class ExpensesPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        expense_service: ExpenseService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._expenses = expense_service

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Operating Expenses")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()
        if self._actor.has_permission(PermissionCode.EXPENSES_CREATE):
            btn = QPushButton("+ Add Expense")
            btn.setProperty("class", "primary")
            btn.clicked.connect(self._add_expense)
            hdr.addWidget(btn)
        root.addLayout(hdr)

        self.empty_hint = make_empty_hint(
            "No operating expenses recorded yet. "
            "Click + Add Expense to log rent, utilities, or other costs."
        )
        root.addWidget(self.empty_hint)

        self.table = make_table(
            ["Date", "Category", "Description", "Method", "Amount"],
            stretch_cols=(2,),
        )
        root.addWidget(self.table)

    def refresh_data(self) -> None:
        curr = self._pharmacy.currency_code
        items = self._expenses.list_expenses(actor=self._actor)
        self.table.setRowCount(len(items))
        self.empty_hint.setVisible(len(items) == 0)
        for i, e in enumerate(items):
            self.table.setItem(i, 0, text_cell(e.expense_date))
            self.table.setItem(i, 1, text_cell(e.category_name))
            self.table.setItem(i, 2, text_cell(e.description))
            self.table.setItem(i, 3, text_cell(e.payment_method))
            self.table.setItem(i, 4, numeric_cell(Money(e.amount_minor).format(curr)))

    def _add_expense(self) -> None:
        cats = self._expenses.list_categories()
        dlg = MedcozModalDialog(
            self,
            title="Add Operating Expense",
            subtitle="Post a pharmacy expense directly into the accounting ledger.",
            icon_name="expenses",
        )
        form = dlg.create_form()
        cat_c = QComboBox()
        for c in cats:
            cat_c.addItem(c.name, c.id)
        amt_in = make_money_input("", placeholder="e.g. 5000.00")
        method_c = QComboBox()
        method_c.addItems(["CASH", "BANK", "CARD"])
        desc_in = QLineEdit()
        desc_in.setMaxLength(200)
        desc_in.setPlaceholderText("e.g. Monthly electricity bill")
        form.addRow("Category:", cat_c)
        form.addRow("Amount *:", amt_in)
        form.addRow("Payment Method:", method_c)
        form.addRow("Description *:", desc_in)

        def _save() -> None:
            try:
                self._expenses.create_expense(
                    actor=self._actor,
                    category_id=str(cat_c.currentData()),
                    amount_minor=Money.parse(amt_in.text()).minor_units,
                    description=desc_in.text(),
                    payment_method=method_c.currentText(),
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Error", exc.message)

        dlg.set_actions("Save Expense", _save)
        if dlg.exec():
            self.refresh_data()
