import html

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from medcoz.core.exceptions import AppError
from medcoz.core.money import Money
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import PharmacyProfile, UserAccount
from medcoz.services.customer_service import CustomerService
from medcoz.services.medicine_service import Medicine, MedicineService
from medcoz.services.report_service import ReportService
from medcoz.services.sales_service import CartItemInput, SalesService
from medcoz.ui.widgets import (
    MedcozModalDialog,
    make_empty_hint,
    make_money_validator,
    make_table,
    numeric_cell,
    text_cell,
)


class PosPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        medicine_service: MedicineService,
        sales_service: SalesService,
        customer_service: CustomerService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._meds = medicine_service
        self._sales = sales_service
        self._customers = customer_service
        self._cart: list[dict[str, object]] = []
        self._catalog: list[Medicine] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        title = QLabel("Point of Sale & Invoices")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        root.addWidget(title)

        self._can_create_sale = self._actor.has_permission(
            PermissionCode.SALES_CREATE
        ) and self._actor.has_permission(PermissionCode.MEDICINES_VIEW)

        self.tabs = QTabWidget()
        if self._can_create_sale:
            self.tabs.addTab(self._build_pos_tab(), "New Sale (POS)")
        self.tabs.addTab(self._build_history_tab(), "Sales History")
        root.addWidget(self.tabs)

        if self._can_create_sale:
            self._bind_shortcuts()

    def _bind_shortcuts(self) -> None:
        QShortcut(QKeySequence("F2"), self).activated.connect(self._focus_search)
        QShortcut(QKeySequence("F9"), self).activated.connect(self._checkout)
        QShortcut(QKeySequence("Ctrl+Return"), self).activated.connect(self._checkout)
        QShortcut(QKeySequence("Delete"), self.cart_table).activated.connect(
            self._remove_cart_item
        )
        QShortcut(QKeySequence("+"), self.cart_table).activated.connect(
            lambda: self._step_cart_qty(1)
        )
        QShortcut(QKeySequence("="), self.cart_table).activated.connect(
            lambda: self._step_cart_qty(1)
        )
        QShortcut(QKeySequence("-"), self.cart_table).activated.connect(
            lambda: self._step_cart_qty(-1)
        )

    def _focus_search(self) -> None:
        self.tabs.setCurrentIndex(0)
        self.search_input.setFocus()
        self.search_input.selectAll()

    def _build_pos_tab(self) -> QWidget:
        w = QWidget()
        main = QHBoxLayout(w)
        main.setSpacing(16)

        # Left: Medicine search & barcode scan
        left = QVBoxLayout()
        search_row = QHBoxLayout()
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Scan barcode or search medicine (F2)...")
        self.search_input.textChanged.connect(self._load_catalog)
        self.search_input.returnPressed.connect(self._on_barcode_enter)
        search_row.addWidget(self.search_input)
        left.addLayout(search_row)

        self.med_empty_hint = make_empty_hint(
            "No medicines available. Add medicines and stock batches first."
        )
        left.addWidget(self.med_empty_hint)

        self.med_table = make_table(
            ["Medicine", "Generic", "Valid Stock", "Price"],
            stretch_cols=(0, 1),
        )
        self.med_table.cellDoubleClicked.connect(self._add_selected_row)
        left.addWidget(self.med_table)

        add_btn = QPushButton("+ Add Selected to Cart")
        add_btn.setProperty("class", "primary")
        add_btn.clicked.connect(self._add_selected_button)
        left.addWidget(add_btn)
        main.addLayout(left, 3)

        # Right: Cart & Checkout panel
        right_card = QFrame()
        right_card.setProperty("class", "card")
        right = QVBoxLayout(right_card)
        right.setContentsMargins(16, 16, 16, 16)
        right.setSpacing(10)

        cart_lbl = QLabel("Current Bill (FEFO Auto-Allocation)")
        cart_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F4C45;")
        right.addWidget(cart_lbl)

        self.cart_table = make_table(["Item", "Qty", "Price", "Total"], stretch_cols=(0,))
        right.addWidget(self.cart_table)

        cart_btns = QHBoxLayout()
        minus_btn = QPushButton("−")
        minus_btn.setProperty("class", "icon-btn")
        minus_btn.setFixedSize(34, 34)
        minus_btn.setToolTip("Decrease quantity (-)")
        minus_btn.clicked.connect(lambda: self._step_cart_qty(-1))

        plus_btn = QPushButton("+")
        plus_btn.setProperty("class", "icon-btn")
        plus_btn.setFixedSize(34, 34)
        plus_btn.setToolTip("Increase quantity (+)")
        plus_btn.clicked.connect(lambda: self._step_cart_qty(1))

        qty_btn = QPushButton("Set Qty")
        qty_btn.setProperty("class", "secondary")
        qty_btn.clicked.connect(self._change_cart_qty)

        rem_btn = QPushButton("Remove (Del)")
        rem_btn.setProperty("class", "danger")
        rem_btn.clicked.connect(self._remove_cart_item)

        cart_btns.addWidget(minus_btn)
        cart_btns.addWidget(plus_btn)
        cart_btns.addWidget(qty_btn)
        cart_btns.addWidget(rem_btn)
        right.addLayout(cart_btns)

        self.customer_combo = QComboBox()
        right.addWidget(QLabel("Customer (required for credit/partial):"))
        right.addWidget(self.customer_combo)

        pay_row = QHBoxLayout()
        self.method_combo = QComboBox()
        self.method_combo.addItems(["CASH", "BANK", "CARD"])
        self.discount_input = QLineEdit("0")
        self.discount_input.setPlaceholderText("Discount PKR")
        self.discount_input.setValidator(make_money_validator(self.discount_input))
        self.discount_input.textChanged.connect(self._refresh_totals)
        self.paid_input = QLineEdit()
        self.paid_input.setPlaceholderText("Amount Paid (blank = full)")
        self.paid_input.setValidator(make_money_validator(self.paid_input))
        pay_row.addWidget(self.method_combo)
        pay_row.addWidget(self.discount_input)
        pay_row.addWidget(self.paid_input)
        right.addLayout(pay_row)

        self.total_label = QLabel("Total: PKR 0.00")
        self.total_label.setStyleSheet("font-size: 18px; font-weight: 800; color: #132220;")
        right.addWidget(self.total_label)

        checkout_btn = QPushButton("Complete Sale (F9)")
        checkout_btn.setProperty("class", "primary")
        checkout_btn.clicked.connect(self._checkout)
        right.addWidget(checkout_btn)

        main.addWidget(right_card, 2)
        return w

    def _build_history_tab(self) -> QWidget:
        w = QWidget()
        lay = QVBoxLayout(w)
        self.history_empty_hint = make_empty_hint(
            "No sales recorded yet. Complete a sale in the New Sale (POS) tab."
        )
        lay.addWidget(self.history_empty_hint)

        self.history_table = make_table(
            ["Invoice #", "Date", "Customer", "Total", "Paid", "COGS", "Status"],
            stretch_cols=(2,),
        )
        lay.addWidget(self.history_table)

        btns = QHBoxLayout()
        pdf_btn = QPushButton("Save 80mm PDF Receipt")
        pdf_btn.setProperty("class", "primary")
        pdf_btn.clicked.connect(self._export_selected_receipt)
        btns.addWidget(pdf_btn)

        if self._actor.has_permission(PermissionCode.SALES_VOID):
            void_btn = QPushButton("Void Selected Sale")
            void_btn.setProperty("class", "danger")
            void_btn.clicked.connect(self._void_selected_sale)
            btns.addWidget(void_btn)

        btns.addStretch()
        lay.addLayout(btns)
        return w

    def refresh_data(self) -> None:
        if self._can_create_sale:
            self._load_catalog()
            self._load_customers()
        self._load_history()

    def _load_customers(self) -> None:
        self.customer_combo.clear()
        self.customer_combo.addItem("Walk-in Customer", None)
        for c in self._customers.list_customers(actor=self._actor):
            self.customer_combo.addItem(c.name, c.id)

    def _load_catalog(self) -> None:
        self._catalog = self._meds.search_medicines(
            actor=self._actor, query=self.search_input.text()
        )
        curr = self._pharmacy.currency_code
        self.med_table.setRowCount(len(self._catalog))
        if not self._catalog:
            if self.search_input.text().strip():
                self.med_empty_hint.setText("No medicines match your search.")
            else:
                self.med_empty_hint.setText(
                    "No medicines available. Add medicines and stock batches first."
                )
            self.med_empty_hint.setVisible(True)
        else:
            self.med_empty_hint.setVisible(False)
        for i, m in enumerate(self._catalog):
            self.med_table.setItem(i, 0, text_cell(m.display_name))
            self.med_table.setItem(i, 1, text_cell(m.generic_name))
            self.med_table.setItem(i, 2, numeric_cell(str(m.available_stock)))
            price_str = (
                Money(m.selling_price_minor).format(curr)
                if m.selling_price_minor is not None
                else "--"
            )
            self.med_table.setItem(i, 3, numeric_cell(price_str))

    def _on_barcode_enter(self) -> None:
        code = self.search_input.text().strip()
        if not code:
            return
        med = self._meds.find_by_barcode(actor=self._actor, barcode=code)
        if med is not None:
            self._add_med_to_cart(med)
            self.search_input.clear()

    def _add_selected_row(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._catalog):
            self._add_med_to_cart(self._catalog[row])

    def _add_selected_button(self) -> None:
        row = self.med_table.currentRow()
        if row >= 0:
            self._add_selected_row(row, 0)

    def _add_med_to_cart(self, med: Medicine) -> None:
        if med.available_stock <= 0 or med.selling_price_minor is None:
            QMessageBox.warning(self, "Out of Stock", f"{med.display_name} has no valid stock.")
            return
        for idx, item in enumerate(self._cart):
            if item["medicine_id"] == med.id:
                if int(item["qty"]) >= med.available_stock:  # type: ignore[call-overload]
                    QMessageBox.warning(
                        self, "Stock Limit", f"Max valid stock is {med.available_stock}."
                    )
                    return
                item["qty"] = int(item["qty"]) + 1  # type: ignore[call-overload]
                self._refresh_cart(select_row=idx)
                return
        self._cart.append(
            {
                "medicine_id": med.id,
                "name": med.display_name,
                "qty": 1,
                "max_stock": med.available_stock,
                "price_minor": med.selling_price_minor,
            }
        )
        self._refresh_cart(select_row=len(self._cart) - 1)

    def _step_cart_qty(self, delta: int) -> None:
        row = self.cart_table.currentRow()
        if row < 0 or row >= len(self._cart):
            return
        item = self._cart[row]
        next_qty = int(item["qty"]) + delta  # type: ignore[call-overload]
        max_stock = int(item["max_stock"])  # type: ignore[call-overload]
        if next_qty <= 0:
            self._cart.pop(row)
            self._refresh_cart()
        elif next_qty <= max_stock:
            item["qty"] = next_qty
            self._refresh_cart(select_row=row)
        else:
            QMessageBox.warning(self, "Stock Limit", f"Max valid stock is {max_stock}.")

    def _change_cart_qty(self) -> None:
        row = self.cart_table.currentRow()
        if row < 0 or row >= len(self._cart):
            return
        item = self._cart[row]
        max_stock = int(item["max_stock"])  # type: ignore[call-overload]
        unit_price = int(item["price_minor"])  # type: ignore[call-overload]
        curr = self._pharmacy.currency_code

        dlg = MedcozModalDialog(
            self,
            title="Update Quantity",
            subtitle=f"{item['name']}  •  Max available: {max_stock}",
            icon_name="pos",
            min_width=400,
        )
        form = dlg.create_form()

        qty_in = QSpinBox()
        qty_in.setRange(1, max_stock)
        qty_in.setValue(int(item["qty"]))  # type: ignore[call-overload]
        qty_in.selectAll()

        line_total_lbl = QLabel(Money(qty_in.value() * unit_price).format(curr))
        line_total_lbl.setStyleSheet("font-weight: 700; color: #0F4C45;")
        qty_in.valueChanged.connect(
            lambda v: line_total_lbl.setText(Money(v * unit_price).format(curr))
        )

        form.addRow("Quantity *:", qty_in)
        form.addRow("Line Total:", line_total_lbl)

        def _apply() -> None:
            item["qty"] = qty_in.value()
            dlg.accept()

        dlg.set_actions("Update Quantity", _apply)
        if dlg.exec():
            self._refresh_cart(select_row=row)

    def _remove_cart_item(self) -> None:
        row = self.cart_table.currentRow()
        if 0 <= row < len(self._cart):
            self._cart.pop(row)
            self._refresh_cart()

    def _refresh_cart(self, *, select_row: int | None = None) -> None:
        curr = self._pharmacy.currency_code
        self.cart_table.setRowCount(len(self._cart))
        for i, item in enumerate(self._cart):
            qty = int(item["qty"])  # type: ignore[call-overload]
            price = int(item["price_minor"])  # type: ignore[call-overload]
            self.cart_table.setItem(i, 0, text_cell(str(item["name"])))
            self.cart_table.setItem(i, 1, numeric_cell(str(qty)))
            self.cart_table.setItem(i, 2, numeric_cell(Money(price).format(curr)))
            self.cart_table.setItem(i, 3, numeric_cell(Money(qty * price).format(curr)))
        if select_row is not None and 0 <= select_row < len(self._cart):
            self.cart_table.selectRow(select_row)
        self._refresh_totals()

    def _refresh_totals(self) -> None:
        curr = self._pharmacy.currency_code
        subtotal = sum(
            int(i["qty"]) * int(i["price_minor"])  # type: ignore[call-overload]
            for i in self._cart
        )
        try:
            disc = Money.parse(self.discount_input.text() or "0").minor_units
        except AppError:
            disc = 0
        total = max(0, subtotal - disc)
        self.total_label.setText(f"Total: {Money(total).format(curr)}")

    def _checkout(self) -> None:
        if not self._cart:
            return
        try:
            subtotal = sum(
                int(i["qty"]) * int(i["price_minor"])  # type: ignore[call-overload]
                for i in self._cart
            )
            disc = Money.parse(self.discount_input.text() or "0").minor_units
            total = subtotal - disc
            paid = (
                total
                if not self.paid_input.text().strip()
                else Money.parse(self.paid_input.text()).minor_units
            )
            sale = self._sales.create_sale(
                actor=self._actor,
                items=[
                    CartItemInput(
                        medicine_id=str(i["medicine_id"]),
                        medicine_name=str(i["name"]),
                        quantity=int(i["qty"]),  # type: ignore[call-overload]
                        unit_price_minor=int(i["price_minor"]),  # type: ignore[call-overload]
                    )
                    for i in self._cart
                ],
                amount_paid_minor=paid,
                payment_method=self.method_combo.currentText(),
                customer_id=self.customer_combo.currentData(),
                discount_minor=disc,
            )
            self._cart.clear()
            self.discount_input.setText("0")
            self.paid_input.clear()
            self._refresh_cart()
            self.refresh_data()
            QMessageBox.information(
                self,
                "Sale Completed",
                f"Invoice {sale.invoice_number} saved!\n"
                f"Total: {Money(sale.total_minor).format(self._pharmacy.currency_code)}\n"
                f"Exact FEFO COGS: {Money(sale.cogs_minor).format(self._pharmacy.currency_code)}",
            )
        except AppError as exc:
            QMessageBox.warning(self, "Checkout Error", exc.message)

    def _load_history(self) -> None:
        self._sales_list = self._sales.list_sales(actor=self._actor, limit=100)
        curr = self._pharmacy.currency_code
        self.history_table.setRowCount(len(self._sales_list))
        self.history_empty_hint.setVisible(len(self._sales_list) == 0)
        for i, s in enumerate(self._sales_list):
            self.history_table.setItem(i, 0, text_cell(s.invoice_number))
            self.history_table.setItem(i, 1, text_cell(s.sale_date))
            self.history_table.setItem(i, 2, text_cell(s.customer_name or "Walk-in"))
            self.history_table.setItem(i, 3, numeric_cell(Money(s.total_minor).format(curr)))
            self.history_table.setItem(i, 4, numeric_cell(Money(s.amount_paid_minor).format(curr)))
            self.history_table.setItem(i, 5, numeric_cell(Money(s.cogs_minor).format(curr)))
            self.history_table.setItem(i, 6, text_cell(s.status))

    def _export_selected_receipt(self) -> None:
        row = self.history_table.currentRow()
        if row < 0 or row >= len(self._sales_list):
            QMessageBox.information(self, "Receipt", "Select an invoice row first.")
            return
        sale = self._sales_list[row]
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Receipt PDF", f"{sale.invoice_number}.pdf", "PDF Files (*.pdf)"
        )
        if not path:
            return
        items = self._sales.get_sale_items(actor=self._actor, sale_id=sale.id)
        ReportService.generate_receipt_pdf(
            output_path=path, pharmacy=self._pharmacy, sale=sale, items=items
        )
        QMessageBox.information(self, "Receipt Saved", f"Saved PDF receipt to:\n{path}")

    def _void_selected_sale(self) -> None:
        row = self.history_table.currentRow()
        if row < 0 or row >= len(self._sales_list):
            QMessageBox.information(self, "Select Sale", "Select an invoice row first.")
            return
        sale = self._sales_list[row]
        curr = self._pharmacy.currency_code
        total_str = Money(sale.total_minor).format(curr)

        dlg = MedcozModalDialog(
            self,
            title=f"Confirm Void Sale — {sale.invoice_number}",
            subtitle="Reverses journal entries and restores batch stock to inventory.",
            icon_name="pos",
            min_width=460,
            danger=True,
        )

        safe_inv = html.escape(sale.invoice_number)
        safe_cust = html.escape(sale.customer_name or "Walk-in")
        summary = QLabel(
            f"<b>Invoice:</b> {safe_inv}<br/>"
            f"<b>Customer:</b> {safe_cust}<br/>"
            f"<b>Total Amount:</b> {total_str}"
        )
        summary.setStyleSheet("font-size: 13px; color: #132220;")
        dlg.body_layout.addWidget(summary)

        warn = QLabel(
            "Warning: Voiding this sale will restore all sold batch quantities back to "
            "inventory and reverse the accounting journal entries."
        )
        warn.setWordWrap(True)
        warn.setStyleSheet(
            "background-color: #FFF1F2; color: #BE123C; border: 1px solid #FECDD3; "
            "border-radius: 8px; padding: 10px 12px; font-size: 12px; font-weight: 600;"
        )
        dlg.body_layout.addWidget(warn)

        form = dlg.create_form()
        reason_in = QLineEdit()
        reason_in.setMaxLength(200)
        reason_in.setPlaceholderText("e.g., Customer returned items or billing mistake")
        form.addRow("Void Reason *:", reason_in)

        def _confirm() -> None:
            reason = reason_in.text().strip()
            if not reason:
                QMessageBox.warning(dlg, "Reason Required", "Please enter a reason to void.")
                return
            try:
                self._sales.void_sale(actor=self._actor, sale_id=sale.id, reason=reason)
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Void Error", exc.message)

        dlg.set_actions("Void Sale && Restore Stock", _confirm, danger=True)

        if dlg.exec():
            self.refresh_data()
            QMessageBox.information(
                self, "Voided", f"{sale.invoice_number} voided and stock restored."
            )
