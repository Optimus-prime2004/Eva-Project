"""Eva's mark, Vector: the bars of an E, cut by the V that follows it. On a 64 x 64 grid, and
drawn from the same corners everywhere: the icon, the windows and the core's emblem."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPolygonF

GRID = 64
TOP = ((5, 5), (62, 5), (51.4, 20), (5, 20))
MIDDLE = ((5, 25), (47.8, 25), (43, 32), (47.8, 39), (5, 39))
LOW = ((5, 44), (51.4, 44), (62, 59), (5, 59))
# The same shape in convex pieces, for the solid emblem.
MARK_PIECES: tuple[tuple[tuple[float, float], ...], ...] = (
    TOP,
    ((5, 25), (47.8, 25), (43, 32), (5, 32)),
    ((5, 32), (43, 32), (47.8, 39), (5, 39)),
    LOW,
)
# The word EVA, on a 128.2 x 40 grid.
WORD: tuple[tuple[tuple[float, float], ...], ...] = (
    ((0, 0), (34, 0), (30.4, 8), (0, 8)),
    ((0, 16), (26.8, 16), (23.2, 24), (0, 24)),
    ((0, 32), (34, 32), (30.4, 40), (0, 40)),
    ((44, 0), (53.4, 0), (67, 30), (80.6, 0), (90, 0), (71.8, 40), (62.2, 40)),
    ((82.2, 40), (100.4, 0), (110, 0), (128.2, 40), (118.8, 40), (105.2, 10), (91.6, 40)),
)
WORD_WIDTH, WORD_HEIGHT = 128.2, 40.0


@lru_cache(maxsize=8)
def _path(shapes: tuple[tuple[tuple[float, float], ...], ...]) -> QPainterPath:
    path = QPainterPath()
    for shape in shapes:
        path.addPolygon(QPolygonF([QPointF(x, y) for x, y in shape]))
        path.closeSubpath()
    return path


def paint_mark(painter: QPainter, rect: QRectF, colour: QColor, accent: QColor) -> None:
    """The three bars in the largest square inside ``rect``."""
    side = min(rect.width(), rect.height())
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.center() - QPointF(side / 2, side / 2))
    painter.scale(side / GRID, side / GRID)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.fillPath(_path((TOP, LOW)), colour)
    painter.fillPath(_path((MIDDLE,)), accent)
    painter.restore()


def paint_word(painter: QPainter, rect: QRectF, colour: QColor) -> None:
    scale = min(rect.width() / WORD_WIDTH, rect.height() / WORD_HEIGHT)
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.x(), rect.center().y() - WORD_HEIGHT * scale / 2)
    painter.scale(scale, scale)
    painter.fillPath(_path(WORD), colour)
    painter.restore()
