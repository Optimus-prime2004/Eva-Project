"""Home: the conversation, around Eva's core. A greeting and suggestions until the first message,
then a plain-text transcript under a smaller core that shows what Eva is doing and says. The
composer floats at the bottom. Nothing here renders markup."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime
from zoneinfo import ZoneInfo

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QKeyEvent, QResizeEvent, QTextCursor
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from eva.core.application import RequestView, message_length
from eva.core.domain.models import ReminderState
from eva.desktop.ui.brand import mark_pixmap
from eva.desktop.ui.captions import Captions, TalkButton
from eva.desktop.ui.controller import ChatMessage, DesktopController
from eva.desktop.ui.diff_view import ChangeDialog
from eva.desktop.ui.drafts import HeldDraft, SavedTextBar, limit_text
from eva.desktop.ui.orb import Orb, OrbState
from eva.desktop.ui.replies import ReplyView, editable_part
from eva.desktop.ui.tools_desk import Change, Found
from eva.desktop.ui.widgets import (
    ElidedLabel,
    FlowLayout,
    IconButton,
    IconLabel,
    WrappedLabel,
    button,
    clear_layout,
    clock_text,
    label,
    on_theme_change,
    plain_tooltip,
    restyle,
    shadow,
    wrapped,
)

COLUMN = 760  # reading width of the conversation
BUBBLE_WIDTH = int(COLUMN * 0.78)
AVATAR = 28
INPUT_PADDING = 12
MAX_LINES = 6  # the composer grows to this many lines, then scrolls
SHORT_PAGE = 340  # px: below this the page keeps to what is needed to talk to Eva
# px above, between and below the parts at the bottom; a short page needs the room for text.
DOCK, DOCK_SHORT = (4, 8, 16), (0, 4, 4)
NARROW_PAGE = 480
CORE = (112, 340)  # px: the smallest and the largest welcome core
STAGE_CORE = 128  # above the conversation
STAGE_PAGE = 600  # px: a shorter page gives the conversation that room instead
TRANSCRIPT_ROOM = 48  # px the composer leaves for the conversation when it grows
# Only what this build can really do. Translation is demo data, so it is not suggested.
SUGGESTIONS = (
    ("clock", "Remind me to stretch in 10 minutes"),
    ("bell", "Remind me to call the bank at 5 pm"),
    ("sun", "Remind me to water the plants tomorrow at 9 am"),
    ("sparkle", "What can you do?"),
)
SUBLINE = "I set reminders on this PC and ask before I act. Nothing you type leaves this computer."
CHECK_WORDS = "Check what Eva heard, then send it."
SHORTCUT_HINT = "Enter to send. Shift+Enter for a new line."
TEMPORARY_HINT = "Temporary conversation: Eva neither uses nor saves memories."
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


PRIVATE_TITLE = "Hidden in Private mode"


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
        self._max_lines = MAX_LINES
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

    def fit_into(self, height: int) -> None:
        """Grow to no more lines than ``height`` has room for, and never less than one."""
        lines = (height - INPUT_PADDING) // self.fontMetrics().lineSpacing()
        self._max_lines = max(1, min(MAX_LINES, lines))
        self._fit()
        self.ensureCursorVisible()

    def _fit(self) -> None:
        needed = round(self.document().size().height())
        lines = max(1, min(self._max_lines, needed))
        line = self.fontMetrics().lineSpacing()
        self.setFixedHeight(lines * line + INPUT_PADDING)
        # A scrollbar only once the box stops growing; before that it is just a stray bar.
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
            if needed > self._max_lines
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
        self.text_label = ElidedLabel()
        self.countdown_label = label("", role="small")
        self.review_button = button("Review", name="Review the waiting request")
        self.review_button.clicked.connect(self._review)
        row.addWidget(self.text_label, 1)
        row.addWidget(self.countdown_label)
        row.addWidget(self.review_button)
        self._request_id: str | None = None
        self._views: list[RequestView] = []
        self._brief = False

    def set_brief(self, brief: bool) -> None:
        """In a narrow window the request itself matters most: the top bar says it is waiting."""
        if brief != self._brief:
            self._brief = brief
            self.show_views(self._views)

    def show_views(self, views: list[RequestView]) -> None:
        self._views = views
        if not views:
            self._request_id = None
            self.hide()
            return
        first = views[0]
        self._request_id = first.id
        more = f" and {len(views) - 1} more" if len(views) > 1 else ""
        what, left = f"{first.title.rstrip('?')}{more}", clock_text(first.seconds_left)
        self.text_label.setText(what if self._brief else f"Waiting for your approval: {what}")
        self.countdown_label.setText(left if self._brief else f"Expires in {left}")
        self.countdown_label.setAccessibleName(f"Expires in {left}")
        self.show()

    def _review(self) -> None:
        if self._request_id is not None:
            self.review.emit(self._request_id)


class ConversationPage(QWidget):
    review_requested = Signal(str)
    voice_setup_requested = Signal()
    compose_requested = Signal(object)  # a message to change in its own window
    opened_file = Signal()  # messages are about it now: back to the message box

    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        self._shown = 0
        self._greeted: tuple[date, int] | None = None
        self._hidden_upto: int | None = None  # rows before this index are hidden (paused)
        self._remark = ""  # about the microphone or a voice, until the next change
        self.show_change: Callable[[Change], None] = self._show_change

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
        self.hidden_note = wrapped(HIDDEN_CONVERSATION, role="small")
        self.hidden_note.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.hidden_note.hide()
        column.addWidget(self.hidden_note)
        self._lines = QVBoxLayout()
        self._lines.setSpacing(10)
        column.addLayout(self._lines)
        self.live = _LiveRow()
        column.addWidget(self.live)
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
        # Without this Qt keeps 70 px for it and squeezes the message box instead.
        self.transcript_scroll.setMinimumHeight(1)
        # Follow new messages. The range grows only after word-wrapped lines are laid out, so
        # scrolling happens on rangeChanged, not right after the message is added.
        self._follow = False
        bar = self.transcript_scroll.verticalScrollBar()
        bar.rangeChanged.connect(self._range_changed)
        bar.actionTriggered.connect(self._user_scrolled)

        # Composer.
        self.input = PromptEdit()
        self.draft = HeldDraft(self.input)
        self.saved_bar = SavedTextBar(self.draft, self.input.setFocus)
        self.draft.changed = self._saved_changed
        self.input.submitted.connect(self._send)
        self.input.textChanged.connect(self._text_changed)
        self.input.installEventFilter(self)
        self.clear_button = IconButton("close", "Clear the message")
        self.clear_button.clicked.connect(self._clear)
        self.talk_button = TalkButton(controller)
        self.talk_button.set_up.connect(self.voice_setup_requested)
        self.screen_button = IconButton("pick", "Pick a part of the screen for Eva to read")
        self.screen_button.clicked.connect(controller.tools.read_screen)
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
        entry.addWidget(self.screen_button, 0, Qt.AlignmentFlag.AlignBottom)
        entry.addWidget(self.talk_button, 0, Qt.AlignmentFlag.AlignBottom)
        entry.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignBottom)
        shadow(self.composer, blur=32, offset=8)

        self.pending_strip = PendingStrip()
        self.pending_strip.review.connect(self.review_requested)
        self.shortcut_hint = label(SHORTCUT_HINT, role="caption")
        self.hint = label("", role="caption")
        self.hint.setAccessibleDescription("Conversation status")
        self.hint_row = QWidget()
        hints = QHBoxLayout(self.hint_row)
        hints.setContentsMargins(6, 0, 6, 0)
        self.shortcut_icon = IconLabel("keyboard", size=14)
        hints.addWidget(self.shortcut_icon)
        hints.addWidget(self.shortcut_hint)
        hints.addStretch(1)
        self.temporary_button = button("Temporary", kind="ghost")
        self.temporary_button.setCheckable(True)
        self.temporary_button.setToolTip(TEMPORARY_HINT)
        self.temporary_button.clicked.connect(self._choose_temporary)
        hints.addWidget(self.temporary_button)
        hints.addWidget(self.hint)

        self.dock = QWidget()
        self.dock.setMaximumWidth(COLUMN)
        self._dock_box = dock_box = QVBoxLayout(self.dock)
        dock_box.addWidget(self.pending_strip)
        dock_box.addWidget(self.saved_bar)
        dock_box.addWidget(self._build_about())
        dock_box.addWidget(self.composer)
        dock_box.addWidget(self.hint_row)
        bottom = QHBoxLayout()
        bottom.addStretch(1)
        bottom.addWidget(self.dock, 100)
        bottom.addStretch(1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_stage())
        layout.addWidget(self.transcript_scroll, 1)
        layout.addLayout(bottom)

        controller.conversation_changed.connect(self._render)
        controller.conversation_reset.connect(self._forget_draft)
        controller.approvals_changed.connect(self._refresh_pending)
        controller.ticked.connect(self._refresh_pending)
        controller.ticked.connect(self._hour_changed)
        controller.presence_changed.connect(self._presence)
        controller.answer_changed.connect(self._answer)
        controller.note_changed.connect(self._answer_note)
        controller.voice.caption.connect(self.captions.show_caption)
        controller.voice.sound.connect(self._loud)
        controller.voice_problem.connect(self._say_remark)
        controller.controls_changed.connect(self._sync_controls)
        controller.reminders_changed.connect(self._refresh_coming_up)
        controller.settings_changed.connect(self._setting_changed)
        controller.identity_changed.connect(self._refresh_coming_up)
        controller.workspace_changed.connect(self._refresh_about)
        controller.controls_changed.connect(self._refresh_about)
        self.screen_button.setVisible(controller.tools.may_read_screen)
        self._text_changed()
        self._refresh_pending()
        self._sync_controls()
        self.refresh_greeting()

    # -- construction ---------------------------------------------------------------------

    def _build_stage(self) -> QWidget:
        """The core above a conversation: what Eva is doing, and the words it says."""
        self.stage = QWidget()
        box = QVBoxLayout(self.stage)
        box.setContentsMargins(24, 10, 24, 0)
        box.setSpacing(2)
        self.stage_orb = Orb(STAGE_CORE, reduce_motion=self._controller.reduce_motion)
        self.stage_orb.set_state(self._controller.presence)
        box.addWidget(self.stage_orb, 0, Qt.AlignmentFlag.AlignHCenter)
        self.captions = Captions()
        self.captions.setMaximumWidth(COLUMN)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.captions, 100)
        row.addStretch(1)
        box.addLayout(row)
        self.stage.hide()
        return self.stage

    def _build_about(self) -> QWidget:
        """Which file, or text from the screen, messages are about: that decides what a model
        gets to read, so it always shows."""
        self.about = QWidget()
        row = QHBoxLayout(self.about)
        row.setContentsMargins(6, 0, 0, 0)
        row.addWidget(IconLabel("file", role="accent_text", size=16))
        self.about_label = ElidedLabel("")
        self.about_label.setAccessibleDescription("What your messages are about")
        row.addWidget(self.about_label, 1)
        self.about_close = button("Close", name="Stop using this file", kind="ghost")
        self.about_close.clicked.connect(self._controller.detach)
        row.addWidget(self.about_close)
        self.about.hide()
        return self.about

    def _refresh_about(self) -> None:
        attached = self._controller.attached
        self.about.setVisible(attached is not None)
        if attached is not None:
            self.about_label.setText(f"About {attached.name}")
        self.fit()

    def _build_hero(self) -> QWidget:
        hero = QWidget()
        box = QVBoxLayout(hero)
        box.setContentsMargins(0, 0, 0, 8)
        box.setSpacing(6)
        self.hero_orb = Orb(CORE[0], reduce_motion=self._controller.reduce_motion)
        self.hero_orb.set_state(self._controller.presence)
        box.addWidget(self.hero_orb, 0, Qt.AlignmentFlag.AlignHCenter)
        self.greeting_label = wrapped("", role="display")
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
        name = None if self._controller.private else self._controller.display_name()
        self.greeting_label.setText(greeting(now, name))
        left, c = None, self._controller
        if not (c.paused or c.locked or c.needs_setup):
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

    def cores(self) -> tuple[Orb, Orb]:
        return self.hero_orb, self.stage_orb

    def check_words(self, text: str) -> None:
        """Eva isn't sure what it heard: the words wait in the message box for the owner."""
        self.draft.offer(text)
        self._say_remark(CHECK_WORDS)
        self.input.setFocus()

    # -- reactions --------------------------------------------------------------------------

    def _send(self) -> None:
        text = self.input.text()
        if not text.strip() or message_length(text) > self._controller.core.max_input:
            return
        self.input.setText("")
        self._controller.send(text)

    def _clear(self) -> None:
        self.input.clear()
        self.input.setFocus()

    def _text_changed(self) -> None:
        has_text = bool(self.input.text())
        length = message_length(self.input.text())
        self._remark = ""
        self.clear_button.setVisible(has_text)
        self.send_button.setEnabled(0 < length <= self._controller.core.max_input)
        self._sync_hint()
        if has_text:
            self._controller.touch()

    def _sync_hint(self) -> None:
        """What stops a message from being sent, or that Eva waits for an answer."""
        length = message_length(self.input.text())
        most = self._controller.core.max_input
        too_long = length > most
        if too_long:
            text = limit_text(length, most)
        elif self._remark:
            text = self._remark
        else:
            waiting = self._controller.core.awaiting_answer
            text = "Eva is waiting for your answer." if waiting else ""
        if text != self.hint.text():
            self.hint.setText(text)
            self.hint.setProperty("tone", "error" if too_long else None)
            restyle(self.hint)
            self.fit()

    def _say_remark(self, text: str) -> None:
        self._remark = text
        self._sync_hint()

    def _presence(self, state: OrbState) -> None:
        for core in self.cores():
            core.set_state(state)
        if state is OrbState.LISTENING and self._remark:
            self._say_remark("")

    def _loud(self, bands: list[float]) -> None:
        for core in self.cores():
            core.set_sound(bands)

    def _answer(self, text: str) -> None:
        self.live.show_text(text)
        self._live_changed()

    def _answer_note(self, note: str) -> None:
        self.live.show_note(note)
        self._live_changed()

    def _live_changed(self) -> None:
        bar = self.transcript_scroll.verticalScrollBar()
        self._follow = self._follow or bar.value() >= bar.maximum()

    def _choose_temporary(self, on: bool) -> None:
        """Only before a conversation starts; what is typed so far stays."""
        text = self.input.text()
        self._controller.new_conversation(temporary=on)
        self.input.setText(text)
        self.input.setFocus()

    def _sync_temporary(self) -> None:
        on, started = self._controller.temporary, bool(self._controller.messages)
        self.temporary_button.setChecked(on)
        self.temporary_button.setText("Temporary: on" if on else "Temporary")
        self.temporary_button.setAccessibleName("Temporary conversation")
        self.temporary_button.setAccessibleDescription(TEMPORARY_HINT)
        self.temporary_button.setHidden(started or self._controller.paused)
        self.shortcut_hint.setText(TEMPORARY_HINT if on and started else SHORTCUT_HINT)

    def _saved_changed(self) -> None:
        self.saved_bar.sync()
        self.fit()

    def fit(self) -> None:
        """Share a short or narrow page: the message box always keeps a full line, then come
        the request waiting for approval, the earlier unsent text and the conversation."""
        short = self.height() < SHORT_PAGE
        bar = self.transcript_scroll.verticalScrollBar()
        said = bool(self.hint.text())
        waiting = not self.pending_strip.isHidden()
        self.pending_strip.set_brief(self.width() < NARROW_PAGE)
        self.hero_orb.setVisible(not short)
        self._show_stage()
        above, between, below = DOCK_SHORT if short else DOCK
        self._dock_box.setContentsMargins(24, above, 24, below)
        self._dock_box.setSpacing(between)
        self.saved_bar.set_room(not (short and waiting))
        self._sync_temporary()
        self.hint_row.setVisible(said or not short)
        shown = [w for w in (self.hint, self.temporary_button) if not w.isHidden()]
        needed = sum(w.sizeHint().width() for w in (*shown, self.shortcut_hint)) + 90
        for part in (self.shortcut_icon, self.shortcut_hint):
            part.setVisible(self.width() >= needed)
        inside = self.width() - 2 * 24 - bar.sizeHint().width()
        for chip in self.suggestion_buttons:  # one that does not fit would be cut off
            chip.setVisible(chip.sizeHint().width() <= inside)
        rows = (self.pending_strip, self.saved_bar, self.about, self.hint_row)
        parts = [p for p in rows if not p.isHidden()]
        around = above + below + 16 + sum(p.sizeHint().height() + between for p in parts)
        stage = 0 if self.stage.isHidden() else self.stage.sizeHint().height()
        self.input.fit_into(self.height() - around - stage - TRANSCRIPT_ROOM)
        self._fit_core(self.height() - around - self.composer.sizeHint().height())

    def _fit_core(self, height: int) -> None:
        """The welcome's core takes what the greeting and the suggestions leave of ``height``."""
        inside = self.hero.layout()
        if self.hero.isHidden() or inside is None:
            return
        width = min(self.width(), COLUMN) - 2 * 24
        others = inside.heightForWidth(width) - self.hero_orb.height()
        self.hero_orb.set_size(max(CORE[0], min(CORE[1], height - others - 28 - 16 - 2 * 18)))

    def _show_stage(self) -> None:
        centre = self._controller.setting("ui.layout") != "workspace"
        self.stage.setVisible(
            centre and bool(self._controller.messages) and self.height() >= STAGE_PAGE
        )

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self.fit()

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
        self.draft.follow(paused=paused, locked=self._controller.locked)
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
        self._sync_hint()  # pause, lock and stop drop an open question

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
        was_hidden = self.pending_strip.isHidden()
        self.pending_strip.show_views(self._controller.pending())
        if self.pending_strip.isHidden() is not was_hidden:
            self.fit()

    def _setting_changed(self, key: str) -> None:
        self.refresh_greeting()
        if key in ("*", "ui.layout"):
            self.fit()
        if key in ("*", "screen.on"):
            self.screen_button.setVisible(self._controller.tools.may_read_screen)
        if key.startswith("ai."):  # a model takes longer messages than the rules do
            self._text_changed()

    def _refresh_coming_up(self) -> None:
        self._fill_coming_up()
        self.fit()

    def _fill_coming_up(self) -> None:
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
            if self._controller.private:
                title = PRIVATE_TITLE
            else:
                title = reminder.title if not reminder.hidden else HIDDEN_TITLE
            row.addWidget(ElidedLabel(title))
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
        self._show_stage()
        if not messages:
            self.refresh_greeting()
        if not messages or self._shown == 0:  # it was cleared, or has just begun
            self.fit()
        for index in range(self._shown, len(messages)):
            message = messages[index]
            if message.author == "you":
                self._lines.addWidget(_YourRow(message))
                continue
            leads = index == 0 or messages[index - 1].author != "eva"
            row = _EvaRow(message, leads=leads or index == self._hidden_upto)
            row.command_chosen.connect(self.suggest)
            row.save_requested.connect(lambda r=row, m=message: r.saved(self._save(m)))
            row.compare_requested.connect(lambda code, r=row, m=message: self._compare(code, m, r))
            row.file_chosen.connect(lambda found, r=row: self._open_found(found, r))
            row.source_chosen.connect(self._controller.tools.open_source)
            row.compose_chosen.connect(self.compose_requested)
            self._lines.addWidget(row)
        self._shown = len(messages)
        self._sync_hint()
        self._follow = True
        bar = self.transcript_scroll.verticalScrollBar()
        bar.setValue(bar.maximum())

    def _save(self, message: ChatMessage) -> tuple[bool, str]:
        if message.plan is not None:
            return self._controller.tools.save(message.plan)
        return self._controller.remember(message.memory or "", message.project)

    def _compare(self, code: str, message: ChatMessage, row: _EvaRow) -> None:
        if message.file is None:
            return
        change = self._controller.tools.prepare(code, *message.file)
        if isinstance(change, str):
            row.saved((False, change))
            return
        self.show_change(change)

    def _open_found(self, found: Found, row: _EvaRow) -> None:
        def done(problem: str) -> None:
            if not problem:
                self.opened_file.emit()
            elif isValid(row):  # a new conversation may have taken it away
                row.saved((False, problem))

        self._controller.attach(found.workspace_id, found.path, done)

    def _show_change(self, change: Change) -> None:
        dialog = ChangeDialog(
            self, change.path, change.summary, change.lines,
            lambda: self._controller.tools.ask_change(change), change.problem,
        )  # fmt: skip
        self._controller.controls_changed.connect(dialog.reject)  # Lock and Pause close it
        dialog.finished.connect(dialog.deleteLater)
        dialog.open()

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
        said.setAccessibleDescription("You said")
        inner.addWidget(said)
        bubble.setMaximumWidth(BUBBLE_WIDTH)
        layout.addStretch(1)
        layout.addWidget(bubble)


class _LiveRow(QWidget):
    """The answer a model is still writing, or what the wait is for."""

    def __init__(self) -> None:
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(AVATAR + 12, 0, 0, 0)
        box = QVBoxLayout()
        box.setSpacing(4)
        self.note = label("", role="small")
        self.text = wrapped("")
        self.text.setAccessibleDescription("Eva is writing")
        for part in (self.note, self.text):
            part.hide()
            box.addWidget(part)
        row.addLayout(box, 1)
        self.hide()

    def show_text(self, text: str) -> None:
        self.text.setText(text)
        self._sync()

    def show_note(self, note: str) -> None:
        self.note.setText(note)
        self._sync()

    def _sync(self) -> None:
        for part in (self.note, self.text):
            part.setVisible(bool(part.text()))
        self.setVisible(bool(self.note.text() or self.text.text()))


class _EvaRow(QWidget):
    """One of Eva's messages. Only the first of several in a row carries the mark and name."""

    command_chosen = Signal(str)
    compare_requested = Signal(str)
    save_requested = Signal()
    file_chosen = Signal(object)
    source_chosen = Signal(str)
    compose_chosen = Signal(object)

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
        text = ReplyView(message.text, compare=message.file is not None)
        text.command_chosen.connect(self.command_chosen)
        text.compare_requested.connect(self.compare_requested)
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
        if message.link:
            self._body.addLayout(self._source(message.link))
        if message.compose is not None:
            draft = message.compose
            change = button("Change it in a window", kind="ghost")
            change.clicked.connect(lambda: self.compose_chosen.emit(draft))
            self._body.addWidget(change, 0, Qt.AlignmentFlag.AlignLeft)
        self._saved = label("", role="small")
        self._saved.hide()
        self._save: QPushButton | None = None
        for found in message.found:
            self._body.addWidget(self._file_row(found))
        if message.memory or message.plan:
            name = f"Save to memory: {message.memory}" if message.memory else "Save to the planner"
            self._save = button("Save", name=name)
            self._save.clicked.connect(self.save_requested)
            line = QHBoxLayout()
            line.addWidget(self._save)
            line.addStretch(0)
            line.addWidget(self._saved, 1)
            self._body.addLayout(line)
        else:
            self._body.addWidget(self._saved)
        self._layout.addLayout(self._body, 1)
        self.show_header(leads)

    def _source(self, link: str) -> QHBoxLayout:
        line = QHBoxLayout()
        address = ElidedLabel(link)
        go = button("Open the source", name=f"Open the source: {link}", kind="ghost")
        go.setToolTip("Opens it in your browser, after your approval")
        go.clicked.connect(lambda: self.source_chosen.emit(link))
        line.addWidget(address, 1)
        line.addWidget(go)
        return line

    def _file_row(self, found: Found) -> QWidget:
        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(IconLabel("file", role="accent_text", size=16))
        path = ElidedLabel(found.path)
        path.setToolTip(plain_tooltip(f"{found.workspace}: {found.path}"))
        row.addWidget(path, 1)
        row.addWidget(label(found.note or found.workspace, role="small"))
        ask = button("Ask about it", name=f"Ask about {found.path}", kind="ghost")
        ask.clicked.connect(lambda: self.file_chosen.emit(found))
        row.addWidget(ask)
        return holder

    def saved(self, outcome: tuple[bool, str]) -> None:
        done, text = outcome
        self._saved.setText(text)
        self._saved.show()
        if self._save is not None and done:
            self._save.hide()

    def show_header(self, shown: bool) -> None:
        if shown and self._avatar is None:
            self._avatar, self._name = _avatar(), label("Eva", author="eva")
            self._mark_box.insertWidget(0, self._avatar)
            self._body.insertWidget(0, self._name)
        if self._avatar is not None and self._name is not None:
            self._avatar.setVisible(shown)
            self._name.setVisible(shown)
        self._layout.setContentsMargins(0, 12 if shown else 0, 0, 0)
