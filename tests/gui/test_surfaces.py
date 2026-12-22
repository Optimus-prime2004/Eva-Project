"""What each open window shows, and does, in awkward moments (E0.2 review)."""

from __future__ import annotations

import sqlite3

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from pytestqt.qtbot import QtBot

from eva.core.application import Delivered
from eva.desktop.ui.overlay import Overlay
from eva.desktop.ui.widgets import wrapped
from tests.gui.conftest import Ui
from tests.gui.test_desktop import open_approval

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


# -- long unbroken text ---------------------------------------------------------------------------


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


# -- the reminder card ----------------------------------------------------------------------------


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


# -- the approval window --------------------------------------------------------------------------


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


# -- the timer ------------------------------------------------------------------------------------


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
