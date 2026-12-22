"""Home: the conversation. A greeting and suggestions until the first message, then a plain-text
transcript; the composer floats at the bottom. Nothing here renders markup."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import RequestView
from eva.core.domain.models import ReminderState
from eva.desktop.ui.brand import mark_pixmap
from eva.desktop.ui.controller import ChatMessage, DesktopController
from eva.desktop.ui.drafts import HeldDraft
from eva.desktop.ui.orb import Orb
from eva.desktop.ui.replies import ReplyView, editable_part
from eva.desktop.ui.widgets import (
    FlowLayout,
    IconButton,
    IconLabel,
    WrappedLabel,
    button,
    clear_layout,
    clock_text,
    label,
    on_theme_change,
    restyle,
    shadow,
    wrapped,
)

COLUMN = 760  # reading width of the conversation
BUBBLE_WIDTH = int(COLUMN * 0.78)
AVATAR = 28
MAX_LINES = 6  # the composer grows to this many lines, then scrolls
MAX_CHARS = 1000
# Only what this build can really do. Translation is demo data, so it is not suggested.
SUGGESTIONS = (
    ("clock", "Remind me to stretch in 10 minutes"),
    ("bell", "Remind me to call the bank at 5 pm"),
    ("sun", "Remind me to water the plants tomorrow at 9 am"),
    ("sparkle", "What can you do?"),
)
SUBLINE = "I set reminders on this PC and ask before I act. Nothing you type leaves this computer."
SHORTCUT_HINT = "Enter to send. Shift+Enter for a new line."
PAUSED_PLACEHOLDER = "Eva is paused. Resume to make new requests."
HELD_PLACEHOLDER = "Eva is paused. Your unsent text comes back when you resume."
HIDDEN_CONVERSATION = "Earlier messages are hidden while Eva is paused. Resume to see them."
HIDDEN_TITLE = "Hidden while Eva is paused"


def greeting(now: datetime, name: str | None) -> str:
    hour = now.hour
    part = "Good morning" if 5 <= hour < 12 else "Good afternoon" if hour < 17 else "Good evening"
    if hour < 5:
        part = "Good evening"
    return f"{part}, {name}" if name else part


class PromptEdit(QPlainTextEdit):
    """Multiline input. Enter sends; Shift+Enter adds a line."""

    submitted = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.setTabChangesFocus(True)
        self.setPlaceholderText("Ask Eva")
        self.setAccessibleName("Message to Eva")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.textChanged.connect(self._limit)
        self.document().documentLayout().documentSizeChanged.connect(lambda _s: self._fit())
        self._fit()

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:  # noqa: N802 - mirrors QLineEdit for callers
        self.setPlainText(text)
        self.moveCursor(QTextCursor.MoveOperation.End)

    def select(self, start: int, length: int) -> None:
        cursor = self.textCursor()
        cursor.setPosition(start)
        cursor.setPosition(start + length, QTextCursor.MoveMode.KeepAnchor)
        self.setTextCursor(cursor)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                self.insertPlainText("\n")
            else:
                self.submitted.emit()
            return
        super().keyPressEvent(event)

    def _limit(self) -> None:
        text = self.toPlainText()
        if len(text) > MAX_CHARS:
            self.blockSignals(True)
            self.setPlainText(text[:MAX_CHARS])
            self.moveCursor(QTextCursor.MoveOperation.End)
            self.blockSignals(False)
            self.textChanged.emit()

    def _fit(self) -> None:
        needed = round(self.document().size().height())
        lines = max(1, min(MAX_LINES, needed))
        line = self.fontMetrics().lineSpacing()
        self.setFixedHeight(lines * line + 12)
        # A scrollbar only once the box stops growing; before that it is just a stray bar.
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
            if needed > MAX_LINES
            else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )


def today_line(now: datetime, left: int | None) -> str:
    """The date, and how many reminders are left today unless that is private just now."""
    day = f"{now:%A}, {now.day} {now:%B}"
    if left is None:
        return day
    count = "No reminders" if left == 0 else "1 reminder" if left == 1 else f"{left} reminders"
    return f"{day}. {count} left today."


class BubbleText(WrappedLabel):
    """Word-wrapped text that asks for its natural one-line width, up to its maximum, so a
    short message stays on one line and a long one wraps. It can still shrink when the window
    is narrow."""

    def __init__(self, text: str, max_width: int) -> None:
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setWordWrap(True)
        self.setMaximumWidth(max_width)

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt override
        metrics = self.fontMetrics()
        lines = self.text().splitlines() or [""]
        natural = max(metrics.horizontalAdvance(line) for line in lines) + 2
        width = min(natural, self.maximumWidth())
        return QSize(width, self.heightForWidth(width))


class PendingStrip(QFrame):
    """The request waiting for approval, with its countdown and a way back to its window."""

    review = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("banner", "info")
        self.setAccessibleName("Waiting for your approval")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 8, 8)
        row.setSpacing(10)
        row.addWidget(IconLabel("shield_check", role="accent_text", size=18))
        self.text_label = label("")
        self.text_label.setTextFormat(Qt.TextFormat.PlainText)
        self.countdown_label = label("", role="small")
        self.review_button = button("Review", name="Review the waiting request")
        self.review_button.clicked.connect(self._review)
        row.addWidget(self.text_label, 1)
        row.addWidget(self.countdown_label)
        row.addWidget(self.review_button)
        self._request_id: str | None = None

    def show_views(self, views: list[RequestView]) -> None:
        if not views:
            self._request_id = None
            self.hide()
            return
        first = views[0]
        self._request_id = first.id
        more = f" and {len(views) - 1} more" if len(views) > 1 else ""
        self.text_label.setText(f"Waiting for your approval: {first.title.rstrip('?')}{more}")
        self.countdown_label.setText(f"Expires in {clock_text(first.seconds_left)}")
        self.show()

    def _review(self) -> None:
        if self._request_id is not None:
            self.review.emit(self._request_id)


class ConversationPage(QWidget):
    review_requested = Signal(str)

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._shown = 0
        self._greeted: tuple[date, int] | None = None
        self._hidden_upto: int | None = None  # rows before this index are hidden (paused)

        # Transcript: a centred reading column inside a scroll area.
        self.transcript = QWidget()
        self.transcript.setObjectName("Transcript")
        self.transcript.setMaximumWidth(COLUMN)
        column = QVBoxLayout(self.transcript)
        column.setContentsMargins(24, 28, 24, 16)
        column.setSpacing(18)
        # The welcome sits a little above the middle; the space above it goes with it.
        self.lead = QWidget()
        column.addWidget(self.lead, 2)
        self.hero = self._build_hero()
        column.addWidget(self.hero)
        self.hidden_note = label(HIDDEN_CONVERSATION, role="small")
        self.hidden_note.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.hidden_note.hide()
        column.addWidget(self.hidden_note)
        self._lines = QVBoxLayout()
        self._lines.setSpacing(10)
        column.addLayout(self._lines)
        column.addStretch(3)

        holder = QWidget()
        centred = QHBoxLayout(holder)
        centred.setContentsMargins(0, 0, 0, 0)
        centred.addStretch(1)
        centred.addWidget(self.transcript, 100)
        centred.addStretch(1)
        self.transcript_scroll = QScrollArea()
        self.transcript_scroll.setWidgetResizable(True)
        self.transcript_scroll.setWidget(holder)
        self.transcript_scroll.setFrameShape(QFrame.Shape.NoFrame)
        # Follow new messages. The range grows only after word-wrapped lines are laid out, so
        # scrolling happens on rangeChanged, not right after the message is added.
        self._follow = False
        bar = self.transcript_scroll.verticalScrollBar()
        bar.rangeChanged.connect(self._range_changed)
        bar.actionTriggered.connect(self._user_scrolled)

        # Composer.
        self.input = PromptEdit()
        self.draft = HeldDraft(self.input, "\n")
        self.input.submitted.connect(self._send)
        self.input.textChanged.connect(self._text_changed)
        self.input.installEventFilter(self)
        self.clear_button = IconButton("close", "Clear the message")
        self.clear_button.clicked.connect(self._clear)
        self.send_button = IconButton("send", "Send", kind="primary", role="on_accent")
        self.send_button.setAccessibleName("Send message")
        self.send_button.clicked.connect(self._send)
        self.composer = QFrame()
        self.composer.setObjectName("Composer")
        self.composer.setProperty("focused", False)
        entry = QHBoxLayout(self.composer)
        entry.setContentsMargins(14, 8, 8, 8)
        entry.setSpacing(6)
        entry.addWidget(self.input, 1, Qt.AlignmentFlag.AlignVCenter)
        entry.addWidget(self.clear_button, 0, Qt.AlignmentFlag.AlignBottom)
        entry.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignBottom)
        shadow(self.composer, blur=32, offset=8)

        self.pending_strip = PendingStrip()
        self.pending_strip.review.connect(self.review_requested)
        self.shortcut_hint = label(SHORTCUT_HINT, role="caption")
        self.hint = label("", role="caption")
        self.hint.setAccessibleName("Conversation status")
        hints = QHBoxLayout()
        hints.setContentsMargins(6, 0, 6, 0)
        hints.addWidget(IconLabel("keyboard", size=14))
        hints.addWidget(self.shortcut_hint, 1)
        hints.addWidget(self.hint)

        dock = QWidget()
        dock.setMaximumWidth(COLUMN)
        dock_box = QVBoxLayout(dock)
        dock_box.setContentsMargins(24, 4, 24, 16)
        dock_box.setSpacing(8)
        dock_box.addWidget(self.pending_strip)
        dock_box.addWidget(self.composer)
        dock_box.addLayout(hints)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(dock, 100)
        bottom.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.transcript_scroll, 1)
        layout.addLayout(bottom)

        controller.conversation_changed.connect(self._render)
        controller.conversation_reset.connect(self._forget_draft)
        controller.approvals_changed.connect(self._refresh_pending)
        controller.ticked.connect(self._refresh_pending)
        controller.ticked.connect(self._hour_changed)
        controller.presence_changed.connect(self.hero_orb.set_state)
        controller.controls_changed.connect(self._sync_controls)
        controller.reminders_changed.connect(self._refresh_coming_up)
        controller.settings_changed.connect(self._setting_changed)
        self._text_changed()
        self._refresh_pending()
        self._sync_controls()
        self.refresh_greeting()

    # -- construction ---------------------------------------------------------------------

    def _build_hero(self) -> QWidget:
        hero = QWidget()
        box = QVBoxLayout(hero)
        box.setContentsMargins(0, 0, 0, 8)
        box.setSpacing(6)
        self.hero_orb = Orb(168, reduce_motion=self._controller.reduce_motion)
        self.hero_orb.set_state(self._controller.presence)
        box.addWidget(self.hero_orb, 0, Qt.AlignmentFlag.AlignHCenter)
        self.greeting_label = label("", role="display")
        self.greeting_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.greeting_label)
        self.today_label = wrapped("", role="muted")
        self.today_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(self.today_label)
        box.addSpacing(18)
        chips = QWidget()
        flow = FlowLayout(chips, spacing=8)
        self.suggestion_buttons = []
        for icon_name, text in SUGGESTIONS:
            chip = IconButton(
                icon_name,
                "Put this in the message box",
                text=text,
                kind="chip",
                role="accent_text",
                icon_size=18,
            )
            chip.setAccessibleName(f"Suggestion: {text}")
            chip.clicked.connect(lambda _=False, t=text: self.suggest(t))
            flow.addWidget(chip)
            self.suggestion_buttons.append(chip)
        box.addWidget(chips)
        box.addSpacing(14)
        self._coming = QVBoxLayout()
        self._coming.setSpacing(6)
        box.addLayout(self._coming)
        sub = wrapped(SUBLINE, role="small")
        sub.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        box.addWidget(sub)
        return hero

    # -- public ---------------------------------------------------------------------------

    def suggest(self, text: str) -> None:
        """Put text in the composer for the owner to edit and send; never send it for them."""
        self.input.setText("help" if text == "What can you do?" else text)
        part = editable_part(text)
        if part is not None:  # select what the reminder is about: typing replaces it
            self.input.select(*part)
        self.input.setFocus()

    def refresh_greeting(self) -> None:
        now = self._now()
        self._greeted = (now.date(), now.hour)
        self.greeting_label.setText(greeting(now, self._controller.display_name()))
        left = None
        if not self._controller.paused and not self._controller.locked:
            left = sum(
                r.state is ReminderState.SCHEDULED
                and r.due_at_utc.astimezone(now.tzinfo).date() == now.date()
                for r in self._controller.reminders()
            )
        self.today_label.setText(today_line(now, left))

    def _now(self) -> datetime:
        return self._controller.core.now().astimezone(ZoneInfo(self._controller.core.zone))

    def _hour_changed(self) -> None:
        now = self._now()
        if self.hero.isVisible() and (now.date(), now.hour) != self._greeted:
            self.refresh_greeting()

    def set_reduce_motion(self, reduce: bool) -> None:
        self.hero_orb.set_reduce_motion(reduce)

    # -- reactions --------------------------------------------------------------------------

    def _send(self) -> None:
        text = self.input.text()
        if not text.strip():
            return
        self.input.setText("")
        self._controller.send(text)

    def _clear(self) -> None:
        self.input.clear()
        self.input.setFocus()

    def _text_changed(self) -> None:
        has_text = bool(self.input.text())
        self.clear_button.setVisible(has_text)
        self.send_button.setEnabled(bool(self.input.text().strip()))
        if has_text:
            self._controller.touch()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt override
        if watched is self.input and event.type() in (QEvent.Type.FocusIn, QEvent.Type.FocusOut):
            self.composer.setProperty("focused", event.type() == QEvent.Type.FocusIn)
            restyle(self.composer)
        return False

    def _forget_draft(self) -> None:
        self.draft.drop()
        self.input.setText("")
        self._sync_controls()

    def _sync_controls(self) -> None:
        paused = self._controller.paused
        # Unsent text can name a reminder: out of the field until Resume or Unlock.
        if paused or self._controller.locked:
            self.draft.hold()
        else:
            self.draft.release()
        if paused:
            self.input.setPlaceholderText(
                HELD_PLACEHOLDER if self.draft.held else PAUSED_PLACEHOLDER
            )
        else:
            self.input.setPlaceholderText("Ask Eva")
        # The conversation can hold reminder text, so what was said before the pause is
        # hidden until Resume; anything said while paused stays visible.
        if paused and self._hidden_upto is None:
            self._hidden_upto = self._shown
        elif not paused:
            self._hidden_upto = None
        self._apply_hiding()
        self._refresh_coming_up()

    def _apply_hiding(self) -> None:
        upto = self._hidden_upto or 0
        for index in range(self._lines.count()):
            item = self._lines.itemAt(index)
            row = item.widget() if item is not None else None
            if row is None:
                continue
            row.setVisible(index >= upto)
            if isinstance(row, _EvaRow):  # the first one still on show says who is speaking
                row.show_header(row.leads or index == upto)
        self.hidden_note.setVisible(upto > 0)

    def _refresh_pending(self) -> None:
        self.pending_strip.show_views(self._controller.pending())

    def _setting_changed(self, _key: str) -> None:
        self.refresh_greeting()

    def _refresh_coming_up(self) -> None:
        self.refresh_greeting()
        clear_layout(self._coming)
        upcoming = [r for r in self._controller.reminders() if r.state is ReminderState.SCHEDULED][
            :2
        ]
        if not upcoming:
            return
        heading = label("Coming up", role="section")
        heading.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._coming.addWidget(heading)
        for reminder in upcoming:
            row = QHBoxLayout()
            row.addStretch(1)
            row.addWidget(IconLabel("bell", role="accent_text", size=16))
            title = reminder.title if not reminder.hidden else HIDDEN_TITLE
            row.addWidget(label(title))
            row.addWidget(label(reminder.when_text, role="small"))
            row.addStretch(1)
            self._coming.addLayout(row)

    def _render(self) -> None:
        messages = self._controller.messages
        if len(messages) < self._shown:  # a new conversation
            clear_layout(self._lines)
            self._shown = 0
            if self._hidden_upto is not None:
                self._hidden_upto = 0
            self._apply_hiding()
        self.hero.setVisible(not messages)
        self.lead.setVisible(not messages)
        if not messages:
            self.refresh_greeting()
        for index in range(self._shown, len(messages)):
            message = messages[index]
            if message.author == "you":
                self._lines.addWidget(_YourRow(message))
                continue
            leads = index == 0 or messages[index - 1].author != "eva"
            row = _EvaRow(message, leads=leads or index == self._hidden_upto)
            row.command_chosen.connect(self.suggest)
            self._lines.addWidget(row)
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


def _avatar() -> QLabel:
    """Eva's mark beside its messages; redrawn when the theme or high contrast changes."""
    avatar = QLabel()
    avatar.setObjectName("evaAvatar")
    avatar.setTextFormat(Qt.TextFormat.PlainText)
    avatar.setFixedSize(AVATAR, AVATAR)

    def paint() -> None:
        avatar.setPixmap(mark_pixmap(AVATAR, dpr=avatar.devicePixelRatioF() or 1.0))

    paint()
    on_theme_change(avatar, paint)
    return avatar


class _YourRow(QWidget):
    def __init__(self, message: ChatMessage) -> None:
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 12, 0, 0)
        bubble = QFrame()
        bubble.setProperty("bubble", "you")
        inner = QVBoxLayout(bubble)
        inner.setContentsMargins(16, 10, 16, 10)
        said = BubbleText(message.text, BUBBLE_WIDTH - 32)
        said.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        said.setAccessibleName("You said")
        inner.addWidget(said)
        bubble.setMaximumWidth(BUBBLE_WIDTH)
        layout.addStretch(1)
        layout.addWidget(bubble)


class _EvaRow(QWidget):
    """One of Eva's messages. Only the first of several in a row carries the mark and name."""

    command_chosen = Signal(str)

    def __init__(self, message: ChatMessage, *, leads: bool) -> None:
        super().__init__()
        self.leads = leads
        self._avatar: QLabel | None = None
        self._name: QLabel | None = None
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(12)
        margin = QWidget()  # keeps the text column straight without the mark
        margin.setFixedWidth(AVATAR)
        self._mark_box = QVBoxLayout(margin)
        self._mark_box.setContentsMargins(0, 0, 0, 0)
        self._mark_box.addStretch(1)
        self._layout.addWidget(margin)
        self._body = QVBoxLayout()
        self._body.setSpacing(6)
        text = ReplyView(message.text)
        text.command_chosen.connect(self.command_chosen)
        if message.done:
            line = QHBoxLayout()
            line.setSpacing(8)
            mark = IconLabel("check", role="success", size=18)
            mark.setObjectName("doneMark")
            mark.setAccessibleName("Done")
            line.addWidget(mark, 0, Qt.AlignmentFlag.AlignTop)
            line.addWidget(text, 1)
            self._body.addLayout(line)
        else:
            self._body.addWidget(text)
        if message.label:
            self._body.addWidget(label(message.label, demo=True))
        self._layout.addLayout(self._body, 1)
        self.show_header(leads)

    def show_header(self, shown: bool) -> None:
        if shown and self._avatar is None:
            self._avatar, self._name = _avatar(), label("Eva", author="eva")
            self._mark_box.insertWidget(0, self._avatar)
            self._body.insertWidget(0, self._name)
        if self._avatar is not None and self._name is not None:
            self._avatar.setVisible(shown)
            self._name.setVisible(shown)
        self._layout.setContentsMargins(0, 12 if shown else 0, 0, 0)
