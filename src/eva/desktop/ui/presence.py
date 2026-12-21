"""The presence mark: a small pulli kolam (3×3 dots, one continuous line) in lamp brass.

Each state has a text label as well as a look, so colour and motion are never the only signal
(ARCHITECTURE.md §9.3). With motion reduced, states change without animation.
"""

from __future__ import annotations

import math
from enum import Enum

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPaintEvent, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from eva.desktop.ui import theme


class PresenceState(Enum):
    READY = "Ready"
    WORKING = "Working"
    WAITING = "Waiting for your approval"
    EXECUTING = "Doing it now"
    DONE = "Done"
    PAUSED = "Paused"
    LOCKED = "Locked"

    @property
    def label(self) -> str:
        return self.value


_ANIMATED = {PresenceState.WORKING, PresenceState.EXECUTING}


def kolam_path(size: float) -> QPainterPath:
    """One closed line weaving a four-lobed loop around a 3×3 dot grid.

    Lobes reach past the corner dots; the edge dots sit outside the line between lobes, and
    the centre dot sits inside, the way a pulli kolam's line passes between its dots.
    """
    centre = size / 2
    spacing = size * 0.26
    r0, r1 = spacing * 1.2, spacing * 0.58
    path = QPainterPath()
    steps = 240
    for i in range(steps + 1):
        theta = 2 * math.pi * i / steps
        r = r0 + r1 * math.cos(4 * (theta - math.pi / 4))
        point = QPointF(centre + r * math.cos(theta), centre + r * math.sin(theta))
        if i == 0:
            path.moveTo(point)
        else:
            path.lineTo(point)
    path.closeSubpath()
    return path


def kolam_dots(size: float) -> list[QPointF]:
    centre = size / 2
    spacing = size * 0.26
    return [
        QPointF(centre + dx * spacing, centre + dy * spacing)
        for dy in (-1, 0, 1)
        for dx in (-1, 0, 1)
    ]


class PresenceMark(QWidget):
    def __init__(
        self, size: int = 28, parent: QWidget | None = None, *, reduce_motion: bool
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._state = PresenceState.READY
        self._phase = 0.0
        self._reduce_motion = reduce_motion
        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._advance)
        self.setFixedSize(QSize(size, size))
        self.setAccessibleName("Eva status")
        self.setAccessibleDescription(self._state.label)

    @property
    def state(self) -> PresenceState:
        return self._state

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce
        self._sync_timer()

    def set_state(self, state: PresenceState) -> None:
        self._state = state
        self._phase = 0.0
        self.setAccessibleDescription(state.label)
        self._sync_timer()
        self.update()

    def _sync_timer(self) -> None:
        if self._state in _ANIMATED and not self._reduce_motion:
            self._timer.start()
        else:
            self._timer.stop()

    def _advance(self) -> None:
        self._phase = (self._phase + 0.02) % 1.0
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        paint_kolam(painter, QRectF(0, 0, self._size, self._size), self._state, self._phase)
        painter.end()


def paint_kolam(painter: QPainter, rect: QRectF, state: PresenceState, phase: float) -> None:
    if state is PresenceState.LOCKED:
        return
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.topLeft())
    size = rect.width()
    brass = QColor(theme.BRASS)
    dim = QColor(theme.BRASS_DIM)
    grey = QColor(theme.PEWTER)
    path = kolam_path(size)
    line_width = max(1.2, size / 18)

    base = grey if state is PresenceState.PAUSED else dim
    if state in (PresenceState.DONE, PresenceState.WAITING):
        base = brass
    painter.setPen(QPen(base, line_width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)

    if state is PresenceState.WORKING:
        # A short bright segment travels along the line.
        pen = QPen(brass, line_width * 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawPath(_segment(path, phase, 0.18))
    elif state is PresenceState.EXECUTING:
        pen = QPen(brass, line_width * 1.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawPath(_segment(path, 0.0, max(phase, 0.05)))

    dot_colour = grey if state is PresenceState.PAUSED else brass
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(dot_colour)
    radius = max(1.0, size / 22)
    for dot in kolam_dots(size):
        painter.drawEllipse(dot, radius, radius)
    if state is PresenceState.WAITING:
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(brass, max(1.0, line_width * 0.6)))
        inset = size * 0.1
        painter.drawRoundedRect(QRectF(inset, inset, size - 2 * inset, size - 2 * inset), 3, 3)


def _segment(path: QPainterPath, start: float, length: float) -> QPainterPath:
    out = QPainterPath()
    steps = 60
    for i in range(steps + 1):
        t = (start + length * i / steps) % 1.0
        point = path.pointAtPercent(t)
        if i == 0:
            out.moveTo(point)
        else:
            out.lineTo(point)
    return out


def kolam_pixmap(size: int, state: PresenceState = PresenceState.READY) -> QPixmap:
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    paint_kolam(painter, QRectF(0, 0, size, size), state, 0.0)
    painter.end()
    return pixmap
