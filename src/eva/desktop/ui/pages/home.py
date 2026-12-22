"""Conversation page: a plain-text transcript and one input. Nothing here renders markup."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from eva.desktop.ui.controller import ChatMessage, DesktopController
from eva.desktop.ui.widgets import button, label, wrapped

EMPTY_TEXT = 'Ask Eva to set a reminder, or type "help" to see what it can do in this build.'


class ConversationPage(QWidget):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._shown = 0

        title = label("Today", role="pageTitle")
        self.transcript = QWidget()
        self.transcript.setObjectName("Transcript")
        self._lines = QVBoxLayout(self.transcript)
        self._lines.setContentsMargins(0, 8, 8, 8)
        self._lines.setSpacing(14)
        self._empty = wrapped(EMPTY_TEXT, role="small")
        self._lines.addWidget(self._empty)
        self._lines.addStretch(1)

        self.transcript_scroll = QScrollArea()
        self.transcript_scroll.setWidgetResizable(True)
        self.transcript_scroll.setWidget(self.transcript)
        self.transcript_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        # Follow new messages. The range grows only after word-wrapped lines are laid out, so
        # scrolling happens on rangeChanged, not right after the message is added.
        self._follow = False
        bar = self.transcript_scroll.verticalScrollBar()
        bar.rangeChanged.connect(self._range_changed)
        bar.actionTriggered.connect(self._user_scrolled)

        self.input = QLineEdit()
        self.input.setPlaceholderText("Type a request")
        self.input.setAccessibleName("Message to Eva")
        self.input.setMaxLength(1000)
        self.input.returnPressed.connect(self._send)
        self.send_button = button("Send", name="Send message", kind="primary")
        self.send_button.clicked.connect(self._send)
        self.hint = label("", role="small")

        entry = QHBoxLayout()
        entry.setSpacing(8)
        entry.addWidget(self.input, 1)
        entry.addWidget(self.send_button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 20)
        layout.setSpacing(12)
        layout.addWidget(title)
        layout.addWidget(self.transcript_scroll, 1)
        layout.addWidget(self.hint)
        layout.addLayout(entry)

        controller.conversation_changed.connect(self._render)

    def _send(self) -> None:
        text = self.input.text()
        if not text.strip():
            return
        self.input.clear()
        self._controller.send(text)

    def _render(self) -> None:
        messages = self._controller.messages
        if messages and self._empty.isVisible():
            self._empty.hide()
        for message in messages[self._shown :]:
            self._lines.insertWidget(self._lines.count() - 1, _line(message))
        self._shown = len(messages)
        waiting = self._controller.core.awaiting_answer
        self.hint.setText("Eva is waiting for your answer." if waiting else "")
        self._follow = True
        bar = self.transcript_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _range_changed(self, _minimum: int, maximum: int) -> None:
        if self._follow:
            self.transcript_scroll.verticalScrollBar().setValue(maximum)

    def _user_scrolled(self, _action: int) -> None:
        self._follow = False  # reading back through the chat: stay where the person put it


def _line(message: ChatMessage) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(16)
    who = label("You" if message.author == "you" else "Eva", author=message.author)
    who.setFixedWidth(36)
    who.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
    body = QVBoxLayout()
    body.setSpacing(2)
    text = wrapped(message.text)
    text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    text.setAccessibleName(f"{'You' if message.author == 'you' else 'Eva'} said")
    body.addWidget(text)
    if message.label:
        body.addWidget(label(message.label, demo=True))
    layout.addWidget(who)
    layout.addLayout(body, 1)
    return row
