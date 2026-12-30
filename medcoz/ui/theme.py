import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap


def _render_indicator_pngs() -> tuple[str, str, str]:
    """Generate crisp 16x16 PNG indicator icons for QComboBox, QSpinBox, and QCheckBox."""
    out_dir = Path(tempfile.gettempdir()) / "medcoz_ui_icons"
    out_dir.mkdir(parents=True, exist_ok=True)
    down_path = out_dir / "chevron_down.png"
    up_path = out_dir / "chevron_up.png"
    check_path = out_dir / "check_white.png"

    def _save_chevron(target: Path, *, up: bool) -> None:
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#3D524F"))
        pen.setWidthF(1.9)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        if up:
            p.drawPolyline([QPointF(4.2, 10.0), QPointF(8.0, 6.0), QPointF(11.8, 10.0)])
        else:
            p.drawPolyline([QPointF(4.2, 6.0), QPointF(8.0, 10.0), QPointF(11.8, 6.0)])
        p.end()
        pm.save(str(target), "PNG")

    def _save_check(target: Path) -> None:
        pm = QPixmap(16, 16)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#FFFFFF"))
        pen.setWidthF(2.2)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        p.setPen(pen)
        p.drawPolyline([QPointF(3.5, 8.2), QPointF(6.7, 11.4), QPointF(12.6, 4.8)])
        p.end()
        pm.save(str(target), "PNG")

    _save_chevron(down_path, up=False)
    _save_chevron(up_path, up=True)
    _save_check(check_path)
    return (
        down_path.as_posix(),
        up_path.as_posix(),
        check_path.as_posix(),
    )


_BASE_STYLESHEET = """
QMainWindow, QDialog, QWidget {
    background-color: #F3F6F5;
    color: #132220;
    font-family: "Segoe UI", Arial, sans-serif;
    font-size: 13px;
}

QLabel, QCheckBox {
    background-color: transparent;
    color: #132220;
}

QCheckBox {
    spacing: 8px;
    font-weight: 500;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border: 1.5px solid #9EB3AE;
    border-radius: 5px;
    background-color: #FFFFFF;
}
QCheckBox::indicator:hover {
    border-color: #0F4C45;
    background-color: #F3F9F8;
}
QCheckBox::indicator:checked {
    background-color: #0F4C45;
    border-color: #0F4C45;
    image: url("__CHECK_ICON__");
}
QCheckBox::indicator:checked:hover {
    background-color: #0A3833;
    border-color: #0A3833;
}

QFrame#NavRail {
    background-color: #EBF0EE;
    border-right: 1px solid #D1DCD9;
}

QFrame#ModalHeader {
    background-color: #EBF0EE;
    border: none;
    border-bottom: 1px solid #D1DCD9;
}
QFrame#ModalHeader[danger="true"] {
    background-color: #FFF1F2;
    border-bottom: 1px solid #FECDD3;
}
QFrame#ModalIconBadge {
    background-color: #D8ECE8;
    border: 1px solid #BBD8D2;
    border-radius: 9px;
}
QFrame#ModalIconBadge[danger="true"] {
    background-color: #FFE4E6;
    border: 1px solid #FECDD3;
}
QWidget#ModalBody {
    background-color: #FFFFFF;
}
QFrame#ModalFooter {
    background-color: #F3F6F5;
    border: none;
    border-top: 1px solid #D1DCD9;
}

QFrame#AuthHeroPanel {
    background: qlineargradient(x1:0, y1:0, x2:0.25, y2:1, stop:0 #0F4C45, stop:1 #082F2B);
    border: none;
}
QFrame#AuthHeroPanel QWidget {
    background-color: transparent;
}

QWidget#AuthRightPane, QScrollArea#AuthRightScroll {
    background-color: #F3F6F5;
    border: none;
}

QFrame#AuthCard {
    background-color: #FFFFFF;
    border: 1px solid #D1DCD9;
    border-radius: 14px;
}

QLabel[class="auth-error"] {
    background-color: #FFF1F2;
    color: #BE123C;
    border: 1px solid #FECDD3;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 12px;
    font-weight: 500;
}

QPushButton[class="nav-toggle"], QPushButton[class="icon-btn"] {
    background-color: #FFFFFF;
    color: #3D524F;
    border: 1px solid #C5D4D0;
    border-radius: 8px;
    padding: 0px;
    font-size: 14px;
    font-weight: 700;
}
QPushButton[class="nav-toggle"]:hover, QPushButton[class="icon-btn"]:hover {
    background-color: #D8ECE8;
    color: #0B3B35;
    border-color: #0F4C45;
}

QPushButton[class="nav-btn"] {
    text-align: left;
    padding: 9px 12px;
    border: none;
    border-radius: 10px;
    color: #3D524F;
    font-weight: 500;
    background-color: transparent;
}
QPushButton[class="nav-btn"][collapsed="true"] {
    text-align: center;
    padding: 9px 0px;
}
QPushButton[class="nav-btn"]:hover {
    background-color: #E0E8E5;
    color: #132220;
}
QPushButton[class="nav-btn"][active="true"] {
    background-color: #D8ECE8;
    color: #0B3B35;
    font-weight: 700;
}

QLabel[class="nav-section"] {
    color: #6F8480;
    font-size: 10px;
    font-weight: 700;
    letter-spacing: 0.8px;
    padding: 6px 10px 2px;
}

QFrame[class="nav-sep"] {
    background-color: #D1DCD9;
    border: none;
    max-height: 1px;
    min-height: 1px;
    margin: 4px 6px;
}

QFrame[class="card"] {
    background-color: #FFFFFF;
    border: 1px solid #D1DCD9;
    border-radius: 12px;
}
QFrame[class="card"][clickable="true"]:hover {
    border: 1px solid #0F4C45;
    background-color: #F6FAF9;
}

QLabel[class="empty-hint"] {
    color: #526663;
    background-color: #FFFFFF;
    border: 1px dashed #BFCFCC;
    border-radius: 8px;
    padding: 10px 14px;
    font-size: 12px;
}

QPushButton[class="primary"] {
    background-color: #0F4C45;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 18px;
    font-weight: 600;
}
QPushButton[class="primary"]:hover {
    background-color: #0A3833;
}
QPushButton[class="primary"]:focus {
    outline: none;
    border: 2px solid #5BA89D;
}
QPushButton[class="primary"]:disabled {
    background-color: #93A8A4;
}

QPushButton[class="secondary"] {
    background-color: #FFFFFF;
    color: #132220;
    border: 1px solid #C5D4D0;
    border-radius: 8px;
    padding: 7px 15px;
    font-weight: 500;
}
QPushButton[class="secondary"]:hover {
    background-color: #EDF2F0;
}
QPushButton[class="secondary"]:focus, QPushButton[class="nav-btn"]:focus {
    outline: none;
    border: 1.5px solid #0F4C45;
}

QPushButton[class="danger"] {
    background-color: #FFF1F2;
    color: #BE123C;
    border: 1px solid #FECDD3;
    border-radius: 8px;
    padding: 7px 15px;
    font-weight: 600;
}
QPushButton[class="danger"]:hover {
    background-color: #FFE4E6;
}
QPushButton[class="danger"]:focus {
    outline: none;
    border: 1.5px solid #BE123C;
}

QLineEdit, QComboBox, QSpinBox, QDateEdit {
    background-color: #FFFFFF;
    border: 1px solid #C5D4D0;
    border-radius: 8px;
    padding: 6px 10px;
    color: #132220;
    min-height: 22px;
    selection-background-color: #D8ECE8;
    selection-color: #0B3B35;
}
QComboBox, QDateEdit, QSpinBox {
    padding-right: 28px;
}
QComboBox::drop-down, QDateEdit::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border-left: 1px solid #D1DCD9;
    border-top-right-radius: 7px;
    border-bottom-right-radius: 7px;
    background-color: #EDF2F0;
}
QComboBox::drop-down:hover, QDateEdit::drop-down:hover {
    background-color: #D8ECE8;
}
QComboBox::down-arrow, QDateEdit::down-arrow {
    image: url("__DOWN_ICON__");
    width: 12px;
    height: 12px;
}

QSpinBox::up-button {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 26px;
    border: none;
    border-left: 1px solid #D1DCD9;
    border-bottom: 1px solid #D1DCD9;
    border-top-right-radius: 6px;
    background-color: #EDF2F0;
}
QSpinBox::down-button {
    subcontrol-origin: padding;
    subcontrol-position: bottom right;
    width: 26px;
    border: none;
    border-left: 1px solid #D1DCD9;
    border-bottom-right-radius: 6px;
    background-color: #EDF2F0;
}
QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background-color: #D8ECE8;
}
QSpinBox::up-arrow {
    image: url("__UP_ICON__");
    width: 10px;
    height: 10px;
}
QSpinBox::down-arrow {
    image: url("__DOWN_ICON__");
    width: 10px;
    height: 10px;
}

QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #132220;
    border: 1px solid #C5D4D0;
    selection-background-color: #D8ECE8;
    selection-color: #0B3B35;
    outline: none;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {
    border: 1.5px solid #0F4C45;
}

QCalendarWidget QWidget {
    background-color: #FFFFFF;
    color: #132220;
}
QCalendarWidget QToolButton {
    color: #132220;
    background-color: #EDF2F0;
    border-radius: 6px;
    padding: 4px 8px;
    font-weight: 600;
}
QCalendarWidget QAbstractItemView:enabled {
    background-color: #FFFFFF;
    color: #132220;
    selection-background-color: #0F4C45;
    selection-color: #FFFFFF;
}

QTableWidget {
    background-color: #FFFFFF;
    color: #132220;
    border: 1px solid #D1DCD9;
    border-radius: 10px;
    gridline-color: #EDF2F0;
    selection-background-color: #D8ECE8;
    selection-color: #0B3B35;
}
QTableWidget::item {
    color: #132220;
    padding: 6px 8px;
}
QTableWidget::item:selected {
    background-color: #D8ECE8;
    color: #0B3B35;
}
QHeaderView::section {
    background-color: #EDF2F0;
    color: #3D524F;
    font-weight: 600;
    border: none;
    border-bottom: 1px solid #D1DCD9;
    padding: 8px 10px;
}
QTableCornerButton::section {
    background-color: #EDF2F0;
    border: none;
    border-bottom: 1px solid #D1DCD9;
}

QTabWidget::pane {
    border: none;
    background-color: transparent;
}
QTabBar::tab {
    background: #FFFFFF;
    border: 1px solid #D1DCD9;
    padding: 8px 16px;
    border-radius: 8px;
    margin-right: 6px;
    color: #3D524F;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: #0F4C45;
    color: #FFFFFF;
    border-color: #0F4C45;
}

QMessageBox {
    background-color: #FFFFFF;
    color: #132220;
}
"""


def build_app_stylesheet() -> str:
    """Build the full application stylesheet with runtime-rendered crisp PNG indicators."""
    down_url, up_url, check_url = _render_indicator_pngs()
    return (
        _BASE_STYLESHEET.replace("__DOWN_ICON__", down_url)
        .replace("__UP_ICON__", up_url)
        .replace("__CHECK_ICON__", check_url)
    )


APP_STYLESHEET = _BASE_STYLESHEET
