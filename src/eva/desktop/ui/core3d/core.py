"""Eva's core: the Reactor, and the Gyroscope that it assembles from when Eva wakes up.

Every ring of the reactor has a job. The outer one shows how well protected Eva is, the plates
carry the work, the bars show a voice, and the emblem sits where the light comes from. When Eva is
locked everything closes around the emblem.

``CoreModel`` holds the state and its springs. ``step`` moves it by a moment and says whether
anything is still moving; when nothing is, nobody needs to draw another picture.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, fields

from PySide6.QtGui import QColor, QImage, QMatrix4x4, QVector3D

from eva.core.voice.sound import BANDS
from eva.desktop.ui.core3d.renderer import Mesh, Quality, Renderer, Value
from eva.desktop.ui.core3d.shapes import TAU, TOP, arc, crystal, move, of, plate, rx, ry, rz, size
from eva.desktop.ui.mark import MARK_PIECES
from eva.desktop.ui.tokens import CoreColours

START_SECONDS = 2.0
WAKE_SECONDS = 0.7  # each time after the first


@dataclass(frozen=True)
class Pose:
    """What a state asks of the core. ``rest``: seconds until it stands still; 0 = never."""

    drive: float = 0.0  # how fast parts turn
    align: float = 1.0  # how far they line up
    open: float = 0.3
    energy: float = 0.5  # the light inside
    voice: float = 0.0  # how much sound moves it
    shut: float = 0.0  # closed round the emblem
    slip: float = 0.0  # parts out of place
    depth: float = 0.3
    bars: float = 0.0  # the guard rings of a lockdown
    rest: float = 0.0


POSES = {
    "idle": Pose(0.16, 0.25, 0.35, 0.50, depth=0.45, rest=4),
    "ready": Pose(0.20, 0.35, 0.42, 0.72, depth=0.45, rest=4),
    "listening": Pose(0.05, 1.0, 0.62, 0.72, voice=1.0, depth=0.10),
    "thinking": Pose(1.0, 0.0, 0.28, 0.70, depth=1.0),
    "speaking": Pose(0.22, 0.55, 0.95, 1.0, voice=1.1, depth=0.60),
    "approval": Pose(0.0, 1.0, 0.16, 0.72, depth=0.15, rest=2),
    "success": Pose(0.05, 1.0, 0.70, 0.95, depth=0.30, rest=2),
    "error": Pose(0.0, 0.5, 0.30, 0.42, slip=1.0, depth=0.40, rest=2),
    "paused": Pose(0.0, 0.5, 0.12, 0.06, depth=0.20, rest=2.5),
    "locked": Pose(0.0, 1.0, 0.0, 0.16, shut=1.0, depth=0.0, rest=2.5),
    "lockdown": Pose(0.0, 1.0, 0.0, 0.10, shut=1.0, depth=0.0, bars=1.0, rest=2.5),
}
_NAMES = tuple(f.name for f in fields(Pose) if f.name != "rest")
SHUT = ("paused", "locked", "lockdown")


class Spring:
    """Follows a goal without overshooting, however long a frame takes."""

    def __init__(self, value: float) -> None:
        self.value = value
        self.speed = 0.0

    def to(self, goal: float, seconds: float, stiffness: float) -> float:
        """Returns how far it still is from rest."""
        w = stiffness * stiffness
        f, h = 1 + 2 * seconds * stiffness, seconds * w
        value = (f * self.value + seconds * self.speed + seconds * h * goal) / (f + seconds * h)
        self.speed = (self.speed + h * (goal - value)) / (f + seconds * h)
        self.value = value
        return abs(goal - value) + abs(self.speed) * 0.15


def _smooth(a: float, b: float, x: float) -> float:
    x = min(1.0, max(0.0, (x - a) / (b - a)))
    return x * x * (3 - 2 * x)


def _lerp(a: float, b: float, k: float) -> float:
    return a + (b - a) * k


def _settle(angle: float, step: float, k: float) -> float:
    """Ease an angle towards its nearest stop."""
    return angle + (round(angle / step) * step - angle) * k


def linear(colour: str, scale: float = 1.0) -> QVector3D:
    c = QColor(colour)
    return QVector3D(*(v**2.2 * scale for v in (c.redF(), c.greenF(), c.blueF())))


def _mix(a: QVector3D, b: QVector3D, k: float) -> QVector3D:
    return a * (1 - k) + b * k


WHITE, BLACK = QVector3D(1, 1, 1), QVector3D(0, 0, 0)


@dataclass
class _Shapes:
    """Every solid, made once for the renderer."""

    plates: list[tuple[float, Mesh, Mesh, float, float]]
    bezel: list[Mesh]
    hair: Mesh
    jaws: list[Mesh]
    jaw_lines: list[Mesh]
    cup: Mesh
    floor: Mesh
    coils: Mesh
    rings: list[tuple[float, Mesh, Mesh]]
    pin: Mesh
    gem: Mesh
    wick: Mesh
    emblem: Mesh
    wave: Mesh
    guards: list[Mesh]


def _shapes(r: Renderer) -> _Shapes:
    d = math.pi / 180
    widths, gap = (54, 28, 44, 28, 54, 28, 44, 28), 6.5
    plates, angle, before = [], 90.0, 0.0
    for width in widths:
        start, end = (angle - width) * d, angle * d
        face = r.solid(arc(0.795, 0.925, 0.034, 0.012, start, end))
        edge = r.solid(arc(0.846, 0.864, 0.006, 0.002, end, start, lit=[TOP], faces=[TOP]))
        plates.append(((angle - width / 2) * d, face, edge, before / 308, width / 308))
        angle -= width + gap
        before += width
    coils = arc(0.60, 0.61, 0.01, 0.002, 0, 0.1, faces=[])
    for i in range(36):  # windings on the floor of the channel, seen between the moving parts
        middle = i * 10 * d
        coils.extend(arc(0.625, 0.755, 0.022, 0.007, middle - 0.05, middle + 0.05, steps=2))
    rings = []
    for i, radius in enumerate((1.0, 0.835, 0.675)):
        half = 0.056 - i * 0.004
        front = arc(radius - 0.031, radius - 0.021, half + 0.0015, 0.001, lit=[0, 4], faces=[0, 4])
        band = r.solid(arc(radius - 0.052, radius, half, 0.013))
        rings.append((radius, band, r.solid(front)))
    scaled = [[((x - 32) / 32, (32 - y) / 32) for x, y in piece] for piece in MARK_PIECES]
    return _Shapes(
        plates=plates,
        bezel=[
            r.solid(arc(1.02, 1.05, 0.022, 0.006, a * d, b * d, lit=[TOP]))
            for a, b in ((8, 118), (128, 238), (248, 358))
        ],
        hair=r.solid(arc(1.115, 1.119, 0.002, 0.0008, lit=[TOP], faces=[TOP])),
        jaws=[
            r.solid(arc(0.46, 0.575, 0.062, 0.020, a * d, b * d))
            for a, b in ((-72, 72), (108, 252))
        ],
        jaw_lines=[
            r.solid(arc(0.512, 0.522, 0.004, 0.0015, a * d, b * d, lit=[TOP], faces=[TOP]))
            for a, b in ((-60, 60), (120, 240))
        ],
        cup=r.solid(arc(0.375, 0.43, 0.05, 0.014)),
        floor=r.solid(arc(0.44, 0.80, 0.02, 0.006, faces=[3, 4, 5])),
        coils=r.solid(coils),
        rings=rings,
        pin=r.solid(arc(0.0005, 0.026, 0.062, 0.008, steps=16)),
        gem=r.solid(crystal(0.20, 0.30, 0.18)),
        wick=r.solid(crystal(0.085, 0.15, 0.2)),
        emblem=r.solid(plate(scaled, 0.11, 0.040)),
        wave=r.solid(arc(0.992, 1.0, 0.002, 0.0005, lit=[TOP], faces=[TOP])),
        guards=[r.solid(arc(1.12, 1.17, 0.02, 0.006)), r.solid(arc(1.21, 1.225, 0.01, 0.003))],
    )


class CoreModel:
    _made: tuple[Renderer, _Shapes] | None = None  # shared by every view

    def __init__(self) -> None:
        self.name = "ready"
        self.sound: Sequence[float] = ()  # the voice now: one level, or BANDS of them
        self._springs = {n: Spring(float(getattr(POSES["ready"], n))) for n in _NAMES}
        self._pose = {n: s.value for n, s in self._springs.items()}
        self._since = 0.0
        self._time = 3.0
        self._start = 1.0  # how far the activation is, 0 to 1
        self._start_seconds = 1.0
        self._pulse = 0.0
        self._level = 0.0
        self._bands = [0.0] * BANDS
        self._a: QVector3D | None = None
        self._b = BLACK
        self._spin = [0.0, 0.0, 0.0]
        self._rings = [0.7, 0.9, 0.5]
        self._still = False

    def set(self, name: str) -> None:
        if name != self.name:
            self.name = name
            self._since = 0.0
            if name == "success":
                self._pulse = 1.0

    def wake(self, seconds: float) -> None:
        """Assemble the core: the gyroscope turns, lines up, and becomes the reactor."""
        self._start, self._start_seconds = 0.0, seconds
        self._since = 0.0

    @property
    def waking(self) -> bool:
        return self._start < 1.0

    @property
    def lively(self) -> bool:
        """A short change that deserves the full frame rate."""
        return self.waking or self._pulse > 0 or self._since < 0.8

    def skip(self) -> None:
        self._start = 1.0

    def _colours(self, c: CoreColours) -> tuple[QVector3D, QVector3D]:
        rest = linear(c.rest, 0.7)
        return {
            "thinking": (linear(c.think), linear(c.think2)),
            "success": (linear(c.success), linear(c.a)),
            "error": (linear(c.error), linear(c.error, 0.55)),
            "approval": (linear(c.warning), linear(c.warning, 0.6)),
            "paused": (rest, rest),
            "locked": (rest, linear(c.a)),
            "lockdown": (linear(c.error), rest),
        }.get(self.name, (linear(c.a), linear(c.b)))

    def step(self, seconds: float, colours: CoreColours, *, still: bool = False) -> bool:
        """Move on. True while there is still something to draw. ``still``: go straight to the
        final picture, for reduced motion."""
        pose = POSES[self.name]
        self._still = still
        self._since += seconds
        if still:
            self._start, self._pulse = 1.0, 0.0
        elif self._start < 1:
            self._start = min(1.0, self._start + seconds / self._start_seconds)
        calm = 1 - _smooth(pose.rest * 0.5, pose.rest, self._since) if pose.rest else 1.0
        moment = 0.0 if still else seconds
        self._time += moment * (calm if pose.drive or pose.voice else 0)
        far = 0.0
        for name, spring in self._springs.items():
            goal = float(getattr(pose, name)) * (calm if name == "drive" else 1)
            if still:
                spring.value, spring.speed = goal, 0.0
            else:
                far = max(far, spring.to(goal, seconds, 7 if name == "shut" else 4.2))
            self._pose[name] = spring.value
        a, b = self._colours(colours)
        k = 1.0 if still or self._a is None else 1 - math.exp(-seconds * 5)
        self._a = a if self._a is None else _mix(self._a, a, k)
        self._b = _mix(self._b, b, k)
        far = max(far, (self._a - a).length())
        self._hear(pose, seconds, still)
        self._turn(moment * calm)
        self._pulse = max(0.0, self._pulse - seconds * 1.1)
        if still:
            return False
        going = calm > 0.002 if pose.rest else True
        return far > 0.004 or self._start < 1 or self._pulse > 0 or going

    def _hear(self, pose: Pose, seconds: float, still: bool) -> None:
        heard = list(self.sound) if pose.voice and not still else []
        level = sum(heard) / len(heard) if heard else 0.0
        k = 1.0 if still else 1 - math.exp(-seconds * 16)
        self._level += (level - self._level) * k
        for i in range(BANDS):
            if len(heard) == BANDS:
                goal = heard[i]
            else:  # only a level: a shape that breathes with it, highest at the low notes
                wave = 0.62 + 0.38 * math.sin(self._time * (3.1 + i * 0.37) + i * 1.9)
                goal = level * wave * (1 - 0.5 * i / BANDS)
            self._bands[i] += (goal - self._bands[i]) * k

    def _turn(self, seconds: float) -> None:
        p = self._pose
        quick = min(1.0, p["align"] ** 2 * seconds * 2.2)
        for i, (rate, stop) in enumerate(((0.22, TAU / 3), (-0.55, math.pi), (0.9, math.pi))):
            angle = self._spin[i] + seconds * p["drive"] * rate
            self._spin[i] = _settle(angle, stop, quick)

    # -- drawing --------------------------------------------------------------------------------

    @staticmethod
    def let_go() -> None:
        """Give the graphics driver back: see ``Renderer.let_go``. The next picture asks anew."""
        if CoreModel._made is not None:
            with CoreModel._made[0]:  # its shapes need their context while they are deleted
                CoreModel._made = None
        Renderer.let_go()

    def draw(self, r: Renderer, side: int, quality: Quality, c: CoreColours, glow: float) -> QImage:
        made = CoreModel._made
        if made is None or made[0] is not r:
            with r:
                made = CoreModel._made = (r, _shapes(r))
        a = self._a or linear(c.a)
        picture = _Picture(self, r, made[1], c, a, self._b)
        r.begin(
            side,
            quality,
            {
                "uTime": self._time,
                "uLevel": self._level,
                "uBands": self._bands,
                "uA": a,
                "uB": self._b,
                "uKey": linear(c.key, 1.5 if c.light else 1.0),
                "uLight": float(c.light),
                "uCore": 0.0,
                "uGroup": QMatrix4x4(),
            },
        )
        picture.draw()
        return r.end(glow * c.glow, c.light, a)


class _Picture:
    """One frame."""

    def __init__(
        self, m: CoreModel, r: Renderer, s: _Shapes, c: CoreColours, a: QVector3D, b: QVector3D
    ) -> None:
        self.m, self.r, self.s, self.c, self.a, self.b = m, r, s, c, a, b
        self.metal = linear(c.metal, 1.1 if c.light else 0.92)
        self.p = dict(m._pose)
        self.t = m._start
        boost = 1.0
        if self.t < 1:
            boost += 1.2 * math.exp(-(((self.t - 0.74) * 11) ** 2))
        if m._pulse > 0:
            boost *= 1 + 0.5 * math.sin(math.pi * m._pulse)
        self.p["energy"] *= boost

    def lit(
        self,
        where: QMatrix4x4,
        mesh: Mesh,
        tint: QVector3D,
        glow: QVector3D = BLACK,
        *,
        rough: float = 0.3,
        alpha: float = 1.0,
        brush: float = 0.0,
        glass: float = 0.0,
        deep: float = 0.0,
        upto: float = 9.0,
    ) -> None:
        values: dict[str, Value] = {
            "uM": where, "uTint": tint, "uEmit": glow, "uRough": rough, "uAlpha": alpha,
            "uClip": 9.0, "uTo": upto, "uBrush": brush, "uGlass": glass, "uDeep": deep,
        }  # fmt: skip
        self.r.put("lit", mesh, values)

    def disc(
        self, where: QMatrix4x4, kind: float, radius: float, glow: QVector3D, **more: float
    ) -> None:
        values: dict[str, Value] = {
            "uM": where, "uKind": kind, "uR": radius, "uEmit": glow, "uAlpha": 1.0, "uPower": 0.0,
            **more,
        }  # fmt: skip
        self.r.put("disc", self.r.quad, values)

    def draw(self) -> None:
        gyro = 1 - _smooth(0.62, 0.80, self.t)
        if self.t < 0.45:  # a line of light in the dark
            self.r.frame("uGroup", QMatrix4x4())
            self.r.light(True)
            width = 1.45 * _smooth(0, 0.14, self.t)
            line = _mix(self.a, WHITE, 0.5) * 2.6
            alpha = 1 - _smooth(0.18, 0.42, self.t)
            self.disc(size(width, 0.5, 1), 2, 1.0, line, uAlpha=alpha)
            self.r.light(False)
        if gyro > 0.01:
            self._gyroscope(gyro)
        if self.t > 0.42:
            self._reactor()
        self._wave()
        if self.p["bars"] > 0.01:
            self.r.frame("uGroup", QMatrix4x4())
            for guard in self.s.guards:
                grow = size(_lerp(1.12, 0.84, self.p["bars"]))
                self.lit(grow, guard, self.metal * 0.5, rough=0.4, alpha=self.p["bars"])

    def _wave(self) -> None:
        m = self.m
        far = _smooth(0.70, 0.99, self.t) if self.t < 1 else 1 - m._pulse
        strength = 1 - _smooth(0.74, 1, self.t) if self.t < 1 else m._pulse**2
        if far <= 0 or strength <= 0.002:
            return
        self.r.frame("uGroup", QMatrix4x4())
        self.r.light(True)
        place = of(move(0, 0, 0.2), size(0.35 + far))
        self.lit(place, self.s.wave, BLACK, self.a * 2.2 * strength, rough=1, alpha=0)
        self.r.light(False)

    # The rings hang inside one another. While Eva wakes they swing round, line up flat, and sink
    # under the parts of the reactor that take their places.
    def _gyroscope(self, left: float) -> None:
        t, s, a, b = self.t, self.s, self.a, self.b
        flat = _smooth(0.30, 0.62, t)
        grown = _smooth(0.05, 0.30, t)
        energy = _smooth(0.10, 0.40, t) * left
        tilt = 1 - flat
        self.r.frame("uGroup", of(rx(0.16 * tilt), ry(0.30 * tilt)))
        self.r.frame("uCore", 0.4 * energy)
        place = QMatrix4x4()
        homes = (0.93, 0.98, 0.65)  # each ring ends hidden: under the plates and round the cup
        for i, (radius, band, front) in enumerate(s.rings):
            swing = (2.6 - 0.5 * i) * tilt * (1 if i != 1 else -1)
            place = place * (ry(swing) if i % 2 else rx(swing))
            wide = _lerp(0.3, 1, grown) * _lerp(1, homes[i], flat)
            here = of(place, move(0, 0, -0.10 * flat), size(wide, wide, _lerp(1, 0.4, flat)))
            colour = _mix(self.metal, b, 0.3) if i == 1 else self.metal
            self.lit(here, band, colour * 0.85, rough=0.16 + i * 0.05)
            self.lit(here, front, BLACK, _mix(a, b, i * 0.3) * (1.4 * energy))
            if i < 2 and tilt > 0.02:
                far = radius * wide - 0.105 * wide
                for side in (-1, 1):
                    spot = move(side * far, 0, 0) if i % 2 else move(0, side * far, 0)
                    turn = ry(math.pi / 2) if i % 2 else rx(math.pi / 2)
                    self.lit(of(place, spot, turn, size(wide * tilt)), s.pin, self.metal * 0.8)
        heart = of(ry(t * 5), size(_smooth(0.12, 0.34, t) * left))
        self.lit(heart, s.wick, QVector3D(0.1, 0.1, 0.1), _mix(a, WHITE, 0.55) * (1.9 * energy))
        self.r.light(True)
        values: dict[str, Value] = {
            "uM": ry(t * 1.2), "uN": 22.0, "uR": 0.52 * grown * _lerp(1, 0.7, flat),
            "uWide": 0.010, "uAmp": 0.0, "uEmit": _mix(a, b, 0.25), "uAlpha": 0.42 * energy,
        }  # fmt: skip
        self.r.put("field", self.r.line, values, 22)
        self.disc(size(0.62, 0.62, 1), 1, 1.0, a * (0.8 * energy))
        self.lit(heart, s.gem, _mix(self.metal, a, 0.3), glass=1, alpha=0.4, rough=0.05)
        self.r.light(False)

    def _reactor(self) -> None:
        p, s, a, b, t = self.p, self.s, self.a, self.b, self.t
        metal, shut, slip, m = self.metal, p["shut"], p["slip"], self.m
        flat = 0.45 + 0.55 * (1 - p["align"])
        z = p["depth"] * 0.34
        energy = p["energy"] * _smooth(0.60, 0.78, t)
        tilted = _smooth(0.70, 1.0, t)  # it assembles face on, then leans back
        group = of(rx(-0.34 * (1 - shut) * flat * tilted), ry(0.42 * (1 - shut) * flat * tilted))
        self.r.frame("uGroup", group)
        self.r.frame("uCore", energy * 0.55 * (1 - shut * 0.6))
        close = _lerp(1, 0.70, shut)

        # The outer ring: how well protected Eva is.
        on = _smooth(0.46, 0.66, t)
        outer = of(move(0, 0, -z * 0.5), rz(m._spin[0] + (1 - on) * 1.6), size(close * on))
        safe = a if m.name in ("error", "approval", *SHUT) else linear(self.c.safe)
        if on > 0.01:
            for piece in s.bezel:
                self.lit(outer, piece, metal * 0.55, safe * (0.75 * (energy + 0.15)), rough=0.42)

        # The channel under the moving parts, with its windings.
        floor = of(move(0, 0, -0.15), size(close * _smooth(0.50, 0.66, t)))
        self.lit(floor, s.floor, metal * 0.16, rough=0.55, deep=0.75)
        warm = _mix(b, a, 0.4) * (0.10 * energy)
        self.lit(of(floor, move(0, 0, 0.02)), s.coils, metal * 0.34, warm, rough=0.36, deep=0.8)

        # The plates.
        on = _smooth(0.48, 0.70, t)
        for i, (middle, face, edge, _before, _width) in enumerate(s.plates):
            out = (p["open"] * 0.055 + (1 - on) * 0.25) * (1 - shut)
            out += slip * (0.10 if i % 3 == 1 else -0.05 if i % 4 == 2 else 0)
            turn = m._spin[1] + slip * (0.06 if i % 2 else -0.03)
            lift = z * 0.15 + (z * 0.10 if i % 2 else -z * 0.10)
            where = of(
                rz(turn),
                move(math.cos(middle) * out, math.sin(middle) * out, lift),
                size(close * _lerp(0.86, 1, on), None, max(0.02, on) * close),
            )
            self.lit(where, face, metal * 0.85, rough=0.26, brush=0.7)
            colour = _mix(a, b, 0.6 if i % 2 else 0.1)
            strength = (0.55 + energy * 0.7) * on * (1 - shut * 0.8)
            self.lit(of(where, move(0, 0, 0.036)), edge, BLACK, colour * strength)

        # The jaws.
        on = _smooth(0.52, 0.74, t)
        for i, (jaw, line) in enumerate(zip(s.jaws, s.jaw_lines, strict=True)):
            apart = (-1 if i else 1) * (0.03 + p["open"] * 0.05) * (1 - shut)
            apart += slip * (-0.05 if i else 0.02)
            where = of(
                move(0, 0, z * 0.55),
                rz(m._spin[2] + (1 - on) * -1.2),
                move(apart, slip * (0.03 if i else 0), 0),
                size(_lerp(1, 0.98, shut) * max(0.01, on)),
            )
            self.lit(where, jaw, metal, rough=0.2)
            self.lit(of(where, move(0, 0, 0.063)), line, BLACK, a * (0.9 * energy + 0.1))
        self.lit(of(move(0, 0, -0.02), size(max(0.01, on))), s.cup, metal * 0.45, rough=0.35)
        self._lights(outer, energy, on, z)

        shown = _smooth(0.70, 0.86, t)
        if shown > 0.01:
            where = of(move(0, 0, 0.07 + z * 0.30), size(_lerp(0.225, 0.34, shut) * shown))
            tint = _mix(metal, WHITE, 0.5) * 1.75
            self.lit(where, s.emblem, tint, a * (0.5 + energy * 0.8), rough=0.22)

    def _lights(self, outer: QMatrix4x4, energy: float, on: float, z: float) -> None:
        p, a, r = self.p, self.a, self.r
        shut = p["shut"]
        r.light(True)
        power = energy * 1.15 * (1 - shut * 0.75) + 0.02
        self.disc(move(0, 0, -0.05), 0, 0.385 * on, a, uPower=power)
        marks: dict[str, Value] = {
            "uM": outer, "uN": 180.0, "uFrom": 0.0, "uSpan": TAU, "uR": 1.066, "uLen": 0.042,
            "uWide": 0.0042, "uZ": 0.0, "uMode": 0.0, "uPhase": 0.0,
            "uEmit": _mix(self.metal, a, 0.5), "uAlpha": 0.55 * on,
        }  # fmt: skip
        r.put("bars", r.bar, marks, 180)
        self.lit(outer, self.s.hair, BLACK, a * (0.22 * on), alpha=0)
        voice = p["voice"] * (1 - shut)
        light = self.c.light
        colour = a * 0.8 if light else _mix(a, WHITE, 0.12) * (0.4 + 1.3 * voice)
        spectrum: dict[str, Value] = {
            **marks, "uM": move(0, 0, z * 0.3), "uN": 120.0, "uFrom": math.pi / 2, "uR": 0.615,
            "uLen": (0.045 + 0.19 * voice) * on * (1 - shut), "uWide": 0.0105, "uMode": 1.0,
            "uEmit": colour, "uAlpha": 0.95 if light else 0.35 + 0.6 * min(1.0, voice),
        }  # fmt: skip
        r.put("bars", r.bar, spectrum, 120)
        r.light(False)
