"""Setting up Windows Hello and the recovery code, and using that code later.

The recovery code is on screen once, in one window that Windows leaves out of screenshots, and so
is the window it is typed in later. Eva never puts it on the clipboard, saves or logs it, and it
goes as soon as Eva locks or the window closes.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import IntEnum

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QGuiApplication,
    QHideEvent,
    QKeyEvent,
    QKeySequence,
    QResizeEvent,
    QShowEvent,
)
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from eva.core.application import CodeCheck, HelloStatus, IdentityState
from eva.desktop.ui.brand import app_icon
from eva.desktop.ui.controller import DesktopController, problem_text
from eva.desktop.ui.dialogs import Confirmation
from eva.desktop.ui.onboarding import point_row
from eva.desktop.ui.widgets import (
    IconLabel,
    button,
    clock_text,
    fit_window,
    restyle,
    scrolled,
    wrapped,
)

PREFERRED = QSize(560, 520)
FORGET_MS = 60_000  # how long a half-typed code stays while Windows doesn't say when it locks
UNWATCHED_WARNING = (
    "Windows isn't telling Eva when it locks, so Eva can't clear this window when you leave. Don't "
    "walk away with a code typed in. Eva clears it after a minute without typing."
)
SHORT = 440  # a dialog this short needs the room for its words, not for the picture on top
HELLO_POINTS = (
    (
        "shield_check",
        "Only you can approve",
        "Windows asks for your PIN, fingerprint or face before Eva approves, unlocks or resumes "
        "anything.",
    ),
    (
        "eye_off",
        "Eva never sees your PIN",
        "Windows asks for it and checks it. Eva gets only a signature that it can verify.",
    ),
    (
        "key",
        "Windows asks twice now",
        "Once to create Eva's key in Windows, and once to check that it works. It asks again "
        "when you confirm your recovery code.",
    ),
)
NOT_AVAILABLE = (
    "Windows Hello is not set up on this PC. In Windows, open Settings > Accounts > Sign-in "
    "options and set up a PIN. Then check again."
)
ANSWER_PROMPT = "Answer the Windows Hello prompt. It may be behind this window."
CODE_LEAD = (
    "If Windows Hello stops working, for example after a PIN reset, this code is the only other "
    "way to open your data. Eva shows it once and does not keep it."
)
REPLACE_LEAD = (
    "Your old code keeps working until you confirm this one. Then the old one stops, the key "
    "that encrypts your data changes too, and Eva deletes its copies from before upgrades, "
    "because the old key opens them."
)
CODE_NOTE = (
    "Write it on paper and keep it away from this PC. Anyone with this code and a copy of your "
    "data folder can read your data."
)
READY_TEXT = (
    "Windows Hello and your recovery code are set up. Eva starts locked from now on, and asks "
    "for Windows Hello before every approval."
)
AGAIN_TEXT = (
    "Windows Hello is set up again. Your recovery code still works. If someone else may have "
    "seen it, replace it in Privacy and security."
)
REPLACED_TEXT = "Your new recovery code works now. The old one no longer opens anything."
LATER_TEXT = (
    "Windows Hello is set up. You have no recovery code yet: without one, a PIN reset would leave "
    "your data closed for good. Eva keeps offering it."
)
FRESH_START = Confirmation(
    "Set your data aside and start fresh?",
    "Eva will close and move its files into a new folder beside its data folder. Nothing is "
    "deleted. Eva can open that data again only with its recovery code, or with the Windows "
    "account and Windows Hello that it was set up with. The next time you start Eva, it is like "
    "new.",
    "Set aside and close Eva",
    typed_word="fresh",
)


class Step(IntEnum):
    HELLO = 0
    CODE = 1
    COPY = 2
    DONE = 3


class _FittedDialog(QDialog):
    """A dialog whose body scrolls above a fixed footer, sized to the screen it opens on."""

    _want = PREFERRED

    def __init__(self, parent: QWidget | None, title: str) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setWindowIcon(app_icon())
        self.setAccessibleName(title)
        self.setMinimumWidth(460)
        self._fitted = False

    def fit_to(self, area: QRect) -> None:
        fit_window(self, area, self.sizeHint().expandedTo(self._want))

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        for halo in self.findChildren(QFrame, "StepIcon"):
            halo.setVisible(self.height() >= SHORT)

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        if not self._fitted:
            self._fitted = True
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is not None:
                self.fit_to(screen.availableGeometry())


def _step_page(icon_name: str, title: str) -> tuple[QWidget, QVBoxLayout]:
    page = QWidget()
    box = QVBoxLayout(page)
    box.setContentsMargins(0, 0, 4, 0)
    box.setSpacing(14)
    halo = QFrame()
    halo.setObjectName("StepIcon")
    halo.setProperty("halo", True)
    halo.setFixedSize(72, 72)  # the style rounds it by half of this
    ring = QVBoxLayout(halo)
    ring.setContentsMargins(0, 0, 0, 0)
    ring.addWidget(
        IconLabel(icon_name, role="accent_text", size=30), 0, Qt.AlignmentFlag.AlignCenter
    )
    box.addWidget(halo, 0, Qt.AlignmentFlag.AlignLeft)
    box.addWidget(wrapped(title, role="title"))
    return page, box


class SetupDialog(_FittedDialog):
    """Windows Hello, then the recovery code. ``start`` skips to the code when Hello is done."""

    def __init__(
        self,
        controller: DesktopController,
        parent: QWidget | None,
        *,
        start: Step = Step.HELLO,
    ) -> None:
        super().__init__(parent, "Set up Windows Hello" if start is Step.HELLO else "Recovery code")
        self._controller = controller
        self._start = start
        self._code = ""
        self._gone = False
        self._replacing = controller.identity is IdentityState.READY and start is Step.CODE
        self._stack = QStackedWidget()
        for page, name in (
            (self._hello_page(), "HelloStep"),
            (self._code_page(), "CodeStep"),
            (self._copy_page(), "CopyStep"),
            (self._done_page(), "DoneStep"),
        ):
            self._stack.addWidget(scrolled(page, name))
        self.status_label = wrapped("", role="small")
        self.status_label.setAccessibleDescription("Setup status")
        self.status_label.hide()
        self.second_button = button("Not now", kind="ghost")
        self.main_button = button("Set up Windows Hello", kind="primary")
        self.main_button.setDefault(True)
        self.second_button.clicked.connect(self._second)
        self.main_button.clicked.connect(self._main)
        footer = QHBoxLayout()
        footer.addStretch(1)
        footer.addWidget(self.second_button)
        footer.addWidget(self.main_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 22)
        layout.setSpacing(14)
        layout.addWidget(self._stack, 1)
        layout.addWidget(self.status_label)
        layout.addLayout(footer)
        controller.controls_changed.connect(self._controls)
        controller.asking_changed.connect(self._asking)
        self._go(start)

    # -- pages --------------------------------------------------------------------------------

    def _hello_page(self) -> QWidget:
        page, box = _step_page("shield_check", "Use Windows Hello with Eva")
        for point in HELLO_POINTS:
            box.addWidget(point_row(*point))
        box.addStretch(1)
        return page

    def _code_page(self) -> QWidget:
        page, box = _step_page("key", "Your recovery code")
        frame = QFrame()
        frame.setProperty("exact", True)
        inner = QVBoxLayout(frame)
        inner.setContentsMargins(16, 18, 16, 18)
        self.code_label = wrapped("", role="code")
        self.code_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.code_label.setAccessibleDescription("Recovery code")
        self.code_label.setFocusPolicy(Qt.FocusPolicy.StrongFocus)  # so a screen reader gets there
        inner.addWidget(self.code_label)
        box.addWidget(frame)  # above the explanation: never below the edge of a short window
        box.addWidget(wrapped(CODE_NOTE))
        self.code_lead = wrapped(REPLACE_LEAD if self._replacing else CODE_LEAD, role="muted")
        box.addWidget(self.code_lead)
        box.addStretch(1)
        return page

    def _copy_page(self) -> QWidget:
        page, box = _step_page("keyboard", "Check your copy")
        box.addWidget(
            wrapped(
                "Type the code from your paper. Capital letters and dashes don't matter.",
                role="muted",
            )
        )
        self.copy_input = _code_input()
        self.copy_input.returnPressed.connect(self._main)
        box.addWidget(self.copy_input)
        box.addStretch(1)
        return page

    def _done_page(self) -> QWidget:
        page, box = _step_page("check", "All set")
        self.done_label = wrapped("", role="muted")
        box.addWidget(self.done_label)
        self.copies = QFrame()
        self.copies.setProperty("banner", "warning")
        inner = QVBoxLayout(self.copies)
        inner.setContentsMargins(14, 12, 14, 12)
        inner.setSpacing(8)
        self.copies_label = wrapped("")
        self.delete_copies_button = button("Delete the copies now", kind="danger")
        self.delete_copies_button.clicked.connect(self._delete_copies)
        inner.addWidget(self.copies_label)
        inner.addWidget(self.delete_copies_button, 0, Qt.AlignmentFlag.AlignLeft)
        box.addWidget(self.copies)
        box.addStretch(1)
        return page

    # -- moving through it ----------------------------------------------------------------------

    def step(self) -> Step:
        return Step(self._stack.currentIndex())

    def _go(self, step: Step) -> None:
        self._stack.setCurrentIndex(step)
        self.say("")
        self.second_button.setVisible(step is not Step.DONE)
        self.main_button.setEnabled(True)
        if step is Step.HELLO:
            self._buttons("Set up Windows Hello", "Not now")
        elif step is Step.CODE:
            self._buttons("I wrote it down", "Cancel" if self._replacing else "Later")
            if not self._code:
                self._code = self._controller.new_recovery_code() or ""
            self.code_label.setText(self._code)
        elif step is Step.COPY:
            self._buttons("Confirm code", "Show it again")
            self.copy_input.setFocus()
        else:
            self._forget_code()
            self._buttons("Done", "")
        if step is not Step.CODE:
            self.code_label.setText("")

    def _buttons(self, main: str, second: str) -> None:
        self.main_button.setText(main)
        self.main_button.setAccessibleName(main)
        self.second_button.setText(second)
        self.second_button.setAccessibleName(second)

    def say(self, text: str, *, problem: bool = False) -> None:
        self.status_label.setText(text)
        self.status_label.setProperty("tone", "error" if problem else None)
        restyle(self.status_label)
        self.status_label.setVisible(bool(text))

    def _main(self) -> None:
        if not self.main_button.isEnabled():
            return
        step = self.step()
        if step is Step.HELLO:
            self._enrol()
        elif step is Step.CODE:
            self._go(Step.COPY)
        elif step is Step.COPY:
            self._confirm()
        else:
            self.accept()

    def _second(self) -> None:
        if self.step() is Step.COPY:
            self.copy_input.setText("")
            self._go(Step.CODE)
            return
        copies = self._controller.upgrade_copies() if self.step() is Step.CODE else 0
        if copies and not self._replacing:
            self._finish(LATER_TEXT)  # these must not go unmentioned
            return
        self.reject()

    def _enrol(self) -> None:
        if not self._controller.hello_available():
            self.say(NOT_AVAILABLE, problem=True)
            self._buttons("Check again", "Not now")
            return
        self.say(ANSWER_PROMPT)
        self.main_button.setEnabled(False)
        self._controller.enrol(self._enrolled)

    def _enrolled(self, result: bool | None, problem: str) -> None:
        if self._gone:
            return
        if not result:
            self._go(Step.HELLO)
            self.say(problem, problem=True)
        elif self._controller.identity is IdentityState.UNFINISHED:
            self._go(Step.CODE)
        else:
            self._finish(AGAIN_TEXT)

    def _confirm(self) -> None:
        typed = self.copy_input.text()
        if not self._code or not self._controller.recovery_code_copied(typed, self._code):
            self.say("That doesn't match the code. Compare your copy with it again.", problem=True)
            return
        self.say(ANSWER_PROMPT)
        self.main_button.setEnabled(False)
        self._controller.confirm_recovery_code(self._code, self._confirmed)

    def _confirmed(self, result: bool | None, problem: str) -> None:
        if self._gone:
            if result:
                self._controller.tell_code_change()
            return
        if not result:
            self.main_button.setEnabled(True)
            self.say(problem, problem=True)
            return
        self.copy_input.setText("")
        self._finish(REPLACED_TEXT if self._replacing else READY_TEXT)
        self._controller.code_change_told()

    def _finish(self, text: str) -> None:
        self.done_label.setText(text)
        count = self._controller.upgrade_copies()
        self.copies.setVisible(count > 0)
        if count:
            what = "a copy of your data" if count == 1 else f"{count} copies of your data"
            self.copies_label.setText(
                f"Eva kept {what} from before the upgrade. Someone at this PC could open it with "
                "the earlier version of Eva, without Windows Hello. Eva deletes it after 7 days."
            )
        self._go(Step.DONE)

    def _delete_copies(self) -> None:
        gone = self._controller.delete_upgrade_copies()
        self.delete_copies_button.setVisible(not gone)
        self.copies_label.setText(
            "Deleted. The earlier version of Eva can't open your data any more."
            if gone
            else "Eva could not delete every copy. Close other programs that use Eva's data "
            "folder, then try again."
        )

    def _asking(self, asking: bool) -> None:
        if not asking and self.status_label.text() == problem_text(HelloStatus.BUSY):
            self.say("")  # the prompt this was about has been answered

    # -- keeping the code private ----------------------------------------------------------------

    def _forget_code(self) -> None:
        self._code = ""
        self.code_label.setText("")
        self.copy_input.setText("")

    def _controls(self) -> None:
        # On the first step the lock may be the reason for being here, unless it also took away
        # the leave to set up: then this window can do nothing more.
        on_first = self.step() is Step.HELLO and self._controller.core.may_enrol
        if self._controller.locked and not on_first:
            self.reject()

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._controller.hide_from_capture(int(self.winId()))

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        if not event.spontaneous():
            self._gone = True
            self._forget_code()
            if self._start is Step.HELLO:
                self._controller.end_enrolment()


class RecoveryDialog(_FittedDialog):
    """Takes the recovery code: on the lock screen, and at start-up when Windows can't open the
    key. ``check`` counts every try; between wrong ones the owner may have to wait."""

    fresh_start = Signal()
    _want = QSize(520, 460)

    def __init__(
        self,
        parent: QWidget | None,
        *,
        lead: str,
        check: Callable[[str], CodeCheck] | None,
        wait: Callable[[], int] = lambda: 0,
        title: str = "Use your recovery code",
        hide_from_capture: Callable[[int], object] = lambda _window: None,
    ) -> None:
        super().__init__(parent, title)
        self._check = check
        self._wait = wait
        self._hide_from_capture = hide_from_capture
        self.code = ""  # the code that worked
        page, box = _step_page("key" if check else "alert", title)
        box.addWidget(wrapped(lead, role="muted"))
        self.unwatched_label = wrapped(UNWATCHED_WARNING, tone="warning")
        self.unwatched_label.setAccessibleDescription("Security warning")
        self.unwatched_label.hide()
        box.addWidget(self.unwatched_label)
        self.input = _code_input()
        self.input.setVisible(check is not None)
        self.input.returnPressed.connect(self._try)
        box.addWidget(self.input)
        self.status_label = wrapped("", tone="error")
        self.status_label.setAccessibleDescription("Recovery result")
        self.status_label.hide()
        box.addWidget(self.status_label)
        box.addStretch(1)
        self.fresh_button = button(
            "I don't have the code" if check else "Start fresh", kind="ghost"
        )
        self.cancel_button = button("Cancel" if parent else "Close Eva")
        self.continue_button = button("Continue", kind="primary")
        self.continue_button.setVisible(check is not None)
        self.continue_button.setDefault(check is not None)
        self.fresh_button.setAutoDefault(False)
        self.fresh_button.clicked.connect(self.fresh_start)
        self.cancel_button.clicked.connect(self.reject)
        self.continue_button.clicked.connect(self._try)
        footer = QHBoxLayout()
        footer.addWidget(self.fresh_button)
        footer.addStretch(1)
        footer.addWidget(self.cancel_button)
        footer.addWidget(self.continue_button)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 22)
        layout.setSpacing(14)
        layout.addWidget(scrolled(page, "RecoveryBody"), 1)
        layout.addLayout(footer)
        self._forget_timer = QTimer(self)
        self._forget_timer.setSingleShot(True)
        self._forget_timer.setInterval(FORGET_MS)
        self._forget_timer.timeout.connect(self.forget)
        self.input.textChanged.connect(self._typed)
        self._watched = True
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._sync_wait)
        self._sync_wait()

    def _try(self) -> None:
        if self._check is None or not self.continue_button.isEnabled():
            return
        text = self.input.text()
        if len("".join(c for c in text if c.isalnum())) != 26:
            self._say("A recovery code has 26 letters and digits. Check what you typed.")
            return
        result = self._check(text)
        if result.ok:
            self.code = text
            self.input.setText("")
            self.accept()
            return
        self._say("That is not the recovery code. Check each group against your paper.")
        self._sync_wait()

    def _say(self, text: str) -> None:
        self.status_label.setText(text)
        self.status_label.setVisible(bool(text))

    def set_watched(self, watched: bool) -> None:
        """While Windows doesn't say when it locks, a code left half typed goes by itself."""
        self._watched = watched
        self.unwatched_label.setVisible(not watched and self._check is not None)
        self._typed(self.input.text())

    def _typed(self, text: str) -> None:
        if text and not self._watched:
            self._forget_timer.start()  # again with every key
        else:
            self._forget_timer.stop()

    def forget(self) -> None:
        """Windows locked: what was typed so far must not wait on the screen."""
        self.input.setText("")

    def _sync_wait(self) -> None:
        left = self._wait() if self._check is not None else 0
        self.continue_button.setEnabled(left == 0)
        if left:
            self._say(
                f"Too many wrong codes. You can try again in {clock_text(left)}. Closing Eva "
                "starts the wait again."
            )
            self._timer.start()
        elif self._timer.isActive():
            self._timer.stop()
            self._say("")

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt override
        super().showEvent(event)
        self._hide_from_capture(int(self.winId()))

    def hideEvent(self, event: QHideEvent) -> None:  # noqa: N802 - Qt override
        super().hideEvent(event)
        if not event.spontaneous():
            self._timer.stop()
            self.forget()


class _CodeField(QLineEdit):
    """Takes a paste but gives nothing back: Windows can keep a history of its clipboard."""

    def __init__(self) -> None:
        super().__init__()
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.setDragEnabled(False)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 - Qt override
        keys = QKeySequence.StandardKey
        if event.matches(keys.Copy) or event.matches(keys.Cut):
            event.accept()
            return
        super().keyPressEvent(event)


def _code_input() -> QLineEdit:
    field = _CodeField()
    field.setAccessibleName("Recovery code")
    field.setPlaceholderText("XXXXX-XXXXX-XXXXX-XXXXX-XXXXXX")
    field.setMaxLength(64)
    field.setProperty("role", "codeInput")
    return field
