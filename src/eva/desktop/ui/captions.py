"""What Eva is saying, with the word being said now marked, and the button to talk to it."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QSize, Qt, Signal
from PySide6.QtGui import QFont, QPainter, QPaintEvent, QTextCharFormat, QTextLayout, QTextOption
from PySide6.QtWidgets import QSizePolicy, QWidget

from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.voice_desk import Caption
from eva.desktop.ui.widgets import IconButton, ink, restyle

LINES = 2
HISTORY = 24  # how much of the last second the core's bars show


class Captions(QWidget):
    """Two lines at most. The word being said is bold and underlined as well as coloured. Drawn as
    plain characters: nothing Eva says can become markup."""

    def __init__(self) -> None:
        super().__init__()
        self._now = Caption("")
        self.setAccessibleName("Captions")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.hide()

    def text(self) -> str:
        return self._now.text

    def show_caption(self, now: Caption | None) -> None:
        new = now or Caption("")
        if new == self._now:
            return
        if new.text != self._now.text:
            self.setAccessibleDescription(new.text)
        self._now = new
        self.setVisible(bool(new.text))
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(200, self.fontMetrics().lineSpacing() * LINES + 4)

    def minimumSizeHint(self) -> QSize:  # noqa: N802 - Qt override
        return QSize(40, self.sizeHint().height())

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802 - Qt override
        text = self._now.text.replace("\n", " ")
        layout = QTextLayout(text, self.font())
        option = QTextOption(Qt.AlignmentFlag.AlignHCenter)
        layout.setTextOption(option)
        marked = QTextCharFormat()
        marked.setForeground(ink("accent_text"))
        marked.setFontWeight(QFont.Weight.DemiBold)
        marked.setFontUnderline(True)
        word = QTextLayout.FormatRange()
        word.start, word.length, word.format = self._now.start, self._now.length, marked
        layout.setFormats([word] if self._now.length else [])
        layout.beginLayout()
        tops: list[float] = []
        current, y = 0, 0.0
        while (line := layout.createLine()).isValid():
            line.setLineWidth(self.width())
            line.setPosition(QPointF(0, y))
            if line.textStart() <= self._now.start:
                current = len(tops)
            tops.append(y)
            y += line.height()
        layout.endLayout()
        if not tops:
            return
        first = min(current, max(0, len(tops) - LINES))  # the spoken line, and the next one
        painter = QPainter(self)
        painter.setPen(ink("text"))
        painter.setClipRect(QRect(0, 0, self.width(), self.height()))
        layout.draw(painter, QPointF(0, -tops[first]))
        painter.end()


class TalkButton(IconButton):
    """Hold to talk, with the mouse or with Space. The microphone is open only meanwhile."""

    set_up = Signal()  # it was pressed, but the microphone is still off in Settings

    def __init__(self, controller: DesktopController) -> None:
        super().__init__("microphone", "Hold to talk")
        self._controller = controller
        voice = controller.voice
        self.pressed.connect(self._press)
        self.released.connect(voice.release)
        voice.listening_changed.connect(lambda _on: self.sync())
        controller.settings_changed.connect(lambda _key: self.sync())
        controller.controls_changed.connect(self.sync)
        self.sync()

    def _press(self) -> None:
        if not self._controller.voice.settings.microphone:
            self.set_up.emit()
            return
        self._controller.talk()

    def sync(self) -> None:
        voice = self._controller.voice
        on, open_now = voice.settings.microphone, not self._controller.paused
        listening = voice.listening
        if listening:
            tip = "Eva is listening. Let go when you have finished."
        elif not on:
            tip = "The microphone is off. Press to choose it in Settings."
        else:
            tip = "Hold to talk"
        self.setVisible(voice.can_listen)
        self.setEnabled(open_now)
        self.setToolTip(tip)
        self.setAccessibleName("Hold to talk" if on else "Talk: the microphone is off")
        self.setAccessibleDescription(tip)
        self.setProperty("kind", "primary" if listening else "icon")
        self.set_icon_name("microphone", "on_accent" if listening else "text_muted")
        restyle(self)


class Levels:
    """The last second of a voice, for the core's bars."""

    def __init__(self) -> None:
        self._levels = [0.0] * HISTORY

    def add(self, value: float) -> list[float]:
        self._levels = [value, *self._levels[: HISTORY - 1]]
        return self._levels
