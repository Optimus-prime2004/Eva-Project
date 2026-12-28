"""What each open window shows, and does, in awkward moments (E0.2 review)."""

from __future__ import annotations

import sqlite3

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible, QKeySequence, QTextDocument
from PySide6.QtGui import Qt as GuiQt
from PySide6.QtWidgets import QApplication, QWidget
from pytestqt.qtbot import QtBot

from eva.core.application import Delivered, EvaCore
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.dialogs import Confirmation, ConfirmDialog
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.overlay import Overlay
from eva.desktop.ui.pages.settings import MOTION_CHOICES
from eva.desktop.ui.widgets import ElidedLabel, wrapped
from tests.gui.conftest import Ui
from tests.gui.test_desktop import open_approval
from tests.helpers import ZONE

SECRET = "remind me about the clinic"
LONG_LINK = "https://example.com/" + "a1b2c3d4" * 18


def _type_in_quick_ask(ui: Ui, qtbot: QtBot) -> Overlay:
    quick = ui.window.overlay
    quick.toggle()
    qtbot.keyClicks(quick.input, SECRET)
    assert quick.input.text() == SECRET
    return quick


@pytest.mark.parametrize("event", ["pause", "clear", "new", "send"])
def test_undo_never_brings_hidden_text_back(ui: Ui, qtbot: QtBot, event: str) -> None:
    quick = _type_in_quick_ask(ui, qtbot)
    if event == "pause":
        ui.controller.toggle_pause()
    elif event == "clear":
        ui.controller.clear_personal_data()
    elif event == "new":
        ui.controller.new_conversation()
    else:
        qtbot.keyClick(quick.input, Qt.Key.Key_Return)
    qtbot.keySequence(quick.input, QKeySequence(QKeySequence.StandardKey.Undo))
    assert quick.input.text() == ""


@pytest.mark.parametrize("event", ["pause", "clear", "new"])
def test_undo_never_brings_hidden_text_back_on_home(ui: Ui, qtbot: QtBot, event: str) -> None:
    field = ui.window.home.input
    qtbot.keyClicks(field, SECRET)
    if event == "pause":
        ui.controller.toggle_pause()
    elif event == "clear":
        ui.controller.clear_personal_data()
    else:
        ui.controller.new_conversation()
    qtbot.keySequence(field, QKeySequence(QKeySequence.StandardKey.Undo))
    assert field.text() == ""


def test_clearing_while_paused_stops_promising_the_text_back(ui: Ui, qtbot: QtBot) -> None:
    quick, home = ui.window.overlay, ui.window.home
    quick.input.setText(SECRET)
    home.input.setText(SECRET)
    ui.controller.toggle_pause()
    assert "comes back" in quick.input.placeholderText()
    assert "comes back" in home.input.placeholderText()
    ui.controller.clear_personal_data()
    assert "comes back" not in quick.input.placeholderText()
    assert "comes back" not in home.input.placeholderText()


# -- long unbroken text ------------------------------------


def test_a_long_unbroken_word_wraps_inside_its_label(qtbot: QtBot) -> None:
    word = "W" * 200
    text = wrapped(f"Open {word}", role="exact")
    qtbot.addWidget(text)
    before = text.heightForWidth(300)  # measured before it is shown, as a layout does
    text.show()
    assert text.minimumSizeHint().width() <= 300
    assert text.heightForWidth(300) == before
    layouts, height = text._lay_out(300)
    lines = [layouts[0].lineAt(n) for n in range(layouts[0].lineCount())]
    assert all(line.naturalTextWidth() <= 300 for line in lines)
    assert sum(line.textLength() for line in lines) == len(text.text())
    assert before >= height
    assert text.text() == f"Open {word}"  # nothing inserted into the text itself


def test_the_approval_window_shows_all_of_a_long_link(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot, f"remind me to open {LONG_LINK} at 5 pm")
    qtbot.wait(30)
    exact = approval.value_label("Reminder")
    assert exact.text() == f"Open {LONG_LINK}"
    view = approval.details_scroll.viewport()
    assert approval.details_scroll.widget().width() <= view.width()
    assert exact.width() <= view.width()
    assert exact.height() >= exact.heightForWidth(exact.width())
    assert exact.heightForWidth(exact.width()) >= 2 * exact.fontMetrics().lineSpacing()


def test_the_last_character_of_a_long_word_is_painted(ui: Ui, qtbot: QtBot) -> None:
    # What is being approved must be seen whole, not only measured: change the end, and the
    # picture has to change.
    pictures = []
    for end in "XY":
        text = wrapped(LONG_LINK + end, role="exact")
        qtbot.addWidget(text)
        text.resize(300, text.heightForWidth(300))
        text.show()
        pictures.append(text.grab().toImage())
    assert pictures[0].size() == pictures[1].size()
    assert pictures[0] != pictures[1]


# -- text that looks like HTML ------------------------------------

MARKUP = "<b>call</b><br><img src='file:///C:/x.png'> & <a href='x'>Sam</a>"


def _read_as_tooltip(tip: str) -> str:
    """The text a tooltip shows: Qt reads it as HTML when it looks like HTML."""
    if not GuiQt.mightBeRichText(tip):
        return tip
    page = QTextDocument()
    page.setHtml(tip)
    return page.toPlainText()


def test_a_tooltip_shows_markup_as_text(qtbot: QtBot) -> None:
    text = ElidedLabel(MARKUP)
    qtbot.addWidget(text)
    assert _read_as_tooltip(text.toolTip()) == MARKUP
    spoken = QAccessible.queryAccessibleInterface(text)  # Qt falls back to the tooltip here
    assert spoken.text(QAccessible.Text.Description) == MARKUP
    text.setText("")
    assert text.toolTip() == ""  # an empty tooltip must not pop up


def test_no_tooltip_loads_an_image_named_in_the_owners_text(ui: Ui) -> None:
    home = ui.window.home
    turn = ui.core.submit_text(f"remind me to open {MARKUP} in 10 minutes")
    assert turn.request is not None
    ui.core.approve(turn.request.id, turn.request.content_digest)
    home.input.setText(f"earlier {MARKUP}")
    ui.controller.toggle_pause()
    home.input.setText("later")
    ui.controller.toggle_pause()
    assert "earlier" in home.saved_bar.text_label.text()
    tips = [w.toolTip() for w in ui.window.findChildren(QWidget)]
    assert sum("img" in tip for tip in tips) >= 2  # the saved text and "Coming up"
    assert not any("<img" in tip for tip in tips)


# -- quick ask over a question ------------------------------------


def test_the_shortcut_does_not_open_quick_ask_over_a_question(ui: Ui, qtbot: QtBot) -> None:
    dialog = ConfirmDialog(ui.window, Confirmation("Delete?", "This can't be undone.", "Delete"))
    qtbot.addWidget(dialog)
    dialog.show()  # modal: quick ask could not take the keyboard
    assert QApplication.activeModalWidget() is dialog
    ui.window.overlay.toggle()
    assert not ui.window.overlay.isVisible()
    dialog.close()
    ui.window.overlay.toggle()
    assert ui.window.overlay.isVisible()


def test_a_windows_setting_change_after_shutdown_is_ignored(ui: Ui) -> None:
    ui.controller.shutdown()
    ui.env.store.close()
    ui.controller.refresh_motion()  # queued before Eva closed its database


# -- the reminder card ------------------------------------


def _due_card(ui: Ui, text: str) -> None:
    turn = ui.core.submit_text(f"remind me to {text} in 1 minutes")
    assert turn.request is not None
    ui.core.approve(turn.request.id, turn.request.content_digest)
    ui.clock.advance(61)
    ui.controller.tick()


def test_a_card_masked_during_pause_fits_its_text_after_resume(ui: Ui, qtbot: QtBot) -> None:
    ui.controller.toggle_pause()
    ui.controller.toggle_pause()
    long = "water every plant on the balcony and " * 5 + "stop"
    turn = ui.core.submit_text(f"remind me to {long} in 1 minutes")
    assert turn.request is not None
    ui.core.approve(turn.request.id, turn.request.content_digest)
    ui.controller.toggle_pause()
    ui.clock.advance(61)
    ui.controller.tick()
    card = ui.window.reminder_popup
    qtbot.wait(20)
    ui.controller.toggle_pause()
    qtbot.wait(20)
    title = card.title_label
    assert title.text().startswith("Water every plant")
    assert title.height() >= title.heightForWidth(title.width())


def test_a_masked_card_waits_for_resume(ui: Ui, qtbot: QtBot) -> None:
    turn = ui.core.submit_text("remind me to stretch in 1 minutes")
    assert turn.request is not None
    ui.core.approve(turn.request.id, turn.request.content_digest)
    ui.controller.toggle_pause()
    ui.clock.advance(61)
    ui.controller.tick()
    card = ui.window.reminder_popup
    assert card.isVisible() and not card.dismiss_button.isEnabled()
    qtbot.keyClick(card, Qt.Key.Key_Escape)
    assert not card.isVisible()
    ui.controller.toggle_pause()
    assert card.isVisible() and card.title_label.text() == "Stretch"
    assert card.dismiss_button.isEnabled()


# -- the approval window ------------------------------------


def test_review_restores_a_minimised_approval_window(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    approval.showMinimized()
    approval.present()
    assert not approval.isMinimized() and approval.isVisible()


def test_a_failed_approve_can_still_be_closed_and_canceled(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)

    def fail(_request: str, _digest: bytes) -> None:
        raise sqlite3.OperationalError("disk full")

    approval._on_approve = fail
    approval.approve_button.setEnabled(True)
    with pytest.raises(sqlite3.OperationalError):
        approval._approve()
    assert approval.deny_button.isEnabled()
    approval.close()
    assert ui.core.pending() == []


def test_approve_sends_the_digest_of_the_details_on_screen(ui: Ui, qtbot: QtBot) -> None:
    from dataclasses import replace

    approval = open_approval(ui, qtbot)
    shown = approval._view.digest
    sent: list[bytes] = []
    approval._on_approve = lambda _request, digest: sent.append(digest)
    approval.refresh(replace(approval._view, digest=b"other details"))
    approval.approve_button.setEnabled(True)
    approval._approve()
    assert sent == [shown]


# -- the timer ------------------------------------


def test_a_tick_that_keeps_failing_slows_down(ui: Ui, monkeypatch: pytest.MonkeyPatch) -> None:
    turn = ui.core.submit_text("remind me to stretch in 1 minutes")
    assert turn.request is not None
    ui.core.approve(turn.request.id, turn.request.content_digest)
    ui.controller.start_timer()
    ui.clock.advance(61)

    def full() -> None:
        raise sqlite3.OperationalError("database or disk is full")

    waits = []
    with monkeypatch.context() as patch:
        patch.setattr(ui.core, "tick", full)
        for _ in range(8):
            with pytest.raises(sqlite3.OperationalError):
                ui.controller.tick()
            waits.append(ui.controller.timer_interval())
    assert waits[0] >= 1000 and waits == sorted(waits) and waits[-1] == 30_000
    got: list[Delivered] = []
    ui.controller.reminder_delivered.connect(got.extend)
    ui.controller.tick()  # the disk has room again: the reminder still arrives, once
    assert [card.title for card in got] == ["Stretch"]


# -- answers from Privacy and security that must match what happened ---------------------------


@pytest.mark.parametrize(
    "button", ["delete_reminders_button", "clear_button", "factory_reset_button", "clean_button"]
)
def test_a_delete_refused_by_the_lock_says_so(ui: Ui, qtbot: QtBot, button: str) -> None:
    # Eva can be locked from the tray while the question is on screen.
    from eva.desktop.ui.pages.privacy import LOCKED_RESULT

    page = ui.window.privacy_page
    _due_card(ui, "stretch")
    asked = []
    left = []
    ui.controller.factory_reset_requested.connect(lambda: left.append(True))

    def lock_then_agree(confirmation: object) -> bool:
        asked.append(confirmation)
        ui.controller.lock()
        return True

    page.ask = lock_then_agree
    if button == "clean_button":
        ui.controller.lock()  # nothing to clean up is not the reason either
    getattr(page, button).click()
    ui.controller.unlock()
    assert page.result_label.text() == LOCKED_RESULT
    assert left == [] and len(ui.controller.reminders()) == 1


def test_an_unfinished_check_is_not_called_leftover_data() -> None:
    from eva.core.application import ClearReport, ClearStep
    from eva.desktop.ui.pages.privacy import clear_result_text

    steps = (ClearStep("records", True), ClearStep("backups", True), ClearStep("verify", False))
    text = clear_result_text(ClearReport(steps))
    assert "could not confirm" in text and "was not removed" not in text


# -- clean-up on hold ------------------------------------


def test_a_hold_found_at_start_shows_at_once(ui: Ui, qtbot: QtBot) -> None:
    ui.clock.advance(8 * 86400)
    core = EvaCore.create(ui.env.store, ui.clock, ui.env.keyring.audit_mac, ZONE)
    controller = DesktopController(core, reduce_motion=True)
    window = MainWindow(controller)
    qtbot.addWidget(window)
    controller.startup()  # no tick yet: those are up to 30 seconds apart
    assert core.retention_status().held
    assert window.retention_banner.isVisibleTo(window)


# -- motion ------------------------------------


def _orbs_still(window: MainWindow) -> list[bool]:
    orbs = (window.topbar.orb, *window.home.cores(), window.overlay.mark, window.floating.core)
    return [orb._reduce_motion for orb in orbs]


def test_motion_follows_windows_again_without_a_restart(ui: Ui, qtbot: QtBot) -> None:
    windows = {"still": False}
    controller = DesktopController(ui.core, reduce_motion=lambda: windows["still"])
    window = MainWindow(controller)
    qtbot.addWidget(window)
    combo = window.settings_page.motion
    assert _orbs_still(window) == [False] * 5
    combo.setCurrentIndex([v for _t, v in MOTION_CHOICES].index(True))
    assert _orbs_still(window) == [True] * 5 and controller.reduce_motion
    combo.setCurrentIndex([v for _t, v in MOTION_CHOICES].index(None))
    assert _orbs_still(window) == [False] * 5 and not controller.reduce_motion
    windows["still"] = True  # changed in Windows while Eva runs
    controller.refresh_motion()
    assert _orbs_still(window) == [True] * 5
    controller.set_setting("ui.reduce_motion", False)
    controller.refresh_motion()  # the owner's own choice wins over Windows
    assert _orbs_still(window) == [False] * 5
