"""Eva's logo and application icon: the Vector mark, drawn in code so it stays sharp at every
size. On the icon it stands on a dark plate, so it reads the same on any taskbar."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication

from eva.desktop.ui import theme
from eva.desktop.ui.mark import WORD_HEIGHT, WORD_WIDTH, paint_mark, paint_word
from eva.desktop.ui.orb import OrbState, state_colour
from eva.desktop.ui.tokens import DARK, Tokens

ICON_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
_CLOSED = (OrbState.PAUSED, OrbState.LOCKED, OrbState.LOCKDOWN)


def paint_logo(painter: QPainter, rect: QRectF, state: OrbState = OrbState.READY) -> None:
    side = min(rect.width(), rect.height())
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.center() - QPointF(side / 2, side / 2))
    edge = side * 0.02
    square = QRectF(edge, edge, side - 2 * edge, side - 2 * edge)
    ground = QLinearGradient(square.topLeft(), square.bottomRight())
    ground.setColorAt(0.0, QColor("#12283A"))
    ground.setColorAt(1.0, QColor("#04080D"))
    painter.setPen(QPen(QColor(234, 247, 255, 46), max(1.0, side / 64)))
    painter.setBrush(ground)
    painter.drawRoundedRect(square, side * 0.22, side * 0.22)
    mark = side * (0.72 if side < 40 else 0.6)  # at small sizes every pixel counts
    face = QColor(DARK.core.rest if state in _CLOSED else DARK.text)
    place = QRectF((side - mark) / 2, (side - mark) / 2, mark, mark)
    paint_mark(painter, place, face, QColor(state_colour(state, DARK.core)))
    painter.restore()


def _blank(width: float, height: float, dpr: float) -> QPixmap:
    pixmap = QPixmap(round(width * dpr), round(height * dpr))
    pixmap.fill(Qt.GlobalColor.transparent)
    return pixmap


def logo_pixmap(size: int, state: OrbState = OrbState.READY, dpr: float = 1.0) -> QPixmap:
    pixmap = _blank(size, size, dpr)
    painter = QPainter(pixmap)
    paint_logo(painter, QRectF(pixmap.rect()), state)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def app_icon(state: OrbState = OrbState.READY) -> QIcon:
    icon = QIcon()
    for size in ICON_SIZES:
        icon.addPixmap(logo_pixmap(size, state))
    return icon


def _inks(tokens: Tokens | None) -> tuple[QColor, QColor]:
    """The mark's two colours: the theme's, or the system's under high contrast."""
    if tokens is None and not theme.high_contrast_active():
        tokens = theme.active_tokens()
    if tokens is None:
        palette = QApplication.palette()
        return (
            palette.color(palette.ColorRole.WindowText),
            palette.color(palette.ColorRole.Highlight),
        )
    return QColor(tokens.text), QColor(tokens.accent)


def mark_pixmap(size: int, *, dpr: float = 1.0, tokens: Tokens | None = None) -> QPixmap:
    """The mark alone, on a transparent ground: for the sidebar and Eva's messages."""
    pixmap = _blank(size, size, dpr)
    face, accent = _inks(tokens)
    painter = QPainter(pixmap)
    edge = pixmap.width() * 0.08
    paint_mark(painter, QRectF(pixmap.rect()).adjusted(edge, edge, -edge, -edge), face, accent)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def word_pixmap(height: int, *, dpr: float = 1.0) -> QPixmap:
    """The word EVA in Eva's own letters."""
    pixmap = _blank(height * WORD_WIDTH / WORD_HEIGHT, height, dpr)
    painter = QPainter(pixmap)
    paint_word(painter, QRectF(pixmap.rect()), _inks(None)[0])
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap
