"""Reading a part of the screen that the owner picks, each time they pick it.

Nothing is looked at before a pick, and Escape, a lock or a pause ends it. The picture exists only
until its text is read, on this PC, and is then overwritten.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFocusEvent,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QMouseEvent,
    QPainter,
    QPaintEvent,
    QPen,
)
from PySide6.QtWidgets import QWidget

from eva.desktop.ui.widgets import ink
from eva.desktop.ui.worker import Worker

HOW = "Drag over the part Eva may read, or click a window. Esc or right-click cancels."
SMALLEST = 12  # px; a shorter drag is a click
_SETTLE_MS = 180  # until the picker has left the screen


class TextReader(Protocol):
    @property
    def available(self) -> bool: ...
    def read(self, gray: bytes, width: int, height: int, canceled: Callable[[], bool]) -> str: ...


class Grabber(Protocol):
    def windows(self) -> list[QRect]:
        """Where the windows are, the one in front first. No titles and no contents."""
        ...

    def grab(self, area: QRect) -> QImage: ...


class ScreenPicker(QWidget):
    """A dimmed sheet over every screen. What is under it is not looked at."""

    picked = Signal(QRect)
    canceled = Signal()

    def __init__(self, windows: list[QRect]) -> None:
        super().__init__(
            None,
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAccessibleName(HOW)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setMouseTracking(True)
        self._windows = windows
        self._start: QPoint | None = None
        self._area = QRect()
        self._done = False
        screens = [s.geometry() for s in QGuiApplication.screens()]
        whole = QRect()
        for one in screens:
            whole = whole.united(one)
        self._screens = screens
        self.setGeometry(whole)

    def _window_at(self, point: QPoint) -> QRect:
        return next((w for w in self._windows if w.contains(point)), QRect())

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() is Qt.MouseButton.LeftButton:
            self._start = event.globalPosition().toPoint()
        else:
            self._end(None)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        now = event.globalPosition().toPoint()
        dragged = QRect() if self._start is None else QRect(self._start, now).normalized()
        self._area = dragged if self._large(dragged) else self._window_at(now)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._start is None:
            return
        now = event.globalPosition().toPoint()
        dragged = QRect(self._start, now).normalized()
        area = dragged if self._large(dragged) else self._window_at(now)
        self._start = None
        if self._large(area):
            self._end(area.intersected(self.geometry()))

    @staticmethod
    def _large(area: QRect) -> bool:
        return area.width() >= SMALLEST and area.height() >= SMALLEST

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self._end(None)

    def focusOutEvent(self, event: QFocusEvent) -> None:  # noqa: N802 - Qt override
        super().focusOutEvent(event)
        if self.isVisible():
            self._end(None)  # another window came up: whatever that is, stop

    def event(self, event: QEvent) -> bool:
        if event.type() is QEvent.Type.Close:
            self._end(None)
        return super().event(event)

    def _end(self, area: QRect | None) -> None:
        if self._done:
            return
        self._done = True
        self.hide()
        if area is None:
            self.canceled.emit()
        else:
            self.picked.emit(area)
        self.deleteLater()

    def cancel(self) -> None:
        self._end(None)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        painter = QPainter(self)
        shade = QColor(0, 0, 0, 110)
        chosen = self._area.translated(-self.pos())
        painter.fillRect(self.rect(), shade)
        if not chosen.isEmpty():
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            painter.fillRect(chosen, QColor(0, 0, 0, 1))  # clear, and still ours to click
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            painter.setPen(QPen(ink("accent"), 3))
            painter.drawRect(chosen.adjusted(1, 1, -2, -2))
        for screen in self._screens:
            place = screen.translated(-self.pos())
            words = painter.fontMetrics().boundingRect(HOW).adjusted(-18, -10, 18, 10)
            words.moveCenter(QPoint(place.center().x(), place.top() + 60))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(8, 15, 24, 235))
            painter.drawRoundedRect(words, 10, 10)
            painter.setPen(QColor(234, 247, 255))
            painter.drawText(words, Qt.AlignmentFlag.AlignCenter, HOW)
        painter.end()


class QtGrabber:
    def __init__(self, windows: Callable[[], list[tuple[int, int, int, int]]]) -> None:
        self._windows = windows  # in the PC's own pixels

    def windows(self) -> list[QRect]:
        found = []
        for left, top, width, height in self._windows():
            for screen in QGuiApplication.screens():
                scale, place = screen.devicePixelRatio(), screen.geometry()
                own = QRect(
                    place.topLeft(), (place.size() * scale)
                )  # Qt keeps a screen's corner in real pixels
                if own.contains(QPoint(left + width // 2, top + height // 2)):
                    corner = place.topLeft() + (QPoint(left, top) - place.topLeft()) / scale
                    size = (round(width / scale), round(height / scale))
                    found.append(QRect(corner.x(), corner.y(), *size))
                    break
        return found

    def grab(self, area: QRect) -> QImage:
        screen = QGuiApplication.screenAt(area.center()) or QGuiApplication.primaryScreen()
        at = area.intersected(screen.geometry()).translated(-screen.geometry().topLeft())
        return screen.grabWindow(0, at.x(), at.y(), at.width(), at.height()).toImage()


def to_gray(image: QImage) -> tuple[bytes, int, int]:
    """One byte a pixel. Small text is made larger: it reads code a little better."""
    if image.width() < 1600 and image.height() < 1200:
        image = image.scaled(
            image.size() * 2.5,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    gray = image.convertToFormat(QImage.Format.Format_Grayscale8)
    width, height, row = gray.width(), gray.height(), gray.bytesPerLine()
    raw = bytes(gray.constBits())
    pixels = b"".join(raw[y * row : y * row + width] for y in range(height))
    dark = sum(pixels[:: max(1, len(pixels) // 4000)]) < 110 * min(4000, len(pixels))
    if dark:  # light letters on a dark editor read much better the other way round
        pixels = pixels.translate(bytes(range(255, -1, -1)))
    return pixels, width, height


class ScreenDesk(QObject):
    changed = Signal()  # picking or reading began or ended

    def __init__(
        self, reader: TextReader | None, grabber: Grabber | None, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._reader, self._grabber = reader, grabber
        self._worker = Worker("eva-reading", self)
        self._round = 0
        self.picker: ScreenPicker | None = None
        self.reading = False

    @property
    def available(self) -> bool:
        return self._reader is not None and self._grabber is not None

    @property
    def active(self) -> bool:
        return self.picker is not None or self.reading

    def pick(self, done: Callable[[str | None, str], None]) -> None:
        """``done`` gets the text, or None and why not ("" when the owner canceled)."""
        reader, grabber = self._reader, self._grabber
        if reader is None or grabber is None or self.active:
            return
        self._round += 1
        now = self._round
        picker = self.picker = ScreenPicker(grabber.windows())

        def canceled() -> None:
            self.picker = None
            self.changed.emit()
            done(None, "")

        def picked(area: QRect) -> None:
            self.picker, self.reading = None, True
            self.changed.emit()
            QTimer.singleShot(_SETTLE_MS, self, lambda: look(area))

        def look(area: QRect) -> None:
            if self._round != now:
                return
            image = grabber.grab(area)
            if image.isNull():
                finished(None, OSError())
                return
            self._worker.submit(lambda: read(image), finished)

        def read(image: QImage) -> str:
            pixels, width, height = to_gray(image)
            image.fill(0)
            return reader.read(pixels, width, height, lambda: self._round != now)

        def finished(text: str | None, problem: Exception | None) -> None:
            if self._round != now:
                return
            self.reading = False
            self.changed.emit()
            if problem is not None:
                done(None, "Windows couldn't read that part of the screen. Try a larger part.")
            else:
                done(text or "", "")

        picker.picked.connect(picked)
        picker.canceled.connect(canceled)
        self.changed.emit()
        picker.show()
        picker.raise_()
        picker.activateWindow()
        picker.setFocus()

    def cancel(self) -> None:
        """Lock, Pause, Stop: nothing is looked at from now on, and what was read is dropped."""
        self._round += 1
        was, self.reading = self.active, False
        if self.picker is not None:
            picker, self.picker = self.picker, None
            picker.blockSignals(True)
            picker.cancel()
        if was:
            self.changed.emit()

    def close(self) -> None:
        self.cancel()
        self._worker.close()
