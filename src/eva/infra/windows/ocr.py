"""Reading text in a picture with the reader that comes with Windows. On this PC, in memory only.

It knows the languages Windows has installed; on most PCs that is English and never Tamil.
"""

from __future__ import annotations

import ctypes
import time
from collections.abc import Callable
from ctypes import byref, c_int, c_long, c_uint, c_void_p, c_wchar_p
from dataclasses import dataclass

from eva.infra.audio.com import ComError, Guid, Scope, Unknown, com

LARGEST = 8000  # pixels a side; Windows takes up to 10,000
_WAIT = 20.0
_GRAY8 = 62
_ENGINE = ("Windows.Media.Ocr.OcrEngine", "5bffa85a-3384-3540-9940-699120d428a8")
_BITMAP = ("Windows.Graphics.Imaging.SoftwareBitmap", "df0385db-672f-4a9d-806e-c2442f343e86")
_BUFFER = (
    "Windows.Security.Cryptography.CryptographicBuffer", "320b7e22-3cb0-4cdf-8663-1d28910065eb",
)  # fmt: skip
_ASYNC = "00000036-0000-0000-c000-000000000046"


@dataclass(frozen=True)
class Placed:
    """A word and where it stands."""

    text: str
    left: float
    top: float
    width: float
    height: float


class _Rect(ctypes.Structure):
    _fields_ = tuple((name, ctypes.c_float) for name in ("x", "y", "w", "h"))


def _strings() -> ctypes.WinDLL:
    base = ctypes.WinDLL("combase")
    base.WindowsCreateString.argtypes = [c_wchar_p, c_uint, c_void_p]
    base.WindowsDeleteString.argtypes = [c_void_p]
    base.WindowsGetStringRawBuffer.argtypes = [c_void_p, c_void_p]
    base.WindowsGetStringRawBuffer.restype = c_wchar_p
    base.RoGetActivationFactory.argtypes = [c_void_p, c_void_p, c_void_p]
    base.RoGetActivationFactory.restype = c_long
    return base


def _factory(scope: Scope, names: tuple[str, str]) -> Unknown:
    base, name, found = _strings(), c_void_p(), c_void_p()
    base.WindowsCreateString(names[0], len(names[0]), byref(name))
    try:
        if base.RoGetActivationFactory(name, byref(Guid.of(names[1])), byref(found)) != 0:
            raise ComError(0, names[0])
    finally:
        base.WindowsDeleteString(name)
    return scope.keep(found)


def _text(source: Unknown, index: int) -> str:
    base, found = _strings(), c_void_p()
    source.call(index, [c_void_p], byref(found))
    try:
        return str(base.WindowsGetStringRawBuffer(found, None) or "")
    finally:
        base.WindowsDeleteString(found)


def _each(scope: Scope, listed: Unknown) -> list[Unknown]:
    count = c_uint()
    listed.call(7, [c_void_p], byref(count))
    return [scope.got(listed, 6, [c_uint], i) for i in range(count.value)]


class WindowsReader:
    """Implements TextReader."""

    @property
    def available(self) -> bool:
        try:
            with com() as scope:
                return bool(self._engine(scope).pointer)
        except ComError, OSError:
            return False

    @staticmethod
    def _engine(scope: Scope) -> Unknown:
        engine = scope.got(_factory(scope, _ENGINE), 10, [])
        if not engine.pointer:
            raise ComError(0, "no language")
        return engine

    def read(self, gray: bytes, width: int, height: int, canceled: Callable[[], bool]) -> str:
        """``gray``: one byte for each pixel, row by row. Raises OSError when it can't be read."""
        if not (0 < width <= LARGEST and 0 < height <= LARGEST and len(gray) == width * height):
            raise ValueError("size")
        with com() as scope:
            engine = self._engine(scope)
            pixels = (ctypes.c_ubyte * len(gray)).from_buffer_copy(gray)
            try:
                buffer = scope.got(
                    _factory(scope, _BUFFER), 9, [c_uint, c_void_p], len(gray), pixels
                )
            finally:
                ctypes.memset(pixels, 0, len(gray))
            bitmap = scope.got(
                _factory(scope, _BITMAP), 9, [c_void_p, c_int, c_int, c_int],
                buffer.pointer, _GRAY8, width, height,
            )  # fmt: skip
            work = scope.got(engine, 6, [c_void_p], bitmap.pointer)
            info = scope.got(work, 0, [c_void_p], byref(Guid.of(_ASYNC)))
            status, end = c_int(), time.monotonic() + _WAIT
            while info.call(7, [c_void_p], byref(status)) == 0 and status.value == 0:
                if canceled() or time.monotonic() > end:
                    info.call(9, [])
                    raise ComError(0, "canceled")
                time.sleep(0.01)
            if status.value != 1:
                raise ComError(0, "failed")
            result = scope.got(work, 8, [])
            lines: list[list[Placed]] = []
            for line in _each(scope, scope.got(result, 6, [])):
                words: list[Placed] = []
                for word in _each(scope, scope.got(line, 6, [])):
                    at = _Rect()
                    word.call(6, [c_void_p], byref(at))
                    words.append(Placed(_text(word, 7), at.x, at.y, at.w, at.h))
                lines.append(words)
            return laid_out(lines)


def laid_out(lines: list[list[Placed]]) -> str:
    """The lines from top to bottom, with the space before each as it was: in code it counts."""
    lines = [line for line in lines if line]
    if not lines:
        return ""
    letters = sum(len(w.text) for line in lines for w in line)
    letter = sum(w.width for line in lines for w in line) / max(1, letters)
    left = min(line[0].left for line in lines)
    rows: list[list[Placed]] = []
    for line in sorted(lines, key=lambda one: one[0].top):
        middle = line[0].top + line[0].height / 2
        last = rows[-1] if rows else None
        if last and last[0].top <= middle <= last[0].top + last[0].height:
            last.extend(line)  # the same line of the picture, read in two parts
        else:
            rows.append(list(line))
    out: list[str] = []
    before: Placed | None = None
    for row in rows:
        row.sort(key=lambda w: w.left)
        if before is not None and row[0].top - before.top > 2.6 * before.height:
            out.append("")
        text = " " * min(40, round((row[0].left - left) / max(letter, 1)))
        end = row[0].left
        for word in row:
            gap = round((word.left - end) / max(letter, 1))
            text += (" " * max(1, min(gap, 12)) if word is not row[0] else "") + word.text
            end = word.left + word.width
        out.append(text)
        before = row[0]
    return "\n".join(out)
