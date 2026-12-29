"""Bespoke minimalist thin-line vector icons for GlassAgenda (zero system emojis)."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


@lru_cache(maxsize=256)
def render_icon_pixmap(
    name: str,
    color_hex: str = "#E2E8F0",
    size: int = 16,
    stroke: float = 1.35,
    alpha: int = 230,
) -> QPixmap:
    """Draw a crisp 2x supersampled hairline vector icon."""
    dpr = 2
    px = size * dpr
    pm = QPixmap(px, px)
    pm.fill(Qt.transparent)
    pm.setDevicePixelRatio(dpr)

    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    c = QColor(color_hex)
    c.setAlpha(max(0, min(255, alpha)))
    pen = QPen(c, stroke, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    s = float(size)
    u = s / 16.0  # coordinate unit in 16x16 design grid

    if name == "search":
        p.drawEllipse(QRectF(2.4 * u, 2.4 * u, 8.6 * u, 8.6 * u))
        p.drawLine(QPointF(9.9 * u, 9.9 * u), QPointF(13.6 * u, 13.6 * u))

    elif name == "lock":
        p.drawRoundedRect(QRectF(3.2 * u, 7.2 * u, 9.6 * u, 6.6 * u), 2.0 * u, 2.0 * u)
        path = QPainterPath()
        path.moveTo(5.2 * u, 7.2 * u)
        path.lineTo(5.2 * u, 5.2 * u)
        path.arcTo(QRectF(5.2 * u, 2.4 * u, 5.6 * u, 5.6 * u), 180, -180)
        path.lineTo(10.8 * u, 7.2 * u)
        p.drawPath(path)

    elif name == "unlock":
        p.drawRoundedRect(QRectF(3.2 * u, 7.2 * u, 9.6 * u, 6.6 * u), 2.0 * u, 2.0 * u)
        path = QPainterPath()
        path.moveTo(5.2 * u, 7.2 * u)
        path.lineTo(5.2 * u, 5.0 * u)
        path.arcTo(QRectF(5.2 * u, 2.2 * u, 5.6 * u, 5.6 * u), 180, -140)
        p.drawPath(path)

    elif name == "sliders":
        # Three refined slider tracks with subtle rings
        p.drawLine(QPointF(2.5 * u, 4.2 * u), QPointF(6.2 * u, 4.2 * u))
        p.drawLine(QPointF(9.2 * u, 4.2 * u), QPointF(13.5 * u, 4.2 * u))
        p.drawEllipse(QRectF(6.2 * u, 2.7 * u, 3.0 * u, 3.0 * u))

        p.drawLine(QPointF(2.5 * u, 8.0 * u), QPointF(9.5 * u, 8.0 * u))
        p.drawLine(QPointF(12.5 * u, 8.0 * u), QPointF(13.5 * u, 8.0 * u))
        p.drawEllipse(QRectF(9.5 * u, 6.5 * u, 3.0 * u, 3.0 * u))

        p.drawLine(QPointF(2.5 * u, 11.8 * u), QPointF(4.4 * u, 11.8 * u))
        p.drawLine(QPointF(7.4 * u, 11.8 * u), QPointF(13.5 * u, 11.8 * u))
        p.drawEllipse(QRectF(4.4 * u, 10.3 * u, 3.0 * u, 3.0 * u))

    elif name == "plus":
        p.drawLine(QPointF(8.0 * u, 3.2 * u), QPointF(8.0 * u, 12.8 * u))
        p.drawLine(QPointF(3.2 * u, 8.0 * u), QPointF(12.8 * u, 8.0 * u))

    elif name == "close":
        p.drawLine(QPointF(4.0 * u, 4.0 * u), QPointF(12.0 * u, 12.0 * u))
        p.drawLine(QPointF(12.0 * u, 4.0 * u), QPointF(4.0 * u, 12.0 * u))

    elif name == "chevron_down":
        path = QPainterPath()
        path.moveTo(4.0 * u, 6.2 * u)
        path.lineTo(8.0 * u, 10.2 * u)
        path.lineTo(12.0 * u, 6.2 * u)
        p.drawPath(path)

    elif name == "chevron_right":
        path = QPainterPath()
        path.moveTo(6.2 * u, 4.0 * u)
        path.lineTo(10.2 * u, 8.0 * u)
        path.lineTo(6.2 * u, 12.0 * u)
        p.drawPath(path)

    elif name == "chevron_left":
        path = QPainterPath()
        path.moveTo(9.8 * u, 4.0 * u)
        path.lineTo(5.8 * u, 8.0 * u)
        path.lineTo(9.8 * u, 12.0 * u)
        p.drawPath(path)

    elif name == "calendar":
        p.drawRoundedRect(QRectF(2.2 * u, 3.6 * u, 11.6 * u, 10.2 * u), 2.2 * u, 2.2 * u)
        p.drawLine(QPointF(2.4 * u, 7.0 * u), QPointF(13.6 * u, 7.0 * u))
        p.drawLine(QPointF(5.4 * u, 2.0 * u), QPointF(5.4 * u, 4.4 * u))
        p.drawLine(QPointF(10.6 * u, 2.0 * u), QPointF(10.6 * u, 4.4 * u))
        # Subtle minimal date dots inside calendar grid
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        for dx, dy in ((5.3, 9.5), (8.0, 9.5), (10.7, 9.5), (5.3, 11.7), (8.0, 11.7)):
            p.drawEllipse(QPointF(dx * u, dy * u), 0.72 * u, 0.72 * u)

    elif name == "pin":
        p.drawEllipse(QRectF(5.0 * u, 2.4 * u, 6.0 * u, 6.0 * u))
        p.drawLine(QPointF(8.0 * u, 8.4 * u), QPointF(8.0 * u, 13.8 * u))

    elif name == "play":
        path = QPainterPath()
        path.moveTo(5.2 * u, 3.6 * u)
        path.lineTo(12.4 * u, 8.0 * u)
        path.lineTo(5.2 * u, 12.4 * u)
        path.closeSubpath()
        p.drawPath(path)

    elif name == "pause":
        p.drawLine(QPointF(5.5 * u, 3.8 * u), QPointF(5.5 * u, 12.2 * u))
        p.drawLine(QPointF(10.5 * u, 3.8 * u), QPointF(10.5 * u, 12.2 * u))

    elif name == "check":
        path = QPainterPath()
        path.moveTo(3.4 * u, 8.4 * u)
        path.lineTo(6.6 * u, 11.6 * u)
        path.lineTo(12.8 * u, 4.8 * u)
        p.drawPath(path)

    elif name == "external":
        path = QPainterPath()
        path.moveTo(9.4 * u, 3.0 * u)
        path.lineTo(13.0 * u, 3.0 * u)
        path.lineTo(13.0 * u, 6.6 * u)
        p.drawPath(path)
        p.drawLine(QPointF(12.8 * u, 3.2 * u), QPointF(7.2 * u, 8.8 * u))
        box = QPainterPath()
        box.moveTo(7.5 * u, 3.6 * u)
        box.lineTo(4.0 * u, 3.6 * u)
        box.quadTo(3.0 * u, 3.6 * u, 3.0 * u, 4.6 * u)
        box.lineTo(3.0 * u, 12.0 * u)
        box.quadTo(3.0 * u, 13.0 * u, 4.0 * u, 13.0 * u)
        box.lineTo(11.4 * u, 13.0 * u)
        box.quadTo(12.4 * u, 13.0 * u, 12.4 * u, 12.0 * u)
        box.lineTo(12.4 * u, 8.5 * u)
        p.drawPath(box)

    elif name == "clock":
        p.drawEllipse(QRectF(2.5 * u, 2.5 * u, 11.0 * u, 11.0 * u))
        p.drawLine(QPointF(8.0 * u, 5.0 * u), QPointF(8.0 * u, 8.2 * u))
        p.drawLine(QPointF(8.0 * u, 8.2 * u), QPointF(10.4 * u, 9.6 * u))

    elif name == "layers":
        top = QPainterPath()
        top.moveTo(8.0 * u, 2.8 * u)
        top.lineTo(13.4 * u, 5.6 * u)
        top.lineTo(8.0 * u, 8.4 * u)
        top.lineTo(2.6 * u, 5.6 * u)
        top.closeSubpath()
        p.drawPath(top)
        mid = QPainterPath()
        mid.moveTo(2.6 * u, 8.6 * u)
        mid.lineTo(8.0 * u, 11.4 * u)
        mid.lineTo(13.4 * u, 8.6 * u)
        p.drawPath(mid)
        bot = QPainterPath()
        bot.moveTo(2.6 * u, 11.2 * u)
        bot.lineTo(8.0 * u, 13.8 * u)
        bot.lineTo(13.4 * u, 11.2 * u)
        p.drawPath(bot)

    elif name == "link":
        p.drawRoundedRect(QRectF(2.4 * u, 6.2 * u, 6.4 * u, 3.6 * u), 1.8 * u, 1.8 * u)
        p.drawRoundedRect(QRectF(7.2 * u, 6.2 * u, 6.4 * u, 3.6 * u), 1.8 * u, 1.8 * u)

    elif name == "dot":
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(QRectF(5.0 * u, 5.0 * u, 6.0 * u, 6.0 * u))

    elif name == "refresh":
        p.drawArc(QRectF(3.0 * u, 3.0 * u, 10.0 * u, 10.0 * u), 35 * 16, 290 * 16)
        p.drawLine(QPointF(12.2 * u, 3.4 * u), QPointF(12.6 * u, 6.2 * u))
        p.drawLine(QPointF(12.6 * u, 6.2 * u), QPointF(9.8 * u, 5.8 * u))

    p.end()
    return pm


def vector_icon(
    name: str,
    color_hex: str = "#E2E8F0",
    size: int = 16,
    stroke: float = 1.35,
    alpha: int = 230,
) -> QIcon:
    return QIcon(render_icon_pixmap(name, color_hex, size, stroke, alpha))
