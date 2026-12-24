"""What the owner sees and does with Windows Hello, on a normal folder. Hello is a software
stand-in with a real RSA key (tests/owner.py): no test here shows a Windows prompt."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QAccessible, QKeySequence
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit, QWidget
from pytestqt.qtbot import QtBot

from eva.core.application import EvaCore, HelloStatus, IdentityState
from eva.core.clock import ManualClock
from eva.desktop.ui.approval_window import ApprovalWindow
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.identity_dialogs import RecoveryDialog, SetupDialog, Step
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.onboarding import CONTROL_POINTS
from eva.desktop.ui.theme import install_theme
from tests.helpers import T0, Env, make_env
from tests.owner import CREDENTIAL, FakeHello, core_for, owned, rsa_key

LEFT = Qt.MouseButton.LeftButton


@dataclass
class App:
    env: Env
    clock: ManualClock
    core: EvaCore
    hello: FakeHello
    controller: DesktopController
    window: MainWindow
    code: str = ""

    def say(self, qtbot: QtBot, text: str = "remind me to call the bank at 5 pm") -> None:
        self.window.home.input.setText(text)
        qtbot.keyClick(self.window.home.input, "\r")

    def approval(self, qtbot: QtBot) -> ApprovalWindow:
        self.say(qtbot)
        (window,) = self.window.approval_windows()
        qtbot.waitUntil(window.approve_button.isEnabled, timeout=2500)
        return window

    def last_reply(self) -> str:
        return [m.text for m in self.controller.messages if m.author == "eva"][-1]


Start = Callable[..., App]


@pytest.fixture
def start(qtbot: QtBot, tmp_path: Path) -> Iterator[Start]:
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    install_theme(app, load_fonts(), mode="dark")
    running: list[App] = []

    def begin(
        *, enrolled: bool = True, code: bool = True, locked: bool = False, onboarded: bool = True
    ) -> App:
        text = ""
        if enrolled:
            found = owned(tmp_path, code=code)
            env, clock, core, text = found.env, found.clock, found.core, found.code
            hello = FakeHello(keys={CREDENTIAL: rsa_key()}, next_key=1)
        else:
            env, clock, hello = make_env(tmp_path, demo=False), ManualClock(T0), FakeHello()
            core = core_for(env, clock)
        core.settings.set("ui.onboarded", onboarded)
        if locked:
            core.lock()
        controller = DesktopController(core, reduce_motion=True, hello=hello)
        window = MainWindow(controller)
        qtbot.addWidget(window)
        window.resize(1280, 820)
        window.show()
        controller.startup()
        running.append(App(env, clock, core, hello, controller, window, text))
        return running[-1]

    yield begin
    for item in running:
        item.controller.shutdown()
        item.window.close_all_popups()
        item.window.close()
        item.window.deleteLater()
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def _text(widget: object) -> str:
    assert hasattr(widget, "findChildren")
    labels = widget.findChildren(QLabel)
    return " ".join(x.text() for x in labels if x.isVisible())


# -- approving --------------------------------------------------------------------------------


def test_approving_asks_windows_and_only_then_creates(start: Start, qtbot: QtBot) -> None:
    app = start()
    app.hello.hold = True
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    assert app.hello.prompts == ["sign"]
    assert app.core.reminders() == []  # the click alone approves nothing
    assert window.isVisible() and not window.approve_button.isEnabled()
    assert window.deny_button.isEnabled()  # saying no never waits for Windows
    assert app.window.asking_banner.isVisible()
    app.hello.answer_now()
    assert len(app.core.reminders()) == 1
    assert not window.isVisible() and not app.window.asking_banner.isVisible()


@pytest.mark.parametrize("answer", [HelloStatus.CANCELED, HelloStatus.BLOCKED, HelloStatus.FAILED])
@pytest.mark.parametrize("at_once", [True, False])  # at once: Windows could not even ask
def test_a_prompt_that_is_not_a_yes_cancels_the_request(
    start: Start, qtbot: QtBot, answer: HelloStatus, at_once: bool
) -> None:
    app = start()
    app.hello.answer, app.hello.hold = answer, not at_once
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    if not at_once:
        app.hello.answer_now()
    assert "Answer the Windows Hello prompt" not in _text(window)
    assert app.core.reminders() == [] and app.controller.pending() == []
    assert window.isVisible() and "canceled" in _text(window)
    assert "canceled" in app.last_reply()
    assert window.deny_button.isEnabled() and window.deny_button.text() == "Close"
    qtbot.mouseClick(window.deny_button, LEFT)
    assert not window.isVisible()


@pytest.mark.parametrize("how", ["deny", "close", "expire", "pause", "lock", "windows lock"])
def test_a_late_yes_counts_for_nothing(start: Start, qtbot: QtBot, how: str) -> None:
    # Windows gives no way to take a prompt back, so it can be answered after the request ended.
    app = start()
    app.hello.hold = True
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    if how == "deny":
        qtbot.mouseClick(window.deny_button, LEFT)
    elif how == "close":
        window.close()
    elif how == "expire":
        app.clock.advance(180)
        app.controller.tick()
    elif how == "pause":
        app.controller.toggle_pause()
    elif how == "lock":
        app.controller.lock()
    else:
        app.controller.lock_with_windows()
    assert app.controller.pending() == []
    app.hello.answer_now()
    app.hello.hold = False
    if app.controller.locked:
        app.controller.unlock()
    assert app.core.reminders() == []


def test_a_second_approval_waits_its_turn(start: Start, qtbot: QtBot) -> None:
    app = start()
    app.hello.hold = True
    first = app.approval(qtbot)
    app.say(qtbot, "remind me to stretch in 10 minutes")
    second = next(w for w in app.window.approval_windows() if w is not first)
    qtbot.waitUntil(second.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(first.approve_button, LEFT)
    qtbot.mouseClick(second.approve_button, LEFT)
    assert app.hello.prompts == ["sign"]
    assert second.approve_button.isEnabled() and second.isVisible()
    app.hello.answer_now()
    (reminder,) = app.core.reminders()
    assert "bank" in reminder.title.lower()
    qtbot.mouseClick(second.approve_button, LEFT)
    app.hello.answer_now()
    assert len(app.core.reminders()) == 2


def test_the_prompt_belongs_to_a_window_of_evas(start: Start, qtbot: QtBot) -> None:
    app = start()
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    assert app.hello.windows[0] in (int(window.winId()), int(app.window.winId()))


# -- the lock screen --------------------------------------------------------------------------


def test_unlocking_needs_windows_hello(start: Start, qtbot: QtBot) -> None:
    app = start(locked=True)
    page = app.window.lock_page
    assert app.window.is_content_hidden()
    assert page.unlock_button.text() == "Unlock with Windows Hello"
    app.hello.answer = HelloStatus.CANCELED
    qtbot.mouseClick(page.unlock_button, LEFT)
    assert app.controller.locked and page.status.isVisible()
    app.hello.answer = HelloStatus.OK
    qtbot.mouseClick(page.unlock_button, LEFT)
    assert not app.controller.locked and not app.window.is_content_hidden()
    assert app.hello.prompts == ["sign", "sign"]


def test_resume_needs_windows_hello_and_pause_does_not(start: Start, qtbot: QtBot) -> None:
    app = start()
    app.hello.answer = HelloStatus.CANCELED
    qtbot.mouseClick(app.window.topbar.pause_button, LEFT)
    assert app.controller.paused and app.hello.prompts == []
    qtbot.mouseClick(app.window.topbar.pause_button, LEFT)
    assert app.controller.paused and app.hello.prompts == ["sign"]
    app.hello.answer = HelloStatus.OK
    qtbot.mouseClick(app.window.topbar.pause_button, LEFT)
    assert not app.controller.paused


def test_lockdown_ends_only_with_windows_hello(start: Start, qtbot: QtBot) -> None:
    app = start()
    page = app.window.privacy_page
    page.ask = lambda _c: True
    qtbot.mouseClick(page.lockdown_button, LEFT)
    assert app.controller.lockdown and app.window.is_content_hidden()
    assert app.window.lock_page.headline.text() == "Lockdown is on"
    app.window.overlay.toggle()
    assert not app.window.overlay.isVisible()
    qtbot.mouseClick(app.window.unlock_button, LEFT)
    assert app.hello.prompts == ["sign"]
    assert not app.controller.lockdown and not app.controller.locked


def test_a_damaged_identity_offers_the_recovery_code_and_no_unlock(
    start: Start, qtbot: QtBot
) -> None:
    app = start(locked=True)
    app.env.store.connection.execute("DELETE FROM auth_credentials")
    app.core._identity.refresh()
    app.controller.identity_changed.emit()
    assert app.controller.identity is IdentityState.DAMAGED
    page = app.window.lock_page
    assert page.unlock_button.text() == "Use recovery code"
    qtbot.mouseClick(page.unlock_button, LEFT)
    assert isinstance(app.window._identity_dialog, RecoveryDialog)
    assert app.hello.prompts == [] and app.controller.locked


# -- setting up ---------------------------------------------------------------------------------


def test_setting_up_from_the_first_start_to_the_first_approval(start: Start, qtbot: QtBot) -> None:
    app = start(enrolled=False)
    assert app.window.identity_banner.isVisible()
    qtbot.mouseClick(app.window.identity_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, SetupDialog) and dialog.step() is Step.HELLO
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert app.hello.prompts == ["create", "sign"]
    assert dialog.step() is Step.CODE
    code = dialog.code_label.text()
    assert len("".join(c for c in code if c.isalnum())) == 26
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.COPY
    assert dialog.code_label.text() == ""  # not on screen while it is being typed back
    dialog.copy_input.setText("WRONG" + code[5:])
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.COPY and dialog.status_label.isVisible()
    assert app.controller.identity is IdentityState.UNFINISHED
    dialog.copy_input.setText(code.lower())
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.DONE
    assert app.controller.identity is IdentityState.READY
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert not app.window.identity_banner.isVisible()
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    assert len(app.core.reminders()) == 1


def test_a_pc_without_windows_hello_is_told_what_to_do(start: Start, qtbot: QtBot) -> None:
    app = start(enrolled=False)
    app.hello.ready = False
    dialog = app.window.show_setup()
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert app.hello.prompts == [] and "Sign-in options" in dialog.status_label.text()
    app.hello.ready = True
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.CODE


def test_a_canceled_setup_leaves_nothing_behind(start: Start, qtbot: QtBot) -> None:
    app = start(enrolled=False)
    app.hello.answer = HelloStatus.CANCELED
    dialog = app.window.show_setup()
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.HELLO and dialog.status_label.isVisible()
    assert app.controller.identity is IdentityState.NOT_SET_UP and app.hello.keys == {}


def test_before_setup_nothing_private_opens(start: Start, qtbot: QtBot) -> None:
    app = start(enrolled=False)
    app.say(qtbot)
    assert app.window.approval_windows() == [] and app.controller.pending() == []
    assert "Windows Hello" in app.last_reply()
    app.say(qtbot, "help")  # ordinary conversation goes on
    assert "Windows Hello" not in app.last_reply() or "remind me" in app.last_reply()
    app.controller.lock()
    assert app.window.lock_page.unlock_button.text() == "Set up Windows Hello"


@pytest.mark.parametrize("how", ["lock", "windows lock"])
def test_the_code_leaves_the_screen_when_eva_locks(start: Start, qtbot: QtBot, how: str) -> None:
    app = start(code=False)
    dialog = app.window.show_recovery_code()
    code = dialog.code_label.text()
    assert code
    if how == "lock":
        app.controller.lock()
    else:
        app.controller.lock_with_windows()
    assert not dialog.isVisible()
    shown = [x.text() for x in dialog.findChildren(QLabel)]
    typed = [x.text() for x in dialog.findChildren(QLineEdit)]
    assert code not in shown + typed and dialog._code == ""
    assert app.controller.identity is IdentityState.UNFINISHED


def test_the_code_window_is_kept_out_of_screenshots(start: Start) -> None:
    app = start(code=False)
    hidden: list[int] = []
    app.controller.hide_from_capture = hidden.append
    dialog = app.window.show_recovery_code()
    assert hidden == [int(dialog.winId())]


# -- the recovery code -----------------------------------------------------------------------------


def _recovery(app: App, qtbot: QtBot) -> RecoveryDialog:
    qtbot.mouseClick(app.window.lock_page.recovery_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, RecoveryDialog)
    return dialog


def test_the_recovery_code_leads_to_a_new_windows_hello(start: Start, qtbot: QtBot) -> None:
    app = start(locked=True)
    app.hello.keys.clear()  # a PIN reset removed it
    qtbot.mouseClick(app.window.unlock_button, LEFT)
    assert app.controller.locked
    dialog = _recovery(app, qtbot)
    dialog.input.setText(app.code)
    qtbot.mouseClick(dialog.continue_button, LEFT)
    assert app.controller.locked  # the code by itself opens nothing
    qtbot.waitUntil(lambda: isinstance(app.window._identity_dialog, SetupDialog), timeout=2000)
    setup = app.window._identity_dialog
    assert isinstance(setup, SetupDialog)
    qtbot.mouseClick(setup.main_button, LEFT)
    assert setup.step() is Step.DONE and not app.controller.locked
    assert app.controller.identity is IdentityState.READY


def test_five_wrong_codes_make_the_next_try_wait(start: Start, qtbot: QtBot) -> None:
    app = start(locked=True)
    dialog = _recovery(app, qtbot)
    for _ in range(5):
        dialog.input.setText("AAAAA-AAAAA-AAAAA-AAAAA-AAAAAA")
        qtbot.mouseClick(dialog.continue_button, LEFT)
    assert not dialog.continue_button.isEnabled() and "again in" in dialog.status_label.text()
    dialog.reject()
    again = _recovery(app, qtbot)  # opening it again is no way round
    assert not again.continue_button.isEnabled()
    again.input.setText(app.code)
    qtbot.keyClick(again.input, Qt.Key.Key_Return)
    assert again.isVisible() and not app.core.may_enrol


def test_replacing_the_code_needs_windows_hello_and_ends_the_old_one(
    start: Start, qtbot: QtBot
) -> None:
    app = start()
    qtbot.mouseClick(app.window.privacy_page.code_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, SetupDialog) and dialog.step() is Step.CODE
    new = dialog.code_label.text()
    qtbot.mouseClick(dialog.main_button, LEFT)
    dialog.copy_input.setText(new)
    app.hello.answer = HelloStatus.CANCELED
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.COPY and dialog.status_label.isVisible()
    app.hello.answer = HelloStatus.OK
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.DONE
    assert app.core.use_recovery_code(app.code).ok is False
    assert app.core.use_recovery_code(new).ok is True


def test_a_fresh_start_needs_the_typed_word(start: Start, qtbot: QtBot) -> None:
    app = start(locked=True)
    asked: list[bool] = []
    app.controller.fresh_start_requested.connect(lambda: asked.append(True))
    dialog = _recovery(app, qtbot)
    app.window.ask = lambda c: c.typed_word != "fresh"
    qtbot.mouseClick(dialog.fresh_button, LEFT)
    assert asked == []
    app.window.ask = lambda c: c.typed_word == "fresh"
    qtbot.mouseClick(dialog.fresh_button, LEFT)
    assert asked == [True]


# -- protected settings ----------------------------------------------------------------------------


def test_a_shorter_retention_period_that_is_not_confirmed_goes_back(
    start: Start, qtbot: QtBot
) -> None:
    app = start()
    key, box = next(iter(app.window.privacy_page.retention_boxes.items()))
    before = box.currentData()
    app.hello.answer = HelloStatus.CANCELED
    box.setCurrentIndex(0)
    box.activated.emit(0)
    assert app.hello.prompts == ["sign"]
    assert app.controller.setting(f"retention.{key}") == before == box.currentData()
    app.hello.answer = HelloStatus.OK
    box.setCurrentIndex(0)
    box.activated.emit(0)
    assert app.controller.setting(f"retention.{key}") == box.itemData(0) != before


@pytest.mark.parametrize("name", ["clear_button", "delete_reminders_button"])
def test_deleting_needs_windows_hello(start: Start, qtbot: QtBot, name: str) -> None:
    app = start()
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    page = app.window.privacy_page
    page.ask = lambda _c: True
    app.hello.prompts.clear()
    app.hello.answer = HelloStatus.CANCELED
    qtbot.mouseClick(getattr(page, name), LEFT)
    assert app.hello.prompts == ["sign"]
    assert len(app.core.reminders()) == 1
    assert "deleted" not in page.result_label.text().lower().replace("nothing was deleted", "")


def test_a_factory_reset_needs_the_word_and_windows_hello(start: Start, qtbot: QtBot) -> None:
    app = start()
    begun: list[bool] = []
    app.controller.factory_reset_requested.connect(lambda: begun.append(True))
    page = app.window.privacy_page
    page.ask = lambda _c: True
    app.hello.answer = HelloStatus.CANCELED
    qtbot.mouseClick(page.factory_reset_button, LEFT)
    assert begun == [] and page.result_label.text()
    app.hello.answer = HelloStatus.OK
    qtbot.mouseClick(page.factory_reset_button, LEFT)
    assert begun == [True]


def test_private_mode_goes_on_freely_and_off_with_windows_hello(start: Start, qtbot: QtBot) -> None:
    app = start()
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    app.hello.prompts.clear()
    toggle = app.window.privacy_page.private_toggle
    toggle.click()
    assert app.controller.private and toggle.isChecked() and app.hello.prompts == []
    app.window.show_page(app.window.home)
    assert app.window.private_banner.isVisible()
    app.controller.new_conversation()
    assert "bank" not in _text(app.window).lower()
    app.hello.answer = HelloStatus.CANCELED
    toggle.click()
    assert app.controller.private and toggle.isChecked()
    app.hello.answer = HelloStatus.OK
    toggle.click()
    assert not app.controller.private and not toggle.isChecked()
    assert not app.window.private_banner.isVisible()


def test_before_setup_home_does_not_say_there_are_no_reminders(start: Start, qtbot: QtBot) -> None:
    # An upgraded folder can hold reminders that stay closed until setup: "none" would be wrong.
    app = start(enrolled=False)
    assert "reminder" not in app.window.home.today_label.text().lower()


def test_a_name_before_setup_says_what_is_missing(start: Start, qtbot: QtBot) -> None:
    app = start(enrolled=False)
    page = app.window.settings_page
    page.name_input.setText("Asha")
    page._save_name()
    assert "Windows Hello" in page.name_status.text()


def _wholly_visible(widget: QWidget) -> bool:
    return widget.visibleRegion().boundingRect() == QRect(QPoint(0, 0), widget.size())


@pytest.mark.parametrize("code", [True, False])  # replacing a code explains more than the first
def test_the_code_is_in_view_on_the_shortest_screen(start: Start, qtbot: QtBot, code: bool) -> None:
    # 1366x768 at 200 %. Below the edge, "I wrote it down" sat beside a code nobody had seen.
    app = start(code=code)
    dialog = app.window.show_recovery_code()
    dialog.fit_to(QRect(0, 0, 683, 336))
    qtbot.waitUntil(lambda: _wholly_visible(dialog.code_label), timeout=1000)
    app.controller.lock()
    recovery = app.window.show_recovery()
    recovery.fit_to(QRect(0, 0, 683, 336))
    qtbot.waitUntil(lambda: _wholly_visible(recovery.input), timeout=1000)


# -- found by the E1a review --------------------------------------------------------------------


def _lose_the_hello_key(app: App) -> None:
    """What a PIN reset does: Windows forgets the key, Eva still knows its public half."""
    app.hello.keys.clear()


def test_hello_lost_before_there_is_a_code_still_leads_somewhere(
    start: Start, qtbot: QtBot
) -> None:
    app = start(code=False, locked=True)
    _lose_the_hello_key(app)
    page = app.window.lock_page
    qtbot.mouseClick(page.unlock_button, LEFT)
    said = page.status.text()
    assert "no recovery code" in said and "use your recovery code" not in said
    assert page.recovery_button.isVisible()
    assert page.recovery_button.text() == "Windows Hello no longer works"
    qtbot.mouseClick(page.recovery_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, RecoveryDialog) and not dialog.input.isVisible()
    asked: list[bool] = []
    app.controller.fresh_start_requested.connect(lambda: asked.append(True))
    app.window.ask = lambda c: c.typed_word == "fresh"
    qtbot.mouseClick(dialog.fresh_button, LEFT)
    assert asked == [True]


def test_a_damaged_record_without_a_code_does_not_ask_for_one(start: Start, qtbot: QtBot) -> None:
    app = start(code=False, locked=True)
    app.env.store.connection.execute("DELETE FROM auth_credentials")
    app.core._identity.refresh()
    app.controller.identity_changed.emit()
    page = app.window.lock_page
    assert page.unlock_button.text() == "Start fresh"
    assert "no recovery code" in page.detail.text()
    qtbot.mouseClick(page.unlock_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, RecoveryDialog) and not dialog.input.isVisible()


def test_a_windows_lock_before_setup_clears_the_screen_and_no_more(
    start: Start, qtbot: QtBot
) -> None:
    app = start(enrolled=False)
    app.say(qtbot)
    app.window.home.input.setText("remind me to call the bank")
    app.controller.lock_with_windows()
    assert not app.controller.locked
    assert "bank" not in _text(app.window) + app.window.home.input.text()
    app.say(qtbot, "help")
    assert "remind me" in app.last_reply()


def _full_disk(*_a: object, **_k: object) -> None:
    raise OSError("disk full")


@pytest.mark.parametrize("control", ["lock", "lockdown", "private", "pause"])
def test_the_screen_follows_a_control_that_cannot_be_saved(
    start: Start, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, control: str
) -> None:
    app = start()
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    assert "bank" in _text(app.window)
    monkeypatch.setattr(app.core._controls, "_save", _full_disk)
    act: dict[str, Callable[[], None]] = {
        "lock": app.controller.lock,
        "lockdown": app.controller.start_lockdown,
        "private": lambda: app.controller.set_private(True),
        "pause": app.controller.toggle_pause,
    }
    with pytest.raises(OSError, match="disk full"):
        act[control]()
    assert "bank" not in _text(app.window)


@pytest.mark.parametrize("first", [True, False])
def test_a_code_that_cannot_be_saved_says_so_and_can_be_tried_again(
    start: Start, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, first: bool
) -> None:
    app = start(code=not first)
    dialog = app.window.show_recovery_code()
    code = dialog.code_label.text()
    qtbot.mouseClick(dialog.main_button, LEFT)
    dialog.copy_input.setText(code)
    with monkeypatch.context() as patch:
        patch.setattr("eva.infra.security.recovery.write_durably", _full_disk)
        with qtbot.captureExceptions() as raised:
            qtbot.mouseClick(dialog.main_button, LEFT)
    assert len(raised) == 1  # it still reaches the log
    assert dialog.step() is Step.COPY and dialog.main_button.isEnabled()
    assert "went wrong" in dialog.status_label.text()
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.DONE and app.core.use_recovery_code(code).ok


def test_a_code_changed_after_its_window_closed_is_told(start: Start, qtbot: QtBot) -> None:
    app = start()
    dialog = app.window.show_recovery_code()
    code = dialog.code_label.text()
    qtbot.mouseClick(dialog.main_button, LEFT)
    dialog.copy_input.setText(code)
    app.hello.hold = True
    qtbot.mouseClick(dialog.main_button, LEFT)
    dialog.reject()  # and then the owner does answer the prompt
    app.hello.answer_now()
    assert app.core.use_recovery_code(code).ok
    assert "new recovery code" in app.last_reply()
    assert not app.core.code_change_untold


def test_private_mode_takes_the_conversation_off_the_screen(start: Start, qtbot: QtBot) -> None:
    app = start()
    app.say(qtbot)
    app.window.home.input.setText("and the bank again")
    app.window.privacy_page.private_toggle.click()
    app.window.show_page(app.window.home)
    assert "bank" not in _text(app.window) + app.window.home.input.text()
    assert len(app.core.pending()) == 1  # the request itself still waits in its own window
    assert "stays on Home" in app.window.private_banner.text_label.text()


def test_a_yes_that_came_too_late_for_the_reminder_says_that(start: Start, qtbot: QtBot) -> None:
    app = start()
    app.hello.hold = True
    app.say(qtbot, "remind me to stretch in 1 minute")
    (window,) = app.window.approval_windows()
    qtbot.waitUntil(window.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(window.approve_button, LEFT)
    app.clock.advance(61)
    app.hello.answer_now()
    assert "The reminder time passed" in window.status_label.text()
    assert "did not confirm" not in window.status_label.text()


def test_leave_to_set_up_again_ends_with_its_window(start: Start, qtbot: QtBot) -> None:
    app = start()
    qtbot.mouseClick(app.window.privacy_page.hello_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, SetupDialog) and app.core.may_enrol
    qtbot.mouseClick(dialog.second_button, LEFT)
    assert not app.core.may_enrol


def test_setting_up_again_too_late_says_why(start: Start, qtbot: QtBot) -> None:
    app = start()
    qtbot.mouseClick(app.window.privacy_page.hello_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, SetupDialog)
    app.clock.advance(600)
    app.hello.prompts.clear()
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert app.hello.prompts == [] and "too long" in dialog.status_label.text()


def test_a_windows_lock_ends_setting_up_after_the_recovery_code(start: Start, qtbot: QtBot) -> None:
    app = start(locked=True)
    dialog = _recovery(app, qtbot)
    dialog.input.setText(app.code)
    qtbot.mouseClick(dialog.continue_button, LEFT)
    qtbot.waitUntil(lambda: isinstance(app.window._identity_dialog, SetupDialog), timeout=1000)
    setup = app.window._identity_dialog
    assert setup is not None
    app.controller.lock_with_windows()
    assert not setup.isVisible()  # what it would need is gone; the lock screen starts again


def test_a_typed_code_can_be_pasted_but_never_copied(start: Start, qtbot: QtBot) -> None:
    app = start(locked=True)
    hidden: list[int] = []
    app.controller.hide_from_capture = hidden.append
    dialog = _recovery(app, qtbot)
    assert hidden == [int(dialog.winId())]
    clipboard = QApplication.clipboard()
    clipboard.setText("something else")
    dialog.input.setText(app.code)
    for keys in ("copy", "cut"):
        dialog.input.selectAll()
        sequence = QKeySequence.StandardKey.Copy if keys == "copy" else QKeySequence.StandardKey.Cut
        for combination in QKeySequence.keyBindings(sequence):
            qtbot.keySequence(dialog.input, combination)
    assert clipboard.text() == "something else" and dialog.input.text() == app.code
    assert dialog.input.contextMenuPolicy() is Qt.ContextMenuPolicy.NoContextMenu
    app.controller.lock_with_windows()
    assert dialog.input.text() == ""


def _spoken(widget: QLabel) -> str:
    return QAccessible.queryAccessibleInterface(widget).text(QAccessible.Text.Name)


def test_a_screen_reader_gets_the_words_of_every_label(start: Start, qtbot: QtBot) -> None:
    app = start(code=False)
    roots: list[QWidget] = [app.approval(qtbot), app.window, app.window.overlay]
    dialog = app.window.show_recovery_code()
    dialog.say("A message")
    roots.append(dialog)
    app.controller.verify_history()
    app.window.activity_page.verify()
    page = app.window.privacy_page
    page._say_owner("A problem")
    page.result_label.setText("A result")
    app.window.lock_page.say("Another problem")
    silent = [
        (label.text(), _spoken(label))
        for root in roots
        for label in root.findChildren(QLabel)
        if label.text() and label.text() not in _spoken(label)
    ]
    assert silent == []
    assert dialog.code_label.focusPolicy() is Qt.FocusPolicy.StrongFocus


def test_a_refused_resume_is_said_beside_the_button(start: Start, qtbot: QtBot) -> None:
    app = start()
    app.controller.toggle_pause()
    app.window.show_page(app.window.reminders_page)
    app.hello.answer = HelloStatus.CANCELED
    app.window.hide()
    app.window.pause_or_resume()  # what the tray does
    assert app.window.isVisible()  # Windows shows the prompt only for a window in front
    assert "canceled" in app.window.paused_banner.text_label.text()
    app.hello.answer = HelloStatus.OK
    app.window.pause_or_resume()
    app.window.pause_or_resume()
    assert "canceled" not in app.window.paused_banner.text_label.text()


def test_copies_from_before_the_upgrade_are_told_also_without_a_code(
    start: Start, qtbot: QtBot
) -> None:
    app = start(enrolled=False)
    backups = app.env.data_dir / "backups"
    backups.mkdir(exist_ok=True)
    (backups / "eva.db.bak-v2-20261221T060000").write_bytes(b"synthetic")
    assert app.core.upgrade_copies() == 1
    dialog = app.window.show_setup()
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.CODE
    qtbot.mouseClick(dialog.second_button, LEFT)  # Later
    assert dialog.step() is Step.DONE and dialog.copies.isVisible()
    assert "no recovery code" in dialog.done_label.text()
    qtbot.mouseClick(dialog.delete_copies_button, LEFT)
    assert app.core.upgrade_copies() == 0


def test_trouble_while_saving_set_up_never_costs_the_new_key(
    start: Start, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = start(enrolled=False, locked=True)
    dialog = app.window.show_setup()
    with monkeypatch.context() as patch:
        patch.setattr(app.core._identity, "refresh", _full_disk)  # just after it was saved
        with qtbot.captureExceptions() as raised:
            qtbot.mouseClick(dialog.main_button, LEFT)
    assert len(raised) == 1 and len(app.hello.keys) == 1  # maybe Eva's now: never thrown away
    assert "went wrong" in dialog.status_label.text() and dialog.main_button.isEnabled()
    app.core._identity.refresh()
    assert app.core.credential_name in app.hello.keys


def test_trouble_after_set_up_does_not_hold_the_window(
    start: Start, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = start(enrolled=False)
    dialog = app.window.show_setup()
    monkeypatch.setattr(app.core, "take_recovery_warnings", _full_disk)
    with qtbot.captureExceptions() as raised:
        qtbot.mouseClick(dialog.main_button, LEFT)
    assert len(raised) == 1
    assert dialog.step() is Step.CODE and dialog.main_button.isEnabled()


def test_old_copies_can_be_deleted_from_privacy(start: Start, qtbot: QtBot) -> None:
    app = start(code=False)
    page = app.window.privacy_page
    app.window.show_page(page)
    assert not page.copies_row.isVisible()
    backups = app.env.data_dir / "backups"
    backups.mkdir(exist_ok=True)
    (backups / "eva.db.bak-v2-20261221T060000").write_bytes(b"synthetic")
    app.controller.identity_changed.emit()
    said = app.window.identity_banner.text_label.text()
    assert "without Windows Hello" in said and "Privacy and security" in said
    assert page.copies_row.isVisible()
    asked: list[str] = []
    page.ask = lambda c: asked.append(c.title) is None
    qtbot.mouseClick(page.copies_button, LEFT)
    assert len(asked) == 1 and app.core.upgrade_copies() == 0
    assert not page.copies_row.isVisible()
    assert "without Windows Hello" not in app.window.identity_banner.text_label.text()


def test_a_replacement_cut_short_is_told_once_after_the_next_unlock(
    start: Start, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = start(locked=True)
    with app.env.store.transaction() as tx:
        tx.set_setting("identity.code_change_untold", True)
    monkeypatch.setattr(app.core, "upgrade_copies", lambda: 1)  # and one copy would not go
    qtbot.mouseClick(app.window.lock_page.unlock_button, LEFT)
    told = [m.text for m in app.controller.messages if "new recovery code" in m.text]
    assert len(told) == 1 and "copy" in told[0]
    app.controller.lock()
    qtbot.mouseClick(app.window.lock_page.unlock_button, LEFT)
    assert len([m for m in app.controller.messages if "new recovery code" in m.text]) == 1


def test_a_normal_replacement_is_not_told_again(start: Start, qtbot: QtBot) -> None:
    app = start()
    dialog = app.window.show_recovery_code()
    code = dialog.code_label.text()
    qtbot.mouseClick(dialog.main_button, LEFT)
    dialog.copy_input.setText(code)
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.DONE and not app.core.code_change_untold


@pytest.mark.parametrize("how", ["windows lock", "typed pause"])
def test_the_screen_also_follows_when_it_was_not_a_button(
    start: Start, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch, how: str
) -> None:
    app = start()
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    monkeypatch.setattr(app.core._controls, "_save", _full_disk)
    with pytest.raises(OSError, match="disk full"):
        if how == "windows lock":
            app.controller.lock_with_windows()
        else:
            app.controller.send("pause everything")
    assert "bank" not in _text(app.window)


def test_before_setup_nothing_promises_a_lock_with_windows(start: Start, qtbot: QtBot) -> None:
    app = start(enrolled=False)
    detail = app.window.privacy_page.lock_row.detail_label
    assert "also locks when Windows" not in detail.text()
    assert "Only setting up Windows Hello ends it" in detail.text()
    assert "Windows Hello" in app.window.topbar.lock_button.toolTip()
    assert any("Once Windows Hello is set up" in text for _i, _t, text in CONTROL_POINTS)
    qtbot.mouseClick(app.window.show_setup().main_button, LEFT)
    assert "also locks when Windows locks" in detail.text()
    assert app.window.topbar.lock_button.toolTip() == "Lock Eva"
