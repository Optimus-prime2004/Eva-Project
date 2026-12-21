"""Desktop UI behaviour on Qt's offscreen platform, against the real core and store."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import QAbstractButton, QComboBox, QLabel, QLineEdit, QWidget
from pytestqt.qtbot import QtBot

from eva.core.domain.models import ReminderState
from eva.desktop.ui.approval_window import ApprovalWindow
from eva.desktop.ui.fonts import load_fonts
from eva.desktop.ui.instance import acquire_instance_lock
from eva.desktop.ui.presence import PresenceState
from tests.gui.conftest import Ui

EXPIRED_TEXT = "This request expired. Nothing was changed."


def open_approval(
    ui: Ui, qtbot: QtBot, text: str = "remind me to call the bank at 5 pm"
) -> ApprovalWindow:
    ui.say(qtbot, text)
    windows = ui.window.approval_windows()
    assert len(windows) == 1, ui.controller.messages[-1].text
    return windows[0]


def last_eva_text(ui: Ui) -> str:
    return [m.text for m in ui.controller.messages if m.author == "eva"][-1]


def test_reminder_clarifies_then_opens_approval_window(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to call the bank at 5")
    assert last_eva_text(ui) == "5 AM or 5 PM?"
    assert ui.window.approval_windows() == []
    ui.say(qtbot, "5 pm")
    (approval,) = ui.window.approval_windows()
    assert approval.isVisible() and approval.isWindow()
    assert approval.title_label.text() == "Create a reminder?"
    assert ("Reminder", "Call the bank") in approval.shown_rows()
    assert approval.request_label.font().family() == ui.fonts.mono


def test_initial_focus_is_deny(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    assert approval.focusWidget() is approval.deny_button


def test_approve_arms_after_one_second(ui: Ui, qtbot: QtBot) -> None:
    started = time.monotonic()
    approval = open_approval(ui, qtbot)
    assert not approval.approve_button.isEnabled()
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    assert time.monotonic() - started >= 0.9


def test_enter_on_open_window_denies_rather_than_approves(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.keyClick(approval.deny_button, Qt.Key.Key_Return)
    assert ui.core.reminders() == []
    assert not approval.isVisible()


def test_countdown_text(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    assert approval.countdown_label.text() == "Expires in 2:00"
    ui.clock.advance(6)
    ui.controller.tick()
    assert approval.countdown_label.text() == "Expires in 1:54"


def test_expiry_greys_window(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    ui.clock.advance(121)
    ui.controller.tick()
    assert approval.status_label.text() == EXPIRED_TEXT
    assert not approval.approve_button.isEnabled()
    assert approval.property("closed") is True
    assert ui.core.reminders() == []


def test_deny_closes_and_leaves_reminders_unchanged(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.mouseClick(approval.deny_button, Qt.MouseButton.LeftButton)
    assert not approval.isVisible()
    assert ui.core.reminders() == [] and ui.core.pending() == []
    assert last_eva_text(ui) == "Denied. Nothing was changed."


def test_approve_once_creates_reminder(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)
    (reminder,) = ui.core.reminders()
    assert reminder.state is ReminderState.SCHEDULED
    assert last_eva_text(ui).startswith("Approved once.")
    assert "Call the bank" in ui.window.reminders_page.upcoming_titles()


def test_pause_everything_cancels_pending_and_shows_paused(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.mouseClick(ui.window.pause_button, Qt.MouseButton.LeftButton)
    assert ui.core.paused and ui.core.pending() == []
    assert ui.window.presence_label.text() == "Paused"
    assert ui.window.pause_button.text() == "Resume"
    assert not approval.approve_button.isEnabled()
    ui.say(qtbot, "remind me to call the bank at 6 pm")
    assert "paused" in last_eva_text(ui).lower()
    assert len(ui.window.approval_windows()) == 1  # no new window for a refused request


def test_typed_approval_word_does_nothing(ui: Ui, qtbot: QtBot) -> None:
    open_approval(ui, qtbot)
    ui.say(qtbot, "approved")
    assert "Approve button" in last_eva_text(ui)
    assert len(ui.core.pending()) == 1 and ui.core.reminders() == []


def test_chat_text_is_plain(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "<b>bold</b> <img src=x>")
    labels = [
        label for label in ui.window.home.transcript.findChildren(QLabel)
        if "<b>bold</b>" in label.text()
    ]  # fmt: skip
    assert labels and all(label.textFormat() is Qt.TextFormat.PlainText for label in labels)
    every = ui.window.home.transcript.findChildren(QLabel)
    assert all(label.textFormat() is Qt.TextFormat.PlainText for label in every)


def test_translation_shows_demo_label(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, 'translate "good morning" to tamil')
    texts = [label.text() for label in ui.window.home.transcript.findChildren(QLabel)]
    assert "காலை வணக்கம்" in texts
    assert "Sample translation (demo data, not a translator)" in texts


def _interactive(root: QWidget) -> list[QWidget]:
    found: list[QWidget] = []
    for kind in (QAbstractButton, QLineEdit, QComboBox):
        found.extend(w for w in root.findChildren(kind) if w.isVisibleTo(root))
    return found


def test_every_interactive_widget_has_an_accessible_name(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    roots: list[QWidget] = [ui.window, approval, ui.window.overlay]
    for page in ui.window.pages():
        ui.window.show_page(page)
        missing = [w for w in _interactive(ui.window) if not w.accessibleName()]
        assert missing == [], [type(w).__name__ + ":" + w.objectName() for w in missing]
    for root in roots[1:]:
        missing = [w for w in _interactive(root) if not w.accessibleName()]
        assert missing == [], [type(w).__name__ + ":" + w.objectName() for w in missing]


def test_targets_are_at_least_40px(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    for button in (approval.deny_button, approval.approve_button, ui.window.pause_button):
        assert button.minimumHeight() >= 40 or button.sizeHint().height() >= 40


def test_right_panel_hidden_below_960px(ui: Ui, qtbot: QtBot) -> None:
    ui.window.resize(900, 700)
    qtbot.waitUntil(lambda: not ui.window.right_panel.isVisible(), timeout=1000)
    ui.window.resize(1280, 800)
    qtbot.waitUntil(ui.window.right_panel.isVisible, timeout=1000)


def test_reminder_popup_on_delivery_and_dismiss(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot, "remind me to stretch in 10 minutes")
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)
    ui.clock.advance(600)
    ui.controller.tick()
    popup = ui.window.reminder_popup
    assert popup.isVisible() and popup.title_label.text() == "Stretch"
    qtbot.mouseClick(popup.dismiss_button, Qt.MouseButton.LeftButton)
    assert not popup.isVisible()
    assert ui.core.startup().undismissed == []


def test_lock_hides_content(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to stretch in 10 minutes")
    qtbot.mouseClick(ui.window.lock_button, Qt.MouseButton.LeftButton)
    assert ui.core.locked
    assert ui.window.presence_label.text() == "Locked"
    assert ui.window.is_content_hidden()
    qtbot.mouseClick(ui.window.unlock_button, Qt.MouseButton.LeftButton)
    assert not ui.core.locked and not ui.window.is_content_hidden()


def test_presence_states_have_text_labels(ui: Ui) -> None:
    for state in PresenceState:
        assert state.label


def test_overlay_uses_the_same_conversation(ui: Ui, qtbot: QtBot) -> None:
    overlay = ui.window.overlay
    overlay.show()
    overlay.input.setText("help")
    qtbot.keyClick(overlay.input, "\r")
    assert "remind me to" in overlay.reply_label.text()
    assert ui.controller.messages[-1].author == "eva"


def test_activity_page_verifies_history(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to stretch in 10 minutes")
    page = ui.window.activity_page
    ui.window.show_page(page)
    qtbot.mouseClick(page.verify_button, Qt.MouseButton.LeftButton)
    assert page.verify_label.text().startswith("History verified")


def test_privacy_page_lists_real_states(ui: Ui) -> None:
    page = ui.window.privacy_page
    text = " ".join(label.text() for label in page.findChildren(QLabel))
    assert "Not available in this build" in text and "Cloud AI" in text


def test_tamil_font_covers_tamil_block() -> None:
    fonts = load_fonts()
    assert "Mukta Malar" in fonts.ui and "JetBrains Mono" in fonts.mono
    metrics = QFontMetrics(QFont(fonts.ui))
    for code_point in (0x0B85, 0x0B95, 0x0BCD, 0x0BF2):
        assert metrics.inFontUcs4(code_point), hex(code_point)


def test_second_instance_refused(tmp_path: Path) -> None:
    first = acquire_instance_lock(tmp_path / "eva.lock")
    assert first is not None
    try:
        assert acquire_instance_lock(tmp_path / "eva.lock") is None
    finally:
        first.unlock()
    again = acquire_instance_lock(tmp_path / "eva.lock")
    assert again is not None
    again.unlock()


@pytest.mark.parametrize("width", [640, 960, 1600])
def test_window_lays_out_at_common_widths(ui: Ui, qtbot: QtBot, width: int) -> None:
    ui.window.resize(width, 720)
    qtbot.wait(10)
    assert ui.window.home.input.isVisible()
