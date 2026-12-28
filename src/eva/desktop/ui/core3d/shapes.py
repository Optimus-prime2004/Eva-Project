"""Matrices, and the solids that the core is built of: bands, plates and a crystal."""

from __future__ import annotations

import math
from array import array
from collections.abc import Sequence
from itertools import pairwise

from PySide6.QtGui import QMatrix4x4

TAU = math.tau
type Point = tuple[float, float]
type Point3 = tuple[float, float, float]


def move(x: float, y: float, z: float) -> QMatrix4x4:
    m = QMatrix4x4()
    m.translate(x, y, z)
    return m


def size(x: float, y: float | None = None, z: float | None = None) -> QMatrix4x4:
    m = QMatrix4x4()
    m.scale(x, x if y is None else y, x if z is None else z)
    return m


def _turn(angle: float, x: float, y: float, z: float) -> QMatrix4x4:
    m = QMatrix4x4()
    m.rotate(math.degrees(angle), x, y, z)
    return m


def rx(angle: float) -> QMatrix4x4:
    return _turn(angle, 1, 0, 0)


def ry(angle: float) -> QMatrix4x4:
    return _turn(angle, 0, 1, 0)


def rz(angle: float) -> QMatrix4x4:
    return _turn(angle, 0, 0, 1)


def of(*steps: QMatrix4x4) -> QMatrix4x4:
    m = QMatrix4x4()
    for step in steps:
        m *= step
    return m


TOP = 4  # the face of a band that looks at the camera
ALL = tuple(range(8))


def arc(
    inner: float,
    outer: float,
    half: float,
    chamfer: float,
    start: float = 0.0,
    end: float = TAU,
    *,
    lit: Sequence[int] = (),
    faces: Sequence[int] = ALL,
    steps: int = 0,
) -> array[float]:
    """A machined band. Each corner holds a position, a direction and (how far along, may glow).
    ``lit`` names the faces that can glow; ``faces`` leaves out those nobody sees."""
    count = steps or max(6, math.ceil(abs(end - start) / TAU * 96))
    corners = (
        (inner + chamfer, -half), (outer - chamfer, -half), (outer, -half + chamfer),
        (outer, half - chamfer), (outer - chamfer, half), (inner + chamfer, half),
        (inner, half - chamfer), (inner, -half + chamfer),
    )  # fmt: skip
    turns = [
        (i / count, math.cos(a), math.sin(a))
        for i in range(count + 1)
        for a in (start + (end - start) * i / count,)
    ]
    out = array("f")
    for face in faces:
        (r0, z0), (r1, z1) = corners[face], corners[(face + 1) % 8]
        length = math.hypot(r1 - r0, z1 - z0) or 1.0
        nr, nz = (z1 - z0) / length, -(r1 - r0) / length
        glow = 1.0 if face in lit else 0.0
        for (u, c, s), (w, d, t) in pairwise(turns):
            a = (r0 * c, r0 * s, z0, nr * c, nr * s, nz, u, glow)
            b = (r1 * c, r1 * s, z1, nr * c, nr * s, nz, u, glow)
            e = (r1 * d, r1 * t, z1, nr * d, nr * t, nz, w, glow)
            f = (r0 * d, r0 * t, z0, nr * d, nr * t, nz, w, glow)
            out.extend((*a, *b, *e, *a, *e, *f))
    if abs(end - start) < TAU - 0.001 and len(faces) == 8:
        for angle, side in ((start, -1), (end, 1)):
            c, s = math.cos(angle), math.sin(angle)
            normal = (-s * side, c * side, 0.0, 0.0, 0.0)
            for k in range(1, 7):
                for i in (0, k, k + 1):
                    r, z = corners[i]
                    out.extend((r * c, r * s, z, *normal))
    return out


def plate(pieces: Sequence[Sequence[Point]], half: float, chamfer: float) -> array[float]:
    """A plate cut from convex pieces, with a glowing chamfer round its outline: the emblem."""

    def area(piece: Sequence[Point]) -> float:
        ring = zip(piece, [*piece[1:], piece[0]], strict=True)
        return sum(a[0] * b[1] - b[0] * a[1] for a, b in ring)

    def key(p: Point) -> Point:
        return round(p[0], 3), round(p[1], 3)

    turned = [list(p) if area(p) > 0 else list(reversed(p)) for p in pieces]
    edges: dict[tuple[Point, Point], tuple[Point, Point]] = {}
    for piece in turned:
        for a, b in zip(piece, [*piece[1:], piece[0]], strict=True):
            if edges.pop((key(b), key(a)), None) is None:
                edges[key(a), key(b)] = (a, b)

    def normal(a: Point, b: Point) -> Point:
        length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        return (b[1] - a[1]) / length, -(b[0] - a[0]) / length

    at: dict[Point, list[Point]] = {}
    for a, b in edges.values():
        for p in (a, b):
            at.setdefault(key(p), []).append(normal(a, b))

    def pushed(p: Point) -> Point:
        near = at[key(p)]
        one, two = near[0], near[-1]
        x, y = one[0] + two[0], one[1] + two[1]
        length = math.hypot(x, y) or 1.0
        x, y = x / length, y / length
        far = chamfer / max(0.45, x * one[0] + y * one[1])
        return p[0] + x * far, p[1] + y * far

    out = array("f")

    def tri(n: Point3, glow: float, *points: Point3) -> None:
        for p in points:
            out.extend((*p, *n, 0.0, glow))

    for piece in turned:
        for b, c in pairwise(piece[1:]):
            a = piece[0]
            tri((0, 0, 1), 0, (*a, half), (*b, half), (*c, half))
            tri((0, 0, -1), 0, (*a, -half), (*c, -half), (*b, -half))
    k, z = math.sqrt(0.5), half - chamfer * 0.8
    for a, b in edges.values():
        n = normal(a, b)
        A, B = pushed(a), pushed(b)  # noqa: N806 - the outer partners of a and b
        up, out_ = (n[0] * k, n[1] * k, k), (n[0], n[1], 0.0)
        tri(up, 1, (*a, half), (*A, z), (*B, z))
        tri(up, 1, (*a, half), (*B, z), (*b, half))
        tri(out_, 0, (*A, z), (*A, -half), (*B, -half))
        tri(out_, 0, (*A, z), (*B, -half), (*B, z))
    return out


def crystal(radius: float, height: float, waist: float, sides: int = 6) -> array[float]:
    """Two pointed ends joined at the waist, with flat faces that catch the light."""
    out = array("f")

    def ring(y: float) -> list[Point3]:
        return [
            (radius * math.cos(TAU * i / sides), y, radius * math.sin(TAU * i / sides))
            for i in range(sides)
        ]

    def tri(a: Point3, b: Point3, c: Point3) -> None:
        u = [q - p for p, q in zip(a, b, strict=True)]
        v = [q - p for p, q in zip(a, c, strict=True)]
        n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        length = math.hypot(*n) or 1.0
        away = 1 if sum(x * y for x, y in zip(n, a, strict=True)) >= 0 else -1
        for p in (a, b, c):
            out.extend((*p, *(x / length * away for x in n), 0.0, 1.0))

    top, low = ring(height * waist), ring(-height * waist)
    for i in range(sides):
        j = (i + 1) % sides
        tri((0, height, 0), top[i], top[j])
        tri((0, -height, 0), low[i], low[j])
        tri(top[i], low[i], low[j])
        tri(top[i], low[j], top[j])
    return out
