from datetime import date
from pathlib import Path

import pytest

from medcoz.core.database import DatabaseManager
from medcoz.core.exceptions import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    UnauthorizedError,
)
from medcoz.core.money import Money
from medcoz.core.permissions import RoleCode
from medcoz.services.auth_service import AuthService
from medcoz.services.customer_service import CustomerService
from medcoz.services.expense_service import ExpenseService
from medcoz.services.inventory_service import InventoryService
from medcoz.services.medicine_service import MedicineService
from medcoz.services.purchase_service import PurchaseItemInput, PurchaseService
from medcoz.services.report_service import ReportService
from medcoz.services.sales_service import CartItemInput, SalesService


def test_money_exact_arithmetic() -> None:
    assert (Money.parse("0.10") + Money.parse("0.20")).minor_units == 30
    assert Money.parse("1,250.50").format("PKR") == "PKR 1,250.50"


def test_auth_rbac_and_audit_redaction() -> None:
    db = DatabaseManager(":memory:")
    auth = AuthService(db)
    assert auth.is_initialized() is False

    _pharmacy, owner = auth.bootstrap_pharmacy(
        pharmacy_name="Al-Shifa Pharmacy",
        owner_full_name="Shahid Owner",
        owner_username="owner",
        owner_password="OwnerSecret!123",
    )
    assert auth.is_initialized() is True

    logged = auth.login(username="owner", password="OwnerSecret!123")
    assert logged.id == owner.id

    with pytest.raises(UnauthorizedError):
        auth.login(username="owner", password="WrongPassword")

    cashier = auth.create_user(
        actor=owner,
        username="ali_cashier",
        full_name="Ali Cashier",
        password="CashierPass!123",
        role_code=RoleCode.CASHIER,
    )

    with pytest.raises(ForbiddenError):
        auth.list_users(cashier)

    updated_cashier = auth.update_user(
        actor=owner,
        target_user_id=cashier.id,
        username="ali_pharma",
        full_name="Ali Pharmacist",
        phone="0300-5551234",
        role_code=RoleCode.PHARMACIST,
        new_password="NewPassword!99",
    )
    assert updated_cashier.username == "ali_pharma"
    assert updated_cashier.full_name == "Ali Pharmacist"
    assert updated_cashier.phone == "0300-5551234"
    assert updated_cashier.role_code == RoleCode.PHARMACIST
    assert auth.login(username="ali_pharma", password="NewPassword!99").id == cashier.id

    with pytest.raises(BusinessRuleError):
        auth.update_user(
            actor=owner,
            target_user_id=owner.id,
            username="owner",
            full_name="Shahid Owner",
            role_code=RoleCode.CASHIER,
        )

    auth.set_user_active(actor=owner, target_user_id=cashier.id, is_active=False)
    with pytest.raises(UnauthorizedError):
        auth.login(username="ali_pharma", password="NewPassword!99")

    logs = auth.list_audit_logs(owner)
    assert len(logs) >= 4
    for lg in logs:
        raw = f"{lg['before_json']}{lg['after_json']}"
        assert "OwnerSecret!123" not in raw
        assert "CashierPass!123" not in raw
        assert "NewPassword!99" not in raw
    db.close()


def test_end_to_end_fefo_sales_purchases_pnl_pdf_excel_and_backup(tmp_path: Path) -> None:
    db_file = tmp_path / "medcoz_test.db"
    db = DatabaseManager(db_file)
    auth = AuthService(db)
    pharmacy, owner = auth.bootstrap_pharmacy(
        pharmacy_name="Medcoz Test Pharmacy",
        owner_full_name="Owner",
        owner_username="owner",
        owner_password="Password!123",
    )

    med_svc = MedicineService(db)
    inv_svc = InventoryService(db)
    pur_svc = PurchaseService(db)
    cust_svc = CustomerService(db)
    sale_svc = SalesService(db)
    exp_svc = ExpenseService(db)
    rep_svc = ReportService(db)

    panadol = med_svc.create_medicine(
        actor=owner,
        brand_name="Panadol",
        generic_name="Paracetamol",
        strength="500mg",
        dosage_form="Tablet",
        barcode="8961001001001",
        reorder_level=10,
    )
    with pytest.raises(ConflictError):
        med_svc.create_medicine(
            actor=owner,
            brand_name=" panadol ",
            generic_name="paracetamol",
            strength="500mg",
            dosage_form="Tablet",
        )
    assert med_svc.find_by_barcode(actor=owner, barcode="8961001001001") is not None

    supplier = pur_svc.create_supplier(actor=owner, name="GSK Distributors")
    customer = cust_svc.create_customer(actor=owner, name="Ahmed Khan", credit_limit_minor=500000)

    tx_date = date(2026, 12, 30)

    # Expired batch must be skipped by FEFO
    inv_svc.add_batch(
        actor=owner,
        medicine_id=panadol.id,
        batch_number="PAN-EXP",
        expiry_date="2026-10-01",
        purchase_cost_minor=800,
        selling_price_minor=1500,
        quantity=50,
    )
    # Purchase two valid batches with different costs
    pur_svc.create_purchase(
        actor=owner,
        supplier_id=supplier.id,
        items=[
            PurchaseItemInput(
                medicine_id=panadol.id,
                batch_number="PAN-FEB27",
                expiry_date="2027-02-01",
                quantity=10,
                unit_cost_minor=1000,
                selling_price_minor=1500,
            ),
            PurchaseItemInput(
                medicine_id=panadol.id,
                batch_number="PAN-AUG27",
                expiry_date="2027-08-01",
                quantity=20,
                unit_cost_minor=1200,
                selling_price_minor=1500,
            ),
        ],
        amount_paid_minor=10000,
        purchase_date=tx_date,
    )

    # Sell 15 units -> FEFO takes 10 @ 1000 + 5 @ 1200 = 16000 COGS; Total = 22500
    sale = sale_svc.create_sale(
        actor=owner,
        customer_id=customer.id,
        items=[
            CartItemInput(
                medicine_id=panadol.id,
                medicine_name=panadol.display_name,
                quantity=15,
                unit_price_minor=1500,
            )
        ],
        amount_paid_minor=12500,
        payment_method="CASH",
        sale_date=tx_date,
    )
    assert sale.invoice_number == "INV-2026-000001"
    assert sale.cogs_minor == 16000
    assert sale.outstanding_minor == 10000

    # Selling 20 more when only 15 non-expired remain must fail atomically
    with pytest.raises(BusinessRuleError):
        sale_svc.create_sale(
            actor=owner,
            items=[
                CartItemInput(
                    medicine_id=panadol.id,
                    medicine_name=panadol.display_name,
                    quantity=20,
                    unit_price_minor=1500,
                )
            ],
            amount_paid_minor=30000,
            sale_date=tx_date,
        )

    # Record operating expense 2500 minor (25.00 PKR)
    exp_svc.create_expense(
        actor=owner,
        category_id="exp-electricity",
        amount_minor=2500,
        description="Shop electricity",
        expense_date=tx_date,
    )

    # Verify P&L: Net Sales 22500 - COGS 16000 = GP 6500; GP 6500 - Exp 2500 = NP 4000
    pnl = rep_svc.get_profit_and_loss(
        actor=owner, from_date="2026-12-01", to_date="2026-12-31"
    )
    assert pnl.net_sales_minor == 22500
    assert pnl.cogs_minor == 16000
    assert pnl.gross_profit_minor == 6500
    assert pnl.net_profit_minor == 4000

    # Verify Trial Balance is balanced: Total Debits == Total Credits
    tb = rep_svc.get_trial_balance(actor=owner)
    assert sum(r.debit_minor for r in tb) == sum(r.credit_minor for r in tb)
    assert sum(r.debit_minor for r in tb) > 0

    # Verify Dashboard trend, recent sales, and stock watchlist queries
    trend = rep_svc.get_daily_sales_trend(days=7, as_of=date(2026, 12, 30))
    assert len(trend) == 7
    assert trend[-1].sales_minor == 22500
    assert trend[-1].gross_profit_minor == 6500
    recent_sales = rep_svc.get_recent_sales(limit=5)
    assert len(recent_sales) == 1
    assert recent_sales[0].invoice_number == "INV-2026-000001"
    watchlist = rep_svc.get_stock_watchlist(as_of=date(2026, 12, 30), expiry_alert_days=60)
    assert any(item.kind == "EXPIRED" for item in watchlist)

    # Verify PDF receipt & Excel export & SQLite backup/restore
    pdf_path = ReportService.generate_receipt_pdf(
        output_path=tmp_path / "receipt.pdf",
        pharmacy=pharmacy,
        sale=sale,
        items=sale_svc.get_sale_items(actor=owner, sale_id=sale.id),
    )
    assert pdf_path.exists() and pdf_path.stat().st_size > 500

    xlsx_path = rep_svc.export_financial_excel(
        actor=owner,
        output_path=tmp_path / "report.xlsx",
        from_date="2026-12-01",
        to_date="2026-12-31",
    )
    assert xlsx_path.exists() and xlsx_path.stat().st_size > 1000

    backup_path = db.export_backup(tmp_path / "backup.db")
    assert backup_path.exists()
    db.restore_backup(backup_path)
    assert auth.is_initialized() is True
    db.close()
