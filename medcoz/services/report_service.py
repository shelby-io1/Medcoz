from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import openpyxl
from reportlab.lib.pagesizes import mm
from reportlab.pdfgen import canvas

from medcoz.core.database import DatabaseManager
from medcoz.core.money import Money
from medcoz.core.permissions import PermissionCode
from medcoz.services.auth_service import PharmacyProfile, UserAccount, require_permission
from medcoz.services.sales_service import SaleItemRecord, SaleRecord


@dataclass(frozen=True)
class DashboardKpis:
    sales_today_minor: int
    cash_collected_today_minor: int
    gross_profit_today_minor: int
    expenses_today_minor: int
    net_profit_today_minor: int
    customer_receivables_minor: int
    supplier_payables_minor: int
    inventory_value_minor: int
    low_stock_count: int
    expiring_batch_count: int


@dataclass(frozen=True)
class ProfitAndLoss:
    from_date: str
    to_date: str
    gross_sales_minor: int
    sales_returns_minor: int
    cogs_minor: int
    operating_expenses_minor: int

    @property
    def net_sales_minor(self) -> int:
        return self.gross_sales_minor - self.sales_returns_minor

    @property
    def gross_profit_minor(self) -> int:
        return self.net_sales_minor - self.cogs_minor

    @property
    def net_profit_minor(self) -> int:
        return self.gross_profit_minor - self.operating_expenses_minor


@dataclass(frozen=True)
class TrialBalanceRow:
    code: str
    name: str
    account_type: str
    debit_minor: int
    credit_minor: int


@dataclass(frozen=True)
class DailySalesPoint:
    day_iso: str
    label: str
    sales_minor: int
    gross_profit_minor: int
    invoice_count: int


@dataclass(frozen=True)
class RecentSaleSummary:
    invoice_number: str
    sale_date: str
    customer_name: str
    total_minor: int
    outstanding_minor: int
    status: str


@dataclass(frozen=True)
class WatchlistItem:
    kind: str  # EXPIRED | EXPIRING | LOW_STOCK
    medicine_name: str
    detail: str
    severity: str  # danger | warning


class ReportService:
    def __init__(self, db: DatabaseManager) -> None:
        self._db = db

    def get_dashboard_kpis(
        self, *, as_of: date | None = None, expiry_alert_days: int = 60
    ) -> DashboardKpis:
        today = as_of or date.today()
        today_iso = today.isoformat()
        cutoff_iso = (today + timedelta(days=expiry_alert_days)).isoformat()

        s_row = self._db.conn.execute(
            """
            SELECT
                COALESCE(SUM(total_minor), 0) AS total_sales,
                COALESCE(SUM(amount_paid_minor), 0) AS paid_sales,
                COALESCE(SUM(cogs_minor), 0) AS total_cogs
            FROM sales
            WHERE sale_date = ? AND status != 'VOIDED'
            """,
            (today_iso,),
        ).fetchone()
        ret_row = self._db.conn.execute(
            "SELECT COALESCE(SUM(refund_minor), 0) AS r FROM sales_returns "
            "WHERE substr(created_at, 1, 10) = ?",
            (today_iso,),
        ).fetchone()
        exp_row = self._db.conn.execute(
            "SELECT COALESCE(SUM(amount_minor), 0) AS e FROM expenses WHERE expense_date = ?",
            (today_iso,),
        ).fetchone()
        ar_row = self._db.conn.execute(
            "SELECT COALESCE(SUM(debit_minor - credit_minor), 0) AS ar FROM customer_ledger"
        ).fetchone()
        ap_row = self._db.conn.execute(
            "SELECT COALESCE(SUM(credit_minor - debit_minor), 0) AS ap FROM supplier_ledger"
        ).fetchone()
        inv_row = self._db.conn.execute(
            """
            SELECT COALESCE(SUM(quantity_available * purchase_cost_minor), 0) AS v
            FROM medicine_batches WHERE quantity_available > 0 AND expiry_date > ?
            """,
            (today_iso,),
        ).fetchone()
        low_row = self._db.conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM (
                SELECT m.id, m.reorder_level,
                    COALESCE((
                        SELECT SUM(b.quantity_available) FROM medicine_batches b
                        WHERE b.medicine_id = m.id AND b.quantity_available > 0
                          AND b.expiry_date > ?
                    ), 0) AS stock
                FROM medicines m WHERE m.is_active = 1
            ) sub WHERE sub.stock <= sub.reorder_level
            """,
            (today_iso,),
        ).fetchone()
        exp_batch_row = self._db.conn.execute(
            "SELECT COUNT(*) AS cnt FROM medicine_batches "
            "WHERE quantity_available > 0 AND expiry_date <= ?",
            (cutoff_iso,),
        ).fetchone()

        net_sales = int(s_row["total_sales"]) - int(ret_row["r"])
        cogs = int(s_row["total_cogs"])
        gross_profit = net_sales - cogs
        expenses = int(exp_row["e"])

        return DashboardKpis(
            sales_today_minor=net_sales,
            cash_collected_today_minor=int(s_row["paid_sales"]),
            gross_profit_today_minor=gross_profit,
            expenses_today_minor=expenses,
            net_profit_today_minor=gross_profit - expenses,
            customer_receivables_minor=int(ar_row["ar"]),
            supplier_payables_minor=int(ap_row["ap"]),
            inventory_value_minor=int(inv_row["v"]),
            low_stock_count=int(low_row["cnt"]),
            expiring_batch_count=int(exp_batch_row["cnt"]),
        )

    def get_daily_sales_trend(
        self, *, days: int = 7, as_of: date | None = None
    ) -> list[DailySalesPoint]:
        today = as_of or date.today()
        start_day = today - timedelta(days=days - 1)
        start_iso = start_day.isoformat()
        end_iso = today.isoformat()

        sales_rows = self._db.conn.execute(
            """
            SELECT
                sale_date,
                COALESCE(SUM(total_minor), 0) AS total_sales,
                COALESCE(SUM(cogs_minor), 0) AS total_cogs,
                COUNT(*) AS cnt
            FROM sales
            WHERE sale_date >= ? AND sale_date <= ? AND status != 'VOIDED'
            GROUP BY sale_date
            """,
            (start_iso, end_iso),
        ).fetchall()
        sales_map = {
            str(r["sale_date"]): (int(r["total_sales"]), int(r["total_cogs"]), int(r["cnt"]))
            for r in sales_rows
        }

        ret_rows = self._db.conn.execute(
            """
            SELECT substr(created_at, 1, 10) AS ret_day, COALESCE(SUM(refund_minor), 0) AS r
            FROM sales_returns
            WHERE substr(created_at, 1, 10) >= ? AND substr(created_at, 1, 10) <= ?
            GROUP BY substr(created_at, 1, 10)
            """,
            (start_iso, end_iso),
        ).fetchall()
        ret_map = {str(r["ret_day"]): int(r["r"]) for r in ret_rows}

        points: list[DailySalesPoint] = []
        for offset in range(days):
            d = start_day + timedelta(days=offset)
            d_iso = d.isoformat()
            gross_s, cogs, cnt = sales_map.get(d_iso, (0, 0, 0))
            net_s = max(0, gross_s - ret_map.get(d_iso, 0))
            gp = max(0, net_s - cogs)
            lbl = "Today" if d == today else d.strftime("%a")
            points.append(
                DailySalesPoint(
                    day_iso=d_iso,
                    label=lbl,
                    sales_minor=net_s,
                    gross_profit_minor=gp,
                    invoice_count=cnt,
                )
            )
        return points

    def get_recent_sales(self, *, limit: int = 8) -> list[RecentSaleSummary]:
        rows = self._db.conn.execute(
            """
            SELECT
                s.invoice_number,
                s.sale_date,
                COALESCE(c.name, 'Walk-in') AS customer_name,
                s.total_minor,
                s.outstanding_minor,
                s.status
            FROM sales s
            LEFT JOIN customers c ON c.id = s.customer_id
            ORDER BY s.created_at DESC
            LIMIT ?
            """,
            (limit,),
        ).fetchall()
        return [
            RecentSaleSummary(
                invoice_number=str(r["invoice_number"]),
                sale_date=str(r["sale_date"]),
                customer_name=str(r["customer_name"]),
                total_minor=int(r["total_minor"]),
                outstanding_minor=int(r["outstanding_minor"]),
                status=str(r["status"]),
            )
            for r in rows
        ]

    def get_stock_watchlist(
        self,
        *,
        as_of: date | None = None,
        expiry_alert_days: int = 60,
        limit: int = 8,
    ) -> list[WatchlistItem]:
        today = as_of or date.today()
        today_iso = today.isoformat()
        cutoff_iso = (today + timedelta(days=expiry_alert_days)).isoformat()
        items: list[WatchlistItem] = []

        exp_rows = self._db.conn.execute(
            """
            SELECT m.brand_name, m.strength, b.batch_number, b.expiry_date, b.quantity_available
            FROM medicine_batches b
            JOIN medicines m ON m.id = b.medicine_id
            WHERE b.quantity_available > 0 AND b.expiry_date <= ?
            ORDER BY b.expiry_date ASC
            LIMIT ?
            """,
            (cutoff_iso, limit),
        ).fetchall()
        for r in exp_rows:
            exp_iso = str(r["expiry_date"])
            exp_dt = date.fromisoformat(exp_iso)
            days_left = (exp_dt - today).days
            med_label = f"{r['brand_name']} {r['strength'] or ''}".strip()
            qty = int(r["quantity_available"])
            if days_left <= 0:
                items.append(
                    WatchlistItem(
                        kind="EXPIRED",
                        medicine_name=med_label,
                        detail=f"Batch {r['batch_number']} • Expired ({qty} left)",
                        severity="danger",
                    )
                )
            else:
                items.append(
                    WatchlistItem(
                        kind="EXPIRING",
                        medicine_name=med_label,
                        detail=f"Batch {r['batch_number']} • {days_left}d left ({qty} units)",
                        severity="warning",
                    )
                )

        remaining = max(0, limit - len(items))
        if remaining > 0:
            low_rows = self._db.conn.execute(
                """
                SELECT brand_name, strength, reorder_level, stock FROM (
                    SELECT m.brand_name, m.strength, m.reorder_level,
                        COALESCE((
                            SELECT SUM(b.quantity_available) FROM medicine_batches b
                            WHERE b.medicine_id = m.id AND b.quantity_available > 0
                              AND b.expiry_date > ?
                        ), 0) AS stock
                    FROM medicines m
                    WHERE m.is_active = 1
                ) sub
                WHERE sub.stock <= sub.reorder_level
                ORDER BY sub.stock ASC, sub.brand_name ASC
                LIMIT ?
                """,
                (today_iso, remaining),
            ).fetchall()
            for r in low_rows:
                med_label = f"{r['brand_name']} {r['strength'] or ''}".strip()
                stock = int(r["stock"])
                reorder = int(r["reorder_level"])
                items.append(
                    WatchlistItem(
                        kind="OUT OF STOCK" if stock == 0 else "LOW STOCK",
                        medicine_name=med_label,
                        detail=f"{stock} in stock (reorder ≤ {reorder})",
                        severity="danger" if stock == 0 else "warning",
                    )
                )
        return items

    def get_profit_and_loss(
        self, *, actor: UserAccount, from_date: str, to_date: str
    ) -> ProfitAndLoss:
        require_permission(actor, PermissionCode.REPORTS_PROFIT_VIEW)
        s_row = self._db.conn.execute(
            """
            SELECT COALESCE(SUM(total_minor), 0) AS gs, COALESCE(SUM(cogs_minor), 0) AS cogs
            FROM sales WHERE sale_date >= ? AND sale_date <= ? AND status != 'VOIDED'
            """,
            (from_date, to_date),
        ).fetchone()
        r_row = self._db.conn.execute(
            """
            SELECT COALESCE(SUM(refund_minor), 0) AS r FROM sales_returns
            WHERE substr(created_at, 1, 10) >= ? AND substr(created_at, 1, 10) <= ?
            """,
            (from_date, to_date),
        ).fetchone()
        e_row = self._db.conn.execute(
            "SELECT COALESCE(SUM(amount_minor), 0) AS e FROM expenses "
            "WHERE expense_date >= ? AND expense_date <= ?",
            (from_date, to_date),
        ).fetchone()
        return ProfitAndLoss(
            from_date=from_date,
            to_date=to_date,
            gross_sales_minor=int(s_row["gs"]),
            sales_returns_minor=int(r_row["r"]),
            cogs_minor=int(s_row["cogs"]),
            operating_expenses_minor=int(e_row["e"]),
        )

    def get_trial_balance(self, *, actor: UserAccount) -> list[TrialBalanceRow]:
        require_permission(actor, PermissionCode.ACCOUNTING_VIEW)
        rows = self._db.conn.execute(
            """
            SELECT coa.code, coa.name, coa.account_type,
                   COALESCE(SUM(jl.debit_minor), 0) AS dr,
                   COALESCE(SUM(jl.credit_minor), 0) AS cr
            FROM chart_of_accounts coa
            LEFT JOIN journal_lines jl ON jl.account_code = coa.code
            GROUP BY coa.code, coa.name, coa.account_type
            HAVING dr > 0 OR cr > 0
            ORDER BY coa.code ASC
            """
        ).fetchall()
        return [
            TrialBalanceRow(
                code=str(r["code"]),
                name=str(r["name"]),
                account_type=str(r["account_type"]),
                debit_minor=int(r["dr"]),
                credit_minor=int(r["cr"]),
            )
            for r in rows
        ]

    @staticmethod
    def generate_receipt_pdf(
        *,
        output_path: str | Path,
        pharmacy: PharmacyProfile,
        sale: SaleRecord,
        items: list[SaleItemRecord],
    ) -> Path:
        """Generate an 80mm thermal PDF receipt using ReportLab."""
        dest = Path(output_path)
        width = 80 * mm
        height = max(130, 92 + len(items) * 8) * mm
        c = canvas.Canvas(str(dest), pagesize=(width, height))
        y = height - 10 * mm

        c.setFont("Helvetica-Bold", 11)
        c.drawCentredString(width / 2, y, pharmacy.name)
        y -= 5 * mm
        c.setFont("Helvetica", 7.5)
        if pharmacy.address:
            c.drawCentredString(width / 2, y, pharmacy.address[:46])
            y -= 4 * mm
        if pharmacy.phone:
            c.drawCentredString(width / 2, y, f"Tel: {pharmacy.phone}")
            y -= 4 * mm

        c.line(4 * mm, y, width - 4 * mm, y)
        y -= 4 * mm
        c.drawString(4 * mm, y, f"Inv: {sale.invoice_number}")
        c.drawRightString(width - 4 * mm, y, sale.sale_date)
        y -= 4 * mm
        if sale.customer_name:
            c.drawString(4 * mm, y, f"Customer: {sale.customer_name[:32]}")
            y -= 4 * mm

        c.line(4 * mm, y, width - 4 * mm, y)
        y -= 5 * mm

        curr = pharmacy.currency_code
        for item in items:
            c.drawString(4 * mm, y, f"{item.medicine_name[:24]} x{item.quantity}")
            c.drawRightString(
                width - 4 * mm,
                y,
                Money(item.line_total_minor).format(curr, include_currency=False),
            )
            y -= 4.5 * mm

        c.line(4 * mm, y, width - 4 * mm, y)
        y -= 4.5 * mm
        c.setFont("Helvetica", 8)
        c.drawString(4 * mm, y, "Subtotal")
        c.drawRightString(width - 4 * mm, y, Money(sale.subtotal_minor).format(curr))
        y -= 4 * mm
        disc_txt = (
            f"-{Money(sale.discount_minor).format(curr)}"
            if sale.discount_minor > 0
            else Money(0).format(curr)
        )
        c.drawString(4 * mm, y, "Discount")
        c.drawRightString(width - 4 * mm, y, disc_txt)
        y -= 4.5 * mm
        c.setFont("Helvetica-Bold", 9)
        c.drawString(4 * mm, y, "TOTAL")
        c.drawRightString(width - 4 * mm, y, Money(sale.total_minor).format(curr))
        y -= 4.5 * mm
        c.setFont("Helvetica", 8)
        c.drawString(4 * mm, y, "Paid")
        c.drawRightString(width - 4 * mm, y, Money(sale.amount_paid_minor).format(curr))
        y -= 4 * mm
        if sale.outstanding_minor > 0:
            c.drawString(4 * mm, y, "Balance Due")
            c.drawRightString(width - 4 * mm, y, Money(sale.outstanding_minor).format(curr))
            y -= 4 * mm

        y -= 4 * mm
        c.setFont("Helvetica", 7.5)
        c.drawCentredString(width / 2, y, "Powered by Medcoz — Thank you!")
        c.save()
        return dest

    def export_financial_excel(
        self, *, actor: UserAccount, output_path: str | Path, from_date: str, to_date: str
    ) -> Path:
        """Export Profit & Loss and Trial Balance to a formatted Excel workbook."""
        pnl = self.get_profit_and_loss(actor=actor, from_date=from_date, to_date=to_date)
        tb = self.get_trial_balance(actor=actor)

        wb = openpyxl.Workbook()
        ws = wb.active
        assert ws is not None
        ws.title = "Profit & Loss"
        ws.append(["Medcoz Profit & Loss Report", f"{from_date} to {to_date}"])
        ws.append([])
        ws.append(["Metric", "Amount (PKR)"])
        ws.append(["Gross Sales", pnl.gross_sales_minor / 100.0])
        ws.append(["Sales Returns", -pnl.sales_returns_minor / 100.0])
        ws.append(["Net Sales Revenue", pnl.net_sales_minor / 100.0])
        ws.append(["Cost of Goods Sold (COGS)", -pnl.cogs_minor / 100.0])
        ws.append(["Gross Profit", pnl.gross_profit_minor / 100.0])
        ws.append(["Operating Expenses", -pnl.operating_expenses_minor / 100.0])
        ws.append(["Net Profit", pnl.net_profit_minor / 100.0])

        ws2 = wb.create_sheet("Trial Balance")
        ws2.append(["Code", "Account", "Type", "Debit (PKR)", "Credit (PKR)"])
        for row in tb:
            ws2.append(
                [
                    row.code,
                    row.name,
                    row.account_type,
                    row.debit_minor / 100.0,
                    row.credit_minor / 100.0,
                ]
            )

        dest = Path(output_path)
        wb.save(dest)
        return dest
