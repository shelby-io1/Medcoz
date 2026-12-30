from collections.abc import Callable

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from medcoz.core.database import DatabaseManager
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import AuthService, PharmacyProfile, UserAccount
from medcoz.services.customer_service import CustomerService
from medcoz.services.expense_service import ExpenseService
from medcoz.services.inventory_service import InventoryService
from medcoz.services.medicine_service import MedicineService
from medcoz.services.purchase_service import PurchaseService
from medcoz.services.report_service import ReportService
from medcoz.services.sales_service import SalesService
from medcoz.ui.icons import create_nav_icon
from medcoz.ui.logo import MedcozLogoWidget, create_medcoz_icon
from medcoz.ui.pages.catalog_and_partners_pages import (
    CustomersPage,
    ExpensesPage,
    MedicinesPage,
    PurchasesPage,
    SuppliersPage,
)
from medcoz.ui.pages.dashboard_page import DashboardPage
from medcoz.ui.pages.inventory_page import InventoryPage
from medcoz.ui.pages.pos_page import PosPage
from medcoz.ui.pages.reports_and_settings_page import ReportsPage, SettingsPage


class MainWindow(QMainWindow):
    """Medcoz Windows Desktop main window with collapsible NavigationRail."""

    def __init__(
        self,
        *,
        db: DatabaseManager,
        pharmacy: PharmacyProfile,
        actor: UserAccount,
        on_switch_user: Callable[[], None],
    ) -> None:
        super().__init__()
        self._db = db
        self._pharmacy = pharmacy
        self._actor = actor
        self._on_switch_user = on_switch_user
        self._rail_expanded = True

        self.setWindowTitle(f"Medcoz — {pharmacy.name}")
        self.setWindowIcon(create_medcoz_icon(64))
        self.resize(1220, 760)

        # Instantiate services
        self.auth_service = AuthService(db)
        self.medicine_service = MedicineService(db)
        self.inventory_service = InventoryService(db)
        self.sales_service = SalesService(db)
        self.purchase_service = PurchaseService(db)
        self.customer_service = CustomerService(db)
        self.expense_service = ExpenseService(db)
        self.report_service = ReportService(db)

        central = QWidget()
        self.setCentralWidget(central)
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Left NavigationRail
        self.nav_rail = QFrame()
        self.nav_rail.setObjectName("NavRail")
        self.nav_rail.setFixedWidth(220)
        rail_lay = QVBoxLayout(self.nav_rail)
        rail_lay.setContentsMargins(12, 16, 12, 14)
        rail_lay.setSpacing(6)

        self.brand_row = QHBoxLayout()
        self.brand_row.setContentsMargins(0, 0, 0, 0)
        self.brand_row.setSpacing(8)
        self.brand_logo = MedcozLogoWidget(34)
        self.brand_row.addWidget(self.brand_logo)
        self.brand_label = QLabel("Medcoz")
        self.brand_label.setStyleSheet("font-size: 18px; font-weight: 800; color: #132220;")
        self.brand_row.addWidget(self.brand_label)
        self.brand_stretch_idx = self.brand_row.count()
        self.brand_row.addStretch()
        self.collapse_btn = QPushButton()
        self.collapse_btn.setFixedSize(30, 30)
        self.collapse_btn.setProperty("class", "icon-btn")
        self.collapse_btn.setIcon(create_nav_icon("chevron_left", "#3D524F", 16))
        self.collapse_btn.setIconSize(QSize(16, 16))
        self.collapse_btn.setToolTip("Collapse sidebar")
        self.collapse_btn.clicked.connect(self._toggle_rail)
        self.brand_row.addWidget(self.collapse_btn)
        rail_lay.addLayout(self.brand_row)

        self.pharmacy_sub = QLabel(f"{pharmacy.name}\n{actor.full_name} ({actor.role_code.value})")
        self.pharmacy_sub.setStyleSheet("color: #526663; font-size: 11px; padding: 4px 2px 10px;")
        rail_lay.addWidget(self.pharmacy_sub)

        self.stack = QStackedWidget()
        self._nav_buttons: list[tuple[QPushButton, str, str, QWidget]] = []
        self._section_headers: list[QLabel] = []
        self._inventory_index: int | None = None
        self._inventory_page: InventoryPage | None = None
        self._page_key_to_index: dict[str, int] = {}

        can_view_inventory = actor.has_permission(PermissionCode.INVENTORY_VIEW)
        available_keys = {"dashboard"}
        if actor.has_permission(PermissionCode.SALES_VIEW):
            available_keys.add("pos")
        if can_view_inventory:
            available_keys.add("inventory")
        if actor.has_permission(PermissionCode.PURCHASES_VIEW):
            available_keys.add("purchases")
        if actor.has_permission(PermissionCode.MEDICINES_VIEW):
            available_keys.add("medicines")
        if actor.has_permission(PermissionCode.CUSTOMERS_VIEW):
            available_keys.add("customers")
        if actor.has_permission(PermissionCode.SUPPLIERS_VIEW):
            available_keys.add("suppliers")
        if actor.has_permission(PermissionCode.EXPENSES_VIEW):
            available_keys.add("expenses")
        if any(
            actor.has_permission(p)
            for p in (
                PermissionCode.REPORTS_PROFIT_VIEW,
                PermissionCode.ACCOUNTING_VIEW,
                PermissionCode.BACKUP_MANAGE,
            )
        ):
            available_keys.add("reports")
        if any(
            actor.has_permission(p)
            for p in (
                PermissionCode.USERS_MANAGE,
                PermissionCode.USERS_VIEW,
                PermissionCode.AUDIT_VIEW,
            )
        ):
            available_keys.add("settings")

        dashboard_page = DashboardPage(
            self.report_service,
            pharmacy,
            actor=actor,
            on_open_inventory=self._open_inventory if can_view_inventory else None,
            on_navigate=self._open_page_by_key,
            available_nav_keys=available_keys,
        )
        inventory_page = InventoryPage(
            actor=actor,
            pharmacy=pharmacy,
            medicine_service=self.medicine_service,
            inventory_service=self.inventory_service,
        )

        sections: list[tuple[str, list[tuple[str, str, QWidget, PermissionCode | None]]]] = [
            (
                "OPERATIONS",
                [
                    ("dashboard", "Dashboard", dashboard_page, None),
                    (
                        "pos",
                        "Sales & POS",
                        PosPage(
                            actor=actor,
                            pharmacy=pharmacy,
                            medicine_service=self.medicine_service,
                            sales_service=self.sales_service,
                            customer_service=self.customer_service,
                        ),
                        PermissionCode.SALES_VIEW,
                    ),
                    ("inventory", "Inventory", inventory_page, PermissionCode.INVENTORY_VIEW),
                    (
                        "purchases",
                        "Purchases",
                        PurchasesPage(
                            actor=actor,
                            pharmacy=pharmacy,
                            medicine_service=self.medicine_service,
                            purchase_service=self.purchase_service,
                        ),
                        PermissionCode.PURCHASES_VIEW,
                    ),
                ],
            ),
            (
                "CATALOG & PARTNERS",
                [
                    (
                        "medicines",
                        "Medicines",
                        MedicinesPage(
                            actor=actor, pharmacy=pharmacy, medicine_service=self.medicine_service
                        ),
                        PermissionCode.MEDICINES_VIEW,
                    ),
                    (
                        "customers",
                        "Customers",
                        CustomersPage(
                            actor=actor, pharmacy=pharmacy, customer_service=self.customer_service
                        ),
                        PermissionCode.CUSTOMERS_VIEW,
                    ),
                    (
                        "suppliers",
                        "Suppliers",
                        SuppliersPage(
                            actor=actor, pharmacy=pharmacy, purchase_service=self.purchase_service
                        ),
                        PermissionCode.SUPPLIERS_VIEW,
                    ),
                ],
            ),
            (
                "FINANCE & ADMIN",
                [
                    (
                        "expenses",
                        "Expenses",
                        ExpensesPage(
                            actor=actor, pharmacy=pharmacy, expense_service=self.expense_service
                        ),
                        PermissionCode.EXPENSES_VIEW,
                    ),
                    (
                        "reports",
                        "Reports & Backup",
                        ReportsPage(
                            actor=actor,
                            pharmacy=pharmacy,
                            db=db,
                            report_service=self.report_service,
                        ),
                        (
                            PermissionCode.REPORTS_PROFIT_VIEW,
                            PermissionCode.ACCOUNTING_VIEW,
                            PermissionCode.BACKUP_MANAGE,
                        ),
                    ),
                    (
                        "settings",
                        "Staff & Settings",
                        SettingsPage(
                            actor=actor, pharmacy=pharmacy, auth_service=self.auth_service
                        ),
                        (
                            PermissionCode.USERS_MANAGE,
                            PermissionCode.USERS_VIEW,
                            PermissionCode.AUDIT_VIEW,
                        ),
                    ),
                ],
            ),
        ]

        def _has_access(req: PermissionCode | tuple[PermissionCode, ...] | None) -> bool:
            if req is None:
                return True
            if isinstance(req, tuple):
                return any(actor.has_permission(p) for p in req)
            return actor.has_permission(req)

        sections_added = 0
        for section_title, items in sections:
            visible_items = [item for item in items if _has_access(item[3])]
            if not visible_items:
                continue
            if sections_added > 0:
                sep = QFrame()
                sep.setProperty("class", "nav-sep")
                sep.setFrameShape(QFrame.Shape.HLine)
                rail_lay.addWidget(sep)
            hdr_lbl = QLabel(section_title)
            hdr_lbl.setProperty("class", "nav-section")
            rail_lay.addWidget(hdr_lbl)
            self._section_headers.append(hdr_lbl)
            sections_added += 1

            for icon_name, label, widget, _perm in visible_items:
                btn = QPushButton(f"  {label.replace('&', '&&')}")
                btn.setProperty("class", "nav-btn")
                btn.setIcon(create_nav_icon(icon_name, "#3D524F", 18))
                btn.setIconSize(QSize(18, 18))
                idx = self.stack.addWidget(widget)
                self._page_key_to_index[icon_name] = idx
                if widget is inventory_page:
                    self._inventory_index = idx
                    self._inventory_page = inventory_page
                btn.clicked.connect(lambda _=False, i=idx: self._select_page(i))
                rail_lay.addWidget(btn)
                self._nav_buttons.append((btn, icon_name, label, widget))

        rail_lay.addStretch()

        self.switch_btn = QPushButton("  Switch User")
        self.switch_btn.setProperty("class", "secondary")
        self.switch_btn.setIcon(create_nav_icon("switch_user", "#132220", 16))
        self.switch_btn.setIconSize(QSize(16, 16))
        self.switch_btn.clicked.connect(self._switch_user)
        rail_lay.addWidget(self.switch_btn)

        root.addWidget(self.nav_rail)
        root.addWidget(self.stack, 1)

        if self._nav_buttons:
            self._select_page(0)
        for nav_idx in range(min(9, len(self._nav_buttons))):
            QShortcut(QKeySequence(f"Ctrl+{nav_idx + 1}"), self).activated.connect(
                lambda i=nav_idx: self._select_page(i)
            )

    def _open_page_by_key(self, key: str) -> None:
        idx = self._page_key_to_index.get(key)
        if idx is not None:
            self._select_page(idx)

    def _open_inventory(self, tab_index: int = 0) -> None:
        if self._inventory_index is None:
            return
        self._select_page(self._inventory_index)
        if self._inventory_page is not None and 0 <= tab_index < self._inventory_page.tabs.count():
            self._inventory_page.tabs.setCurrentIndex(tab_index)

    def _select_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for i, (btn, icon_name, _lbl, widget) in enumerate(self._nav_buttons):
            is_active = i == index
            btn.setProperty("active", is_active)
            btn.setIcon(create_nav_icon(icon_name, "#0B3B35" if is_active else "#3D524F", 18))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            if is_active and hasattr(widget, "refresh_data"):
                widget.refresh_data()

    def _toggle_rail(self) -> None:
        self._rail_expanded = not self._rail_expanded
        self.nav_rail.setFixedWidth(220 if self._rail_expanded else 72)
        self.brand_logo.setVisible(self._rail_expanded)
        self.brand_label.setVisible(self._rail_expanded)
        self.pharmacy_sub.setVisible(self._rail_expanded)
        for hdr_lbl in self._section_headers:
            hdr_lbl.setVisible(self._rail_expanded)
        self.collapse_btn.setIcon(
            create_nav_icon(
                "chevron_left" if self._rail_expanded else "chevron_right", "#3D524F", 16
            )
        )
        self.collapse_btn.setToolTip(
            "Collapse sidebar" if self._rail_expanded else "Expand sidebar"
        )
        self.brand_row.setAlignment(
            self.collapse_btn,
            Qt.AlignmentFlag.AlignRight
            if self._rail_expanded
            else Qt.AlignmentFlag.AlignHCenter,
        )
        spacer_item = self.brand_row.itemAt(self.brand_stretch_idx)
        spacer = spacer_item.spacerItem() if spacer_item is not None else None
        if spacer is not None:
            spacer.changeSize(
                0,
                0,
                QSizePolicy.Policy.Expanding
                if self._rail_expanded
                else QSizePolicy.Policy.Fixed,
                QSizePolicy.Policy.Minimum,
            )
        self.brand_row.invalidate()
        self.switch_btn.setProperty("class", "secondary" if self._rail_expanded else "icon-btn")
        self.switch_btn.setText("  Switch User" if self._rail_expanded else "")
        self.switch_btn.setFixedHeight(36)
        self.switch_btn.setToolTip("" if self._rail_expanded else "Switch User")
        self.switch_btn.style().unpolish(self.switch_btn)
        self.switch_btn.style().polish(self.switch_btn)
        for btn, _icon_name, label, _w in self._nav_buttons:
            btn.setText(f"  {label.replace('&', '&&')}" if self._rail_expanded else "")
            btn.setProperty("collapsed", not self._rail_expanded)
            btn.setToolTip("" if self._rail_expanded else label)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _switch_user(self) -> None:
        self.close()
        self._on_switch_user()
