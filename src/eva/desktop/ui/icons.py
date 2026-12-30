"""Eva's icon set, drawn with QPainter paths on a 24-unit grid.

Every icon is vector, so it stays sharp at 100-200 % display scaling, and takes its colour
from the caller (normally a theme token). There are no icons for features Eva does not have:
no microphone, camera or cloud.
"""

from __future__ import annotations

import math
from collections.abc import Callable

from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QIconEngine,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)

GRID = 24.0
STROKE = 1.75


class _Shape:
    """A stroked outline plus an optional filled part, in grid units."""

    def __init__(self) -> None:
        self.stroke = QPainterPath()
        self.fill = QPainterPath()

    def line(self, *points: float) -> _Shape:
        pts = [QPointF(points[i], points[i + 1]) for i in range(0, len(points), 2)]
        self.stroke.moveTo(pts[0])
        for point in pts[1:]:
            self.stroke.lineTo(point)
        return self

    def closed(self, *points: float) -> _Shape:
        self.line(*points)
        self.stroke.closeSubpath()
        return self

    def circle(self, cx: float, cy: float, r: float) -> _Shape:
        self.stroke.addEllipse(QPointF(cx, cy), r, r)
        return self

    def dot(self, cx: float, cy: float, r: float = 1.1) -> _Shape:
        self.fill.addEllipse(QPointF(cx, cy), r, r)
        return self

    def rect(self, x: float, y: float, w: float, h: float, r: float) -> _Shape:
        self.stroke.addRoundedRect(QRectF(x, y, w, h), r, r)
        return self

    def filled_rect(self, x: float, y: float, w: float, h: float, r: float) -> _Shape:
        self.fill.addRoundedRect(QRectF(x, y, w, h), r, r)
        return self

    def arc(self, cx: float, cy: float, r: float, start: float, span: float) -> _Shape:
        """Counter-clockwise from ``start`` degrees (0 = 3 o'clock), as Qt measures."""
        box = QRectF(cx - r, cy - r, 2 * r, 2 * r)
        rad = math.radians(start)
        self.stroke.moveTo(cx + r * math.cos(rad), cy - r * math.sin(rad))
        self.stroke.arcTo(box, start, span)
        return self


def _home() -> _Shape:
    return (
        _Shape()
        .line(3.5, 11, 12, 4, 20.5, 11)
        .line(6, 9.5, 6, 20, 18, 20, 18, 9.5)
        .line(10, 20, 10, 14.5, 14, 14.5, 14, 20)
    )


def _compose() -> _Shape:
    shape = _Shape().rect(3.5, 4, 17, 12.5, 4).line(8, 16.5, 8, 20.5, 12.5, 16.5)
    return shape.line(12, 7.25, 12, 13.25).line(9, 10.25, 15, 10.25)


def _bell() -> _Shape:
    shape = _Shape().line(4.5, 17, 19.5, 17)
    shape.stroke.moveTo(6.5, 17)
    shape.stroke.lineTo(6.5, 11)
    shape.stroke.arcTo(QRectF(6.5, 5.5, 11, 11), 180, -180)
    shape.stroke.lineTo(17.5, 17)
    return shape.line(12, 3.5, 12, 5.5).line(10, 20, 14, 20)


def _activity() -> _Shape:
    return _Shape().line(3, 12, 7, 12, 9.5, 6, 14, 18, 16.5, 12, 21, 12)


def _shield_path(shape: _Shape) -> _Shape:
    path = shape.stroke
    path.moveTo(12, 3)
    path.lineTo(19.5, 6)
    path.lineTo(19.5, 11.5)
    path.cubicTo(19.5, 16.3, 16.2, 19.6, 12, 21)
    path.cubicTo(7.8, 19.6, 4.5, 16.3, 4.5, 11.5)
    path.lineTo(4.5, 6)
    path.closeSubpath()
    return shape


def _shield() -> _Shape:
    return _shield_path(_Shape())


def _shield_check() -> _Shape:
    return _shield_path(_Shape()).line(8.75, 12, 11, 14.25, 15.5, 9.75)


def _sliders() -> _Shape:
    shape = _Shape()
    for y, knob in ((6.5, 9.0), (12, 15.0), (17.5, 8.0)):
        shape.line(3.5, y, knob - 2.4, y).line(knob + 2.4, y, 20.5, y).circle(knob, y, 2.2)
    return shape


def _pause() -> _Shape:
    return _Shape().filled_rect(6.5, 5, 4, 14, 1.3).filled_rect(13.5, 5, 4, 14, 1.3)


def _play() -> _Shape:
    shape = _Shape()
    path = shape.fill
    path.moveTo(8, 5.2)
    path.lineTo(19, 12)
    path.lineTo(8, 18.8)
    path.closeSubpath()
    return shape.closed(8, 5.2, 19, 12, 8, 18.8)


def _lock_body(shape: _Shape) -> _Shape:
    return shape.rect(5, 10.5, 14, 10, 2.5).line(12, 14.5, 12, 16.5)


def _lock() -> _Shape:
    shape = _lock_body(_Shape())
    shape.stroke.moveTo(8, 10.5)
    shape.stroke.lineTo(8, 7.5)
    shape.stroke.arcTo(QRectF(8, 3.5, 8, 8), 180, -180)
    shape.stroke.lineTo(16, 10.5)
    return shape


def _unlock() -> _Shape:
    shape = _lock_body(_Shape())
    shape.stroke.moveTo(8, 10.5)
    shape.stroke.lineTo(8, 7.5)
    shape.stroke.arcTo(QRectF(8, 3.5, 8, 8), 180, -150)
    return shape


def _sun() -> _Shape:
    shape = _Shape().circle(12, 12, 4)
    for i in range(8):
        a = math.radians(i * 45)
        shape.line(
            12 + 6.6 * math.cos(a), 12 + 6.6 * math.sin(a),
            12 + 8.9 * math.cos(a), 12 + 8.9 * math.sin(a),
        )  # fmt: skip
    return shape


def _moon() -> _Shape:
    shape = _Shape()
    disc = QPainterPath()
    disc.addEllipse(QPointF(12, 12), 8, 8)
    bite = QPainterPath()
    bite.addEllipse(QPointF(16.5, 8.5), 6.8, 6.8)
    shape.stroke.addPath(disc.subtracted(bite))
    return shape


def _monitor() -> _Shape:
    return _Shape().rect(3, 4.5, 18, 12, 2).line(12, 16.5, 12, 19.5).line(8, 19.5, 16, 19.5)


def _send() -> _Shape:
    return _Shape().line(12, 19, 12, 5.5).line(6.5, 11, 12, 5.5, 17.5, 11)


def _close() -> _Shape:
    return _Shape().line(6.5, 6.5, 17.5, 17.5).line(17.5, 6.5, 6.5, 17.5)


def _clear() -> _Shape:
    shape = _Shape().closed(9, 5.5, 20.5, 5.5, 20.5, 18.5, 9, 18.5, 3.5, 12)
    return shape.line(12.25, 9.25, 17.25, 14.75).line(17.25, 9.25, 12.25, 14.75)


def _check() -> _Shape:
    return _Shape().line(5, 12.5, 10, 17.5, 19, 7)


def _alert() -> _Shape:
    shape = _Shape().closed(12, 4, 21, 19.5, 3, 19.5).line(12, 9.75, 12, 14)
    return shape.dot(12, 16.75)


def _info() -> _Shape:
    return _Shape().circle(12, 12, 9).line(12, 11, 12, 16.5).dot(12, 7.75)


def _clock() -> _Shape:
    return _Shape().circle(12, 12, 9).line(12, 7, 12, 12, 15.5, 14)


def _calendar() -> _Shape:
    shape = _Shape().closed(4, 6, 20, 6, 20, 20, 4, 20)
    return shape.line(4, 10.5, 20, 10.5).line(8.5, 3.5, 8.5, 7.5).line(15.5, 3.5, 15.5, 7.5)


def _pick() -> _Shape:
    """The corners of a frame around a line of text."""
    shape = _Shape().line(4, 8.5, 4, 4, 8.5, 4).line(15.5, 4, 20, 4, 20, 8.5)
    shape.line(20, 15.5, 20, 20, 15.5, 20).line(8.5, 20, 4, 20, 4, 15.5)
    return shape.line(8, 10, 16, 10).line(8, 14, 13, 14)


def _chevron_left() -> _Shape:
    return _Shape().line(14.5, 6, 8.5, 12, 14.5, 18)


def _chevron_right() -> _Shape:
    return _Shape().line(9.5, 6, 15.5, 12, 9.5, 18)


def _chevron_down() -> _Shape:
    return _Shape().line(6, 9.5, 12, 15.5, 18, 9.5)


def _sidebar() -> _Shape:
    return _Shape().rect(3.5, 4.5, 17, 15, 2.5).line(9.5, 4.5, 9.5, 19.5)


def _trash() -> _Shape:
    shape = _Shape().line(4.5, 7, 19.5, 7).line(9, 7, 9, 4.5, 15, 4.5, 15, 7)
    shape.line(6.5, 7, 7.5, 20, 16.5, 20, 17.5, 7)
    return shape.line(10.25, 10.5, 10.25, 16.5).line(13.75, 10.5, 13.75, 16.5)


def _chip() -> _Shape:
    shape = _Shape().rect(6.5, 6.5, 11, 11, 2).rect(9.5, 9.5, 5, 5, 1)
    for p in (9.5, 14.5):
        shape.line(p, 3.5, p, 6.5).line(p, 17.5, p, 20.5)
        shape.line(3.5, p, 6.5, p).line(17.5, p, 20.5, p)
    return shape


def _no_network() -> _Shape:
    shape = _Shape().dot(12, 18.5, 1.3)
    shape.arc(12, 18.5, 5, 45, 90).arc(12, 18.5, 9.5, 40, 100)
    return shape.line(4, 4, 20, 20)


def _network() -> _Shape:
    shape = _Shape().dot(12, 18.5, 1.3)
    return shape.arc(12, 18.5, 5, 45, 90).arc(12, 18.5, 9.5, 40, 100)


def _key() -> _Shape:
    shape = _Shape().circle(8, 15.5, 4).line(10.9, 12.6, 19.5, 4)
    return shape.line(16.5, 7, 19, 9.5).line(14, 9.5, 15.8, 11.3)


def _user() -> _Shape:
    shape = _Shape().circle(12, 8, 4)
    shape.stroke.moveTo(4.5, 20)
    shape.stroke.cubicTo(4.5, 15.6, 8, 13.5, 12, 13.5)
    shape.stroke.cubicTo(16, 13.5, 19.5, 15.6, 19.5, 20)
    return shape


def _sparkle() -> _Shape:
    shape = _Shape()
    path = shape.stroke
    path.moveTo(11, 3.5)
    path.quadTo(11.7, 10.8, 18.5, 11.5)
    path.quadTo(11.7, 12.2, 11, 19.5)
    path.quadTo(10.3, 12.2, 3.5, 11.5)
    path.quadTo(10.3, 10.8, 11, 3.5)
    path.closeSubpath()
    return shape.line(18.5, 15.5, 18.5, 20.5).line(16, 18, 21, 18)


def _keyboard() -> _Shape:
    shape = _Shape().rect(2.5, 6, 19, 12, 2.5).line(8, 14.5, 16, 14.5)
    for x in (6.5, 9.5, 12.5, 15.5, 18):
        shape.dot(x, 10.25, 0.95)
    return shape


def _refresh() -> _Shape:
    shape = _Shape().arc(12, 12, 7.5, 60, 290)
    return shape.line(15.4, 3.4, 15.9, 6.8, 12.6, 7.6)


def _grip() -> _Shape:
    shape = _Shape()
    for x in (9.0, 15.0):
        for y in (7.0, 12.0, 17.0):
            shape.dot(x, y, 1.35)
    return shape


def _open() -> _Shape:
    shape = _Shape().line(10, 4.5, 5.5, 4.5, 5.5, 18.5, 19.5, 18.5, 19.5, 14)
    return shape.line(13.5, 4.5, 19.5, 4.5, 19.5, 10.5).line(19.5, 4.5, 11, 13)


def _text_size() -> _Shape:
    return (
        _Shape()
        .line(4, 7, 4, 5.5, 14, 5.5, 14, 7)
        .line(9, 5.5, 9, 18.5)
        .line(14.5, 12, 14.5, 11, 20.5, 11, 20.5, 12)
        .line(17.5, 11, 17.5, 18.5)
    )


def _contrast() -> _Shape:
    shape = _Shape().circle(12, 12, 8.5)
    half = QPainterPath()
    half.moveTo(12, 3.5)
    half.arcTo(QRectF(3.5, 3.5, 17, 17), 90, -180)
    half.closeSubpath()
    shape.fill.addPath(half)
    return shape


def _history() -> _Shape:
    shape = _Shape().arc(12, 12, 8, 200, -320).line(3.2, 7.2, 4.6, 10.8, 8.2, 9.6)
    return shape.line(12, 8, 12, 12, 14.8, 13.8)


def _eye_off() -> _Shape:
    shape = _Shape()
    path = shape.stroke
    path.moveTo(3, 12)
    path.cubicTo(5.5, 7.5, 8.5, 6, 12, 6)
    path.cubicTo(15.5, 6, 18.5, 7.5, 21, 12)
    path.cubicTo(18.5, 16.5, 15.5, 18, 12, 18)
    path.cubicTo(8.5, 18, 5.5, 16.5, 3, 12)
    path.closeSubpath()
    return shape.circle(12, 12, 2.6).line(4.5, 4.5, 19.5, 19.5)


def _microphone() -> _Shape:
    shape = _Shape().rect(8.75, 3, 6.5, 11.5, 3.25)
    shape.stroke.moveTo(5.5, 11)
    shape.stroke.arcTo(QRectF(5.5, 4.75, 13, 13), 180, 180)
    return shape.line(12, 17.75, 12, 21)


def _speaker_body() -> _Shape:
    return _Shape().closed(3.5, 9.5, 7, 9.5, 11.5, 5.5, 11.5, 18.5, 7, 14.5, 3.5, 14.5)


def _speaker() -> _Shape:
    return _speaker_body().arc(11.5, 12, 4, -45, 90).arc(11.5, 12, 7.8, -45, 90)


def _speaker_off() -> _Shape:
    return _speaker_body().line(15.5, 9.5, 20.5, 14.5).line(20.5, 9.5, 15.5, 14.5)


def _stop() -> _Shape:
    return _Shape().filled_rect(6.5, 6.5, 11, 11, 2)


def _folder() -> _Shape:
    return _Shape().closed(3.5, 6, 9.5, 6, 11.5, 8.5, 20.5, 8.5, 20.5, 18.5, 3.5, 18.5)


def _file() -> _Shape:
    shape = _Shape().closed(6, 3.5, 14, 3.5, 18.5, 8, 18.5, 20.5, 6, 20.5)
    return shape.line(14, 3.5, 14, 8, 18.5, 8).line(9, 12.5, 15.5, 12.5).line(9, 16, 13.5, 16)


def _bookmark() -> _Shape:
    return _Shape().closed(6.5, 4, 17.5, 4, 17.5, 20, 12, 15.75, 6.5, 20)


def _person() -> _Shape:
    return _Shape().circle(12, 8, 4).arc(12, 21, 7.5, 0, 180)


def _full_screen() -> _Shape:
    shape = _Shape().line(4, 9, 4, 4, 9, 4).line(15, 4, 20, 4, 20, 9)
    return shape.line(20, 15, 20, 20, 15, 20).line(9, 20, 4, 20, 4, 15)


def _copy() -> _Shape:
    return _Shape().rect(8.5, 8.5, 11.5, 11.5, 2).line(5.5, 15.5, 4, 15.5, 4, 4, 15.5, 4, 15.5, 5.5)


_ICONS: dict[str, Callable[[], _Shape]] = {
    "home": _home,
    "compose": _compose,
    "bell": _bell,
    "activity": _activity,
    "shield": _shield,
    "shield_check": _shield_check,
    "settings": _sliders,
    "pause": _pause,
    "play": _play,
    "lock": _lock,
    "unlock": _unlock,
    "sun": _sun,
    "moon": _moon,
    "monitor": _monitor,
    "send": _send,
    "close": _close,
    "clear": _clear,
    "check": _check,
    "alert": _alert,
    "info": _info,
    "clock": _clock,
    "calendar": _calendar,
    "person": _person,
    "pick": _pick,
    "chevron_left": _chevron_left,
    "chevron_right": _chevron_right,
    "chevron_down": _chevron_down,
    "sidebar": _sidebar,
    "trash": _trash,
    "chip": _chip,
    "no_network": _no_network,
    "network": _network,
    "key": _key,
    "user": _user,
    "sparkle": _sparkle,
    "keyboard": _keyboard,
    "refresh": _refresh,
    "grip": _grip,
    "open": _open,
    "text_size": _text_size,
    "contrast": _contrast,
    "history": _history,
    "eye_off": _eye_off,
    "microphone": _microphone,
    "speaker": _speaker,
    "speaker_off": _speaker_off,
    "stop": _stop,
    "folder": _folder,
    "file": _file,
    "bookmark": _bookmark,
    "full_screen": _full_screen,
    "copy": _copy,
}
ICON_NAMES = tuple(_ICONS)


def paint_icon(painter: QPainter, rect: QRectF, name: str, colour: QColor) -> None:
    shape = _ICONS[name]()
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    side = min(rect.width(), rect.height())
    painter.translate(rect.x() + (rect.width() - side) / 2, rect.y() + (rect.height() - side) / 2)
    painter.scale(side / GRID, side / GRID)
    pen = QPen(colour, STROKE, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(shape.stroke)
    if not shape.fill.isEmpty():
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(colour)
        painter.drawPath(shape.fill)
    painter.restore()


class _Engine(QIconEngine):
    def __init__(self, name: str, colour: QColor, disabled: QColor | None = None) -> None:
        super().__init__()
        self._name = name
        self._colour = QColor(colour)
        self._disabled = None if disabled is None else QColor(disabled)

    def _colour_for(self, mode: QIcon.Mode) -> QColor:
        if mode is QIcon.Mode.Disabled and self._disabled is not None:
            return QColor(self._disabled)
        colour = QColor(self._colour)
        if mode is QIcon.Mode.Disabled:
            colour.setAlphaF(colour.alphaF() * 0.38)
        return colour

    def paint(self, painter: QPainter, rect: QRect, mode: QIcon.Mode, state: QIcon.State) -> None:
        paint_icon(painter, QRectF(rect), self._name, self._colour_for(mode))

    def pixmap(self, size: QSize, mode: QIcon.Mode, state: QIcon.State) -> QPixmap:
        return self.scaledPixmap(size, mode, state, 1.0)

    def scaledPixmap(  # noqa: N802 - Qt override
        self, size: QSize, mode: QIcon.Mode, state: QIcon.State, scale: float
    ) -> QPixmap:
        pixmap = QPixmap(max(1, round(size.width() * scale)), max(1, round(size.height() * scale)))
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        paint_icon(
            painter,
            QRectF(0, 0, pixmap.width(), pixmap.height()),
            self._name,
            self._colour_for(mode),
        )
        painter.end()
        pixmap.setDevicePixelRatio(scale)
        return pixmap

    def clone(self) -> QIconEngine:
        return _Engine(self._name, self._colour, self._disabled)

    def key(self) -> str:
        return "eva-icon"


def icon(
    name: str, colour: str | QColor, size: int = 20, *, disabled: str | QColor | None = None
) -> QIcon:
    """A vector icon. ``size`` is a hint for callers that ask the icon for its sizes. Disabled,
    it is drawn in ``disabled`` if given, else in ``colour`` at reduced opacity."""
    if name not in _ICONS:
        raise KeyError(name)
    del size  # vector: every size is available
    return QIcon(_Engine(name, QColor(colour), None if disabled is None else QColor(disabled)))
