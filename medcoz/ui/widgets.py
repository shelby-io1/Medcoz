from collections.abc import Callable

from PySide6.QtCore import QDate, QObject, Qt
from PySide6.QtGui import QDoubleValidator
from PySide6.QtWidgets import (
    QDateEdit,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from medcoz.ui.icons import create_nav_icon
from medcoz.ui.logo import create_medcoz_icon


def make_table(headers: list[str], *, stretch_cols: tuple[int, ...] = (0,)) -> QTableWidget:
    """Create a table with centered headers/columns where primary text columns stretch."""
    tbl = QTableWidget(0, len(headers))
    tbl.setHorizontalHeaderLabels(headers)
    header = tbl.horizontalHeader()
    header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
    for col in range(len(headers)):
        mode = (
            QHeaderView.ResizeMode.Stretch
            if col in stretch_cols
            else QHeaderView.ResizeMode.ResizeToContents
        )
        header.setSectionResizeMode(col, mode)
    tbl.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
    tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
    tbl.setAlternatingRowColors(False)
    tbl.verticalHeader().setVisible(False)
    tbl.verticalHeader().setDefaultSectionSize(34)
    return tbl


def text_cell(value: str) -> QTableWidgetItem:
    """Create a centered text cell with tooltip so truncated strings remain readable."""
    item = QTableWidgetItem(value)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    item.setToolTip(value)
    return item


def numeric_cell(value: str) -> QTableWidgetItem:
    """Create a centered numeric/currency cell with tooltip."""
    item = QTableWidgetItem(value)
    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
    item.setToolTip(value)
    return item


def make_money_validator(parent: QObject | None = None) -> QDoubleValidator:
    """Create a validator allowing non-negative monetary values up to 2 decimals."""
    validator = QDoubleValidator(0.0, 9_999_999.99, 2, parent)
    validator.setNotation(QDoubleValidator.Notation.StandardNotation)
    return validator


def make_money_input(default: str = "", *, placeholder: str = "0.00") -> QLineEdit:
    """Create a QLineEdit restricted to non-negative 2-decimal monetary amounts."""
    field = QLineEdit(default)
    field.setPlaceholderText(placeholder)
    field.setMaxLength(12)
    field.setValidator(make_money_validator(field))
    return field


def make_empty_hint(text: str) -> QLabel:
    """Create a dashed empty-state guidance banner hidden by default."""
    label = QLabel(text)
    label.setProperty("class", "empty-hint")
    label.setWordWrap(True)
    label.setVisible(False)
    return label


def make_expiry_date_edit(default_days: int = 365) -> QDateEdit:
    """Create a calendar-enabled expiry QDateEdit constrained to future dates."""
    picker = QDateEdit()
    picker.setCalendarPopup(True)
    picker.setDisplayFormat("yyyy-MM-dd")
    picker.setMinimumWidth(145)
    tomorrow = QDate.currentDate().addDays(1)
    picker.setMinimumDate(tomorrow)
    picker.setDate(QDate.currentDate().addDays(default_days))
    return picker


def make_date_edit(initial_date: QDate) -> QDateEdit:
    """Create a calendar-enabled QDateEdit formatted as yyyy-MM-dd."""
    picker = QDateEdit()
    picker.setCalendarPopup(True)
    picker.setDisplayFormat("yyyy-MM-dd")
    picker.setMinimumWidth(145)
    picker.setDate(initial_date)
    return picker


def make_dialog_buttons(
    dialog: QDialog,
    primary_label: str,
    on_submit: Callable[[], None],
) -> QHBoxLayout:
    """Create a standard modal action row with explicit Cancel and Primary buttons."""
    row = QHBoxLayout()
    row.addStretch()
    cancel_btn = QPushButton("Cancel")
    cancel_btn.setProperty("class", "secondary")
    cancel_btn.setAutoDefault(False)
    cancel_btn.clicked.connect(dialog.reject)
    primary_btn = QPushButton(primary_label)
    primary_btn.setProperty("class", "primary")
    primary_btn.setDefault(True)
    primary_btn.clicked.connect(on_submit)
    row.addWidget(cancel_btn)
    row.addWidget(primary_btn)
    return row


class MedcozModalDialog(QDialog):
    """Consistent Clinical Pine & Mineral Mist modal sheet for all Medcoz popups."""

    def __init__(
        self,
        parent: QWidget | None,
        *,
        title: str,
        subtitle: str = "",
        icon_name: str = "medicines",
        min_width: int = 470,
        danger: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(create_medcoz_icon(64))
        self.setMinimumWidth(min_width)
        self.setModal(True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # 1. Branded Header Band
        header = QFrame()
        header.setObjectName("ModalHeader")
        if danger:
            header.setProperty("danger", True)
        hdr_lay = QHBoxLayout(header)
        hdr_lay.setContentsMargins(22, 16, 22, 16)
        hdr_lay.setSpacing(12)

        badge = QFrame()
        badge.setObjectName("ModalIconBadge")
        if danger:
            badge.setProperty("danger", True)
        badge.setFixedSize(36, 36)
        badge_lay = QVBoxLayout(badge)
        badge_lay.setContentsMargins(0, 0, 0, 0)
        badge_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon_lbl = QLabel()
        icon_lbl.setPixmap(
            create_nav_icon(icon_name, "#BE123C" if danger else "#0F4C45", 18).pixmap(18, 18)
        )
        badge_lay.addWidget(icon_lbl)
        hdr_lay.addWidget(badge)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title_lbl = QLabel(title)
        title_lbl.setStyleSheet(
            f"font-size: 15px; font-weight: 800; color: {'#9F1239' if danger else '#132220'};"
        )
        text_col.addWidget(title_lbl)
        if subtitle:
            sub_lbl = QLabel(subtitle)
            sub_lbl.setWordWrap(True)
            sub_lbl.setStyleSheet("font-size: 12px; color: #526663;")
            text_col.addWidget(sub_lbl)
        hdr_lay.addLayout(text_col, 1)
        outer.addWidget(header)

        # 2. Clean White Form Body
        body = QWidget()
        body.setObjectName("ModalBody")
        self.body_layout = QVBoxLayout(body)
        self.body_layout.setContentsMargins(22, 18, 22, 18)
        self.body_layout.setSpacing(12)
        outer.addWidget(body, 1)

        # 3. Mineral Mist Footer Bar
        self._footer = QFrame()
        self._footer.setObjectName("ModalFooter")
        self._footer_lay = QHBoxLayout(self._footer)
        self._footer_lay.setContentsMargins(22, 13, 22, 13)
        self._footer_lay.setSpacing(10)
        outer.addWidget(self._footer)

    def create_form(self) -> QFormLayout:
        """Create and attach a cleanly spaced QFormLayout inside the modal body."""
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        form.setFormAlignment(Qt.AlignmentFlag.AlignTop)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.ExpandingFieldsGrow)
        form.setHorizontalSpacing(18)
        form.setVerticalSpacing(11)
        self.body_layout.addLayout(form)
        return form

    def set_actions(
        self,
        primary_label: str,
        on_submit: Callable[[], None],
        *,
        cancel_label: str = "Cancel",
        danger: bool = False,
    ) -> None:
        """Populate the footer with Cancel and Primary/Danger buttons."""
        self._footer_lay.addStretch()
        cancel_btn = QPushButton(cancel_label)
        cancel_btn.setProperty("class", "secondary")
        cancel_btn.setMinimumHeight(36)
        cancel_btn.setAutoDefault(False)
        cancel_btn.setDefault(False)
        cancel_btn.clicked.connect(self.reject)

        primary_btn = QPushButton(primary_label)
        primary_btn.setProperty("class", "danger" if danger else "primary")
        primary_btn.setMinimumHeight(36)
        primary_btn.setAutoDefault(False)
        primary_btn.setDefault(False)
        primary_btn.clicked.connect(on_submit)

        self._footer_lay.addWidget(cancel_btn)
        self._footer_lay.addWidget(primary_btn)
