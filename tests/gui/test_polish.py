"""E0.2 polish: the kolam mark, the welcome screen, formatted replies, the approval window's
order of importance and empty states. Plain text only; nothing here may look like approval."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtWidgets import QLabel, QPushButton, QWidget
from pytestqt.qtbot import QtBot

from eva.desktop.ui.controller import ChatMessage
from eva.desktop.ui.orb import kolam_crossings, kolam_dots, kolam_path
from eva.desktop.ui.replies import ReplyView
from tests.gui.conftest import Ui
from tests.gui.test_desktop import open_approval


def _cut_labels(root: QWidget) -> list[str]:
    """Visible word-wrapped labels given less height than their text needs."""
    return [
        w.text()
        for w in root.findChildren(QLabel)
        if w.isVisibleTo(root) and w.wordWrap() and w.height() < w.heightForWidth(w.width())
    ]


def _top(widget: QWidget, window: QWidget) -> int:
    return widget.mapTo(window, QPoint(0, 0)).y()


# -- identity -----------------------------------------------------------------------------------


def test_kolam_is_one_thread_looped_around_five_dots() -> None:
    path, dots = kolam_path(100.0), kolam_dots(100.0)
    path.setFillRule(Qt.FillRule.WindingFill)
    assert len(dots) == 5
    assert all(path.contains(dot) for dot in dots)
    # One closed line: a single move, then only lines back to the start.
    moves = [i for i in range(path.elementCount()) if path.elementAt(i).isMoveTo()]
    assert moves == [0]
    # The line stays inside its box and looks the same after a quarter turn.
    box = path.boundingRect().adjusted(1e-6, 1e-6, -1e-6, -1e-6)
    assert box.left() >= 0 and box.top() >= 0 and box.right() <= 100 and box.bottom() <= 100
    assert box.width() == pytest.approx(box.height(), abs=0.5)
    # It crosses itself once per outer dot, between that dot and the centre.
    centre = dots[2]
    crossings = kolam_crossings(100.0)
    assert len(crossings) == 4
    for point in crossings:
        outer = min((d for d in dots if d != centre), key=lambda d: _distance(point, d))
        reach = _distance(centre, outer)
        assert 0 < _distance(point, centre) < reach and _distance(point, outer) < reach


def _distance(a: QPointF, b: QPointF) -> float:
    return ((a.x() - b.x()) ** 2 + (a.y() - b.y()) ** 2) ** 0.5


# -- welcome ------------------------------------------------------------------------------------


def test_welcome_shows_the_date_and_what_is_left_today(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    assert "December" in home.today_label.text() or "," in home.today_label.text()
    assert "No reminders left today" in home.today_label.text()
    approval = open_approval(ui, qtbot, "remind me to stretch in 10 minutes")
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)
    ui.controller.new_conversation()
    assert "1 reminder left today" in home.today_label.text()
    ui.controller.toggle_pause()  # how many there are is private too
    assert "reminder" not in home.today_label.text()


def test_welcome_sits_in_the_middle_until_the_first_message(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    qtbot.wait(20)
    view = home.transcript_scroll.viewport()
    above = _top(home.hero, home) - _top(view, home)
    below = view.height() - above - home.hero.height()
    assert above > 40 and abs(above - below) < view.height() * 0.3
    ui.say(qtbot, "help")
    qtbot.wait(20)
    first = home.transcript.findChildren(QLabel)
    assert first and not home.hero.isVisibleTo(home)
    assert not home.lead.isVisibleTo(home)


def test_a_suggestion_selects_the_part_to_change(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    (chip,) = [b for b in home.suggestion_buttons if "call the bank" in b.text()]
    qtbot.mouseClick(chip, Qt.MouseButton.LeftButton)
    assert home.input.text() == "Remind me to call the bank at 5 pm"
    assert home.input.textCursor().selectedText() == "call the bank"
    assert ui.controller.messages == []  # filled in, never sent
    qtbot.keyClicks(home.input, "pay the rent")
    assert home.input.text() == "Remind me to pay the rent at 5 pm"


# -- replies ------------------------------------------------------------------------------------


def _commands(root: QWidget) -> list[QPushButton]:
    return [b for b in root.findChildren(QPushButton) if b.property("kind") == "command"]


def test_help_reply_renders_commands_as_a_list(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    ui.say(qtbot, "what can you do")
    rows = _commands(home.transcript)
    assert [r.text() for r in rows][:2] == [
        "remind me to call the bank at 5 pm",
        "remind me to stretch in 10 minutes",
    ]
    assert len(rows) == 7
    said = len(ui.controller.messages)
    qtbot.mouseClick(rows[1], Qt.MouseButton.LeftButton)
    assert home.input.text() == "remind me to stretch in 10 minutes"
    assert len(ui.controller.messages) == said  # filled in, never sent


def test_only_the_real_help_reply_becomes_buttons(qtbot: QtBot) -> None:
    # A reply that quotes someone's text must stay text, whatever it looks like.
    view = ReplyView()
    qtbot.addWidget(view)
    view.setText("Here is what I can do:\n\nremind me to pay <b>Ravi</b>\nstop\n\nBye.")
    assert _commands(view) == []
    texts = [w.text() for w in view.findChildren(QLabel)]
    assert texts == ["Here is what I can do:", "remind me to pay <b>Ravi</b>\nstop", "Bye."]
    assert all(w.textFormat() is Qt.TextFormat.PlainText for w in view.findChildren(QLabel))


def test_consecutive_eva_messages_share_one_header(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    ui.say(qtbot, "help")
    ui.say(qtbot, "remind me to call the bank at 5 pm")
    ui.controller.messages.append(ChatMessage("eva", "A second line in a row."))
    ui.controller.conversation_changed.emit()
    assert len(home.findChildren(QLabel, "evaAvatar")) == 2  # help, then the reminder
    names = [w for w in home.findChildren(QLabel) if w.property("author") == "eva"]
    assert len(names) == 2


def test_an_approved_request_is_confirmed_with_a_check(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot, "remind me to stretch in 10 minutes")
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)
    assert ui.controller.messages[-1].done
    assert not any(m.done for m in ui.controller.messages[:-1])
    marks = ui.window.home.findChildren(QLabel, "doneMark")
    assert len(marks) == 1 and marks[0].accessibleName() == "Done"


def test_quick_ask_shows_the_same_command_list(ui: Ui, qtbot: QtBot) -> None:
    quick = ui.window.overlay
    quick.toggle()
    quick.input.setText("help")
    qtbot.keyClick(quick.input, Qt.Key.Key_Return)
    rows = _commands(quick)
    assert len(rows) == 7
    qtbot.mouseClick(rows[0], Qt.MouseButton.LeftButton)
    assert quick.input.text() == "remind me to call the bank at 5 pm"


# -- the approval window ------------------------------------------------------------------------


def test_approval_window_leads_with_what_and_when(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.wait(20)
    assert approval.primary_names() == ["Reminder", "When"]
    what, when = approval.value_label("Reminder"), approval.value_label("When")
    assert what.text() == "Call the bank"
    assert when.font().pixelSize() > approval.value_label("Cost").font().pixelSize()
    order = [_top(approval.value_label(n), approval) for n in ("Reminder", "When", "Target")]
    assert order == sorted(order)
    # Every row the core sent is still on the window, in full.
    view = ui.core.request_view(approval.request_id)
    assert view is not None and approval.shown_rows() == list(view.rows)
    assert "no real authentication" in approval.verification_label.text()


def test_cancel_request_leads_with_its_effect(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot, "remind me to stretch in 10 minutes")
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)
    (reminder,) = ui.core.reminders()
    ui.controller.request_cancel_reminder(reminder.id)
    (cancel,) = ui.window.approval_windows()
    assert "Effect" in cancel.primary_names()


def test_countdown_bar_tracks_expiry(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    assert approval.expiry_bar.fraction() == pytest.approx(1.0, abs=0.02)
    assert not approval.expiry_bar.urgent()
    ui.clock.advance(60)
    ui.controller.tick()
    assert approval.expiry_bar.fraction() == pytest.approx(0.5, abs=0.02)
    ui.clock.advance(45)
    ui.controller.tick()
    assert approval.expiry_bar.urgent()
    assert "0:15" in approval.countdown_label.text()  # the words say it too


# -- empty states and the sidebar ---------------------------------------------------------------


def test_empty_state_text_is_never_cut(ui: Ui, qtbot: QtBot) -> None:
    window = ui.window
    for width in (1280, 900, 683, 480):
        window.resize(width, 700)
        for page in (window.reminders_page, window.activity_page):
            window.show_page(page)
            qtbot.wait(15)
            assert _cut_labels(page) == [], (width, type(page).__name__)


def test_the_current_page_is_marked_by_more_than_colour(ui: Ui) -> None:
    nav = ui.window.sidebar.nav_buttons()
    ui.window.show_page(ui.window.reminders_page)
    marked = [b.accessibleDescription() for b in nav]
    assert marked.count("Current page") == 1 and nav[1].accessibleDescription() == "Current page"


def test_command_notes_stay_on_one_line_when_there_is_room(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    ui.say(qtbot, "help")
    note = "cancels pending requests and blocks new ones"
    for width, one_line in ((1280, True), (480, False)):
        ui.window.resize(width, 820)
        (shown,) = [w for w in home.transcript.findChildren(QLabel) if w.text() == note]
        (command,) = [r for r in _commands(home.transcript) if r.text() == "pause everything"]

        def settled(note: QLabel = shown, row: QWidget = command, beside: bool = one_line) -> None:
            if beside:
                assert note.sizeHint().height() < 2 * note.fontMetrics().lineSpacing()
            assert (_top(note, home) < _top(row, home) + row.height()) is beside
            assert _cut_labels(home.transcript) == []

        qtbot.waitUntil(settled, timeout=2000)  # a real desktop lays out over several frames


def test_approval_window_is_as_tall_as_its_details_need(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.wait(30)
    band = approval.verification
    bottom = band.mapTo(approval, QPoint(0, band.height())).y()
    footer = approval.deny_button.mapTo(approval, QPoint(0, 0)).y()
    assert 0 < footer - bottom < 56  # the divider and its margins, not an empty stretch
    assert approval.details_scroll.verticalScrollBar().maximum() == 0


def test_an_expired_request_says_so_in_view(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.wait(30)
    ui.clock.advance(121)
    ui.controller.tick()
    qtbot.wait(30)
    status, view = approval.status_label, approval.details_scroll.viewport()
    assert "expired" in status.text() and status.isVisibleTo(approval)
    assert _top(status, approval) < _top(approval.value_label("Reminder"), approval)
    assert _top(status, approval) + status.height() <= _top(view, approval) + view.height()
    assert approval.details_scroll.verticalScrollBar().maximum() == 0
    assert _cut_labels(approval) == []


def test_a_shortened_approval_window_scrolls_and_recovers(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.wait(30)
    full = approval.height()
    approval.resize(approval.width(), full - 120)
    qtbot.wait(30)
    assert approval.details_scroll.verticalScrollBar().isVisibleTo(approval)
    assert approval.details_scroll.verticalScrollBar().maximum() > 0
    approval.resize(approval.width(), full)
    qtbot.wait(30)
    assert approval.details_scroll.verticalScrollBar().maximum() == 0
