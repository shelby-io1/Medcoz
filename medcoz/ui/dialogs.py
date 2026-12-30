from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from medcoz.core.exceptions import AppError
from medcoz.services.auth_service import AuthService, PharmacyProfile, UserAccount
from medcoz.ui.logo import MedcozLogoWidget, create_medcoz_icon


def _build_hero_panel(subtitle: str) -> QFrame:
    hero = QFrame()
    hero.setObjectName("AuthHeroPanel")
    hero.setMinimumWidth(420)
    lay = QVBoxLayout(hero)
    lay.setContentsMargins(52, 56, 52, 48)
    lay.setSpacing(18)

    lay.addStretch(2)

    logo_row = QHBoxLayout()
    logo_row.addWidget(MedcozLogoWidget(68))
    logo_row.addSpacing(14)
    brand_col = QVBoxLayout()
    brand_col.setSpacing(2)
    brand = QLabel("Medcoz")
    brand.setStyleSheet("font-size: 32px; font-weight: 800; color: #FFFFFF;")
    sub = QLabel(subtitle)
    sub.setStyleSheet("font-size: 14px; font-weight: 500; color: #B8DDD7;")
    sub.setWordWrap(True)
    brand_col.addWidget(brand)
    brand_col.addWidget(sub)
    logo_row.addLayout(brand_col)
    logo_row.addStretch()
    lay.addLayout(logo_row)

    lay.addSpacing(16)

    tagline = QLabel("Fast offline pharmacy POS, FEFO batch inventory, and automated accounting.")
    tagline.setWordWrap(True)
    tagline.setStyleSheet("font-size: 16px; color: #E8F4F2; line-height: 1.5;")
    lay.addWidget(tagline)

    lay.addSpacing(12)

    for bullet in [
        "FEFO expiry-first dispensing & batch tracking",
        "Automated double-entry ledger & P&L reports",
        "100% local SQLite storage with instant backups",
    ]:
        lbl = QLabel(f"•  {bullet}")
        lbl.setWordWrap(True)
        lbl.setStyleSheet("font-size: 13px; color: #CBE6E1;")
        lay.addWidget(lbl)

    lay.addStretch(3)

    footer = QLabel("Medcoz Desktop  •  Offline Pharmacy Management")
    footer.setStyleSheet("font-size: 11px; color: #7EC7BC;")
    lay.addWidget(footer)
    return hero


class SetupDialog(QDialog):
    """First-run full-screen offline pharmacy setup wizard."""

    def __init__(self, auth_service: AuthService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._auth = auth_service
        self.result_pharmacy: PharmacyProfile | None = None
        self.result_owner: UserAccount | None = None

        self.setWindowTitle("Medcoz — Initial Pharmacy Setup")
        self.setWindowIcon(create_medcoz_icon(64))
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setWindowState(Qt.WindowState.WindowMaximized)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(_build_hero_panel("Initial Pharmacy Setup"), 4)

        right_scroll = QScrollArea()
        right_scroll.setObjectName("AuthRightScroll")
        right_scroll.setWidgetResizable(True)
        right_scroll.setFrameShape(QFrame.Shape.NoFrame)

        right_wrap = QWidget()
        right_wrap.setObjectName("AuthRightPane")
        right_lay = QVBoxLayout(right_wrap)
        right_lay.setContentsMargins(40, 32, 40, 32)
        right_lay.addStretch()

        card = QFrame()
        card.setObjectName("AuthCard")
        card.setMaximumWidth(520)
        card.setMinimumWidth(420)
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(32, 28, 32, 28)
        card_lay.setSpacing(14)

        title = QLabel("Set Up Your Pharmacy")
        title.setStyleSheet("font-size: 22px; font-weight: 800; color: #132220;")
        sub = QLabel("Create your pharmacy profile and Owner administrator account.")
        sub.setStyleSheet("color: #526663; font-size: 13px;")
        sub.setWordWrap(True)
        card_lay.addWidget(title)
        card_lay.addWidget(sub)

        self.error_label = QLabel()
        self.error_label.setProperty("class", "auth-error")
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(False)
        card_lay.addWidget(self.error_label)

        form = QFormLayout()
        form.setSpacing(10)
        self.pharmacy_name = QLineEdit()
        self.pharmacy_name.setPlaceholderText("e.g. Al-Shifa Pharmacy")
        self.pharmacy_name.setMaxLength(120)
        self.phone = QLineEdit()
        self.phone.setPlaceholderText("e.g. 0300-1234567")
        self.phone.setMaxLength(40)
        self.address = QLineEdit()
        self.address.setPlaceholderText("Shop address")
        self.address.setMaxLength(200)
        self.currency = QLineEdit("PKR")
        self.currency.setMaxLength(10)
        self.owner_name = QLineEdit()
        self.owner_name.setPlaceholderText("Owner full name")
        self.owner_name.setMaxLength(120)
        self.username = QLineEdit("owner")
        self.username.setMaxLength(60)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Min 6 characters")
        self.password.setMaxLength(128)
        self.confirm = QLineEdit()
        self.confirm.setEchoMode(QLineEdit.EchoMode.Password)
        self.confirm.setPlaceholderText("Re-enter password")
        self.confirm.setMaxLength(128)
        self.pharmacy_name.returnPressed.connect(self.phone.setFocus)
        self.phone.returnPressed.connect(self.address.setFocus)
        self.address.returnPressed.connect(self.currency.setFocus)
        self.currency.returnPressed.connect(self.owner_name.setFocus)
        self.owner_name.returnPressed.connect(self.username.setFocus)
        self.username.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self.confirm.setFocus)
        self.confirm.returnPressed.connect(self._submit)

        form.addRow("Pharmacy Name *:", self.pharmacy_name)
        form.addRow("Phone:", self.phone)
        form.addRow("Address:", self.address)
        form.addRow("Currency:", self.currency)
        form.addRow("Owner Full Name *:", self.owner_name)
        form.addRow("Owner Username *:", self.username)
        form.addRow("Password *:", self.password)
        form.addRow("Confirm Password *:", self.confirm)
        card_lay.addLayout(form)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        exit_btn = QPushButton("Exit")
        exit_btn.setProperty("class", "secondary")
        exit_btn.setFixedHeight(40)
        exit_btn.setAutoDefault(False)
        exit_btn.setDefault(False)
        exit_btn.clicked.connect(self.reject)

        submit = QPushButton("Create Pharmacy")
        submit.setProperty("class", "primary")
        submit.setFixedHeight(40)
        submit.setAutoDefault(False)
        submit.setDefault(False)
        submit.clicked.connect(self._submit)

        btn_row.addWidget(exit_btn, 1)
        btn_row.addWidget(submit, 2)
        card_lay.addLayout(btn_row)

        center_row = QHBoxLayout()
        center_row.addStretch()
        center_row.addWidget(card)
        center_row.addStretch()
        right_lay.addLayout(center_row)
        right_lay.addStretch()

        right_scroll.setWidget(right_wrap)
        root.addWidget(right_scroll, 6)

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.setVisible(True)

    def _submit(self) -> None:
        self.error_label.setVisible(False)
        if self.password.text() != self.confirm.text():
            self._show_error("Passwords do not match. Please re-enter your password.")
            self.confirm.setFocus()
            self.confirm.selectAll()
            return
        try:
            pharmacy, owner = self._auth.bootstrap_pharmacy(
                pharmacy_name=self.pharmacy_name.text(),
                phone=self.phone.text() or None,
                address=self.address.text() or None,
                currency_code=self.currency.text() or "PKR",
                owner_full_name=self.owner_name.text(),
                owner_username=self.username.text(),
                owner_password=self.password.text(),
            )
            self.result_pharmacy = pharmacy
            self.result_owner = owner
            self.accept()
        except AppError as exc:
            self._show_error(exc.message)


class LoginDialog(QDialog):
    """Full-screen local staff sign-in screen with Argon2id verification."""

    def __init__(self, auth_service: AuthService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._auth = auth_service
        self.authenticated_user: UserAccount | None = None

        pharmacy = self._auth.get_pharmacy()
        pharmacy_name = pharmacy.name if pharmacy else "Offline Pharmacy Manager"

        self.setWindowTitle(f"Medcoz — Staff Sign In ({pharmacy_name})")
        self.setWindowIcon(create_medcoz_icon(64))
        self.setWindowFlags(
            Qt.WindowType.Window
            | Qt.WindowType.WindowMinimizeButtonHint
            | Qt.WindowType.WindowMaximizeButtonHint
            | Qt.WindowType.WindowCloseButtonHint
        )
        self.setWindowState(Qt.WindowState.WindowMaximized)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        root.addWidget(_build_hero_panel(pharmacy_name), 4)

        right = QWidget()
        right.setObjectName("AuthRightPane")
        right_lay = QVBoxLayout(right)
        right_lay.setContentsMargins(40, 40, 40, 40)
        right_lay.addStretch()

        card = QFrame()
        card.setObjectName("AuthCard")
        card.setMinimumWidth(380)
        card.setMaximumWidth(440)
        card_lay = QVBoxLayout(card)
        card_lay.setContentsMargins(34, 34, 34, 34)
        card_lay.setSpacing(12)

        title = QLabel("Staff Sign In")
        title.setStyleSheet("font-size: 24px; font-weight: 800; color: #132220;")
        card_lay.addWidget(title)

        sub = QLabel(f"Sign in to continue to {pharmacy_name}.")
        sub.setWordWrap(True)
        sub.setStyleSheet("color: #526663; font-size: 13px; padding-bottom: 6px;")
        card_lay.addWidget(sub)

        self.error_label = QLabel()
        self.error_label.setProperty("class", "auth-error")
        self.error_label.setWordWrap(True)
        self.error_label.setVisible(False)
        card_lay.addWidget(self.error_label)

        user_lbl = QLabel("Username")
        user_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #3D524F;")
        self.username = QLineEdit()
        self.username.setPlaceholderText("Enter your username")
        self.username.setMaxLength(60)
        self.username.setFixedHeight(38)

        pass_lbl = QLabel("Password")
        pass_lbl.setStyleSheet("font-size: 12px; font-weight: 600; color: #3D524F;")
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.password.setPlaceholderText("Enter your password")
        self.password.setMaxLength(128)
        self.password.setFixedHeight(38)

        self.username.returnPressed.connect(self.password.setFocus)
        self.password.returnPressed.connect(self._submit)
        self.username.textChanged.connect(lambda: self.error_label.setVisible(False))
        self.password.textChanged.connect(lambda: self.error_label.setVisible(False))

        card_lay.addWidget(user_lbl)
        card_lay.addWidget(self.username)
        card_lay.addSpacing(4)
        card_lay.addWidget(pass_lbl)
        card_lay.addWidget(self.password)
        card_lay.addSpacing(8)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        exit_btn = QPushButton("Exit")
        exit_btn.setProperty("class", "secondary")
        exit_btn.setFixedHeight(42)
        exit_btn.setAutoDefault(False)
        exit_btn.setDefault(False)
        exit_btn.clicked.connect(self.reject)

        sign_in_btn = QPushButton("Sign In")
        sign_in_btn.setProperty("class", "primary")
        sign_in_btn.setFixedHeight(42)
        sign_in_btn.setAutoDefault(False)
        sign_in_btn.setDefault(False)
        sign_in_btn.clicked.connect(self._submit)

        btn_row.addWidget(exit_btn, 1)
        btn_row.addWidget(sign_in_btn, 2)
        card_lay.addLayout(btn_row)

        center_row = QHBoxLayout()
        center_row.addStretch()
        center_row.addWidget(card)
        center_row.addStretch()
        right_lay.addLayout(center_row)
        right_lay.addStretch()

        root.addWidget(right, 6)
        self.username.setFocus()

    def _submit(self) -> None:
        self.error_label.setVisible(False)
        try:
            self.authenticated_user = self._auth.login(
                username=self.username.text(),
                password=self.password.text(),
            )
            self.accept()
        except AppError as exc:
            self.error_label.setText(exc.message)
            self.error_label.setVisible(True)
            self.password.selectAll()
            self.password.setFocus()
