"""Eva's core on screen: the reactor in three dimensions where it is large, the same reactor
drawn flat where it is small, under high contrast, or on a PC without 3D graphics.

Every state has a text label as well as a look, so colour and motion are never the only signal.
The core moves only while there is something to show: it settles after each change, and it stops
when it is hidden, its window is minimised, or the owner wants less motion. A still core costs
nothing.
"""

from __future__ import annotations

import math
import time
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import ClassVar

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QHideEvent,
    QImage,
    QPainter,
    QPaintEvent,
    QPen,
    QRadialGradient,
    QShowEvent,
)
from PySide6.QtWidgets import QApplication, QWidget

from eva.desktop.ui import theme
from eva.desktop.ui.core3d.core import WAKE_SECONDS, CoreModel
from eva.desktop.ui.core3d.renderer import QUALITIES, NoGraphicsError, Quality, Renderer
from eva.desktop.ui.mark import paint_mark
from eva.desktop.ui.tokens import CoreColours, Tokens


class OrbState(Enum):
    IDLE = "Idle"
    READY = "Ready"
    LISTENING = "Listening"
    PROCESSING = "Working on it"
    SPEAKING = "Speaking"
    WAITING = "Waiting for your approval"
    SUCCESS = "Done"
    ERROR = "Something went wrong"
    PAUSED = "Paused"
    LOCKED = "Locked"
    LOCKDOWN = "Locked down"
    # Telling voices apart belongs to a later milestone, and it will never approve anything.
    VOICE_VERIFICATION = "Checking your voice"

    @property
    def label(self) -> str:
        return self.value


FUTURE_STATES = frozenset({OrbState.VOICE_VERIFICATION})
_POSE = {
    OrbState.IDLE: "idle",
    OrbState.READY: "ready",
    OrbState.LISTENING: "listening",
    OrbState.PROCESSING: "thinking",
    OrbState.SPEAKING: "speaking",
    OrbState.WAITING: "approval",
    OrbState.SUCCESS: "success",
    OrbState.ERROR: "error",
    OrbState.PAUSED: "paused",
    OrbState.LOCKED: "locked",
    OrbState.LOCKDOWN: "lockdown",
    OrbState.VOICE_VERIFICATION: "listening",
}
SOLID_FROM = 56  # px: smaller than this, three dimensions would only blur
DETAIL_FROM = 44  # px: from here the flat drawing shows the reactor's plates as well

# The flat drawing moves in these states only.
_FLAT_MOVES = frozenset(
    {OrbState.PROCESSING, OrbState.WAITING, OrbState.SUCCESS, OrbState.LISTENING, OrbState.SPEAKING}
)
SUCCESS_SECONDS = 0.9
REST_MS = 10_000  # nothing drawn for so long: the graphics driver isn't needed


@dataclass
class Look:
    """What the owner chose in Settings. Shared by every core on screen."""

    quality: str = "auto"
    glow: float = 1.0
    saver: bool = False


class _Watcher(QObject):
    """What all cores have in common: the owner's choices, and when the last one moved."""

    changed = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._drawn = 0.0
        self._rest = QTimer(self)
        self._rest.setSingleShot(True)
        self._rest.setTimerType(Qt.TimerType.VeryCoarseTimer)
        self._rest.timeout.connect(self._rested)

    def drew(self) -> None:
        self._drawn = time.perf_counter()
        if not self._rest.isActive():
            self._rest.start(REST_MS)

    def _rested(self) -> None:
        left = REST_MS - round((time.perf_counter() - self._drawn) * 1000)
        if left > 0:
            self._rest.start(max(1000, left))
        else:
            CoreModel.let_go()


class Orb(QWidget):
    look: ClassVar[Look] = Look()
    _watcher: ClassVar[_Watcher | None] = None
    _step_down: ClassVar[int] = 0  # what "auto" learned about this PC

    def __init__(
        self, size: int = 96, parent: QWidget | None = None, *, reduce_motion: bool
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._state = OrbState.READY
        self._reduce_motion = reduce_motion
        self._model = CoreModel()
        self._picture: QImage | None = None
        self._stale = True
        self._phase = 0.0
        self._last = 0.0
        self._costs: list[float] = []
        self._watched: QWidget | None = None
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._advance)
        self.setFixedSize(QSize(size, size))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName("Eva status")
        self.setAccessibleDescription(self._state.label)
        if Orb._watcher is None:
            Orb._watcher = _Watcher()
        Orb._watcher.changed.connect(self._refresh)
        manager = theme.ThemeManager.instance()
        if manager is not None:
            manager.changed.connect(self._refresh)

    @classmethod
    def set_look(cls, look: Look) -> None:
        if look != Orb.look:
            Orb.look = look
            Orb._step_down = 0
            if Orb._watcher is not None:
                Orb._watcher.changed.emit()

    # -- state ----------------------------------------------------------------------------------

    @property
    def state(self) -> OrbState:
        return self._state

    def set_state(self, state: OrbState) -> None:
        if state is self._state and state is not OrbState.SUCCESS:
            return
        self._state = state
        self._phase = 0.0
        self._model.set(_POSE[state])
        self.setAccessibleDescription(state.label)
        self._refresh()

    def set_sound(self, levels: Sequence[float]) -> None:
        """The voice being heard or spoken now, 0 to 1. Drawn in the listening and speaking
        states only."""
        self._model.sound = tuple(levels)

    def wake(self, seconds: float = WAKE_SECONDS) -> None:
        """Assemble the core. Nothing waits for it: every control works meanwhile."""
        if not self._quiet():
            self._model.wake(seconds)
            self._refresh()

    def skip(self) -> None:
        self._model.skip()

    @property
    def waking(self) -> bool:
        return self._model.waking

    def set_size(self, size: int) -> None:
        if size != self._size:
            self._size = size
            self.setFixedSize(QSize(size, size))
            self._refresh()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce
        self._refresh()

    def is_animating(self) -> bool:
        return self._timer.isActive()

    def is_solid(self) -> bool:
        """Whether this one is drawn in three dimensions."""
        return self._solid()

    # -- when to move ---------------------------------------------------------------------------

    def _quiet(self) -> bool:
        return self._reduce_motion or Orb.look.quality == "still"

    def _solid(self) -> bool:
        """As ``_renderer``, without making one that was let go."""
        if self._size < SOLID_FROM or theme.high_contrast_active():
            return False
        return Renderer.usable() or Renderer.shared() is not None

    def _renderer(self) -> Renderer | None:
        if self._size < SOLID_FROM or theme.high_contrast_active():
            return None
        return Renderer.shared()

    def _refresh(self) -> None:
        self._stale = True
        self._sync()
        self.update()

    def _on_screen(self) -> bool:
        return self.isVisible() and not self.window().isMinimized()

    def _sync(self) -> None:
        wanted = self._on_screen() and not self._quiet() and self._moves()
        if not wanted:
            self._timer.stop()
        elif not self._timer.isActive():
            self._last = time.perf_counter()
            self._pace()

    def _moves(self) -> bool:
        if self._solid():
            return True  # until it has settled; the model says when
        return self._state in _FLAT_MOVES and not (
            self._state is OrbState.SUCCESS and self._phase >= SUCCESS_SECONDS
        )

    def _pace(self) -> None:
        """60 pictures a second for short changes, 30 while something goes on, 15 to save power."""
        lively = self._solid() and self._model.lively
        wait = 66 if Orb.look.saver else 16 if lively else 33
        if self._timer.interval() != wait or not self._timer.isActive():
            # Windows rounds a coarse 33 ms up to about 47: 21 pictures a second instead of 30.
            fine = Qt.TimerType.CoarseTimer if Orb.look.saver else Qt.TimerType.PreciseTimer
            self._timer.setTimerType(fine)
            self._timer.start(wait)

    def _advance(self) -> None:
        now = time.perf_counter()
        passed, self._last = min(0.1, now - self._last), now
        self._phase += passed
        if not self._solid():
            if not self._moves():
                self._timer.stop()
        elif self._model.step(passed, theme.active_tokens().core):
            self._pace()
        else:
            self._timer.stop()
        self._stale = True
        self.update()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        window = self.window()
        if window is not self._watched:
            if self._watched is not None:
                self._watched.removeEventFilter(self)
            window.installEventFilter(self)
            self._watched = window
        self._sync()

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        self._sync()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if event.type() in (QEvent.Type.WindowStateChange, QEvent.Type.Show, QEvent.Type.Hide):
            QTimer.singleShot(0, self, self._sync)  # dropped if the orb is deleted first
        return False

    # -- drawing --------------------------------------------------------------------------------

    def _quality(self) -> Quality:
        order = ("high", "medium", "low")
        chosen = Orb.look.quality
        return QUALITIES[chosen if chosen in order else order[Orb._step_down]]

    def _learn(self, seconds: float) -> None:
        """Automatic quality: go down a step when this PC takes too long for a picture."""
        if Orb.look.quality != "auto" or not self._timer.isActive():
            return
        self._costs.append(seconds)
        if len(self._costs) >= 24:
            usual = sorted(self._costs)[12]
            self._costs.clear()
            if usual > 0.013 and Orb._step_down < 2:
                Orb._step_down += 1

    def _draw_solid(self, renderer: Renderer) -> QImage | None:
        colours = theme.active_tokens().core
        if self._quiet() or not self._timer.isActive():
            # What a still core shows is where the movement would have ended.
            self._model.step(0.0, colours, still=self._quiet() or self._picture is None)
        quality = self._quality()
        side = max(32, round(self._size * self.devicePixelRatioF() * quality.scale))
        began = time.perf_counter()
        try:
            picture = self._model.draw(renderer, side, quality, colours, Orb.look.glow)
        except NoGraphicsError:
            return None
        self._learn(time.perf_counter() - began)
        if Orb._watcher is not None:
            Orb._watcher.drew()
        return picture

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        solid = self._solid()
        if solid and (self._stale or self._picture is None):
            renderer = self._renderer()
            self._picture = None if renderer is None else self._draw_solid(renderer)
            self._stale = False
        if solid and self._picture is not None:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(QRectF(0, 0, self._size, self._size), self._picture)
        else:
            tokens = None if theme.high_contrast_active() else theme.active_tokens()
            self.paint_state(painter, self._size, self._state, self._phase, tokens)
        painter.end()

    @staticmethod
    def paint_state(
        painter: QPainter, size: float, state: OrbState, seconds: float, tokens: Tokens | None
    ) -> None:
        """The flat drawing in a size x size square at the painter's origin. ``tokens`` None means
        Windows high contrast: system colours only."""
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if tokens is None:
            _paint_plain(painter, size, state)
        else:
            _paint_flat(painter, size, state, seconds, tokens.core)
        painter.restore()


_REST = (OrbState.PAUSED, OrbState.LOCKED, OrbState.LOCKDOWN)


def state_colour(state: OrbState, core: CoreColours) -> str:
    return {
        OrbState.PROCESSING: core.think,
        OrbState.SUCCESS: core.success,
        OrbState.ERROR: core.error,
        OrbState.WAITING: core.warning,
        OrbState.PAUSED: core.rest,
        OrbState.LOCKED: core.rest,
        OrbState.LOCKDOWN: core.error,
    }.get(state, core.a)


def _paint_plain(painter: QPainter, size: float, state: OrbState) -> None:
    palette = QApplication.palette()
    text = palette.color(palette.ColorRole.WindowText)
    muted = state in (*_REST, OrbState.IDLE)
    accent = palette.color(palette.ColorRole.WindowText if muted else palette.ColorRole.Highlight)
    painter.setPen(QPen(accent, max(1.5, size / 14)))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawEllipse(QPointF(size / 2, size / 2), size * 0.42, size * 0.42)
    side = size * 0.42
    paint_mark(painter, QRectF((size - side) / 2, (size - side) / 2, side, side), text, text)


def _ring(
    painter: QPainter,
    size: float,
    radius: float,
    width: float,
    pieces: int,
    gap: float,
    turn: float,
) -> None:
    """A ring in equal pieces. ``gap`` and ``turn`` in degrees."""
    pen = QPen(painter.pen())
    pen.setWidthF(width)
    pen.setCapStyle(Qt.PenCapStyle.FlatCap)
    painter.setPen(pen)
    box = QRectF((size / 2) - radius, (size / 2) - radius, 2 * radius, 2 * radius)
    span = 360 / pieces
    for i in range(pieces):
        start = turn + 90 + i * span + gap / 2
        painter.drawArc(box, round(start * 16), round((span - gap) * 16))


def _paint_flat(
    painter: QPainter, s: float, state: OrbState, seconds: float, core: CoreColours
) -> None:
    colour = QColor(state_colour(state, core))
    closed = state in _REST
    beat = 0.5 + 0.5 * math.sin(seconds * 4)
    centre = QPointF(s / 2, s / 2)
    glow = 0.0 if closed else 0.16 if state is OrbState.IDLE else 0.34
    if state is OrbState.SUCCESS:
        glow += 0.35 * max(0.0, 1 - seconds / SUCCESS_SECONDS)
    elif state in (OrbState.LISTENING, OrbState.SPEAKING, OrbState.WAITING):
        glow += 0.2 * beat
    turn = seconds * 80 if state is OrbState.PROCESSING else 0.0

    halo = QRadialGradient(centre, s / 2)
    for at, strength in ((0.0, glow), (0.6, glow * 0.5), (1.0, 0.0)):
        shade = QColor(colour)
        shade.setAlphaF(strength * (0.6 if core.light else 1.0))
        halo.setColorAt(at, shade)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(halo)
    painter.drawEllipse(centre, s / 2, s / 2)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    metal = QColor(core.metal)
    detailed = s >= DETAIL_FROM
    outer = s * (0.36 if closed else 0.43)
    painter.setPen(QPen(colour))
    _ring(painter, s, outer, max(1.4, s * (0.022 if detailed else 0.065)), 3, 14, -turn / 3)
    if detailed:
        metal.setAlphaF(0.85)
        painter.setPen(QPen(metal))
        _ring(painter, s, outer - s * 0.07, s * 0.055, 8, 8, turn)
        painter.setPen(QPen(colour))
        _ring(painter, s, outer - s * 0.07, max(1.0, s * 0.009), 8, 10, turn)
    if state is OrbState.LOCKDOWN:
        painter.setPen(QPen(metal))
        _ring(painter, s, s * 0.47, max(1.2, s * 0.02), 1, 0, 0)
    side = s * (0.46 if closed else 0.30 if detailed else 0.40)
    face = QColor(core.metal if core.light or closed else "#FFFFFF")
    if core.light:
        face = QColor(core.rest)
    paint_mark(painter, QRectF((s - side) / 2, (s - side) / 2, side, side), face, colour)
