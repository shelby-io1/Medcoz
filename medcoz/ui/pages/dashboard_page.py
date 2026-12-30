from collections.abc import Callable
from datetime import date

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTableWidget,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from medcoz.core.money import Money
from medcoz.core.permissions import RoleCode
from medcoz.services.auth_service import PharmacyProfile, UserAccount
from medcoz.services.report_service import DailySalesPoint, ReportService
from medcoz.ui.widgets import make_table, numeric_cell, text_cell


class _KpiCard(QFrame):
    def __init__(
        self,
        label: str,
        accent: str = "#0F4C45",
        *,
        subtitle: str = "",
        on_click: Callable[[], None] | None = None,
    ) -> None:
        super().__init__()
        self._on_click = on_click
        self.setProperty("class", "card")
        if on_click is not None:
            self.setProperty("clickable", True)
            self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(4)

        self.title = QLabel(label)
        self.title.setStyleSheet("color: #526663; font-size: 12px; font-weight: 600;")
        self.title.setWordWrap(True)

        self.value = QLabel("--")
        self.value.setWordWrap(True)
        self.value.setStyleSheet(
            f"color: {accent}; font-size: 17px; font-weight: 800; "
            "font-family: 'Segoe UI', 'Consolas', sans-serif;"
        )

        lay.addWidget(self.title)
        lay.addWidget(self.value)

        self.subtitle = QLabel(subtitle, self)
        self.subtitle.setWordWrap(True)
        self.subtitle.setStyleSheet("color: #526663; font-size: 11px;")
        lay.addWidget(self.subtitle)
        self.subtitle.setVisible(bool(subtitle))

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._on_click is not None and event.button() == Qt.MouseButton.LeftButton:
            self._on_click()
            event.accept()
            return
        super().mousePressEvent(event)


class _SalesTrendChart(QWidget):
    """Native QPainter 7-day Net Sales (and optional Gross Profit) bar chart with tooltips."""

    def __init__(
        self,
        currency_code: str,
        *,
        show_profit: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._currency = currency_code
        self._show_profit = show_profit
        self._points: list[DailySalesPoint] = []
        self._bar_hitboxes: list[tuple[QRectF, DailySalesPoint]] = []
        self._hover_idx: int = -1
        self.setMinimumHeight(195)
        self.setMouseTracking(True)
        self.setStyleSheet("background: transparent;")

    def set_points(self, points: list[DailySalesPoint]) -> None:
        self._points = points
        self._hover_idx = -1
        self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        pos = event.position()
        new_hover = -1
        for idx, (rect, pt) in enumerate(self._bar_hitboxes):
            if rect.contains(pos):
                new_hover = idx
                sales_txt = Money(pt.sales_minor).format(self._currency)
                lines = [
                    f"{pt.day_iso} ({pt.label})",
                    f"Net Sales: {sales_txt}",
                ]
                if self._show_profit:
                    gp_txt = Money(pt.gross_profit_minor).format(self._currency)
                    lines.append(f"Gross Profit: {gp_txt}")
                lines.append(f"Invoices: {pt.invoice_count}")
                QToolTip.showText(event.globalPosition().toPoint(), "\n".join(lines), self)
                break
        if new_hover != self._hover_idx:
            self._hover_idx = new_hover
            self.update()
        if new_hover == -1:
            QToolTip.hideText()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event: object) -> None:  # noqa: N802
        self._hover_idx = -1
        QToolTip.hideText()
        self.update()
        super().leaveEvent(event)  # type: ignore[arg-type]

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        h = float(self.height())
        self._bar_hitboxes.clear()

        if not self._points or all(p.sales_minor == 0 for p in self._points):
            painter.setPen(QColor("#526663"))
            painter.setFont(QFont("Segoe UI", 10))
            painter.drawText(
                QRectF(0, 0, w, h),
                Qt.AlignmentFlag.AlignCenter,
                "No sales recorded in the last 7 days — complete a sale in POS to see trends.",
            )
            painter.end()
            return

        left_pad = 64.0
        right_pad = 16.0
        top_pad = 14.0
        bottom_pad = 30.0
        plot_w = max(40.0, w - left_pad - right_pad)
        plot_h = max(40.0, h - top_pad - bottom_pad)

        if self._show_profit:
            max_val = max(max(p.sales_minor, p.gross_profit_minor) for p in self._points)
        else:
            max_val = max(p.sales_minor for p in self._points)
        max_val = max(max_val, 100)

        grid_pen = QPen(QColor("#E2EAE7"))
        grid_pen.setWidthF(1.0)
        label_font = QFont("Segoe UI", 8)
        painter.setFont(label_font)

        steps = 4
        for step in range(steps + 1):
            frac = step / steps
            y = top_pad + plot_h * (1.0 - frac)
            painter.setPen(grid_pen)
            painter.drawLine(int(left_pad), int(y), int(left_pad + plot_w), int(y))

            val_major = int((max_val * frac) / 100)
            y_lbl = f"{val_major:,}" if val_major < 10000 else f"{val_major / 1000:.1f}k"
            painter.setPen(QColor("#6F8480"))
            painter.drawText(
                QRectF(0, y - 9, left_pad - 8, 18),
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                y_lbl,
            )

        count = len(self._points)
        slot_w = plot_w / count
        bar_w = min(26.0, max(10.0, slot_w * (0.28 if self._show_profit else 0.36)))
        gap = 4.0

        for idx, pt in enumerate(self._points):
            cx = left_pad + slot_w * (idx + 0.5)
            slot_rect = QRectF(left_pad + slot_w * idx, top_pad, slot_w, plot_h)
            self._bar_hitboxes.append((slot_rect, pt))

            if idx == self._hover_idx:
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#EDF2F0"))
                painter.drawRoundedRect(slot_rect.adjusted(4, 0, -4, 0), 6, 6)

            s_h = (pt.sales_minor / max_val) * plot_h if pt.sales_minor > 0 else 0.0
            if s_h > 0:
                x_pos = cx - bar_w - gap / 2 if self._show_profit else cx - bar_w / 2
                s_rect = QRectF(x_pos, top_pad + plot_h - s_h, bar_w, s_h)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor("#0A3833" if idx == self._hover_idx else "#0F4C45"))
                painter.drawRoundedRect(s_rect, 4, 4)

            if self._show_profit:
                gp_h = (
                    (pt.gross_profit_minor / max_val) * plot_h
                    if pt.gross_profit_minor > 0
                    else 0.0
                )
                if gp_h > 0:
                    gp_rect = QRectF(cx + gap / 2, top_pad + plot_h - gp_h, bar_w, gp_h)
                    painter.setPen(Qt.PenStyle.NoPen)
                    painter.setBrush(QColor("#5BA89D" if idx == self._hover_idx else "#7EC7BC"))
                    painter.drawRoundedRect(gp_rect, 4, 4)

            painter.setPen(QColor("#132220" if pt.label == "Today" else "#526663"))
            day_font = QFont("Segoe UI", 8)
            day_font.setBold(pt.label == "Today")
            painter.setFont(day_font)
            painter.drawText(
                QRectF(left_pad + slot_w * idx, top_pad + plot_h + 6, slot_w, 18),
                Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
                pt.label,
            )

        painter.end()


_ROLE_HEADERS: dict[RoleCode, tuple[str, str]] = {
    RoleCode.OWNER: ("Executive Dashboard", "Full pharmacy performance, finances, and alerts"),
    RoleCode.MANAGER: ("Operations Dashboard", "Daily sales, store expenses, and stock alerts"),
    RoleCode.PHARMACIST: (
        "Pharmacy & Inventory Desk",
        "Batch expiry tracking, reorder alerts, and dispensing activity",
    ),
    RoleCode.CASHIER: ("Counter & POS Desk", "Today's billing, cash collection, and recent sales"),
    RoleCode.ACCOUNTANT: (
        "Finance & Accounting Dashboard",
        "Revenue, profit margins, expenses, receivables, and payables",
    ),
}


class DashboardPage(QWidget):
    def __init__(
        self,
        report_service: ReportService,
        pharmacy: PharmacyProfile,
        actor: UserAccount | None = None,
        on_open_inventory: Callable[[int], None] | None = None,
        on_navigate: Callable[[str], None] | None = None,
        available_nav_keys: set[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._reports = report_service
        self._pharmacy = pharmacy
        self._role = actor.role_code if actor is not None else RoleCode.OWNER
        self._on_open_inventory = on_open_inventory
        self._on_navigate = on_navigate
        nav_keys = available_nav_keys or set()

        # Optional widgets populated depending on role scope
        self.card_sales: _KpiCard | None = None
        self.card_cash: _KpiCard | None = None
        self.card_gp: _KpiCard | None = None
        self.card_np: _KpiCard | None = None
        self.card_exp: _KpiCard | None = None
        self.card_inv: _KpiCard | None = None
        self.card_ar: _KpiCard | None = None
        self.card_ap: _KpiCard | None = None
        self.card_low: _KpiCard | None = None
        self.card_expiry: _KpiCard | None = None
        self.trend_chart: _SalesTrendChart | None = None
        self.recent_sales_table: QTableWidget | None = None
        self.watchlist_table: QTableWidget | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)

        content = QWidget()
        root = QVBoxLayout(content)
        root.setContentsMargins(24, 20, 24, 24)
        root.setSpacing(14)

        # Header tailored to role
        heading, scope_desc = _ROLE_HEADERS[self._role]
        hdr = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel(heading)
        title.setStyleSheet("font-size: 20px; font-weight: 800; color: #132220;")
        date_sub = QLabel(
            f"{date.today().strftime('%A, %d %b %Y')}  •  {pharmacy.name}  •  {scope_desc}"
        )
        date_sub.setStyleSheet("color: #526663; font-size: 12px;")
        title_col.addWidget(title)
        title_col.addWidget(date_sub)

        refresh_btn = QPushButton("Refresh")
        refresh_btn.setProperty("class", "secondary")
        refresh_btn.clicked.connect(self.refresh_data)
        hdr.addLayout(title_col)
        hdr.addStretch()
        hdr.addWidget(refresh_btn)
        root.addLayout(hdr)

        # Role-tailored Quick Actions Strip
        if on_navigate is not None:
            actions_row = QHBoxLayout()
            actions_row.setSpacing(8)
            for key, label, style_cls in self._quick_actions_for_role():
                if key in nav_keys:
                    btn = QPushButton(label)
                    btn.setProperty("class", style_cls)
                    btn.clicked.connect(lambda _=False, k=key: on_navigate(k))
                    actions_row.addWidget(btn)
            if actions_row.count() > 0:
                actions_row.addStretch()
                root.addLayout(actions_row)

        self.empty_hint = QLabel(self._empty_hint_for_role())
        self.empty_hint.setProperty("class", "empty-hint")
        self.empty_hint.setWordWrap(True)
        self.empty_hint.setVisible(False)
        root.addWidget(self.empty_hint)

        # Role-scoped KPI Rows
        self._build_kpi_sections(root)

        # Role-scoped Chart (Owner/Accountant: Sales + Gross Profit; Manager: Net Sales only)
        if self._role in (RoleCode.OWNER, RoleCode.ACCOUNTANT, RoleCode.MANAGER):
            show_profit = self._role in (RoleCode.OWNER, RoleCode.ACCOUNTANT)
            chart_card = QFrame()
            chart_card.setProperty("class", "card")
            chart_lay = QVBoxLayout(chart_card)
            chart_lay.setContentsMargins(16, 14, 16, 14)
            chart_lay.setSpacing(8)

            chart_hdr = QHBoxLayout()
            chart_title = QLabel(
                "7-Day Sales & Gross Profit Trend" if show_profit else "7-Day Net Sales Trend"
            )
            chart_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #132220;")
            legend_html = "<span style='color:#0F4C45; font-weight:700;'>■</span> Net Sales"
            if show_profit:
                legend_html += (
                    "   <span style='color:#5BA89D; font-weight:700;'>■</span> Gross Profit"
                )
            legend_lbl = QLabel(legend_html)
            legend_lbl.setStyleSheet("font-size: 11px; color: #526663;")
            chart_hdr.addWidget(chart_title)
            chart_hdr.addStretch()
            chart_hdr.addWidget(legend_lbl)
            chart_lay.addLayout(chart_hdr)

            self.trend_chart = _SalesTrendChart(pharmacy.currency_code, show_profit=show_profit)
            chart_lay.addWidget(self.trend_chart)
            root.addWidget(chart_card)

        # Role-scoped Live Tables
        self._build_live_tables(root, nav_keys)
        root.addStretch()

        scroll.setWidget(content)
        outer.addWidget(scroll)

    def _quick_actions_for_role(self) -> list[tuple[str, str, str]]:
        if self._role == RoleCode.OWNER:
            return [
                ("pos", "+ New Sale (POS)", "primary"),
                ("purchases", "+ Record Purchase", "secondary"),
                ("medicines", "Medicines Catalog", "secondary"),
                ("expenses", "+ Add Expense", "secondary"),
                ("reports", "Reports && Backup", "secondary"),
            ]
        if self._role == RoleCode.MANAGER:
            return [
                ("pos", "+ New Sale (POS)", "primary"),
                ("purchases", "+ Record Purchase", "secondary"),
                ("inventory", "Inventory && Batches", "secondary"),
                ("expenses", "+ Add Expense", "secondary"),
                ("reports", "Backup DB", "secondary"),
            ]
        if self._role == RoleCode.PHARMACIST:
            return [
                ("inventory", "Inventory && Batches", "primary"),
                ("medicines", "Medicines Catalog", "secondary"),
                ("pos", "+ New Sale (POS)", "secondary"),
            ]
        if self._role == RoleCode.CASHIER:
            return [
                ("pos", "+ New Sale (POS)", "primary"),
                ("customers", "Customers && Payments", "secondary"),
                ("medicines", "Medicines Lookup", "secondary"),
            ]
        # ACCOUNTANT
        return [
            ("reports", "P&&L && Trial Balance", "primary"),
            ("expenses", "+ Add Expense", "secondary"),
            ("pos", "Sales History", "secondary"),
            ("purchases", "Purchases", "secondary"),
            ("suppliers", "Supplier Payables", "secondary"),
        ]

    def _empty_hint_for_role(self) -> str:
        if self._role == RoleCode.CASHIER:
            return "No sales recorded today yet. Click + New Sale (POS) to start billing."
        if self._role == RoleCode.PHARMACIST:
            return (
                "No inventory batches or sales yet. Add Medicines and Stock Batches in Inventory "
                "to start dispensing."
            )
        if self._role == RoleCode.ACCOUNTANT:
            return (
                "No financial activity recorded yet. Sales, purchases, and expenses will appear "
                "here automatically."
            )
        return (
            "No activity recorded yet. Start by adding Medicines, then record a Purchase or "
            "Stock Batch in Inventory to begin selling."
        )

    def _add_kpi_row(self, root: QVBoxLayout, section_title: str, cards: list[_KpiCard]) -> None:
        lbl = QLabel(section_title)
        lbl.setStyleSheet("font-size: 13px; font-weight: 700; color: #3D524F;")
        root.addWidget(lbl)
        grid = QGridLayout()
        grid.setSpacing(12)
        for col, card in enumerate(cards):
            grid.addWidget(card, 0, col)
            grid.setColumnStretch(col, 1)
        root.addLayout(grid)

    def _build_kpi_sections(self, root: QVBoxLayout) -> None:
        inv_cb = self._on_open_inventory
        self.card_sales = _KpiCard("Net Sales Today", "#0F4C45")
        self.card_cash = _KpiCard("Cash Collected Today", "#15635A")
        self.card_ar = _KpiCard("Customer Receivables", "#C27803")

        if self._role == RoleCode.OWNER:
            self.card_np = _KpiCard("Net Profit Today", "#0A3833", subtitle="Gross: -- | Exp: --")
            self.card_inv = _KpiCard("Inventory Cost Value", "#132220")
            self.card_ap = _KpiCard("Supplier Payables", "#BE123C")
            self.card_low = _KpiCard(
                "Low Stock Medicines",
                "#C27803",
                subtitle="Open Inventory →" if inv_cb else "",
                on_click=(lambda: inv_cb(0)) if inv_cb else None,
            )
            self.card_expiry = _KpiCard(
                "Expiring / Expired Batches",
                "#BE123C",
                subtitle="View Expiring →" if inv_cb else "",
                on_click=(lambda: inv_cb(1)) if inv_cb else None,
            )
            self._add_kpi_row(
                root,
                "Today's Performance",
                [self.card_sales, self.card_cash, self.card_np, self.card_inv],
            )
            self._add_kpi_row(
                root,
                "Financial & Alert Position",
                [self.card_ar, self.card_ap, self.card_low, self.card_expiry],
            )
        elif self._role == RoleCode.MANAGER:
            self.card_exp = _KpiCard("Expenses Today", "#BE123C")
            self.card_inv = _KpiCard("Inventory Cost Value", "#132220")
            self.card_ap = _KpiCard("Supplier Payables", "#BE123C")
            self.card_low = _KpiCard(
                "Low Stock Medicines",
                "#C27803",
                subtitle="Open Inventory →" if inv_cb else "",
                on_click=(lambda: inv_cb(0)) if inv_cb else None,
            )
            self.card_expiry = _KpiCard(
                "Expiring / Expired Batches",
                "#BE123C",
                subtitle="View Expiring →" if inv_cb else "",
                on_click=(lambda: inv_cb(1)) if inv_cb else None,
            )
            self._add_kpi_row(
                root,
                "Operations Today",
                [self.card_sales, self.card_cash, self.card_exp, self.card_inv],
            )
            self._add_kpi_row(
                root,
                "Balances & Stock Alerts",
                [self.card_ar, self.card_ap, self.card_low, self.card_expiry],
            )
        elif self._role == RoleCode.PHARMACIST:
            self.card_low = _KpiCard(
                "Low Stock Medicines",
                "#C27803",
                subtitle="Open Inventory →" if inv_cb else "",
                on_click=(lambda: inv_cb(0)) if inv_cb else None,
            )
            self.card_expiry = _KpiCard(
                "Expiring / Expired Batches",
                "#BE123C",
                subtitle="View Expiring →" if inv_cb else "",
                on_click=(lambda: inv_cb(1)) if inv_cb else None,
            )
            self._add_kpi_row(
                root,
                "Stock Health & Dispensing",
                [self.card_low, self.card_expiry, self.card_sales, self.card_cash],
            )
        elif self._role == RoleCode.CASHIER:
            self.card_low = _KpiCard(
                "Low Stock Medicines",
                "#C27803",
                subtitle="View Inventory →" if inv_cb else "",
                on_click=(lambda: inv_cb(0)) if inv_cb else None,
            )
            self._add_kpi_row(
                root,
                "Counter Summary",
                [self.card_sales, self.card_cash, self.card_ar, self.card_low],
            )
        else:  # ACCOUNTANT
            self.card_np = _KpiCard("Net Profit Today", "#0A3833", subtitle="Gross: -- | Exp: --")
            self.card_exp = _KpiCard("Expenses Today", "#BE123C")
            self.card_inv = _KpiCard("Inventory Cost Value", "#132220")
            self.card_ap = _KpiCard("Supplier Payables", "#BE123C")
            self.card_gp = _KpiCard("Gross Profit Today", "#0F4C45")
            self._add_kpi_row(
                root,
                "Financial Performance",
                [self.card_sales, self.card_cash, self.card_np, self.card_exp],
            )
            self._add_kpi_row(
                root,
                "Balance Sheet Position",
                [self.card_inv, self.card_ar, self.card_ap, self.card_gp],
            )

    def _make_recent_sales_card(self, nav_keys: set[str]) -> QFrame:
        sales_card = QFrame()
        sales_card.setProperty("class", "card")
        sales_lay = QVBoxLayout(sales_card)
        sales_lay.setContentsMargins(16, 14, 16, 14)
        sales_lay.setSpacing(8)

        s_hdr = QHBoxLayout()
        s_title = QLabel("Recent Sales")
        s_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #132220;")
        s_hdr.addWidget(s_title)
        s_hdr.addStretch()
        if self._on_navigate is not None and "pos" in nav_keys:
            btn_lbl = "Sales History →" if self._role == RoleCode.ACCOUNTANT else "Open POS →"
            open_pos_btn = QPushButton(btn_lbl)
            open_pos_btn.setProperty("class", "secondary")
            open_pos_btn.clicked.connect(lambda: self._on_navigate("pos"))  # type: ignore[misc]
            s_hdr.addWidget(open_pos_btn)
        sales_lay.addLayout(s_hdr)

        self.recent_sales_table = make_table(
            ["Invoice", "Customer", "Total", "Due", "Status"], stretch_cols=(1,)
        )
        self.recent_sales_table.setMinimumHeight(210)
        sales_lay.addWidget(self.recent_sales_table)
        return sales_card

    def _make_watchlist_card(self) -> QFrame:
        watch_card = QFrame()
        watch_card.setProperty("class", "card")
        watch_lay = QVBoxLayout(watch_card)
        watch_lay.setContentsMargins(16, 14, 16, 14)
        watch_lay.setSpacing(8)

        w_hdr = QHBoxLayout()
        w_title = QLabel("Stock & Expiry Watchlist")
        w_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #132220;")
        w_hdr.addWidget(w_title)
        w_hdr.addStretch()
        if self._on_open_inventory is not None:
            open_inv_btn = QPushButton("Open Inventory →")
            open_inv_btn.setProperty("class", "secondary")
            open_inv_btn.clicked.connect(
                lambda: self._on_open_inventory(0)  # type: ignore[misc]
            )
            w_hdr.addWidget(open_inv_btn)
        watch_lay.addLayout(w_hdr)

        self.watchlist_table = make_table(["Alert", "Medicine", "Details"], stretch_cols=(1,))
        self.watchlist_table.setMinimumHeight(210)
        watch_lay.addWidget(self.watchlist_table)
        return watch_card

    def _build_live_tables(self, root: QVBoxLayout, nav_keys: set[str]) -> None:
        if self._role in (RoleCode.OWNER, RoleCode.MANAGER):
            ops_row = QHBoxLayout()
            ops_row.setSpacing(14)
            ops_row.addWidget(self._make_recent_sales_card(nav_keys), 11)
            ops_row.addWidget(self._make_watchlist_card(), 9)
            root.addLayout(ops_row)
        elif self._role == RoleCode.PHARMACIST:
            # Pharmacist prioritizes Stock & Expiry Watchlist on the left
            ops_row = QHBoxLayout()
            ops_row.setSpacing(14)
            ops_row.addWidget(self._make_watchlist_card(), 11)
            ops_row.addWidget(self._make_recent_sales_card(nav_keys), 9)
            root.addLayout(ops_row)
        else:
            # Cashier & Accountant get full-width Recent Sales
            root.addWidget(self._make_recent_sales_card(nav_keys))

    def refresh_data(self) -> None:
        curr = self._pharmacy.currency_code
        k = self._reports.get_dashboard_kpis(expiry_alert_days=self._pharmacy.expiry_alert_days)

        if self.card_sales is not None:
            self.card_sales.value.setText(Money(k.sales_today_minor).format(curr))
        if self.card_cash is not None:
            self.card_cash.value.setText(Money(k.cash_collected_today_minor).format(curr))
        if self.card_gp is not None:
            self.card_gp.value.setText(Money(k.gross_profit_today_minor).format(curr))
        if self.card_np is not None:
            self.card_np.value.setText(Money(k.net_profit_today_minor).format(curr))
            gp_txt = Money(k.gross_profit_today_minor).format(curr)
            exp_txt = Money(k.expenses_today_minor).format(curr)
            self.card_np.subtitle.setText(f"Gross: {gp_txt} | Exp: {exp_txt}")
        if self.card_exp is not None:
            self.card_exp.value.setText(Money(k.expenses_today_minor).format(curr))
        if self.card_inv is not None:
            self.card_inv.value.setText(Money(k.inventory_value_minor).format(curr))
        if self.card_ar is not None:
            self.card_ar.value.setText(Money(k.customer_receivables_minor).format(curr))
        if self.card_ap is not None:
            self.card_ap.value.setText(Money(k.supplier_payables_minor).format(curr))
        if self.card_low is not None:
            self.card_low.value.setText(str(k.low_stock_count))
        if self.card_expiry is not None:
            self.card_expiry.value.setText(str(k.expiring_batch_count))

        is_fresh = (
            k.sales_today_minor == 0
            and k.inventory_value_minor == 0
            and k.customer_receivables_minor == 0
            and k.supplier_payables_minor == 0
            and k.expenses_today_minor == 0
            and k.low_stock_count == 0
            and k.expiring_batch_count == 0
        )
        self.empty_hint.setVisible(is_fresh)

        if self.trend_chart is not None:
            self.trend_chart.set_points(self._reports.get_daily_sales_trend(days=7))

        if self.recent_sales_table is not None:
            recent = self._reports.get_recent_sales(limit=8)
            self.recent_sales_table.setRowCount(len(recent))
            for r, s in enumerate(recent):
                self.recent_sales_table.setItem(r, 0, text_cell(s.invoice_number))
                self.recent_sales_table.setItem(r, 1, text_cell(s.customer_name))
                self.recent_sales_table.setItem(
                    r, 2, numeric_cell(Money(s.total_minor).format(curr))
                )
                due_item = numeric_cell(
                    Money(s.outstanding_minor).format(curr) if s.outstanding_minor > 0 else "Paid"
                )
                if s.outstanding_minor > 0:
                    due_item.setForeground(QColor("#C27803"))
                self.recent_sales_table.setItem(r, 3, due_item)
                st_item = text_cell(s.status)
                if s.status == "VOIDED":
                    st_item.setForeground(QColor("#BE123C"))
                elif s.status == "COMPLETED":
                    st_item.setForeground(QColor("#0F4C45"))
                self.recent_sales_table.setItem(r, 4, st_item)

        if self.watchlist_table is not None:
            watch = self._reports.get_stock_watchlist(
                expiry_alert_days=self._pharmacy.expiry_alert_days, limit=8
            )
            self.watchlist_table.setRowCount(len(watch))
            for r, item in enumerate(watch):
                kind_item = text_cell(item.kind)
                kind_item.setForeground(
                    QColor("#BE123C" if item.severity == "danger" else "#C27803")
                )
                self.watchlist_table.setItem(r, 0, kind_item)
                self.watchlist_table.setItem(r, 1, text_cell(item.medicine_name))
                self.watchlist_table.setItem(r, 2, text_cell(item.detail))
