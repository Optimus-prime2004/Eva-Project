"""Eva's orb: a sphere of layered light with a kolam thread woven inside (E0.1 §3, E0.2 §6).

The kolam is the sikku kind drawn at doorways in Tamil Nadu: one unbroken thread that loops
around every dot of a five-dot diamond and passes over and under itself. It is Eva's mark from
the logo to the live status.

Every state has a text label as well as a look, so colour and motion are never the only
signal. The orb animates only in busy states, only while it is visible and its window is not
minimised, and never with reduced motion. Still states cost no CPU at all.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import Enum
from functools import lru_cache

from PySide6.QtCore import QElapsedTimer, QEvent, QObject, QPointF, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QHideEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QRadialGradient,
    QShowEvent,
)
from PySide6.QtWidgets import QApplication, QWidget

from eva.desktop.ui import theme
from eva.desktop.ui.tokens import Tokens


class OrbState(Enum):
    IDLE = "Idle"
    READY = "Ready"
    PROCESSING = "Working on it"
    WAITING = "Waiting for your approval"
    SUCCESS = "Done"
    ERROR = "Something went wrong"
    PAUSED = "Paused"
    LOCKED = "Locked"
    # Voice arrives in a later milestone. These looks exist so the visual language is ready;
    # nothing in this version produces them, and no microphone code exists.
    LISTENING = "Listening"
    SPEAKING = "Speaking"
    VOICE_VERIFICATION = "Checking your voice"

    @property
    def label(self) -> str:
        return self.value


FUTURE_STATES = frozenset({OrbState.LISTENING, OrbState.SPEAKING, OrbState.VOICE_VERIFICATION})


@dataclass(frozen=True)
class _Look:
    core: str  # deep body colour
    light: str  # inner light colour
    glow: float  # halo strength, 0-1
    shine: float = 1.0  # specular highlight strength
    frame_ms: int = 0  # animation interval; 0 = still


_LOOKS: dict[OrbState, _Look] = {
    OrbState.IDLE: _Look("#4C3F8F", "#2F7F96", 0.16, 0.7),
    OrbState.READY: _Look("#7C3AED", "#22D3EE", 0.36),
    OrbState.PROCESSING: _Look("#8B5CF6", "#22D3EE", 0.5, frame_ms=33),
    OrbState.WAITING: _Look("#8B5CF6", "#FBBF24", 0.42, frame_ms=50),
    OrbState.SUCCESS: _Look("#059669", "#5EEAD4", 0.46, frame_ms=33),
    OrbState.ERROR: _Look("#B91C1C", "#FB7185", 0.38),
    OrbState.PAUSED: _Look("#3F4B60", "#94A3B8", 0.06, 0.55),
    OrbState.LOCKED: _Look("#2A3447", "#64748B", 0.05, 0.45),
    OrbState.LISTENING: _Look("#0E7490", "#67E8F9", 0.5, frame_ms=33),
    OrbState.SPEAKING: _Look("#7C3AED", "#F0ABFC", 0.5, frame_ms=33),
    OrbState.VOICE_VERIFICATION: _Look("#0E7490", "#34D399", 0.5, frame_ms=33),
}
SUCCESS_MS = 900  # the success glow fades once, then the orb is still

# With the outer dots one unit from the centre, each loop is three quarters of a circle around
# its dot, and the straight runs between loops cross halfway to the centre at right angles.
_LOOP = math.sqrt(2) / 4
_REACH = 1 + _LOOP


def _place(size: float, x: float, y: float) -> QPointF:
    unit = size / 2 / _REACH
    return QPointF(size / 2 + unit * x, size / 2 + unit * y)


def _turned(quarter: int, x: float, y: float) -> tuple[float, float]:
    """(x, y) after ``quarter`` quarter turns to the left on screen."""
    for _ in range(quarter % 4):
        x, y = y, -x
    return x, y


@lru_cache(maxsize=32)
def kolam_path(size: float) -> QPainterPath:
    """The thread: one closed line in a size x size box, looping once around each outer dot."""
    radius = size / 2 / _REACH * _LOOP
    path = QPainterPath(_place(size, 0.25, -0.75))  # leaving the top loop
    for quarter in range(1, 5):  # left, bottom, right, and the top again
        dot = _place(size, *_turned(quarter, 0.0, -1.0))
        circle = QRectF(dot.x() - radius, dot.y() - radius, 2 * radius, 2 * radius)
        path.arcTo(circle, 225 + 90 * quarter, -270)  # with the straight run that leads there
    path.closeSubpath()
    return path


def kolam_crossings(size: float) -> list[QPointF]:
    return [_place(size, *_turned(quarter, 0.0, -0.5)) for quarter in range(4)]


@lru_cache(maxsize=32)
def kolam_over(size: float) -> QPainterPath:
    """The short stretches where the thread passes over itself: at each crossing, the run on
    its way into the loop. Along the thread, over and under alternate: a real weave."""
    path = QPainterPath()
    for quarter in range(4):
        path.moveTo(_place(size, *_turned(quarter, 0.12, -0.38)))
        path.lineTo(_place(size, *_turned(quarter, -0.12, -0.62)))
    return path


def kolam_dots(size: float) -> list[QPointF]:
    """Five dots in a diamond, row by row: one, three (the centre in the middle), one."""
    return [_place(size, x, y) for x, y in ((0, -1), (-1, 0), (0, 0), (1, 0), (0, 1))]


def _alpha(colour: QColor | str, alpha: float) -> QColor:
    out = QColor(colour)
    out.setAlphaF(max(0.0, min(1.0, alpha)))
    return out


def _mix(a: QColor | str, b: QColor | str, t: float) -> QColor:
    ca, cb = QColor(a), QColor(b)
    return QColor.fromRgbF(
        ca.redF() + (cb.redF() - ca.redF()) * t,
        ca.greenF() + (cb.greenF() - ca.greenF()) * t,
        ca.blueF() + (cb.blueF() - ca.blueF()) * t,
        1.0,
    )


class Orb(QWidget):
    def __init__(
        self, size: int = 96, parent: QWidget | None = None, *, reduce_motion: bool
    ) -> None:
        super().__init__(parent)
        self._size = size
        self._state = OrbState.READY
        self._phase = 0.0
        self._progress = 1.0
        self._reduce_motion = reduce_motion
        self._watched: QWidget | None = None
        self._clock = QElapsedTimer()
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.TimerType.CoarseTimer)
        self._timer.timeout.connect(self._advance)
        self.setFixedSize(QSize(size, size))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName("Eva status")
        self.setAccessibleDescription(self._state.label)
        manager = theme.ThemeManager.instance()
        if manager is not None:
            manager.changed.connect(self.update)

    @property
    def state(self) -> OrbState:
        return self._state

    def set_state(self, state: OrbState) -> None:
        if state is self._state and state is not OrbState.SUCCESS:
            return
        self._state = state
        self._phase = 0.0
        self._progress = 0.0 if state is OrbState.SUCCESS else 1.0
        self._clock.start()
        self.setAccessibleDescription(state.label)
        self._sync()
        self.update()

    def set_reduce_motion(self, reduce: bool) -> None:
        self._reduce_motion = reduce
        self._sync()
        self.update()

    def is_animating(self) -> bool:
        return self._timer.isActive()

    # --- when to move -------------------------------------------------------------------

    def _visible_on_screen(self) -> bool:
        window = self.window()
        return self.isVisible() and not window.isMinimized()

    def _sync(self) -> None:
        look = _LOOKS[self._state]
        if self._state is OrbState.SUCCESS:
            self._progress = min(1.0, self._clock.elapsed() / SUCCESS_MS)
        wanted = (
            look.frame_ms > 0
            and not self._reduce_motion
            and self._visible_on_screen()
            and not (self._state is OrbState.SUCCESS and self._progress >= 1.0)
        )
        if self._reduce_motion and self._state is OrbState.SUCCESS:
            self._progress = 1.0
        if wanted and not self._timer.isActive():
            self._timer.start(look.frame_ms)
        elif not wanted:
            self._timer.stop()

    def _advance(self) -> None:
        if self._state is OrbState.SUCCESS:
            self._progress = min(1.0, self._clock.elapsed() / SUCCESS_MS)
            if self._progress >= 1.0:
                self._timer.stop()
        else:
            self._phase = (self._phase + self._timer.interval() / 3000) % 1.0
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

    # --- drawing ------------------------------------------------------------------------

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        tokens = None if theme.high_contrast_active() else theme.active_tokens()
        self.paint_state(
            painter, self._size, self._state, self._phase, tokens, progress=self._progress
        )
        painter.end()

    @staticmethod
    def paint_state(
        painter: QPainter,
        size: float,
        state: OrbState,
        phase: float,
        tokens: Tokens | None,
        *,
        progress: float = 1.0,
    ) -> None:
        """Draw the orb in a size x size square at the painter's origin. ``tokens`` None means
        Windows high contrast: a flat disc in system colours."""
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if tokens is None:
            _paint_flat(painter, size, state)
        else:
            _paint_layers(painter, size, state, phase, progress, tokens)
        painter.restore()


def _paint_flat(painter: QPainter, size: float, state: OrbState) -> None:
    palette = QApplication.palette()
    centre, radius = QPointF(size / 2, size / 2), size * 0.36
    muted = state in (OrbState.PAUSED, OrbState.LOCKED, OrbState.IDLE)
    fill = palette.color(palette.ColorRole.Mid if muted else palette.ColorRole.Highlight)
    painter.setPen(QPen(palette.color(palette.ColorRole.WindowText), max(1.0, size / 40)))
    painter.setBrush(fill)
    painter.drawEllipse(centre, radius, radius)


THREAD_FROM = 40  # px: below this the thread would blur, and the lit sphere is enough


def _paint_thread(
    painter: QPainter,
    centre: QPointF,
    r: float,
    s: float,
    state: OrbState,
    phase: float,
    look: _Look,
) -> None:
    box = r * 1.56
    quiet = state in (OrbState.IDLE, OrbState.PAUSED, OrbState.LOCKED)
    strength = 0.5 if quiet else 0.92
    line = max(1.1, s / 76)
    painter.save()
    painter.translate(centre)
    if state is OrbState.PROCESSING:
        painter.rotate(phase * 90)  # a quarter turn looks the same, so the loop has no seam
    painter.translate(-box / 2, -box / 2)

    def stroke(path: QPainterPath, colour: QColor, width: float) -> None:
        pen = QPen(colour, width, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.strokePath(path, pen)

    thread = _alpha(_mix(look.light, "#FFFFFF", 0.78), strength)
    whole = kolam_path(box)
    stroke(whole, _alpha(look.light, 0.16 * strength), line * 3.4)  # its own light
    stroke(whole, thread, line)
    if s >= 72:  # over and under: a gap in the lower strand, then the upper one across it
        over = kolam_over(box)
        stroke(over, _mix(look.core, "#0B0720", 0.3), line * 2.6)
        stroke(over, thread, line)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(thread)
    dot = max(1.0, s / 62)
    for point in kolam_dots(box):
        painter.drawEllipse(point, dot, dot)
    painter.restore()


def _paint_layers(
    painter: QPainter, size: float, state: OrbState, phase: float, progress: float, tokens: Tokens
) -> None:
    look = _LOOKS[state]
    s = float(size)
    centre = QPointF(s / 2, s / 2)
    r = s * 0.33
    core, light = QColor(look.core), QColor(look.light)
    turn = phase * 2 * math.pi
    pulse = 0.5 + 0.5 * math.sin(turn * 2.5) if state is OrbState.WAITING else 1.0

    # 1. Halo: soft light around the body, weaker on light backgrounds.
    glow = look.glow * (1.0 if tokens.is_dark else 0.65)
    if state is OrbState.WAITING:
        glow *= 0.6 + 0.4 * pulse
    if state is OrbState.SUCCESS:
        glow *= 1.0 + 0.9 * (1.0 - progress)
    if glow > 0.01:
        halo = QRadialGradient(centre, s / 2)
        halo.setColorAt(0.0, _alpha(core, glow))
        halo.setColorAt(0.62, _alpha(_mix(core, light, 0.4), glow * 0.45))
        halo.setColorAt(1.0, _alpha(core, 0.0))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(halo)
        painter.drawEllipse(QRectF(0, 0, s, s))

    # 2. Body: a deep glass sphere lit from the upper left. It stays dark enough below the
    # light for the thread to be the brightest thing in it.
    body = QRadialGradient(centre, r, centre + QPointF(-0.42 * r, -0.5 * r))
    body.setColorAt(0.0, _mix(light, core, 0.12))
    body.setColorAt(0.3, _mix(light, core, 0.5))
    body.setColorAt(0.64, _mix(core, "#0B0720", 0.22))
    body.setColorAt(1.0, _mix(core, "#0B0720", 0.74))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(body)
    painter.drawEllipse(centre, r, r)

    # 3. Inner light: two soft lobes that drift around inside the sphere.
    clip = QPainterPath()
    clip.addEllipse(centre, r, r)
    painter.save()
    painter.setClipPath(clip)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
    for colour, orbit, spread, strength, direction, offset in (
        (light, 0.62, 0.8, 0.26, 1.0, 0.9),
        (_mix(core, "#FFFFFF", 0.25), 0.4, 0.8, 0.34, -1.0, 0.6 + math.pi),
    ):
        angle = direction * turn + offset
        spot = centre + QPointF(math.cos(angle) * orbit * r, math.sin(angle) * orbit * r * 0.8)
        lobe = QRadialGradient(spot, spread * r)
        lobe.setColorAt(0.0, _alpha(colour, strength))
        lobe.setColorAt(1.0, _alpha(colour, 0.0))
        painter.setBrush(lobe)
        painter.drawEllipse(spot, spread * r, spread * r)
    # Light caught along the inside edge, brightest away from the lamp, gives the glass its
    # thickness.
    edge = QRadialGradient(centre, r, centre + QPointF(-0.16 * r, -0.2 * r))
    edge.setColorAt(0.0, _alpha(light, 0.0))
    edge.setColorAt(0.86, _alpha(light, 0.0))
    edge.setColorAt(1.0, _alpha(light, 0.34 * look.shine))
    painter.setBrush(edge)
    painter.drawEllipse(centre, r, r)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)

    # 4. The kolam thread, only where it can be seen clearly.
    if s >= THREAD_FROM:
        _paint_thread(painter, centre, r, s, state, phase, look)
    painter.restore()

    # 5. Specular highlight: a soft window of light near the lamp.
    spot = centre + QPointF(-0.36 * r, -0.56 * r)
    painter.save()
    painter.translate(spot)
    painter.rotate(-32)
    painter.scale(1.0, 0.52)
    shine = QRadialGradient(QPointF(0, 0), 0.42 * r)
    shine.setColorAt(0.0, _alpha("#FFFFFF", 0.62 * look.shine))
    shine.setColorAt(0.45, _alpha("#FFFFFF", 0.22 * look.shine))
    shine.setColorAt(1.0, _alpha("#FFFFFF", 0.0))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(shine)
    painter.drawEllipse(QPointF(0, 0), 0.42 * r, 0.42 * r)
    painter.restore()

    # 6. Rim: a thin ring of light, turning while Eva works.
    rim = QConicalGradient(centre, -math.degrees(turn) + 120)
    rim.setColorAt(0.0, _alpha(light, 0.95))
    rim.setColorAt(0.28, _alpha(light, 0.0))
    rim.setColorAt(0.5, _alpha(core, 0.55))
    rim.setColorAt(0.75, _alpha(core, 0.0))
    rim.setColorAt(1.0, _alpha(light, 0.95))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.setPen(QPen(rim, max(1.0, s / 72)))
    painter.drawEllipse(centre, r, r)

    # 7. State marks outside the body.
    if state is OrbState.WAITING:
        painter.setPen(QPen(_alpha(look.light, 0.3 + 0.5 * pulse), max(1.2, s / 60)))
        painter.drawEllipse(centre, r * 1.2, r * 1.2)
    elif state is OrbState.SUCCESS and progress < 1.0:
        ring = r * (1.05 + 0.38 * progress)
        painter.setPen(QPen(_alpha(look.light, 0.8 * (1.0 - progress)), max(1.2, s / 60)))
        painter.drawEllipse(centre, ring, ring)
