import html

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from medcoz.core.database import DatabaseManager, default_db_path
from medcoz.core.exceptions import AppError
from medcoz.core.money import Money
from medcoz.core.permissions import PermissionCode, RoleCode
from medcoz.services.auth_service import AuthService, PharmacyProfile, UserAccount
from medcoz.services.report_service import ReportService
from medcoz.ui.logo import MedcozLogoWidget
from medcoz.ui.widgets import (
    MedcozModalDialog,
    make_date_edit,
    make_table,
    numeric_cell,
    text_cell,
)


class ReportsPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        db: DatabaseManager,
        report_service: ReportService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._db = db
        self._reports = report_service

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        hdr = QHBoxLayout()
        title = QLabel("Reports, Accounting & Backups")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()

        if self._actor.has_permission(PermissionCode.REPORTS_PROFIT_VIEW):
            xl_btn = QPushButton("Export Excel (.xlsx)")
            xl_btn.setProperty("class", "secondary")
            xl_btn.clicked.connect(self._export_excel)
            hdr.addWidget(xl_btn)

        if self._actor.has_permission(PermissionCode.BACKUP_MANAGE):
            bkp_btn = QPushButton("Backup DB")
            bkp_btn.setProperty("class", "primary")
            bkp_btn.clicked.connect(self._backup_db)
            rst_btn = QPushButton("Restore DB")
            rst_btn.setProperty("class", "danger")
            rst_btn.clicked.connect(self._restore_db)
            hdr.addWidget(bkp_btn)
            hdr.addWidget(rst_btn)
        root.addLayout(hdr)

        can_view_pnl = self._actor.has_permission(PermissionCode.REPORTS_PROFIT_VIEW)
        can_view_tb = self._actor.has_permission(PermissionCode.ACCOUNTING_VIEW)
        self._can_view_pnl = can_view_pnl
        self._can_view_tb = can_view_tb

        # Date range filter bar (only relevant for P&L / Excel reports)
        today = QDate.currentDate()
        month_start = QDate(today.year(), today.month(), 1)
        self.from_date_edit = make_date_edit(month_start)
        self.to_date_edit = make_date_edit(today)
        if can_view_pnl:
            filter_row = QHBoxLayout()
            load_btn = QPushButton("Load Report")
            load_btn.setProperty("class", "primary")
            load_btn.clicked.connect(self.refresh_data)

            filter_row.addWidget(QLabel("From:"))
            filter_row.addWidget(self.from_date_edit)
            filter_row.addWidget(QLabel("To:"))
            filter_row.addWidget(self.to_date_edit)
            filter_row.addWidget(load_btn)
            filter_row.addStretch()
            root.addLayout(filter_row)

            self.pnl_card = QFrame()
            self.pnl_card.setProperty("class", "card")
            pnl_lay = QVBoxLayout(self.pnl_card)
            pnl_lay.setContentsMargins(16, 14, 16, 14)
            self.pnl_label = QLabel("Loading Profit & Loss...")
            self.pnl_label.setStyleSheet("font-size: 13px; line-height: 1.5;")
            pnl_lay.addWidget(self.pnl_label)
            root.addWidget(self.pnl_card)
        else:
            self.pnl_label = QLabel()

        if can_view_tb:
            self.tb_status = QLabel("Trial Balance")
            self.tb_status.setStyleSheet("font-size: 14px; font-weight: 700; color: #0F4C45;")
            root.addWidget(self.tb_status)

            self.tb_table = make_table(
                ["Code", "Account", "Type", "Debit", "Credit"],
                stretch_cols=(1,),
            )
            root.addWidget(self.tb_table)
        else:
            self.tb_status = QLabel()
            self.tb_table = make_table(
                ["Code", "Account", "Type", "Debit", "Credit"],
                stretch_cols=(1,),
            )
            self.tb_table.setVisible(False)

        if not can_view_pnl and not can_view_tb:
            backup_card = QFrame()
            backup_card.setProperty("class", "card")
            bkp_lay = QVBoxLayout(backup_card)
            bkp_lay.setContentsMargins(20, 18, 20, 18)
            bkp_lay.setSpacing(6)
            bkp_title = QLabel("Offline Database Backup & Restore")
            bkp_title.setStyleSheet("font-size: 15px; font-weight: 700; color: #0F4C45;")
            bkp_desc = QLabel(
                "Use Backup DB above to save a local SQLite copy of your pharmacy data, "
                "or Restore DB to recover from a previous backup."
            )
            bkp_desc.setWordWrap(True)
            bkp_desc.setStyleSheet("color: #526663; font-size: 13px;")
            bkp_lay.addWidget(bkp_title)
            bkp_lay.addWidget(bkp_desc)
            root.addWidget(backup_card)
            root.addStretch()

    def _selected_date_range(self) -> tuple[str, str]:
        return (
            self.from_date_edit.date().toString("yyyy-MM-dd"),
            self.to_date_edit.date().toString("yyyy-MM-dd"),
        )

    def refresh_data(self) -> None:
        curr = self._pharmacy.currency_code
        from_iso, to_iso = self._selected_date_range()
        if from_iso > to_iso:
            QMessageBox.warning(
                self, "Invalid Date Range", "'From' date cannot be after 'To' date."
            )
            return

        if self._actor.has_permission(PermissionCode.REPORTS_PROFIT_VIEW):
            pnl = self._reports.get_profit_and_loss(
                actor=self._actor, from_date=from_iso, to_date=to_iso
            )
            self.pnl_label.setText(
                f"<b>Profit &amp; Loss ({from_iso} to {to_iso})</b><br/>"
                f"Net Sales Revenue: <b>{Money(pnl.net_sales_minor).format(curr)}</b> | "
                f"COGS (FEFO): <b>-{Money(pnl.cogs_minor).format(curr)}</b> | "
                f"Gross Profit: <b>{Money(pnl.gross_profit_minor).format(curr)}</b><br/>"
                f"Operating Expenses: <b>-{Money(pnl.operating_expenses_minor).format(curr)}</b> | "
                f"Net Profit: <b style='color:#0F4C45;'>"
                f"{Money(pnl.net_profit_minor).format(curr)}</b>"
            )
        else:
            self.pnl_label.setText("Only owners and accountants can view Profit & Loss.")

        if self._actor.has_permission(PermissionCode.ACCOUNTING_VIEW):
            rows = self._reports.get_trial_balance(actor=self._actor)
            total_dr = sum(r.debit_minor for r in rows)
            total_cr = sum(r.credit_minor for r in rows)
            balanced = "BALANCED" if total_dr == total_cr else "UNBALANCED"
            dr_txt = Money(total_dr).format(curr)
            cr_txt = Money(total_cr).format(curr)
            self.tb_status.setText(
                f"Trial Balance — {balanced} (Debits: {dr_txt} | Credits: {cr_txt})"
            )
            self.tb_table.setRowCount(len(rows))
            for i, r in enumerate(rows):
                self.tb_table.setItem(i, 0, text_cell(r.code))
                self.tb_table.setItem(i, 1, text_cell(r.name))
                self.tb_table.setItem(i, 2, text_cell(r.account_type))
                self.tb_table.setItem(i, 3, numeric_cell(Money(r.debit_minor).format(curr)))
                self.tb_table.setItem(i, 4, numeric_cell(Money(r.credit_minor).format(curr)))

    def _export_excel(self) -> None:
        from_iso, to_iso = self._selected_date_range()
        if from_iso > to_iso:
            QMessageBox.warning(
                self, "Invalid Date Range", "'From' date cannot be after 'To' date."
            )
            return
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Financial Excel",
            f"medcoz_report_{from_iso}_to_{to_iso}.xlsx",
            "Excel (*.xlsx)",
        )
        if not path:
            return
        try:
            self._reports.export_financial_excel(
                actor=self._actor,
                output_path=path,
                from_date=from_iso,
                to_date=to_iso,
            )
            QMessageBox.information(self, "Exported", f"Excel report saved to:\n{path}")
        except AppError as exc:
            QMessageBox.warning(self, "Export Error", exc.message)

    def _backup_db(self) -> None:
        today_iso = QDate.currentDate().toString("yyyy-MM-dd")
        path, _ = QFileDialog.getSaveFileName(
            self, "Save Offline Backup", f"medcoz_backup_{today_iso}.db", "SQLite DB (*.db)"
        )
        if not path:
            return
        try:
            self._db.export_backup(path)
            QMessageBox.information(self, "Backup Complete", f"Backup saved to:\n{path}")
        except AppError as exc:
            QMessageBox.warning(self, "Backup Error", exc.message)

    def _restore_db(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Select SQLite Backup to Restore", "", "SQLite DB (*.db)"
        )
        if not path:
            return
        ans = QMessageBox.question(
            self,
            "Confirm Restore",
            "Restoring a backup replaces all current local data. Continue?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        try:
            self._db.restore_backup(path)
            self.refresh_data()
            QMessageBox.information(self, "Restored", "Database restored successfully.")
        except AppError as exc:
            QMessageBox.warning(self, "Restore Error", exc.message)


class SettingsPage(QWidget):
    def __init__(
        self,
        *,
        actor: UserAccount,
        pharmacy: PharmacyProfile,
        auth_service: AuthService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._actor = actor
        self._pharmacy = pharmacy
        self._auth = auth_service
        self._users: list[UserAccount] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)

        hdr = QHBoxLayout()
        title = QLabel("Staff, Roles & Audit Logs")
        title.setStyleSheet("font-size: 20px; font-weight: 800;")
        hdr.addWidget(title)
        hdr.addStretch()
        if self._actor.has_permission(PermissionCode.USERS_MANAGE):
            edit_btn = QPushButton("Edit Selected")
            edit_btn.setProperty("class", "secondary")
            edit_btn.clicked.connect(self._edit_selected_user)
            toggle_btn = QPushButton("Activate / Deactivate")
            toggle_btn.setProperty("class", "secondary")
            toggle_btn.clicked.connect(self._toggle_active)
            add_btn = QPushButton("+ Add Staff User")
            add_btn.setProperty("class", "primary")
            add_btn.clicked.connect(self._add_user)
            hdr.addWidget(edit_btn)
            hdr.addWidget(toggle_btn)
            hdr.addWidget(add_btn)
        root.addLayout(hdr)

        safe_pharmacy = html.escape(pharmacy.name)
        safe_currency = html.escape(pharmacy.currency_code)
        safe_name = html.escape(actor.full_name)
        safe_role = html.escape(actor.role_code.value)
        can_manage_users = self._actor.has_permission(PermissionCode.USERS_MANAGE)
        can_view_users = can_manage_users or self._actor.has_permission(PermissionCode.USERS_VIEW)
        can_view_audit = self._actor.has_permission(PermissionCode.AUDIT_VIEW)
        self._can_view_users = can_view_users
        self._can_view_audit = can_view_audit

        access_badge = "" if can_manage_users else " | <i>Read-only access</i>"
        info = QLabel(
            f"<b>{safe_pharmacy}</b> | Currency: {safe_currency} | "
            f"Signed in as: <b>{safe_name}</b> ({safe_role}){access_badge}"
        )
        root.addWidget(info)

        tabs = QTabWidget()
        self.users_table = make_table(
            ["Full Name", "Username", "Phone", "Role", "Status", "Last Login"],
            stretch_cols=(0,),
        )
        if can_manage_users:
            self.users_table.cellDoubleClicked.connect(
                lambda r, _c: self._open_edit_user(self._users[r]) if r < len(self._users) else None
            )
        self.audit_table = make_table(
            ["Timestamp", "User", "Action", "Details"],
            stretch_cols=(3,),
        )

        if can_view_users:
            tabs.addTab(self.users_table, "Staff && Roles")
        if can_view_audit:
            tabs.addTab(self.audit_table, "Audit Logs")
        tabs.addTab(self._build_about_tab(), "About Medcoz")
        root.addWidget(tabs)

    def _build_about_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        container = QWidget()
        lay = QVBoxLayout(container)
        lay.setContentsMargins(4, 10, 4, 14)
        lay.setSpacing(14)

        # Card 1: Application Details
        app_card = QFrame()
        app_card.setProperty("class", "card")
        app_lay = QVBoxLayout(app_card)
        app_lay.setContentsMargins(22, 20, 22, 20)
        app_lay.setSpacing(14)

        brand_row = QHBoxLayout()
        brand_row.setSpacing(14)
        brand_row.addWidget(MedcozLogoWidget(54))
        brand_col = QVBoxLayout()
        brand_col.setSpacing(2)
        app_name = QLabel("Medcoz")
        app_name.setStyleSheet("font-size: 22px; font-weight: 800; color: #132220;")
        app_sub = QLabel("Offline Pharmacy Management System  •  Version 1.0.0 (Windows Desktop)")
        app_sub.setStyleSheet("font-size: 12px; font-weight: 600; color: #0F4C45;")
        brand_col.addWidget(app_name)
        brand_col.addWidget(app_sub)
        brand_row.addLayout(brand_col)
        brand_row.addStretch()
        app_lay.addLayout(brand_row)

        desc = QLabel(
            "Medcoz is a fast, 100% offline Windows desktop application built for independent "
            "pharmacies to manage daily counter POS sales, FEFO batch inventory, supplier "
            "purchases, customer credit ledgers, operating expenses, and automated double-entry "
            "accounting without requiring an internet connection."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #3D524F; font-size: 13px; line-height: 1.45;")
        app_lay.addWidget(desc)

        app_form = QFormLayout()
        app_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        app_form.setHorizontalSpacing(20)
        app_form.setVerticalSpacing(8)

        def _row_val(text: str, *, link: bool = False) -> QLabel:
            lbl = QLabel(text)
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextBrowserInteraction
                if link
                else Qt.TextInteractionFlag.TextSelectableByMouse
            )
            if link:
                lbl.setOpenExternalLinks(True)
            lbl.setStyleSheet("color: #132220; font-size: 13px;")
            return lbl

        def _row_key(text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setStyleSheet("color: #526663; font-size: 12px; font-weight: 600;")
            return lbl

        app_form.addRow(_row_key("Edition:"), _row_val("Standalone Windows 64-bit Desktop App"))
        app_form.addRow(
            _row_key("Technology:"),
            _row_val("Python 3.14 • PySide6 (Qt 6) • SQLite WAL • Argon2id"),
        )
        app_form.addRow(
            _row_key("Core Modules:"),
            _row_val(
                "Counter POS (FEFO), Batch Inventory & Expiry Alerts, Multi-Item Purchases, "
                "Customer & Supplier Ledgers, Double-Entry Accounting, 80mm PDF Receipts, "
                "Excel Reports, Role-Based Access Control"
            ),
        )
        app_form.addRow(_row_key("Local Database:"), _row_val(str(default_db_path())))
        app_lay.addLayout(app_form)
        lay.addWidget(app_card)

        # Card 2: Developer Details
        dev_card = QFrame()
        dev_card.setProperty("class", "card")
        dev_lay = QVBoxLayout(dev_card)
        dev_lay.setContentsMargins(22, 18, 22, 20)
        dev_lay.setSpacing(10)

        dev_title = QLabel("Developer Details")
        dev_title.setStyleSheet("font-size: 15px; font-weight: 800; color: #132220;")
        dev_lay.addWidget(dev_title)

        dev_form = QFormLayout()
        dev_form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        dev_form.setHorizontalSpacing(20)
        dev_form.setVerticalSpacing(8)
        dev_form.addRow(_row_key("Developer:"), _row_val("Shahid Zahoor Khan"))
        dev_form.addRow(_row_key("Phone:"), _row_val("03008307918"))
        dev_form.addRow(
            _row_key("Email:"),
            _row_val(
                "<a href='mailto:shahikhan2022@gmail.com' style='color:#0F4C45;'>"
                "shahikhan2022@gmail.com</a>",
                link=True,
            ),
        )
        dev_form.addRow(
            _row_key("Instagram:"),
            _row_val(
                "<a href='https://instagram.com/shahi.khan.io1' style='color:#0F4C45;'>"
                "@shahi.khan.io1</a>",
                link=True,
            ),
        )
        dev_form.addRow(
            _row_key("Data & Privacy:"),
            _row_val("100% local offline storage — no telemetry, no cloud sync required."),
        )
        dev_lay.addLayout(dev_form)
        lay.addWidget(dev_card)

        lay.addStretch()
        scroll.setWidget(container)
        return scroll

    def refresh_data(self) -> None:
        if self._can_view_users:
            self._users = self._auth.list_users(self._actor)
            self.users_table.setRowCount(len(self._users))
            for i, u in enumerate(self._users):
                self.users_table.setItem(i, 0, text_cell(u.full_name))
                self.users_table.setItem(i, 1, text_cell(u.username))
                self.users_table.setItem(i, 2, text_cell(u.phone or ""))
                self.users_table.setItem(i, 3, text_cell(u.role_code.value))
                self.users_table.setItem(
                    i, 4, text_cell("Active" if u.is_active else "Inactive")
                )
                self.users_table.setItem(i, 5, text_cell((u.last_login_at or "")[:19]))

        if self._can_view_audit:
            logs = self._auth.list_audit_logs(self._actor, limit=100)
            self.audit_table.setRowCount(len(logs))
            for i, lg in enumerate(logs):
                self.audit_table.setItem(i, 0, text_cell(str(lg["created_at"])[:19]))
                self.audit_table.setItem(i, 1, text_cell(str(lg["username"])))
                self.audit_table.setItem(i, 2, text_cell(str(lg["action"])))
                self.audit_table.setItem(i, 3, text_cell(str(lg["after_json"] or "")))

    def _add_user(self) -> None:
        dlg = MedcozModalDialog(
            self,
            title="Add Staff User",
            subtitle="Create a local account with role-based permissions.",
            icon_name="settings",
        )
        form = dlg.create_form()
        name_in = QLineEdit()
        name_in.setMaxLength(120)
        name_in.setPlaceholderText("e.g. Ayesha Khan")
        user_in = QLineEdit()
        user_in.setMaxLength(60)
        user_in.setPlaceholderText("e.g. ayesha")
        phone_in = QLineEdit()
        phone_in.setMaxLength(40)
        phone_in.setPlaceholderText("e.g. 0300-1234567")
        pass_in = QLineEdit()
        pass_in.setEchoMode(QLineEdit.EchoMode.Password)
        pass_in.setMaxLength(128)
        pass_in.setPlaceholderText("Minimum 6 characters")
        role_c = QComboBox()
        role_c.addItems([r.value for r in RoleCode])
        form.addRow("Full Name *:", name_in)
        form.addRow("Username *:", user_in)
        form.addRow("Phone:", phone_in)
        form.addRow("Password *:", pass_in)
        form.addRow("Role:", role_c)

        def _save() -> None:
            try:
                self._auth.create_user(
                    actor=self._actor,
                    username=user_in.text(),
                    full_name=name_in.text(),
                    phone=phone_in.text() or None,
                    password=pass_in.text(),
                    role_code=RoleCode(role_c.currentText()),
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Error", exc.message)

        dlg.set_actions("Create User", _save)
        if dlg.exec():
            self.refresh_data()

    def _edit_selected_user(self) -> None:
        row = self.users_table.currentRow()
        if row < 0 or row >= len(self._users):
            QMessageBox.information(self, "Select Staff", "Select a staff row first.")
            return
        self._open_edit_user(self._users[row])

    def _open_edit_user(self, target: UserAccount) -> None:
        dlg = MedcozModalDialog(
            self,
            title="Edit Staff User",
            subtitle=f"Update details, role, or reset password for {target.full_name}.",
            icon_name="settings",
        )
        form = dlg.create_form()
        name_in = QLineEdit(target.full_name)
        name_in.setMaxLength(120)
        user_in = QLineEdit(target.username)
        user_in.setMaxLength(60)
        phone_in = QLineEdit(target.phone or "")
        phone_in.setMaxLength(40)
        phone_in.setPlaceholderText("e.g. 0300-1234567")
        role_c = QComboBox()
        role_c.addItems([r.value for r in RoleCode])
        role_c.setCurrentText(target.role_code.value)
        if target.id == self._actor.id:
            role_c.setEnabled(False)
            role_c.setToolTip("You cannot change your own role.")
        pass_in = QLineEdit()
        pass_in.setEchoMode(QLineEdit.EchoMode.Password)
        pass_in.setMaxLength(128)
        pass_in.setPlaceholderText("Leave blank to keep current password")

        form.addRow("Full Name *:", name_in)
        form.addRow("Username *:", user_in)
        form.addRow("Phone:", phone_in)
        form.addRow("Role:", role_c)
        form.addRow("New Password:", pass_in)

        def _save() -> None:
            try:
                self._auth.update_user(
                    actor=self._actor,
                    target_user_id=target.id,
                    username=user_in.text(),
                    full_name=name_in.text(),
                    phone=phone_in.text() or None,
                    role_code=RoleCode(role_c.currentText()),
                    new_password=pass_in.text() or None,
                )
                dlg.accept()
            except AppError as exc:
                QMessageBox.warning(dlg, "Error", exc.message)

        dlg.set_actions("Save Changes", _save)
        if dlg.exec():
            self.refresh_data()

    def _toggle_active(self) -> None:
        row = self.users_table.currentRow()
        if row < 0 or row >= len(self._users):
            QMessageBox.information(self, "Select Staff", "Select a staff row first.")
            return
        target = self._users[row]
        try:
            self._auth.set_user_active(
                actor=self._actor, target_user_id=target.id, is_active=not target.is_active
            )
            self.refresh_data()
        except AppError as exc:
            QMessageBox.warning(self, "Error", exc.message)
