from enum import StrEnum


class RoleCode(StrEnum):
    OWNER = "OWNER"
    MANAGER = "MANAGER"
    PHARMACIST = "PHARMACIST"
    CASHIER = "CASHIER"
    ACCOUNTANT = "ACCOUNTANT"


class PermissionCode(StrEnum):
    SALES_CREATE = "sales.create"
    SALES_VIEW = "sales.view"
    SALES_RETURN = "sales.return"
    SALES_VOID = "sales.void"

    INVENTORY_VIEW = "inventory.view"
    INVENTORY_ADJUST = "inventory.adjust"

    MEDICINES_VIEW = "medicines.view"
    MEDICINES_CREATE = "medicines.create"
    MEDICINES_UPDATE = "medicines.update"
    MEDICINES_ARCHIVE = "medicines.archive"

    PURCHASES_VIEW = "purchases.view"
    PURCHASES_CREATE = "purchases.create"

    CUSTOMERS_VIEW = "customers.view"
    CUSTOMERS_MANAGE = "customers.manage"
    SUPPLIERS_VIEW = "suppliers.view"
    SUPPLIERS_MANAGE = "suppliers.manage"

    PAYMENTS_RECORD = "payments.record"
    EXPENSES_VIEW = "expenses.view"
    EXPENSES_CREATE = "expenses.create"

    ACCOUNTING_VIEW = "accounting.view"
    REPORTS_SALES_VIEW = "reports.sales.view"
    REPORTS_PROFIT_VIEW = "reports.profit.view"
    REPORTS_INVENTORY_VIEW = "reports.inventory.view"

    USERS_VIEW = "users.view"
    USERS_MANAGE = "users.manage"
    SETTINGS_MANAGE = "settings.manage"
    AUDIT_VIEW = "audit.view"
    BACKUP_MANAGE = "backup.manage"


PERMISSION_DESCRIPTIONS: dict[PermissionCode, str] = {
    PermissionCode.SALES_CREATE: "creating sales",
    PermissionCode.SALES_VIEW: "viewing sales history",
    PermissionCode.SALES_RETURN: "processing sales returns",
    PermissionCode.SALES_VOID: "voiding sales",
    PermissionCode.INVENTORY_VIEW: "viewing inventory and batches",
    PermissionCode.INVENTORY_ADJUST: "adding or adjusting inventory stock",
    PermissionCode.MEDICINES_VIEW: "viewing the medicines catalog",
    PermissionCode.MEDICINES_CREATE: "adding new medicines",
    PermissionCode.MEDICINES_UPDATE: "editing medicines",
    PermissionCode.MEDICINES_ARCHIVE: "archiving medicines",
    PermissionCode.PURCHASES_VIEW: "viewing purchases",
    PermissionCode.PURCHASES_CREATE: "recording new purchases",
    PermissionCode.CUSTOMERS_VIEW: "viewing customers",
    PermissionCode.CUSTOMERS_MANAGE: "managing customer accounts",
    PermissionCode.SUPPLIERS_VIEW: "viewing suppliers",
    PermissionCode.SUPPLIERS_MANAGE: "managing suppliers",
    PermissionCode.PAYMENTS_RECORD: "recording customer or supplier payments",
    PermissionCode.EXPENSES_VIEW: "viewing operating expenses",
    PermissionCode.EXPENSES_CREATE: "recording operating expenses",
    PermissionCode.ACCOUNTING_VIEW: "viewing accounting and trial balance reports",
    PermissionCode.REPORTS_SALES_VIEW: "viewing sales reports",
    PermissionCode.REPORTS_PROFIT_VIEW: "viewing Profit & Loss reports",
    PermissionCode.REPORTS_INVENTORY_VIEW: "viewing inventory reports",
    PermissionCode.USERS_VIEW: "viewing staff accounts",
    PermissionCode.USERS_MANAGE: "managing staff accounts and roles",
    PermissionCode.SETTINGS_MANAGE: "changing pharmacy settings",
    PermissionCode.AUDIT_VIEW: "viewing audit logs",
    PermissionCode.BACKUP_MANAGE: "creating or restoring database backups",
}


def permission_denied_message(code: PermissionCode) -> str:
    action = PERMISSION_DESCRIPTIONS.get(code, "performing this action")
    return f"Your role does not allow {action}."


DEFAULT_ROLE_PERMISSIONS: dict[RoleCode, frozenset[PermissionCode]] = {
    RoleCode.OWNER: frozenset(PermissionCode),
    RoleCode.MANAGER: frozenset(
        {
            PermissionCode.SALES_CREATE,
            PermissionCode.SALES_VIEW,
            PermissionCode.SALES_RETURN,
            PermissionCode.SALES_VOID,
            PermissionCode.INVENTORY_VIEW,
            PermissionCode.INVENTORY_ADJUST,
            PermissionCode.MEDICINES_VIEW,
            PermissionCode.MEDICINES_CREATE,
            PermissionCode.MEDICINES_UPDATE,
            PermissionCode.MEDICINES_ARCHIVE,
            PermissionCode.PURCHASES_VIEW,
            PermissionCode.PURCHASES_CREATE,
            PermissionCode.CUSTOMERS_VIEW,
            PermissionCode.CUSTOMERS_MANAGE,
            PermissionCode.SUPPLIERS_VIEW,
            PermissionCode.SUPPLIERS_MANAGE,
            PermissionCode.PAYMENTS_RECORD,
            PermissionCode.EXPENSES_VIEW,
            PermissionCode.EXPENSES_CREATE,
            PermissionCode.REPORTS_SALES_VIEW,
            PermissionCode.REPORTS_INVENTORY_VIEW,
            PermissionCode.USERS_VIEW,
            PermissionCode.AUDIT_VIEW,
            PermissionCode.BACKUP_MANAGE,
        }
    ),
    RoleCode.PHARMACIST: frozenset(
        {
            PermissionCode.SALES_CREATE,
            PermissionCode.SALES_VIEW,
            PermissionCode.INVENTORY_VIEW,
            PermissionCode.INVENTORY_ADJUST,
            PermissionCode.MEDICINES_VIEW,
            PermissionCode.MEDICINES_CREATE,
            PermissionCode.MEDICINES_UPDATE,
            PermissionCode.CUSTOMERS_VIEW,
            PermissionCode.REPORTS_INVENTORY_VIEW,
        }
    ),
    RoleCode.CASHIER: frozenset(
        {
            PermissionCode.SALES_CREATE,
            PermissionCode.SALES_VIEW,
            PermissionCode.MEDICINES_VIEW,
            PermissionCode.INVENTORY_VIEW,
            PermissionCode.CUSTOMERS_VIEW,
            PermissionCode.PAYMENTS_RECORD,
        }
    ),
    RoleCode.ACCOUNTANT: frozenset(
        {
            PermissionCode.SALES_VIEW,
            PermissionCode.PURCHASES_VIEW,
            PermissionCode.CUSTOMERS_VIEW,
            PermissionCode.SUPPLIERS_VIEW,
            PermissionCode.PAYMENTS_RECORD,
            PermissionCode.EXPENSES_VIEW,
            PermissionCode.EXPENSES_CREATE,
            PermissionCode.ACCOUNTING_VIEW,
            PermissionCode.REPORTS_SALES_VIEW,
            PermissionCode.REPORTS_PROFIT_VIEW,
            PermissionCode.REPORTS_INVENTORY_VIEW,
            PermissionCode.USERS_VIEW,
            PermissionCode.AUDIT_VIEW,
            PermissionCode.BACKUP_MANAGE,
        }
    ),
}
