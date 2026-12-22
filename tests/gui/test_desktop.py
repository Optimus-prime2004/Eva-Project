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
from eva.desktop.ui.orb import OrbState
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
    # The canceled window closed with the pause (it showed reminder text), and a refused
    # request opens no window.
    assert ui.window.approval_windows() == []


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


def test_pending_request_stays_reachable_when_narrow(ui: Ui, qtbot: QtBot) -> None:
    # E0 showed waiting requests in a right-hand panel that hid below 960 px; E0.1 shows them
    # in a strip above the composer, which stays at every width.
    open_approval(ui, qtbot)
    ui.window.resize(600, 600)
    strip = ui.window.home.pending_strip
    qtbot.waitUntil(lambda: strip.review_button.isVisibleTo(ui.window), timeout=1000)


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
    for state in OrbState:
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


# -- defects found by the real-platform screenshot walkthrough --------------------------------


def _visible_texts(root: QWidget, top: QWidget) -> list[str]:
    return [w.text() for w in root.findChildren(QLabel) if w.isVisibleTo(top) and w.text()]


def test_replaced_rows_are_not_left_on_screen(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot, "remind me to call the plumber at 5 pm")
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)
    page = ui.window.reminders_page
    ui.window.show_page(page)
    qtbot.wait(20)  # Qt shows widgets newly added to a visible layout via a queued call
    assert _visible_texts(page, ui.window).count("Call the plumber") == 1
    ui.window.sidebar.new_conversation.emit()  # the welcome view with "Coming up" returns
    hero = ui.window.home.hero
    qtbot.wait(20)
    assert _visible_texts(hero, hero).count("Call the plumber") == 1


def test_transcript_follows_new_messages(ui: Ui, qtbot: QtBot) -> None:
    ui.window.resize(900, 600)
    for _ in range(4):
        ui.say(qtbot, "help")
    bar = ui.window.home.transcript_scroll.verticalScrollBar()
    qtbot.waitUntil(lambda: bar.maximum() > 0 and bar.value() == bar.maximum(), timeout=2000)


def test_wrapped_text_is_not_clipped_on_lock_screen(ui: Ui, qtbot: QtBot) -> None:
    qtbot.mouseClick(ui.window.lock_button, Qt.MouseButton.LeftButton)
    qtbot.wait(50)
    for widget in ui.window.findChildren(QLabel):
        if widget.isVisibleTo(ui.window) and widget.wordWrap():
            assert widget.height() >= widget.heightForWidth(widget.width()), widget.text()


def test_digits_render_at_cap_height(ui: Ui) -> None:
    from PySide6.QtGui import QColor, QImage, QPainter

    def ink(text: str) -> int:
        probe = QLabel(text)
        probe.ensurePolished()
        image = QImage(200, 80, QImage.Format.Format_ARGB32)
        image.fill(QColor("white"))
        painter = QPainter(image)
        font = probe.font()
        font.setPixelSize(40)  # large enough to tell figure styles apart
        painter.setFont(font)
        painter.setPen(QColor("black"))
        painter.drawText(10, 60, text)
        painter.end()
        rows = [
            y for y in range(80) if any(image.pixelColor(x, y).value() < 128 for x in range(200))
        ]
        return max(rows) - min(rows) + 1

    assert ink("0") >= ink("H") - 1  # lining figures, so "E0" never reads as "Eo"


def test_activity_columns_fit_their_text(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)
    ui.window.show_page(ui.window.activity_page)
    table = ui.window.activity_page.table
    qtbot.wait(20)
    metrics = QFontMetrics(table.font())
    for column in (0, 2):
        for row in range(table.rowCount()):
            item = table.item(row, column)
            if item is not None and item.text():
                # Slack for fractional display scaling (125% rounds glyphs wider than 1x metrics).
                needed = metrics.horizontalAdvance(item.text()) + 16
                assert table.columnWidth(column) >= needed, item.text()


def test_locked_tray_icon_is_drawn(ui: Ui) -> None:
    from eva.desktop.ui.brand import logo_pixmap

    image = logo_pixmap(32, OrbState.LOCKED).toImage()
    assert any(image.pixelColor(x, y).alpha() > 0 for x in range(32) for y in range(32))


def test_settings_shows_data_folder_without_account_name() -> None:
    from eva.desktop.ui.pages.settings import display_path

    env = {"LOCALAPPDATA": r"C:\Users\Someone\AppData\Local", "USERPROFILE": r"C:\Users\Someone"}
    assert display_path(r"C:\Users\Someone\AppData\Local\Eva", env) == r"%LOCALAPPDATA%\Eva"
    assert display_path(r"c:\users\someone\Documents\Eva", env) == r"%USERPROFILE%\Documents\Eva"
    assert display_path(r"D:\EvaData", env) == r"D:\EvaData"
    assert display_path(r"C:\Users\SomeoneElse\Eva", env) == r"C:\Users\SomeoneElse\Eva"


def test_dividers_are_hairlines(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.wait(20)
    rules = [w for w in approval.findChildren(QWidget) if w.property("rule")]
    assert rules and all(r.height() == 1 for r in rules), [r.height() for r in rules]


def test_every_widget_uses_full_height_figures(ui: Ui, qtbot: QtBot) -> None:
    qtbot.wait(20)
    tag = QFont.Tag("tnum")
    missing = {
        f"{type(w).__name__}:{w.objectName()}"
        for w in ui.window.findChildren(QWidget)
        if w.font().featureValue(tag) != 1
    }
    assert not missing


@pytest.mark.parametrize(("mode", "text_scale"), [("dark", 100), ("light", 125)])
def test_windows_class_fonts_give_way_to_evas_font(ui: Ui, mode: str, text_scale: int) -> None:
    """Every style change makes Windows hand menus and item views their own font (Segoe UI
    9 pt). Eva's font, figures and text size must win there too (EVA_GUI_REAL=1 shows it)."""
    from PySide6.QtWidgets import QApplication

    from eva.desktop.ui.theme import install_theme

    install_theme(QApplication.instance(), ui.fonts, mode=mode, text_scale=text_scale)  # type: ignore[arg-type]
    expected = QApplication.font()
    assert expected.featureValue(QFont.Tag("tnum")) == 1
    for name in ("QMenu", "QAbstractItemView", "QListView", "QHeaderView", "QComboBox"):
        # PySide6 accepts only str here at run time, although its stub says bytes.
        font = QApplication.font(name)  # type: ignore[call-overload]
        got = (font.family(), font.pixelSize(), font.featureValue(QFont.Tag("tnum")))
        assert got == (expected.family(), expected.pixelSize(), 1), name


def test_table_cells_paint_full_height_figures(ui: Ui, qtbot: QtBot) -> None:
    """Windows item views drop font features when they lay out cell text (EVA_GUI_REAL=1
    shows it); the activity table paints its cells like labels do."""
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem

    from eva.desktop.ui.widgets import PlainTextDelegate

    assert isinstance(ui.window.activity_page.table.itemDelegate(), PlainTextDelegate)
    table = QTableWidget(1, 2)
    qtbot.addWidget(table)
    table.setItemDelegate(PlainTextDelegate(table))
    table.resize(400, 120)
    for column, text in enumerate(("0000", "HHHH")):
        table.setItem(0, column, QTableWidgetItem(text))
    table.show()
    qtbot.wait(20)

    def ink(column: int) -> int:
        image = table.viewport().grab(table.visualItemRect(table.item(0, column))).toImage()
        background = image.pixelColor(1, 1).lightness()
        rows = [
            y
            for y in range(image.height())
            if any(
                abs(image.pixelColor(x, y).lightness() - background) > 60
                for x in range(image.width())
            )
        ]
        return max(rows) - min(rows) + 1

    assert ink(0) >= ink(1)


def test_quick_ask_can_pause_everything(ui: Ui, qtbot: QtBot) -> None:
    """The global shortcut opens quick ask; one more click pauses everything (§6.7)."""
    open_approval(ui, qtbot)
    overlay = ui.window.overlay
    overlay.toggle()
    assert overlay.pause_button.text() == "Pause everything"
    qtbot.mouseClick(overlay.pause_button, Qt.MouseButton.LeftButton)
    assert ui.core.paused and ui.core.pending() == []
    assert overlay.pause_button.text() == "Resume"
    qtbot.mouseClick(overlay.pause_button, Qt.MouseButton.LeftButton)
    assert not ui.core.paused


def test_high_contrast_keeps_system_colours(ui: Ui) -> None:
    from PySide6.QtGui import QPalette
    from PySide6.QtWidgets import QApplication

    from eva.desktop.ui.theme import install_theme
    from eva.desktop.ui.tokens import DARK

    app = QApplication.instance()
    assert isinstance(app, QApplication)
    try:
        install_theme(app, ui.fonts, high_contrast=True)
        assert app.styleSheet() == ""
        assert app.palette().color(QPalette.ColorRole.Window).name().upper() != DARK.bg.upper()
    finally:
        install_theme(app, ui.fonts, mode="dark")


def test_request_opens_approval_window_within_100ms(ui: Ui, qtbot: QtBot) -> None:
    """ARCHITECTURE.md §13: UI response to input under 100 ms (best of three, offscreen)."""
    timings = []
    for minutes in (10, 11, 12):
        ui.window.home.input.setText(f"remind me to stretch in {minutes} minutes")
        started = time.perf_counter()
        qtbot.keyClick(ui.window.home.input, Qt.Key.Key_Return)
        assert ui.window.approval_windows()
        timings.append(time.perf_counter() - started)
        ui.controller.deny(ui.core.pending()[0].id)
    assert min(timings) < 0.100, timings
