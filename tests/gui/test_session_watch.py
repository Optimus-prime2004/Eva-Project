"""What the owner sees while Windows refuses to tell Eva when it locks: Eva is locked and says why,
the ways to set up and to recover stay open, and nothing opens by itself when Windows agrees."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QWidget
from pytestqt.qtbot import QtBot

from eva.core.application import IdentityState
from eva.desktop.ui import identity_dialogs
from eva.desktop.ui.identity_dialogs import Step
from tests.gui.test_owner_flows import App, Start, start  # noqa: F401 - a fixture

LEFT = Qt.MouseButton.LeftButton


def _can_click(button: QWidget) -> bool:
    return button.isVisible() and button.isEnabled()


def _shown(app: App) -> str:
    found = app.window.findChildren(QLabel)
    return " ".join(x.text() for x in found if x.isVisible())


@pytest.mark.parametrize("state", ["owner", "no code", "setup", "demo"])
def test_a_refusal_shows_why_eva_is_locked(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    state: str,
) -> None:
    app = start(enrolled=state != "setup", code=state != "no code")
    page = app.window.lock_page
    if state == "demo":
        app.core._identity._demo = True
        app.core._identity.refresh()
    app.say(qtbot, "remind me about the clinic")
    app.controller.set_watched(False)
    assert app.controller.locked and app.window.is_content_hidden()
    said = _shown(app)
    assert "Windows isn't telling Eva when it locks" in said and "30 seconds" in said
    assert "clinic" not in said
    # Locked for good only as long as Windows refuses: setting up stays possible.
    assert _can_click(page.unlock_button) is (state == "setup")
    assert app.window.topbar.pause_button.isEnabled()


def test_unlocking_is_refused_in_words_and_without_a_prompt(
    start: Start,  # noqa: F811
) -> None:
    app = start()
    app.controller.set_watched(False)
    answers: list[str] = []
    app.controller.unlock(lambda _ok, problem: answers.append(problem))
    assert app.hello.prompts == [] and app.controller.locked
    assert "Windows isn't telling Eva" in answers[0]


def test_the_refusal_is_not_left_on_show_when_windows_agrees(
    start: Start,  # noqa: F811
) -> None:
    app = start()
    page = app.window.lock_page
    app.controller.set_watched(False)
    app.window.unlock()  # from the tray
    assert page.status.isVisible() and "telling Eva" in page.status.text()
    app.controller.set_watched(True)
    assert not page.status.isVisible() and "telling Eva" not in _shown(app)


@pytest.mark.parametrize("enrolled", [True, False])
def test_the_welcome_tour_missed_at_a_locked_start_comes_later(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    enrolled: bool,
) -> None:
    app = start(enrolled=enrolled, onboarded=False)
    app.controller.set_watched(False)
    assert app.window.maybe_onboard() is None
    app.controller.set_watched(True)
    if enrolled:
        qtbot.wait(20)
        assert app.window._onboarding is None  # still locked
        app.controller.unlock()
    qtbot.waitUntil(lambda: app.window._onboarding is not None, timeout=2000)
    tour = app.window._onboarding
    assert tour is not None and tour.isVisible()
    tour._skip()
    app.controller.lock()
    app.controller.unlock() if enrolled else app.controller.set_watched(True)
    qtbot.wait(20)
    assert not tour.isVisible()  # once is enough


def test_the_welcome_tour_waits_for_a_window_in_the_tray(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False, onboarded=False)
    app.controller.set_watched(False)
    app.window.hide()
    app.controller.set_watched(True)
    qtbot.wait(20)
    assert app.window._onboarding is None
    app.window.bring_to_front()
    qtbot.waitUntil(lambda: app.window._onboarding is not None, timeout=2000)


def test_the_welcome_tour_does_not_cover_a_set_up(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False, onboarded=False)
    app.controller.set_watched(False)
    dialog = app.window.show_setup()
    app.controller.set_watched(True)
    qtbot.wait(20)
    assert dialog.isVisible() and app.window._onboarding is None


def test_an_open_approval_goes_and_its_late_answer_does_nothing(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start()
    app.hello.hold = True
    window = app.approval(qtbot)
    qtbot.mouseClick(window.approve_button, LEFT)
    app.controller.set_watched(False)
    assert not window.isVisible() and app.window.approval_windows() == []
    app.hello.answer_now()
    app.controller.set_watched(True)
    app.hello.hold = False
    app.controller.unlock()
    assert app.core.reminders() == [] and app.controller.pending() == []


def test_a_late_unlock_answer_does_not_open_eva_when_windows_agrees(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(locked=True)
    page = app.window.lock_page
    app.hello.hold = True
    qtbot.mouseClick(page.unlock_button, LEFT)
    app.controller.set_watched(False)
    app.controller.set_watched(True)
    assert not _can_click(page.unlock_button)  # the old prompt is still open
    app.hello.answer_now()
    assert app.controller.locked and _can_click(page.unlock_button)
    app.hello.hold = False
    qtbot.mouseClick(page.unlock_button, LEFT)
    assert not app.controller.locked
    assert "telling Eva" not in _shown(app)


def test_setting_up_while_windows_refuses_ends_on_the_lock_page(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    page = app.window.lock_page
    app.controller.set_watched(False)
    qtbot.mouseClick(page.unlock_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, identity_dialogs.SetupDialog)
    qtbot.mouseClick(dialog.main_button, LEFT)
    assert app.controller.identity is IdentityState.UNFINISHED and app.controller.locked
    assert not dialog.isVisible() and not _can_click(page.unlock_button)
    assert "Windows Hello is set up" in _shown(app)
    app.controller.set_watched(True)
    assert app.controller.locked and _can_click(page.unlock_button)
    qtbot.mouseClick(page.unlock_button, LEFT)
    assert not app.controller.locked
    assert app.window.show_recovery_code().step() is Step.CODE  # what was left to do


def test_a_refusal_during_the_recovery_code_takes_it_away(
    start: Start,  # noqa: F811
) -> None:
    app = start(code=False)
    dialog = app.window.show_recovery_code()
    code = dialog.code_label.text()
    app.controller.set_watched(False)
    assert code and not dialog.isVisible() and dialog.code_label.text() == ""


def test_wrong_codes_are_told_only_after_a_real_unlock(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start()
    app.controller.set_watched(False)
    app.core.use_recovery_code("0" * 26)
    assert app.core.use_recovery_code(app.code).ok
    app.controller.enrol(lambda _ok, _problem: None)
    assert app.controller.locked and app.controller.messages == []
    app.controller.set_watched(True)
    app.controller.unlock()
    assert "wrong recovery code" in app.last_reply()


def test_recovery_works_and_warns_and_a_half_typed_code_goes(
    start: Start,  # noqa: F811
    qtbot: QtBot,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(identity_dialogs, "FORGET_MS", 60)
    app = start()
    app.controller.set_watched(False)
    qtbot.mouseClick(app.window.lock_page.recovery_button, LEFT)
    dialog = app.window._identity_dialog
    assert isinstance(dialog, identity_dialogs.RecoveryDialog)
    assert dialog.unwatched_label.isVisible()
    dialog.input.setText("ABCDE-123")
    qtbot.waitUntil(lambda: dialog.input.text() == "", timeout=2000)
    dialog.input.setText("ABCDE-123")
    dialog.set_watched(True)  # while the minute is running, as in the window at start-up
    assert not dialog.unwatched_label.isVisible()
    qtbot.wait(150)
    assert dialog.input.text() == "ABCDE-123"  # Windows says when it locks, so no hurry
    app.controller.set_watched(True)
    dialog.input.setText(app.code)
    qtbot.mouseClick(dialog.continue_button, LEFT)
    assert app.core.may_enrol and app.controller.locked


def test_before_setup_a_refusal_clears_what_was_typed(
    start: Start,  # noqa: F811
    qtbot: QtBot,
) -> None:
    app = start(enrolled=False)
    app.say(qtbot, "remind me about the clinic")
    app.window.home.input.setText("call the clinic")
    app.window.overlay.toggle()
    app.controller.set_watched(False)
    assert app.controller.messages == [] and not app.window.overlay.isVisible()
    app.controller.set_watched(True)
    # Back in restricted setup mode: there is no owner whose lock could stay.
    assert not app.controller.locked and app.controller.needs_setup
    assert app.window.home.input.text() == "" and app.window.identity_banner.isVisible()


def test_the_screen_follows_even_if_the_history_cannot_be_written(
    start: Start,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app = start()

    def full(*_a: object, **_k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(app.core, "_record_security", full)
    with pytest.raises(OSError, match="disk full"):
        app.controller.set_watched(False)
    assert app.window.is_content_hidden() and not _can_click(app.window.lock_page.unlock_button)
    with pytest.raises(OSError, match="disk full"):
        app.controller.set_watched(True)
    assert app.controller.locked and _can_click(app.window.lock_page.unlock_button)
