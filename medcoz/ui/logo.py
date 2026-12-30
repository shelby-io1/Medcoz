from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPixmap,
)
from PySide6.QtWidgets import QWidget


def paint_shooting_plus(painter: QPainter, size: float) -> None:
    """Render the Medcoz shooting-plus brand mark at any square resolution."""
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 120.0

    # Clinical Pine diagonal gradient badge
    bg_grad = QLinearGradient(12 * s, 108 * s, 108 * s, 12 * s)
    bg_grad.setColorAt(0.0, QColor("#0A3833"))
    bg_grad.setColorAt(1.0, QColor("#15635A"))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(bg_grad)
    painter.drawRoundedRect(QRectF(0, 0, size, size), 28 * s, 28 * s)

    # Main mineral-teal shooting trail
    main_grad = QLinearGradient(18 * s, 102 * s, 72 * s, 48 * s)
    main_grad.setColorAt(0.0, QColor(126, 199, 188, 0))
    main_grad.setColorAt(1.0, QColor(126, 199, 188, 235))
    main_trail = QPainterPath()
    main_trail.moveTo(18 * s, 100 * s)
    main_trail.lineTo(66 * s, 44 * s)
    main_trail.lineTo(76 * s, 54 * s)
    main_trail.lineTo(22 * s, 104 * s)
    main_trail.closeSubpath()
    painter.setBrush(main_grad)
    painter.drawPath(main_trail)

    # Secondary crisp white speed streaks
    sub_grad = QLinearGradient(22 * s, 88 * s, 62 * s, 48 * s)
    sub_grad.setColorAt(0.0, QColor(255, 255, 255, 0))
    sub_grad.setColorAt(1.0, QColor(255, 255, 255, 165))
    painter.setBrush(sub_grad)

    upper = QPainterPath()
    upper.moveTo(16 * s, 82 * s)
    upper.lineTo(54 * s, 44 * s)
    upper.lineTo(59 * s, 49 * s)
    upper.lineTo(19 * s, 85 * s)
    upper.closeSubpath()
    painter.drawPath(upper)

    lower = QPainterPath()
    lower.moveTo(35 * s, 103 * s)
    lower.lineTo(73 * s, 65 * s)
    lower.lineTo(78 * s, 70 * s)
    lower.lineTo(38 * s, 106 * s)
    lower.closeSubpath()
    painter.drawPath(lower)

    # Crisp white shooting medical plus sign at the tip
    painter.setBrush(QColor("#FFFFFF"))
    painter.drawRoundedRect(QRectF(69 * s, 20 * s, 16 * s, 50 * s), 5 * s, 5 * s)
    painter.drawRoundedRect(QRectF(52 * s, 37 * s, 50 * s, 16 * s), 5 * s, 5 * s)

    # Sparkle dots along the trail
    painter.setBrush(QColor(184, 221, 215, 215))
    painter.drawEllipse(QPointF(34 * s, 60 * s), 3 * s, 3 * s)
    painter.drawEllipse(QPointF(62 * s, 88 * s), 2.5 * s, 2.5 * s)


def create_medcoz_icon(size: int = 64) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint_shooting_plus(painter, float(size))
    painter.end()
    return QIcon(pixmap)


class MedcozLogoWidget(QWidget):
    def __init__(self, size: int = 44, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._size = size
        self.setFixedSize(size, size)
        self.setStyleSheet("background: transparent;")

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802
        painter = QPainter(self)
        paint_shooting_plus(painter, float(self._size))
        painter.end()
