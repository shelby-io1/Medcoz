from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _paint_icon(painter: QPainter, name: str, color: str, size: float) -> None:
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    s = size / 24.0
    pen = QPen(QColor(color), 1.8 * s)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if name == "dashboard":
        painter.drawRoundedRect(QRectF(3 * s, 3 * s, 7.5 * s, 7.5 * s), 1.8 * s, 1.8 * s)
        painter.drawRoundedRect(QRectF(13.5 * s, 3 * s, 7.5 * s, 7.5 * s), 1.8 * s, 1.8 * s)
        painter.drawRoundedRect(QRectF(3 * s, 13.5 * s, 7.5 * s, 7.5 * s), 1.8 * s, 1.8 * s)
        painter.drawRoundedRect(QRectF(13.5 * s, 13.5 * s, 7.5 * s, 7.5 * s), 1.8 * s, 1.8 * s)
    elif name == "pos":
        path = QPainterPath()
        path.moveTo(5 * s, 3 * s)
        path.lineTo(19 * s, 3 * s)
        path.lineTo(19 * s, 21 * s)
        path.lineTo(16 * s, 19 * s)
        path.lineTo(12 * s, 21 * s)
        path.lineTo(8 * s, 19 * s)
        path.lineTo(5 * s, 21 * s)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawLine(QPointF(8.5 * s, 8 * s), QPointF(15.5 * s, 8 * s))
        painter.drawLine(QPointF(8.5 * s, 12 * s), QPointF(15.5 * s, 12 * s))
        painter.drawLine(QPointF(8.5 * s, 15.5 * s), QPointF(12.5 * s, 15.5 * s))
    elif name == "inventory":
        box = QPainterPath()
        box.moveTo(12 * s, 2.5 * s)
        box.lineTo(20.5 * s, 7 * s)
        box.lineTo(20.5 * s, 17 * s)
        box.lineTo(12 * s, 21.5 * s)
        box.lineTo(3.5 * s, 17 * s)
        box.lineTo(3.5 * s, 7 * s)
        box.closeSubpath()
        painter.drawPath(box)
        painter.drawLine(QPointF(3.5 * s, 7 * s), QPointF(12 * s, 11.5 * s))
        painter.drawLine(QPointF(20.5 * s, 7 * s), QPointF(12 * s, 11.5 * s))
        painter.drawLine(QPointF(12 * s, 11.5 * s), QPointF(12 * s, 21.5 * s))
    elif name == "purchases":
        painter.drawLine(QPointF(2.5 * s, 4 * s), QPointF(5.5 * s, 4 * s))
        painter.drawLine(QPointF(5.5 * s, 4 * s), QPointF(8 * s, 15 * s))
        painter.drawLine(QPointF(8 * s, 15 * s), QPointF(19 * s, 15 * s))
        painter.drawLine(QPointF(19 * s, 15 * s), QPointF(21 * s, 7 * s))
        painter.drawLine(QPointF(21 * s, 7 * s), QPointF(6.3 * s, 7 * s))
        painter.drawEllipse(QPointF(9.5 * s, 19 * s), 1.6 * s, 1.6 * s)
        painter.drawEllipse(QPointF(17.5 * s, 19 * s), 1.6 * s, 1.6 * s)
    elif name == "medicines":
        painter.drawRoundedRect(QRectF(4 * s, 4 * s, 16 * s, 16 * s), 4 * s, 4 * s)
        painter.drawLine(QPointF(12 * s, 8 * s), QPointF(12 * s, 16 * s))
        painter.drawLine(QPointF(8 * s, 12 * s), QPointF(16 * s, 12 * s))
    elif name == "customers":
        painter.drawEllipse(QPointF(9.5 * s, 7.5 * s), 3.2 * s, 3.2 * s)
        arc1 = QPainterPath()
        arc1.moveTo(3.5 * s, 19.5 * s)
        arc1.quadTo(9.5 * s, 13 * s, 15.5 * s, 19.5 * s)
        painter.drawPath(arc1)
        painter.drawEllipse(QPointF(16.8 * s, 8.8 * s), 2.3 * s, 2.3 * s)
        arc2 = QPainterPath()
        arc2.moveTo(15.5 * s, 14.2 * s)
        arc2.quadTo(19 * s, 14.5 * s, 21 * s, 18.5 * s)
        painter.drawPath(arc2)
    elif name == "suppliers":
        painter.drawRoundedRect(QRectF(2.5 * s, 6 * s, 12 * s, 10 * s), 1.5 * s, 1.5 * s)
        cab = QPainterPath()
        cab.moveTo(14.5 * s, 9 * s)
        cab.lineTo(18.5 * s, 9 * s)
        cab.lineTo(21.5 * s, 12.5 * s)
        cab.lineTo(21.5 * s, 16 * s)
        cab.lineTo(14.5 * s, 16 * s)
        painter.drawPath(cab)
        painter.drawEllipse(QPointF(7 * s, 18.2 * s), 2 * s, 2 * s)
        painter.drawEllipse(QPointF(17.5 * s, 18.2 * s), 2 * s, 2 * s)
    elif name == "expenses":
        painter.drawRoundedRect(QRectF(3 * s, 6 * s, 18 * s, 12 * s), 2.2 * s, 2.2 * s)
        painter.drawEllipse(QPointF(12 * s, 12 * s), 2.8 * s, 2.8 * s)
        painter.drawLine(QPointF(6.5 * s, 9 * s), QPointF(6.5 * s, 15 * s))
        painter.drawLine(QPointF(17.5 * s, 9 * s), QPointF(17.5 * s, 15 * s))
    elif name == "reports":
        painter.drawLine(QPointF(4 * s, 19.5 * s), QPointF(20 * s, 19.5 * s))
        painter.drawLine(QPointF(4 * s, 4.5 * s), QPointF(4 * s, 19.5 * s))
        painter.drawLine(QPointF(8 * s, 16 * s), QPointF(8 * s, 12 * s))
        painter.drawLine(QPointF(12.5 * s, 16 * s), QPointF(12.5 * s, 9 * s))
        painter.drawLine(QPointF(17 * s, 16 * s), QPointF(17 * s, 6 * s))
    elif name == "settings":
        painter.drawEllipse(QPointF(12 * s, 12 * s), 3.2 * s, 3.2 * s)
        painter.drawEllipse(QPointF(12 * s, 12 * s), 7.2 * s, 7.2 * s)
        directions = [
            (0, -1), (0, 1), (-1, 0), (1, 0),
            (-0.7, -0.7), (0.7, -0.7), (-0.7, 0.7), (0.7, 0.7),
        ]
        for dx, dy in directions:
            painter.drawLine(
                QPointF((12 + dx * 7.2) * s, (12 + dy * 7.2) * s),
                QPointF((12 + dx * 9.5) * s, (12 + dy * 9.5) * s),
            )
    elif name == "switch_user":
        painter.drawLine(QPointF(4 * s, 8.5 * s), QPointF(19 * s, 8.5 * s))
        painter.drawLine(QPointF(15.5 * s, 5 * s), QPointF(19 * s, 8.5 * s))
        painter.drawLine(QPointF(15.5 * s, 12 * s), QPointF(19 * s, 8.5 * s))
        painter.drawLine(QPointF(20 * s, 15.5 * s), QPointF(5 * s, 15.5 * s))
        painter.drawLine(QPointF(8.5 * s, 12 * s), QPointF(5 * s, 15.5 * s))
        painter.drawLine(QPointF(8.5 * s, 19 * s), QPointF(5 * s, 15.5 * s))
    elif name == "chevron_left":
        painter.drawLine(QPointF(13.5 * s, 6.5 * s), QPointF(8 * s, 12 * s))
        painter.drawLine(QPointF(8 * s, 12 * s), QPointF(13.5 * s, 17.5 * s))
        painter.drawLine(QPointF(18 * s, 6.5 * s), QPointF(12.5 * s, 12 * s))
        painter.drawLine(QPointF(12.5 * s, 12 * s), QPointF(18 * s, 17.5 * s))
    elif name == "chevron_right":
        painter.drawLine(QPointF(10.5 * s, 6.5 * s), QPointF(16 * s, 12 * s))
        painter.drawLine(QPointF(16 * s, 12 * s), QPointF(10.5 * s, 17.5 * s))
        painter.drawLine(QPointF(6 * s, 6.5 * s), QPointF(11.5 * s, 12 * s))
        painter.drawLine(QPointF(11.5 * s, 12 * s), QPointF(6 * s, 17.5 * s))


def create_nav_icon(name: str, color: str = "#3D524F", size: int = 18) -> QIcon:
    """Create a crisp monochrome vector QIcon rendered via QPainter."""
    # Render at 2x for sharp HiDPI output
    px_size = size * 2
    pixmap = QPixmap(px_size, px_size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    _paint_icon(painter, name, color, float(px_size))
    painter.end()
    pixmap.setDevicePixelRatio(2.0)
    return QIcon(pixmap)
