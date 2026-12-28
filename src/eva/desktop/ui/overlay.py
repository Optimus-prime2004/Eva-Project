"""Quick ask (ARCHITECTURE.md §9.5, E0.1 §5): a small floating window opened from the tray or
the global shortcut. It shares the main conversation, can pause everything in one click, and
remembers where you dragged it."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt
from PySide6.QtGui import QGuiApplication, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import message_length
from eva.desktop.ui.captions import Captions, Levels, TalkButton
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.drafts import HeldDraft, SavedTextBar, limit_text
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.replies import ReplyView, editable_part
from eva.desktop.ui.voice_desk import Caption
from eva.desktop.ui.widgets import (
    IconButton,
    IconLabel,
    button,
    label,
    restyle,
    shadow,
    wrapped,
)

WIDTH = 660
ANSWER = 300  # px: a longer answer scrolls
MARGIN = 22  # room for the shadow around the floating card
FADE_MS = 140
HELD_PLACEHOLDER = "Paused. Your unsent text comes back when you resume."


class DragHandle(QWidget):
    """Grip that moves its window; tells ``on_dropped`` where the window ended up."""

    def __init__(self, on_dropped: Callable[[QPoint], None]) -> None:
        super().__init__()
        self._on_dropped = on_dropped
        self._offset: QPoint | None = None
        self.setCursor(Qt.CursorShape.SizeAllCursor)
        self.setToolTip("Drag to move quick ask")
        self.setAccessibleName("Move quick ask")
        self.setFixedSize(22, 40)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(IconLabel("grip", size=18), 0, Qt.AlignmentFlag.AlignCenter)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if event.button() == Qt.MouseButton.LeftButton:
            self._offset = event.globalPosition().toPoint() - self.window().pos()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._offset is not None:
            self.window().move(event.globalPosition().toPoint() - self._offset)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt override
        if self._offset is not None:
            self._offset = None
            self._on_dropped(self.window().pos())


class Overlay(QWidget):
    def __init__(self, controller: DesktopController, on_open: Callable[[], None]) -> None:
        super().__init__(
            None, self._flags(on_top=controller.setting("ui.quick_ask_on_top") is not False)
        )
        self._controller = controller
        self._on_open = on_open
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAccessibleName("Eva quick ask")
        self.setWindowTitle("Eva quick ask (demo)" if controller.demo else "Eva quick ask")
        self.setFixedWidth(WIDTH + 2 * MARGIN)
        self._fade = QPropertyAnimation(self, b"windowOpacity", self)
        self._fade.setDuration(FADE_MS)
        self._fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._fade.finished.connect(self._fade_done)
        self._closing = False
        self._asked = False  # the next answer belongs here
        self._levels = Levels()

        self.frame = QFrame()
        self.frame.setObjectName("Floating")
        shadow(self.frame, blur=44, offset=12)

        self.drag_handle = DragHandle(self._dropped)
        self.mark = Orb(64, reduce_motion=controller.reduce_motion)
        self.mark.set_state(controller.presence)
        self.input = QLineEdit()
        self.input.setMaxLength(2**31 - 1)  # never cut a paste; the limit shows as a message
        self.draft = HeldDraft(self.input)
        self.saved_bar = SavedTextBar(self.draft, self.input.setFocus)
        self.draft.changed = self._saved_changed
        self.input.setPlaceholderText("Ask Eva")
        self.input.setAccessibleName("Quick message to Eva")
        self.input.setStyleSheet(
            "QLineEdit { border: none; background: transparent; padding: 0 4px; }"
        )
        self.input.returnPressed.connect(self._send)
        self.talk_button = TalkButton(controller)
        self.send_button = IconButton("send", "Send", kind="primary", role="on_accent")
        self.send_button.setAccessibleName("Send quick message")
        self.send_button.clicked.connect(self._send)
        entry = QHBoxLayout()
        entry.setSpacing(8)
        entry.addWidget(self.drag_handle)
        entry.addWidget(self.mark)
        entry.addWidget(self.input, 1)
        entry.addWidget(self.talk_button)
        entry.addWidget(self.send_button)

        self.limit_label = wrapped("", tone="error")
        self.limit_label.setAccessibleDescription("Message length")
        self.limit_label.setVisible(False)
        self.input.textChanged.connect(self._text_changed)

        self.reply_label = ReplyView(name="Eva's reply")
        self.reply_label.command_chosen.connect(self._choose)
        self.reply_label.setVisible(False)
        self.answer = QScrollArea()
        self.answer.setWidgetResizable(True)
        self.answer.setFrameShape(QFrame.Shape.NoFrame)
        self.answer.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.answer.setWidget(self.reply_label)
        self.answer.hide()
        self.captions = Captions()

        self._demo = "Demo. " if controller.demo else ""
        self.state_label = label(self._demo + controller.presence.label, role="caption")
        self.state_label.setAccessibleDescription("Eva status")
        self.stop_button = button("Stop", name="Stop pending requests", kind="ghost")
        self.pause_button = IconButton(
            "pause", "Pause everything", text="Pause everything", kind="warning", role="warning"
        )
        self.lock_button = IconButton("lock", "Lock Eva")
        self.open_button = IconButton("open", "Open the Eva window")
        self.stop_button.clicked.connect(controller.stop)
        self.pause_button.clicked.connect(controller.toggle_pause)
        self.lock_button.clicked.connect(self._lock)
        self.open_button.clicked.connect(self._open)
        footer = QHBoxLayout()
        footer.setSpacing(6)
        footer.addWidget(self.state_label, 1)
        footer.addWidget(self.stop_button)
        footer.addWidget(self.pause_button)
        footer.addWidget(self.lock_button)
        footer.addWidget(self.open_button)

        inner = QVBoxLayout(self.frame)
        inner.setContentsMargins(10, 10, 12, 10)
        inner.setSpacing(8)
        inner.addLayout(entry)
        inner.addWidget(self.limit_label)
        inner.addWidget(self.saved_bar)
        inner.addWidget(self.answer)
        inner.addWidget(self.captions)
        inner.addLayout(footer)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(MARGIN, MARGIN, MARGIN, MARGIN)
        outer.addWidget(self.frame)

        self.setTabOrder(self.input, self.talk_button)
        self.setTabOrder(self.talk_button, self.send_button)
        self.setTabOrder(self.send_button, self.saved_bar.use_button)
        self.setTabOrder(self.saved_bar.use_button, self.saved_bar.discard_button)
        self.setTabOrder(self.saved_bar.discard_button, self.stop_button)
        self.setTabOrder(self.stop_button, self.pause_button)
        self.setTabOrder(self.pause_button, self.lock_button)
        self.setTabOrder(self.lock_button, self.open_button)
        controller.presence_changed.connect(self._presence)
        controller.controls_changed.connect(self._sync_pause)
        controller.conversation_reset.connect(self.forget)
        controller.conversation_changed.connect(self._answered)
        controller.answer_changed.connect(self._writing)
        controller.note_changed.connect(self._writing)
        controller.voice_problem.connect(self._remark)
        controller.voice.caption.connect(self._caption)
        controller.voice.loudness.connect(lambda v: self.mark.set_sound(self._levels.add(v)))
        controller.voice.listening_changed.connect(self._heard)
        self._sync_pause()

    def forget(self) -> None:
        """Drop unsent text and the last reply (a new conversation, or personal data cleared)."""
        self.draft.drop()
        self.input.setText("")  # not clear(): that can be undone with Ctrl+Z
        self.input.setPlaceholderText("Ask Eva")
        self._asked = False
        self._show_answer("")

    def _show_answer(self, text: str) -> None:
        """What Eva answered; "" for nothing. A long answer scrolls inside the card."""
        self.reply_label.setText(text)
        self.reply_label.setVisible(bool(text))
        self.answer.setVisible(bool(text))
        if text:
            inside = self.reply_label.layout()
            width = WIDTH - 34
            tall = inside.heightForWidth(width) if inside is not None else 0
            self.answer.setFixedHeight(min(ANSWER, max(tall, 24) + 4))
        if self.isVisible():
            self.adjustSize()

    @staticmethod
    def _flags(*, on_top: bool) -> Qt.WindowType:
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
        return flags | Qt.WindowType.WindowStaysOnTopHint if on_top else flags

    # -- showing and hiding ---------------------------------------------------------------

    def toggle(self) -> None:
        if self.isVisible() and not self._closing:
            self.dismiss()
            return
        if self._controller.lockdown:
            return
        if self._controller.locked:
            self._on_open()  # the lock screen, not a quick-ask box that can do nothing
            return
        if (question := QApplication.activeModalWidget()) is not None:
            question.raise_()  # it has the keyboard: quick ask would open and take no typing
            question.activateWindow()
            return
        self._closing = False
        self._fade.stop()
        self.adjustSize()
        self.move(self._remembered() or self._default_position())
        if self._controller.reduce_motion:
            self.setWindowOpacity(1.0)
        else:
            self.setWindowOpacity(0.0)
            self._fade.setStartValue(0.0)
            self._fade.setEndValue(1.0)
            self._fade.start()
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()
        self.mark.wake()
        self._controller.voice.chime("activate")

    def dismiss(self) -> None:
        if not self.isVisible():
            return
        if self._controller.reduce_motion:
            self.hide()
            return
        self._closing = True
        self._fade.stop()
        self._fade.setStartValue(self.windowOpacity())
        self._fade.setEndValue(0.0)
        self._fade.start()

    def _fade_done(self) -> None:
        if self._closing:
            self._closing = False
            self.hide()
            self.setWindowOpacity(1.0)

    def set_on_top(self, on_top: bool) -> None:
        visible = self.isVisible()
        self.setWindowFlags(self._flags(on_top=on_top))
        if visible:
            self.show()

    def reset_position(self) -> None:
        if self.isVisible():
            self.move(self._default_position())

    def _default_position(self) -> QPoint:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return QPoint(100, 100)
        area = screen.availableGeometry()
        return QPoint(area.center().x() - self.width() // 2, area.top() + area.height() // 5)

    def _remembered(self) -> QPoint | None:
        saved = self._controller.setting("ui.quick_ask_pos")
        if not (isinstance(saved, list) and len(saved) == 2):
            return None
        x, y = saved
        if not (isinstance(x, int) and isinstance(y, int)):
            return None
        point = QPoint(x, y)
        # Only while the card's grip is still on a screen: monitors come and go.
        probe = point + QPoint(MARGIN + 20, MARGIN + 20)
        screens = QGuiApplication.screens()
        return point if any(s.availableGeometry().contains(probe) for s in screens) else None

    def _dropped(self, where: QPoint) -> None:
        self._controller.set_setting("ui.quick_ask_pos", [where.x(), where.y()])

    # -- reactions --------------------------------------------------------------------------

    def _presence(self, state: OrbState) -> None:
        self.mark.set_state(state)
        self.state_label.setText(self._demo + state.label)

    def _sync_pause(self) -> None:
        paused = self._controller.paused
        self.pause_button.setText("Resume" if paused else "Pause everything")
        self.pause_button.setAccessibleName("Resume Eva" if paused else "Pause everything")
        self.pause_button.setProperty("kind", "primary" if paused else "warning")
        self.pause_button.set_icon_name(
            "play" if paused else "pause", "on_accent" if paused else "warning"
        )
        restyle(self.pause_button)
        if paused:  # an earlier reply can mention a reminder
            self._asked = False
            self._show_answer("")
        self.draft.follow(paused=paused, locked=self._controller.locked)
        self.input.setPlaceholderText(HELD_PLACEHOLDER if self.draft.held else "Ask Eva")
        if self._controller.locked:
            self.hide()

    def _saved_changed(self) -> None:
        self.saved_bar.sync()
        if self.isVisible():
            self.adjustSize()

    def _text_changed(self, text: str) -> None:
        length = message_length(text)
        most = self._controller.core.max_input
        too_long = length > most
        self.send_button.setEnabled(not too_long)
        self._remark(limit_text(length, most) if too_long else "")

    def _remark(self, text: str) -> None:
        """Why the text can't be sent, or what went wrong with the microphone."""
        self.limit_label.setText(text)
        if self.limit_label.isHidden() is bool(text):
            self.limit_label.setVisible(bool(text))
            if self.isVisible():
                self.adjustSize()

    def _send(self) -> None:
        text = self.input.text()
        if not text.strip() or message_length(text) > self._controller.core.max_input:
            return
        self.input.setText("")
        self._asked = True
        self._controller.send(text)

    def _heard(self, on: bool) -> None:
        if on and self.isVisible():
            self._asked = True

    def _writing(self, _text: str) -> None:
        if self._asked and self.isVisible():
            self._show_answer(self._controller.answer or self._controller.note)

    def _answered(self) -> None:
        messages = self._controller.messages
        if self._asked and messages and messages[-1].author == "eva":
            self._show_answer(messages[-1].text)

    def _caption(self, now: Caption | None) -> None:
        showed = self.captions.isVisible()
        self.captions.show_caption(now)
        if self.isVisible() and showed != self.captions.isVisible():
            self.adjustSize()

    def check_words(self, text: str) -> None:
        """Eva isn't sure what it heard: the owner checks the words before they are sent."""
        self.input.setText(text)
        self._remark("Check what Eva heard, then send it.")
        self.input.setFocus()

    def _choose(self, command: str) -> None:
        """Put a listed command in the field to change or send; never send it for them."""
        self.input.setText(command)
        part = editable_part(command)
        if part is not None:
            self.input.setSelection(*part)
        self.input.setFocus()

    def _open(self) -> None:
        self.hide()
        self._on_open()

    def _lock(self) -> None:
        self.hide()
        self._controller.lock()

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
            return
        super().keyPressEvent(event)
