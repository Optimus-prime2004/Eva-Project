"""Before Windows Hello is set up Eva is in restricted setup mode. When Windows locks, sleeps or
switches user it drops what was open and comes back to exactly that mode; with an owner it always
locks, and nothing but the owner's own answer opens it again."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QLabel, QLineEdit
from pytestqt.qtbot import QtBot

from eva.core.application import HelloStatus, IdentityState
from eva.desktop.ui.dialogs import Confirmation, ConfirmDialog
from eva.desktop.ui.identity_dialogs import FRESH_START, Step
from eva.desktop.ui.pages.privacy import LOCKDOWN
from eva.desktop.ui.tray import EvaTray
from tests.gui.test_owner_flows import App, Start, start  # noqa: F401 - a fixture

LEFT = Qt.MouseButton.LeftButton


def _shown(app: App) -> str:
    """Every word on show, or typed, in any of Eva's windows."""
    found = [app.window, *QApplication.topLevelWidgets()]
    labels = [x.text() for w in found for x in w.findChildren(QLabel) if x.isVisible()]
    fields = [x.text() for w in found for x in w.findChildren(QLineEdit)]
    return " ".join([*labels, *fields, app.window.home.input.text()])


@pytest.mark.parametrize("answered", [0, 1], ids=["creating the key", "checking the key"])
def test_a_windows_lock_cancels_a_set_up_that_is_under_way(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    answered: int,
) -> None:
    app = start(enrolled=False)
    dialog = app.window.show_setup()
    app.hello.hold = True
    qtbot.mouseClick(dialog.main_button, LEFT)
    for _ in range(answered):
        app.hello.answer_now()
    app.controller.lock_with_windows()
    while app.hello.waiting:  # whoever comes back answers the prompt that stayed open
        app.hello.answer_now()
    assert app.controller.identity is IdentityState.NOT_SET_UP
    assert app.hello.keys == {}  # the half-made key does not stay in Windows either
    assert dialog.isVisible() and dialog.step() is Step.HELLO
    assert "interrupted" in dialog.status_label.text()
    app.hello.hold = False  # setting up stays possible, from the start
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.CODE


def test_closing_the_set_up_window_cancels_the_set_up(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    dialog = app.window.show_setup()
    app.hello.hold = True
    qtbot.mouseClick(dialog.main_button, LEFT)
    qtbot.mouseClick(dialog.second_button, LEFT)
    while app.hello.waiting:
        app.hello.answer_now()
    assert app.controller.identity is IdentityState.NOT_SET_UP and app.hello.keys == {}


def test_a_windows_lock_before_setup_leaves_nothing_typed_or_open(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    window, overlay = app.window, app.window.overlay
    overlay.toggle()
    overlay.input.setText("remind me about the clinic")
    qtbot.keyClick(overlay.input, "\r")
    overlay.input.setText("call the clinic")
    window.home.input.setText("call the clinic again")
    window.show_page(window.settings_page)
    window.settings_page.name_input.setText("Clinic Asha")
    app.controller.lock_with_windows()
    assert "linic" not in _shown(app)
    assert not overlay.isVisible() and app.controller.messages == []
    assert window._stack.currentWidget() is window.home
    # Restricted setup mode, not a lock: no private data, and the way to set up is on show.
    assert not app.controller.locked and app.controller.needs_setup
    assert window.identity_banner.isVisible() and window.identity_button.isVisible()
    assert app.controller.pending() == [] and app.controller.activity() == []


def test_a_windows_lock_clears_an_eva_that_was_locked_by_hand_before_setup(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    app.say(qtbot, "remind me about the clinic")
    app.window.home.input.setText("call the clinic")
    app.window.settings_page.name_input.setText("Clinic Asha")
    app.controller.lock()
    app.controller.lock_with_windows()
    assert app.controller.locked and app.window.is_content_hidden()  # the owner's lock holds
    assert app.window.settings_page.name_input.text() == ""
    app.controller.enrol(lambda _ok, _problem: None)
    assert not app.controller.locked and app.controller.messages == []
    assert "linic" not in _shown(app) and app.window.home.draft.offered == ()


def test_a_draft_held_by_a_pause_does_not_survive_a_windows_lock_before_setup(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    app.window.home.input.setText("call the clinic")
    app.window.overlay.input.setText("call the clinic")
    app.controller.toggle_pause()
    app.controller.lock_with_windows()
    for draft in (app.window.home.draft, app.window.overlay.draft):
        assert not draft.held and draft.offered == ()
    assert app.controller.paused  # and a pause stays a pause


@pytest.mark.parametrize("enrolled", [False, True])
@pytest.mark.parametrize("question", [FRESH_START, LOCKDOWN], ids=["typed", "plain"])
def test_a_windows_lock_takes_back_an_open_question(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    enrolled: bool,
    question: Confirmation,
) -> None:
    app = start(enrolled=enrolled)
    left: list[ConfirmDialog] = []

    def leave() -> None:
        (dialog,) = (w for w in QApplication.topLevelWidgets() if isinstance(w, ConfirmDialog))
        left.append(dialog)
        dialog.word_input.setText(question.typed_word or "")
        app.controller.lock_with_windows()
        if dialog.isVisible():  # don't hang: the check below fails
            dialog.accept()

    QTimer.singleShot(50, leave)
    assert app.window.ask(question) is False
    assert len(left) == 1 and app.controller.locked is enrolled


def test_any_lock_takes_back_an_open_question(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start()

    def lock() -> None:  # from the tray, which stays in reach while a question is open
        try:
            app.controller.lock()
        finally:  # don't hang: the check below fails
            for window in QApplication.topLevelWidgets():
                if isinstance(window, ConfirmDialog) and window.isVisible():
                    window.accept()

    QTimer.singleShot(50, lock)
    assert app.window.ask(LOCKDOWN) is False and app.controller.locked


def test_the_screen_is_cleared_before_setup_even_when_eva_has_trouble(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = start(enrolled=False)
    app.say(qtbot, "remind me about the clinic")
    assert app.controller.messages

    def broken(*_a: object, **_k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(app.core._approvals, "cancel_all_pending", broken)
    with pytest.raises(OSError, match="disk full"):
        app.controller.lock_with_windows()
    assert app.controller.messages == [] and "clinic" not in _shown(app)


# -- once there is an owner -------------------------------------------------------------------


@pytest.mark.parametrize(
    "status",
    [HelloStatus.UNAVAILABLE, HelloStatus.NOT_FOUND, HelloStatus.BLOCKED, HelloStatus.CANCELED,
     HelloStatus.FAILED],
)  # fmt: skip
def test_eva_stays_locked_when_windows_hello_does_not_work(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    status: HelloStatus,
) -> None:
    app = start()
    app.controller.lock_with_windows()
    app.hello.answer = status
    if status is HelloStatus.NOT_FOUND:
        app.hello.keys.clear()
    page = app.window.lock_page
    qtbot.mouseClick(page.unlock_button, LEFT)
    assert app.controller.locked and app.window.is_content_hidden() and page.status.text()
    assert page.recovery_button.isVisible()
    assert page.recovery_button.text() == "Use recovery code"
    app.controller.tick()  # and time alone changes nothing
    assert app.controller.locked


def test_an_answer_from_before_a_windows_lock_does_not_unlock(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(locked=True)
    app.hello.hold = True
    qtbot.mouseClick(app.window.lock_page.unlock_button, LEFT)
    app.controller.lock_with_windows()
    app.hello.answer_now()
    assert app.controller.locked


# -- what the last review left open --------------------------------------------------------------


def test_before_setup_every_lock_says_what_ends_it(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    tray = EvaTray(app.controller, lambda: None, lambda: None, lambda: None)
    page = app.window.privacy_page
    asked: list[Confirmation] = []
    page.ask = lambda c: bool(asked.append(c))
    qtbot.mouseClick(page.lockdown_button, LEFT)
    assert "only setting up Windows Hello ends it" in asked[0].text
    assert tray._lock.text() == "Lock until Windows Hello is set up"
    qtbot.mouseClick(app.window.show_setup().main_button, LEFT)
    assert tray._lock.text() == "Lock"
    qtbot.mouseClick(page.lockdown_button, LEFT)
    assert asked[1] == LOCKDOWN
    tray.deleteLater()


def _no_disk(*_a: object, **_k: object) -> None:
    raise OSError("disk full")


@pytest.mark.parametrize("trouble", ["reading", "saving"])
def test_a_first_code_counts_as_soon_as_it_is_saved(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
    trouble: str,
) -> None:
    app = start(code=False)
    dialog = app.window.show_recovery_code()
    code = dialog.code_label.text()
    qtbot.mouseClick(dialog.main_button, LEFT)
    dialog.copy_input.setText(code)
    if trouble == "reading":  # right after the code was saved
        monkeypatch.setattr(app.core._identity, "refresh", _no_disk)
        qtbot.mouseClick(dialog.main_button, LEFT)
        assert dialog.step() is Step.DONE
        assert app.controller.identity is IdentityState.READY
        return
    with monkeypatch.context() as patch:
        patch.setattr("eva.infra.security.recovery.write_durably", _no_disk)
        with qtbot.captureExceptions():
            qtbot.mouseClick(dialog.main_button, LEFT)
    assert app.controller.identity is IdentityState.UNFINISHED


def test_a_replaced_code_counts_as_soon_as_it_is_saved(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = start()
    dialog = app.window.show_recovery_code()
    code = dialog.code_label.text()
    qtbot.mouseClick(dialog.main_button, LEFT)
    dialog.copy_input.setText(code)
    monkeypatch.setattr(app.core._identity, "refresh", _no_disk)
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert dialog.step() is Step.DONE and app.controller.identity is IdentityState.READY
    assert app.core.use_recovery_code(code).ok


def test_the_hint_about_an_open_prompt_goes_when_it_is_answered(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    app.hello.hold = True
    first = app.window.show_setup()
    qtbot.mouseClick(first.main_button, LEFT)
    first.reject()
    second = app.window.show_setup()
    qtbot.mouseClick(second.main_button, LEFT)
    assert "still open" in second.status_label.text()
    app.hello.answer_now()
    assert second.status_label.text() == "" and second.main_button.isEnabled()


def test_trouble_while_setting_up_again_gives_the_right_reason(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = start()
    dialog = app.window.show_setup()
    app.controller.allow_enrolment(lambda _ok, _problem: None)
    with monkeypatch.context() as patch:
        patch.setattr(app.core._controls, "write_open", _no_disk)
        with qtbot.captureExceptions():
            qtbot.mouseClick(dialog.main_button, LEFT)
    qtbot.mouseClick(dialog.main_button, LEFT)
    said = dialog.status_label.text()
    assert "too long" not in said and "Close this window" in said
