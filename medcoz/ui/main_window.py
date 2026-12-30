from collections.abc import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QTimer,
)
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
from medcoz.ui.dialogs import LoginView, SetupView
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


class WorkspaceView(QWidget):
    """Medcoz authenticated workspace with collapsible NavigationRail and module stack."""

    def __init__(
        self,
        *,
        db: DatabaseManager,
        pharmacy: PharmacyProfile,
        actor: UserAccount,
        on_switch_user: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._db = db
        self._pharmacy = pharmacy
        self._actor = actor
        self._on_switch_user = on_switch_user
        self._rail_expanded = True

        # Instantiate services
        self.auth_service = AuthService(db)
        self.medicine_service = MedicineService(db)
        self.inventory_service = InventoryService(db)
        self.sales_service = SalesService(db)
        self.purchase_service = PurchaseService(db)
        self.customer_service = CustomerService(db)
        self.expense_service = ExpenseService(db)
        self.report_service = ReportService(db)

        root = QHBoxLayout(self)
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

        sections: list[
            tuple[
                str,
                list[tuple[str, str, QWidget, PermissionCode | tuple[PermissionCode, ...] | None]],
            ]
        ] = [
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
                        "Settings & About",
                        SettingsPage(
                            actor=actor, pharmacy=pharmacy, auth_service=self.auth_service
                        ),
                        None,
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

        self.switch_btn = QPushButton("  Logout")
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
        self.switch_btn.setText("  Logout" if self._rail_expanded else "")
        self.switch_btn.setFixedHeight(36)
        self.switch_btn.setToolTip("" if self._rail_expanded else "Logout")
        self.switch_btn.style().unpolish(self.switch_btn)
        self.switch_btn.style().polish(self.switch_btn)
        for btn, _icon_name, label, _w in self._nav_buttons:
            btn.setText(f"  {label.replace('&', '&&')}" if self._rail_expanded else "")
            btn.setProperty("collapsed", not self._rail_expanded)
            btn.setToolTip("" if self._rail_expanded else label)
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def _switch_user(self) -> None:
        self._on_switch_user()


class _BrandSwipeCurtain(QWidget):
    """Pure white Medcoz logo transition curtain that swipes in, swaps, and swipes out."""

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("BrandSwipeCurtain")
        self.setStyleSheet("QWidget#BrandSwipeCurtain { background-color: #FFFFFF; }")
        self.setAutoFillBackground(True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        center = QWidget(self)
        center.setStyleSheet("background: transparent;")
        center_lay = QHBoxLayout(center)
        center_lay.setContentsMargins(0, 0, 0, 0)
        center_lay.setSpacing(16)
        center_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logo = MedcozLogoWidget(64, center)
        wordmark = QLabel("Medcoz", center)
        wordmark.setStyleSheet(
            "font-size: 36px; font-weight: 800; color: #0F4C45; "
            "letter-spacing: -0.5px; background: transparent;"
        )
        center_lay.addWidget(logo)
        center_lay.addWidget(wordmark)
        lay.addWidget(center)

        self._anim: QPropertyAnimation | None = None
        self.hide()

    def run(
        self,
        *,
        on_covered: Callable[[], None],
        swipe_in_ms: int = 420,
        hold_ms: int = 420,
        swipe_out_ms: int = 460,
    ) -> None:
        parent = self.parentWidget()
        if parent is None:
            on_covered()
            return
        w = parent.width()
        h = parent.height()
        self.resize(w, h)
        self.move(w, 0)
        self.show()
        self.raise_()

        anim_in = QPropertyAnimation(self, b"pos", self)
        anim_in.setDuration(swipe_in_ms)
        anim_in.setStartValue(QPoint(w, 0))
        anim_in.setEndValue(QPoint(0, 0))
        anim_in.setEasingCurve(QEasingCurve.Type.OutQuart)
        self._anim = anim_in

        def _after_in() -> None:
            on_covered()
            self.raise_()
            QTimer.singleShot(hold_ms, _swipe_out)

        def _swipe_out() -> None:
            cur_parent = self.parentWidget()
            cur_w = cur_parent.width() if cur_parent is not None else w
            anim_out = QPropertyAnimation(self, b"pos", self)
            anim_out.setDuration(swipe_out_ms)
            anim_out.setStartValue(QPoint(0, 0))
            anim_out.setEndValue(QPoint(-cur_w, 0))
            anim_out.setEasingCurve(QEasingCurve.Type.InOutQuart)
            anim_out.finished.connect(self.hide)
            self._anim = anim_out
            anim_out.start()

        anim_in.finished.connect(_after_in)
        anim_in.start()


class MedcozAppWindow(QMainWindow):
    """Single unified Medcoz desktop window hosting Setup, Sign-In, and Workspace."""

    def __init__(self, *, db: DatabaseManager) -> None:
        super().__init__()
        self._db = db
        self._auth = AuthService(db)
        self._workspace: WorkspaceView | None = None
        self._login_view: LoginView | None = None
        self._curtain = _BrandSwipeCurtain(self)

        self.setWindowIcon(create_medcoz_icon(64))
        self.resize(1280, 780)

        self._root_stack = QStackedWidget()
        self.setCentralWidget(self._root_stack)

        if not self._auth.is_initialized():
            self.setWindowTitle("Medcoz — Initial Pharmacy Setup")
            setup = SetupView(
                self._auth,
                on_completed=self._enter_workspace,
                on_exit=self.close,
            )
            self._root_stack.addWidget(setup)
            self._root_stack.setCurrentWidget(setup)
        else:
            self._show_login(animate=False)

    def _run_transition(self, swap_fn: Callable[[], None], *, animate: bool) -> None:
        if not animate or not self.isVisible():
            swap_fn()
            return
        self._curtain.run(on_covered=swap_fn)

    def _show_login(self, *, animate: bool = True) -> None:
        def _swap() -> None:
            pharmacy = self._auth.get_pharmacy()
            title_suffix = f" ({pharmacy.name})" if pharmacy else ""
            self.setWindowTitle(f"Medcoz — Staff Sign In{title_suffix}")

            old_workspace = self._workspace
            self._workspace = None

            if self._login_view is None:
                self._login_view = LoginView(
                    self._auth,
                    on_authenticated=self._enter_workspace,
                    on_exit=self.close,
                )
                self._root_stack.addWidget(self._login_view)
            else:
                self._login_view.reset_form()

            self._root_stack.setCurrentWidget(self._login_view)

            if old_workspace is not None:
                old_workspace.hide()
                self._root_stack.removeWidget(old_workspace)
                old_workspace.deleteLater()

        self._run_transition(_swap, animate=animate)

    def _enter_workspace(self, pharmacy: PharmacyProfile, actor: UserAccount) -> None:
        def _swap() -> None:
            self.setWindowTitle(f"Medcoz — {pharmacy.name}")

            old_workspace = self._workspace
            self._workspace = WorkspaceView(
                db=self._db,
                pharmacy=pharmacy,
                actor=actor,
                on_switch_user=self._show_login,
            )
            self._root_stack.addWidget(self._workspace)
            self._root_stack.setCurrentWidget(self._workspace)

            if old_workspace is not None:
                old_workspace.hide()
                self._root_stack.removeWidget(old_workspace)
                old_workspace.deleteLater()

        self._run_transition(_swap, animate=True)
