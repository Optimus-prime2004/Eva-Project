"""Eva's logo and application icon, drawn in code so they stay sharp at every size.

The mark is Eva's orb at rest on a night-blue rounded square. Small sizes drop the kolam
line, which would blur below 40 px, and keep the lit sphere.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap

from eva.desktop.ui import theme
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.tokens import DARK, Tokens

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def paint_logo(painter: QPainter, rect: QRectF, state: OrbState = OrbState.READY) -> None:
    side = min(rect.width(), rect.height())
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.x() + (rect.width() - side) / 2, rect.y() + (rect.height() - side) / 2)
    square = QRectF(0, 0, side, side).adjusted(side * 0.02, side * 0.02, -side * 0.02, -side * 0.02)
    radius = side * 0.24
    ground = QLinearGradient(square.topLeft(), square.bottomRight())
    ground.setColorAt(0.0, QColor("#18213A"))
    ground.setColorAt(1.0, QColor("#070A14"))
    painter.setPen(QPen(QColor(255, 255, 255, 28), max(1.0, side / 64)))
    painter.setBrush(ground)
    painter.drawRoundedRect(square, radius, radius)
    # The orb fills more of the square at small sizes, where every pixel counts.
    scale = 1.32 if side < 40 else 1.18
    orb = side * scale
    painter.translate(QPointF((side - orb) / 2, (side - orb) / 2))
    Orb.paint_state(painter, orb, state, 0.0, DARK)
    painter.restore()


def logo_pixmap(size: int, state: OrbState = OrbState.READY, dpr: float = 1.0) -> QPixmap:
    pixmap = QPixmap(round(size * dpr), round(size * dpr))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint_logo(painter, QRectF(0, 0, pixmap.width(), pixmap.height()), state)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def app_icon(state: OrbState = OrbState.READY) -> QIcon:
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(logo_pixmap(size, state))
    return icon


def mark_pixmap(
    size: int, state: OrbState = OrbState.READY, dpr: float = 1.0, tokens: Tokens | None = None
) -> QPixmap:
    """The orb alone, on a transparent ground: for the sidebar and Eva's messages. Without
    ``tokens`` it follows the theme, and is a flat system-coloured disc under high contrast."""
    pixmap = QPixmap(round(size * dpr), round(size * dpr))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    side = pixmap.width() * 1.3
    painter.translate(QPointF((pixmap.width() - side) / 2, (pixmap.height() - side) / 2))
    if tokens is None and not theme.high_contrast_active():
        tokens = theme.active_tokens()
    Orb.paint_state(painter, side, state, 0.0, tokens)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap
