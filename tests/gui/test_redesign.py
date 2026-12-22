"""E0.1 redesign: shell, theme controls, approval close, quick ask, onboarding, privacy data
controls and paused or locked masking, on the offscreen platform against the real core."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from PySide6.QtCore import QEvent, QObject, QPoint, QRect, Qt
from PySide6.QtWidgets import QApplication, QLabel, QPushButton, QWidget
from pytestqt.qtbot import QtBot

from eva.core.application import ClearReport, ClearStep
from eva.desktop.ui.dialogs import Confirmation, ConfirmDialog
from eva.desktop.ui.main_window import MainWindow
from eva.desktop.ui.orb import OrbState
from eva.desktop.ui.theme import ThemeManager
from eva.desktop.ui.tokens import DARK, LIGHT
from eva.desktop.ui.widgets import IconButton
from tests.gui.conftest import Ui
from tests.gui.test_desktop import last_eva_text, open_approval


def _visible_text(root: QWidget) -> str:
    return " ".join(w.text() for w in root.findChildren(QLabel) if w.isVisibleTo(root))


def _approve(ui: Ui, qtbot: QtBot, text: str) -> None:
    approval = open_approval(ui, qtbot, text)
    qtbot.waitUntil(approval.approve_button.isEnabled, timeout=2500)
    qtbot.mouseClick(approval.approve_button, Qt.MouseButton.LeftButton)


@pytest.fixture
def theme() -> Iterator[ThemeManager]:
    manager = ThemeManager.instance()
    assert manager is not None
    yield manager
    manager.apply("dark", text_scale=100)


# --- shell ----------------------------------------------------------------------------


def test_sidebar_has_the_briefed_destinations(ui: Ui) -> None:
    sidebar = ui.window.sidebar
    assert [b.accessibleName() for b in sidebar.nav_buttons()] == [
        "Home",
        "Reminders",
        "Activity",
        "Privacy and security",
        "Settings",
    ]
    assert sidebar.new_conversation_button.accessibleName() == "New conversation"


def test_sidebar_collapses_below_900px(ui: Ui, qtbot: QtBot) -> None:
    ui.window.resize(860, 700)
    qtbot.waitUntil(ui.window.sidebar.is_collapsed, timeout=1000)
    assert all(b.toolTip() for b in ui.window.sidebar.nav_buttons())  # icons keep a name
    ui.window.resize(1280, 800)
    qtbot.waitUntil(lambda: not ui.window.sidebar.is_collapsed(), timeout=1000)


def test_sidebar_toggle_is_remembered(ui: Ui, qtbot: QtBot) -> None:
    qtbot.mouseClick(ui.window.sidebar.toggle_button, Qt.MouseButton.LeftButton)
    assert ui.window.sidebar.is_collapsed()
    assert ui.core.settings.get("ui.sidebar_collapsed") is True


def test_navigation_updates_the_page_title(ui: Ui, qtbot: QtBot) -> None:
    reminders = ui.window.sidebar.nav_buttons()[1]
    qtbot.mouseClick(reminders, Qt.MouseButton.LeftButton)
    assert ui.window.topbar.title_label.text() == "Reminders"


def test_new_conversation_starts_fresh(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "help")
    assert not ui.window.home.hero.isVisibleTo(ui.window)
    qtbot.mouseClick(ui.window.sidebar.new_conversation_button, Qt.MouseButton.LeftButton)
    assert ui.controller.messages == []
    assert ui.window.home.hero.isVisibleTo(ui.window)


def test_icon_only_buttons_have_tooltips(ui: Ui) -> None:
    for widget in ui.window.findChildren(IconButton):
        if not widget.text():
            assert widget.toolTip(), widget.accessibleName()


def test_status_chips_explain_local_processing(ui: Ui) -> None:
    chips = ui.window.topbar.chips()
    assert {c.text_label.text() for c in chips} == {"On this PC", "No network"}
    assert all(c.toolTip() for c in chips)


# --- themes and text size ---------------------------------------------------------------


def test_theme_menu_switches_and_saves_the_theme(ui: Ui, theme: ThemeManager) -> None:
    ui.window.topbar.choose_theme("light")
    assert theme.tokens is LIGHT and ui.core.settings.get("ui.theme") == "light"
    ui.window.topbar.choose_theme("dark")
    assert theme.tokens is DARK and ui.core.settings.get("ui.theme") == "dark"


def test_settings_theme_and_text_size(ui: Ui, theme: ThemeManager) -> None:
    page = ui.window.settings_page
    page.theme_control.button("light").click()
    assert theme.tokens is LIGHT
    page.text_size_control.button("125").click()
    assert theme.text_scale == 125 and ui.core.settings.get("ui.text_scale") == 125
    assert page.theme_control.value() == "light"


# --- conversation ------------------------------------------------------------------------


def test_enter_sends_and_shift_enter_adds_a_line(ui: Ui, qtbot: QtBot) -> None:
    field = ui.window.home.input
    field.setText("help")
    qtbot.keyClick(field, Qt.Key.Key_Return, Qt.KeyboardModifier.ShiftModifier)
    assert "\n" in field.text() and ui.controller.messages == []
    field.setText("help")
    qtbot.keyClick(field, Qt.Key.Key_Return)
    assert field.text() == "" and ui.controller.messages[-1].author == "eva"


def test_clear_button_empties_the_composer(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    home.input.setText("remind me to")
    assert home.clear_button.isVisibleTo(ui.window)
    qtbot.mouseClick(home.clear_button, Qt.MouseButton.LeftButton)
    assert home.input.text() == "" and not home.clear_button.isVisibleTo(ui.window)


def test_input_is_limited_to_1000_characters(ui: Ui) -> None:
    ui.window.home.input.setText("a" * 1500)
    assert len(ui.window.home.input.text()) == 1000


def test_suggestions_fill_the_composer_without_sending(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    (first, *_rest) = home.suggestion_buttons
    qtbot.mouseClick(first, Qt.MouseButton.LeftButton)
    assert home.input.text() and ui.controller.messages == []


def test_suggestions_only_offer_what_eva_can_do(ui: Ui) -> None:
    texts = [b.text().lower() for b in ui.window.home.suggestion_buttons]
    assert texts and all("remind" in t or "what can you do" in t for t in texts)


def test_greeting_uses_the_display_name_when_set(ui: Ui) -> None:
    assert "," not in ui.window.home.greeting_label.text()
    assert ui.controller.set_display_name("Asha")
    ui.window.home.refresh_greeting()
    assert ui.window.home.greeting_label.text().endswith(", Asha")


def test_pending_strip_shows_and_opens_the_request(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    strip = ui.window.home.pending_strip
    assert strip.isVisibleTo(ui.window) and "Expires in 2:00" in _visible_text(strip)
    approval.hide()
    qtbot.mouseClick(strip.review_button, Qt.MouseButton.LeftButton)
    assert approval.isVisible()


def test_tamil_text_round_trips(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "நினைவூட்டு")
    transcript = ui.window.home.transcript
    # Qt shows a label added to a visible layout on the next pass of the event loop.
    qtbot.waitUntil(lambda: "நினைவூட்டு" in _visible_text(transcript), timeout=1000)


# --- approval window -------------------------------------------------------------------


def test_closing_the_approval_window_cancels_the_request(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    approval.close()
    assert ui.core.pending() == [] and ui.core.reminders() == []
    assert "canceled" in last_eva_text(ui).lower()


def test_escape_closes_the_approval_window_and_cancels(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    qtbot.keyClick(approval, Qt.Key.Key_Escape)
    assert not approval.isVisible() and ui.core.pending() == []


def test_approval_window_states_everything_the_brief_asks(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    names = [name for name, _ in approval.shown_rows()]
    assert {"Reminder", "When", "Target", "Requested from"} <= set(names)
    text = _visible_text(approval)
    assert "Eva security check" in text
    assert "Closing this window cancels the request." in text
    assert "Demo" in approval.verification_label.text()
    assert approval.focusWidget() is approval.deny_button


def test_closing_a_finished_approval_window_changes_nothing(ui: Ui, qtbot: QtBot) -> None:
    approval = open_approval(ui, qtbot)
    ui.clock.advance(121)
    ui.controller.tick()
    approval.close()
    assert "canceled" not in last_eva_text(ui).lower()


# --- quick ask ---------------------------------------------------------------------------


def test_quick_ask_escape_dismisses(ui: Ui, qtbot: QtBot) -> None:
    overlay = ui.window.overlay
    overlay.toggle()
    assert overlay.isVisible()
    qtbot.keyClick(overlay.input, Qt.Key.Key_Escape)
    assert not overlay.isVisible()


def test_quick_ask_drag_moves_and_remembers_position(ui: Ui, qtbot: QtBot) -> None:
    overlay = ui.window.overlay
    overlay.toggle()
    start = overlay.pos()
    grip = overlay.drag_handle
    centre = grip.rect().center()
    qtbot.mousePress(grip, Qt.MouseButton.LeftButton, pos=centre)
    qtbot.mouseMove(grip, centre + QPoint(60, 40))
    qtbot.mouseRelease(grip, Qt.MouseButton.LeftButton, pos=centre + QPoint(60, 40))
    moved = overlay.pos()
    assert moved != start
    assert ui.core.settings.get("ui.quick_ask_pos") == [moved.x(), moved.y()]
    overlay.toggle()
    overlay.toggle()
    assert overlay.pos() == moved


def test_quick_ask_always_on_top_follows_the_setting(ui: Ui) -> None:
    overlay = ui.window.overlay
    assert overlay.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    ui.window.settings_page.on_top_toggle.click()
    assert not overlay.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert ui.core.settings.get("ui.quick_ask_on_top") is False


def test_quick_ask_while_locked_shows_the_lock_screen(ui: Ui, qtbot: QtBot) -> None:
    qtbot.mouseClick(ui.window.lock_button, Qt.MouseButton.LeftButton)
    ui.window.overlay.toggle()
    assert not ui.window.overlay.isVisible() and ui.window.isVisible()


# --- onboarding --------------------------------------------------------------------------


def test_onboarding_shows_once(ui: Ui, qtbot: QtBot) -> None:
    dialog = ui.window.maybe_onboard()
    assert dialog is not None and dialog.isVisible()
    qtbot.addWidget(dialog)
    dialog.skip_button.click()
    assert ui.core.settings.get("ui.onboarded") is True
    assert ui.window.maybe_onboard() is None


def test_onboarding_name_is_optional_and_kept_encrypted(ui: Ui, qtbot: QtBot) -> None:
    dialog = ui.window.maybe_onboard()
    assert dialog is not None
    qtbot.addWidget(dialog)
    assert dialog.name_input.text() == ""  # nothing collected unless typed
    while dialog.step() < dialog.step_count() - 1:
        dialog.next_button.click()
    dialog.name_input.setText("Asha")
    dialog.next_button.click()  # finish
    assert ui.core.display_name() == "Asha"
    assert ui.window.home.greeting_label.text().endswith(", Asha")
    rows = ui.env.store.connection.execute("SELECT value_enc FROM private_settings").fetchall()
    assert rows and all(b"Asha" not in bytes(r[0]) for r in rows)


def test_onboarding_blank_name_stores_nothing(ui: Ui, qtbot: QtBot) -> None:
    dialog = ui.window.maybe_onboard()
    assert dialog is not None
    qtbot.addWidget(dialog)
    while dialog.step() < dialog.step_count() - 1:
        dialog.next_button.click()
    dialog.next_button.click()
    assert ui.core.display_name() is None


def test_onboarding_waits_while_locked(ui: Ui, qtbot: QtBot) -> None:
    qtbot.mouseClick(ui.window.lock_button, Qt.MouseButton.LeftButton)
    assert ui.window.maybe_onboard() is None


# --- paused, locked, errors ------------------------------------------------------------


def test_paused_banner_offers_resume(ui: Ui, qtbot: QtBot) -> None:
    qtbot.mouseClick(ui.window.pause_button, Qt.MouseButton.LeftButton)
    assert ui.window.paused_banner.isVisibleTo(ui.window)
    resume = ui.window.paused_banner.findChildren(QPushButton)[0]
    qtbot.mouseClick(resume, Qt.MouseButton.LeftButton)
    assert not ui.core.paused and not ui.window.paused_banner.isVisibleTo(ui.window)


def test_paused_hides_reminder_text_everywhere(ui: Ui, qtbot: QtBot) -> None:
    # Case-insensitive on purpose: the transcript keeps what was typed ("water the plants"),
    # cards and lists show the title ("Water the plants").
    _approve(ui, qtbot, "remind me to water the plants in 10 minutes")
    ui.window.overlay.toggle()
    ui.window.overlay.input.setText("remind me to call the bank at 5 pm")
    qtbot.keyClick(ui.window.overlay.input, Qt.Key.Key_Return)  # an approval window is open
    assert ui.window.approval_windows()
    ui.controller.toggle_pause()
    qtbot.wait(20)
    assert not ui.window.approval_windows()
    page = ui.window.reminders_page
    ui.window.show_page(page)
    assert "Hidden while Eva is paused" in _visible_text(page)
    surfaces = (page, ui.window.home, ui.window.overlay)
    for surface in surfaces:
        text = _visible_text(surface).lower()
        assert "plants" not in text and "bank" not in text, type(surface).__name__
    assert "hidden while eva is paused" in _visible_text(ui.window.home).lower()
    ui.clock.advance(600)
    ui.controller.tick()
    popup = ui.window.reminder_popup
    assert popup.isVisible() and "plants" not in _visible_text(popup).lower()
    ui.controller.toggle_pause()
    assert "Water the plants" in _visible_text(popup)
    assert "water the plants" in _visible_text(ui.window.home)


def test_deleting_data_clears_reminder_text_from_screen(ui: Ui, qtbot: QtBot) -> None:
    # The card kept a deleted reminder's title, even after a later pause, and an open
    # approval window stayed armed with the deleted text.
    _approve(ui, qtbot, "remind me to water the plants in 10 minutes")
    ui.clock.advance(600)
    ui.controller.tick()
    popup = ui.window.reminder_popup
    assert "Water the plants" in _visible_text(popup)
    ui.say(qtbot, "remind me to call the bank at 5 pm")
    assert ui.window.approval_windows()
    assert ui.controller.clear_personal_data() is not None
    qtbot.wait(20)
    assert not popup.isVisible()
    assert not ui.window.approval_windows()
    ui.controller.toggle_pause()
    assert not popup.isVisible()


def test_deleting_reminder_history_removes_its_card(ui: Ui, qtbot: QtBot) -> None:
    _approve(ui, qtbot, "remind me to water the plants in 10 minutes")
    ui.clock.advance(600)
    ui.controller.tick()
    popup = ui.window.reminder_popup
    assert popup.isVisible()
    assert ui.controller.delete_reminder_history() == 1
    assert not popup.isVisible()


def test_locked_window_shows_no_private_text(ui: Ui, qtbot: QtBot) -> None:
    _approve(ui, qtbot, "remind me to call the plumber in 10 minutes")
    qtbot.mouseClick(ui.window.lock_button, Qt.MouseButton.LeftButton)
    qtbot.wait(20)
    assert "plumber" not in _visible_text(ui.window).lower()
    assert not ui.window.sidebar.isVisible()
    assert not ui.window.topbar.theme_button.isVisible()
    text = _visible_text(ui.window).lower()
    assert "local demo" in text and "windows hello" in text


def test_lock_survives_a_restart_of_the_window(ui: Ui, qtbot: QtBot) -> None:
    from eva.core.application import EvaCore
    from eva.desktop.ui.controller import DesktopController
    from tests.helpers import ZONE

    ui.controller.lock()
    core = EvaCore.create(ui.env.store, ui.clock, ui.env.keyring.audit_mac, ZONE)
    controller = DesktopController(core, reduce_motion=True)
    window = MainWindow(controller, ui.fonts)
    qtbot.addWidget(window)
    window.show()
    controller.startup()
    assert window.is_content_hidden() and controller.presence is OrbState.LOCKED
    window.close_all_popups()


def test_floating_windows_are_deleted_with_the_main_window(ui: Ui, qtbot: QtBot) -> None:
    # Quick ask and the reminder card are separate top-level windows; left behind, every theme
    # change would keep restyling them.
    from eva.core.application import EvaCore
    from eva.desktop.ui.controller import DesktopController
    from tests.helpers import ZONE

    core = EvaCore.create(ui.env.store, ui.clock, ui.env.keyring.audit_mac, ZONE)
    window = MainWindow(DesktopController(core, reduce_motion=True), ui.fonts)
    gone: list[str] = []
    window.overlay.destroyed.connect(lambda: gone.append("quick ask"))
    window.reminder_popup.destroyed.connect(lambda: gone.append("reminder card"))
    window.deleteLater()
    qtbot.waitUntil(lambda: len(gone) == 2, timeout=1000)


def test_error_banner_appears_and_can_be_dismissed(ui: Ui, qtbot: QtBot) -> None:
    ui.controller.report_error()
    banner = ui.window.error_banner
    assert banner.isVisibleTo(ui.window)
    assert "log" in _visible_text(banner).lower()
    qtbot.mouseClick(banner.findChildren(QPushButton)[0], Qt.MouseButton.LeftButton)
    assert not banner.isVisibleTo(ui.window)


def test_idle_after_a_quiet_spell_and_ready_on_return(ui: Ui) -> None:
    assert ui.controller.presence is OrbState.READY
    ui.controller.idle_timer.timeout.emit()
    assert ui.controller.presence is OrbState.IDLE
    ui.controller.touch()
    assert ui.controller.presence is OrbState.READY


# --- privacy: retention and deletion --------------------------------------------------


def test_retention_choice_is_saved_and_previewed(ui: Ui) -> None:
    page = ui.window.privacy_page
    box = page.retention_boxes["activity"]
    box.setCurrentIndex(box.findData(30))
    assert ui.core.settings.get("retention.activity") == 30
    assert page.preview_label.text()


def test_clock_hold_is_explained_and_can_be_confirmed(ui: Ui, qtbot: QtBot) -> None:
    ui.clock.set_wall(ui.clock.now() + timedelta(days=30))
    ui.controller.tick()
    page = ui.window.privacy_page
    page.refresh()
    assert page.hold_banner.isVisibleTo(ui.window) or page.hold_banner.isVisibleTo(page)
    assert ui.window.retention_banner.isVisibleTo(ui.window)
    page.ask = lambda _c: True
    qtbot.mouseClick(page.confirm_clock_button, Qt.MouseButton.LeftButton)
    assert not ui.core.retention_status().held
    assert not ui.window.retention_banner.isVisibleTo(ui.window)


def test_clear_personal_data_asks_first(ui: Ui, qtbot: QtBot) -> None:
    _approve(ui, qtbot, "remind me to stretch in 10 minutes")
    ui.core.settings.set("ui.theme", "dark")
    page = ui.window.privacy_page
    asked: list[Confirmation] = []
    page.ask = lambda c: asked.append(c) or False
    qtbot.mouseClick(page.clear_button, Qt.MouseButton.LeftButton)
    assert asked and asked[0].typed_word == "clear" and len(ui.core.reminders()) == 1
    page.ask = lambda _c: True
    qtbot.mouseClick(page.clear_button, Qt.MouseButton.LeftButton)
    assert ui.core.reminders() == []
    assert ui.core.settings.get("ui.theme") == "dark"  # Eva's own setup stays
    assert page.result_label.text() == "Personal data cleared."


def test_clear_personal_data_reports_partial_failure_without_success(
    ui: Ui, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    partial = ClearReport(
        (ClearStep("records", True), ClearStep("backups", False), ClearStep("verify", False))
    )
    monkeypatch.setattr(ui.core, "clear_personal_data", lambda: partial)
    page = ui.window.privacy_page
    page.ask = lambda _c: True
    qtbot.mouseClick(page.clear_button, Qt.MouseButton.LeftButton)
    text = page.result_label.text()
    assert "cleared." not in text.lower()
    assert "not" in text and "copies kept from before upgrades" in text
    assert "try again" in text.lower()


def test_factory_reset_asks_for_the_typed_word_and_explains_what_goes(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to call the bank at 5 pm")
    page = ui.window.privacy_page
    asked: list[Confirmation] = []
    page.ask = lambda c: asked.append(c) or False
    requested: list[bool] = []
    ui.controller.factory_reset_requested.connect(lambda: requested.append(True))
    qtbot.mouseClick(page.factory_reset_button, Qt.MouseButton.LeftButton)
    assert asked and asked[0].typed_word == "reset"
    text = asked[0].text.lower()
    for part in (
        "reminders",
        "activity",
        "name",
        "settings",
        "encryption key",
        "logs",
        "backups",
        "cannot be undone",
        "close",
    ):
        assert part in text, part
    assert not requested and ui.core.pending()
    page.ask = lambda _c: True
    qtbot.mouseClick(page.factory_reset_button, Qt.MouseButton.LeftButton)
    assert requested == [True]
    assert ui.core.pending() == []  # nothing waits for approval while Eva closes


def test_factory_reset_is_refused_while_locked(ui: Ui, qtbot: QtBot) -> None:
    requested: list[bool] = []
    ui.controller.factory_reset_requested.connect(lambda: requested.append(True))
    ui.controller.lock()
    assert not ui.controller.request_factory_reset()
    assert not requested


def test_delete_reminder_history_asks_first(ui: Ui, qtbot: QtBot) -> None:
    page = ui.window.privacy_page
    asked: list[Confirmation] = []
    page.ask = lambda c: asked.append(c) or False
    qtbot.mouseClick(page.delete_reminders_button, Qt.MouseButton.LeftButton)
    assert asked and "cannot be undone" in asked[0].text


def test_activity_delete_asks_first(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to stretch in 10 minutes")
    page = ui.window.activity_page
    page.ask = lambda _c: False
    qtbot.mouseClick(page.delete_button, Qt.MouseButton.LeftButton)
    assert ui.core.activity()
    page.ask = lambda _c: True
    qtbot.mouseClick(page.delete_button, Qt.MouseButton.LeftButton)
    assert [e.action_type for e in ui.core.activity()] == ["history.delete"]


def test_confirm_dialog_defaults_to_cancel_and_needs_the_word(qtbot: QtBot) -> None:
    dialog = ConfirmDialog(
        None, Confirmation("Delete all", "This cannot be undone.", "Delete", typed_word="delete")
    )
    qtbot.addWidget(dialog)
    dialog.show()
    assert dialog.focusWidget() is dialog.cancel_button or dialog.cancel_button.isDefault()
    assert not dialog.confirm_button.isEnabled()
    dialog.word_input.setText("delete")
    assert dialog.confirm_button.isEnabled()
    qtbot.keyClick(dialog, Qt.Key.Key_Escape)
    assert dialog.result() == 0


# --- layout --------------------------------------------------------------------------


@pytest.mark.parametrize("size", [(560, 480), (683, 512), (960, 540), (1366, 768), (1920, 1080)])
def test_shell_fits_small_and_large_windows(ui: Ui, qtbot: QtBot, size: tuple[int, int]) -> None:
    ui.window.resize(*size)
    qtbot.wait(20)
    assert ui.window.width() <= max(size[0], ui.window.minimumWidth())
    composer = ui.window.home.composer
    assert composer.isVisibleTo(ui.window)
    bottom = composer.mapTo(ui.window, QPoint(0, composer.height())).y()
    assert bottom <= ui.window.height()


def test_app_icon_is_set(ui: Ui) -> None:
    assert not QApplication.windowIcon().isNull() or not ui.window.windowIcon().isNull()


# --- defects found by looking at the rendered screens ----------------------------------------


def test_short_messages_stay_on_one_line(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to call the plumber at 5 pm")
    said = [
        w
        for w in ui.window.home.transcript.findChildren(QLabel)
        if w.accessibleName() == "You said"
    ]
    assert len(said) == 1
    text = said[0]
    qtbot.waitUntil(text.isVisible, timeout=1000)
    assert text.height() < 2 * text.fontMetrics().lineSpacing()


def test_long_messages_wrap_inside_the_window(ui: Ui, qtbot: QtBot) -> None:
    ui.window.resize(600, 600)
    ui.say(qtbot, "remind me to " + "really " * 30 + "stretch in 10 minutes")
    labels = ui.window.home.transcript.findChildren(QLabel)
    said = next(w for w in labels if w.accessibleName() == "You said")
    qtbot.waitUntil(said.isVisible, timeout=1000)
    right = said.mapTo(ui.window, QPoint(said.width(), 0)).x()
    assert right <= ui.window.width()


def test_composer_shows_no_scrollbar_until_it_is_full(ui: Ui, qtbot: QtBot) -> None:
    field = ui.window.home.input
    assert field.verticalScrollBarPolicy() is Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    field.setText("\n".join(f"line {n}" for n in range(10)))
    assert field.verticalScrollBarPolicy() is Qt.ScrollBarPolicy.ScrollBarAsNeeded


def test_the_message_box_has_focus_at_start(ui: Ui, qtbot: QtBot) -> None:
    assert ui.window.focusWidget() is ui.window.home.input


def test_empty_name_status_takes_no_space(ui: Ui) -> None:
    page = ui.window.settings_page
    assert not page.name_status.isVisibleTo(page)


def test_activity_uses_the_shared_reading_width(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to stretch in 10 minutes")
    ui.window.resize(1800, 900)
    ui.window.show_page(ui.window.activity_page)
    qtbot.wait(20)
    assert ui.window.activity_page.table.width() <= 760


def test_notices_keep_a_gap_above_the_page(ui: Ui, qtbot: QtBot) -> None:
    ui.controller.toggle_pause()
    margins = ui.window.paused_banner.parentWidget().contentsMargins()
    assert margins.top() > 0 and margins.bottom() > 0


# --- defects found by the scaling run ------------------------------------------------------


def _clipped(root: QWidget) -> list[str]:
    found = []
    for widget in root.findChildren(QWidget):
        if not isinstance(widget, QLabel | QPushButton) or not widget.isVisible():
            continue
        if not widget.text() or (isinstance(widget, QLabel) and widget.wordWrap()):
            continue
        if widget.width() + 1 < widget.sizeHint().width():
            found.append(widget.text())
    return found


def test_top_bar_fits_beside_the_open_sidebar(ui: Ui, qtbot: QtBot) -> None:
    # 1366x768 at 150 %: 911 px wide, so the sidebar stays open and leaves the bar ~675 px.
    open_approval(ui, qtbot)
    ui.window.resize(911, 464)
    qtbot.wait(30)
    assert not ui.window.sidebar.is_collapsed()
    assert _clipped(ui.window.topbar) == []
    corner = ui.window.lock_button.mapTo(ui.window, QPoint(ui.window.lock_button.width(), 0))
    assert corner.x() <= ui.window.width()


def test_approval_window_fits_a_short_screen(ui: Ui, qtbot: QtBot) -> None:
    # Its natural height (about 640 px) is taller than many laptop screens at 150 % or more.
    approval = open_approval(ui, qtbot)
    screen = QRect(0, 0, 1093, 566)  # 1366x768 at 125 %, less the taskbar
    assert approval.sizeHint().height() > screen.height()  # the case under test
    approval.fit_to(screen)
    qtbot.wait(20)
    assert approval.frameGeometry().height() <= screen.height()
    assert screen.contains(approval.frameGeometry())
    for button in (approval.deny_button, approval.approve_button):
        corner = button.mapTo(approval, QPoint(button.width(), button.height()))
        assert corner.y() <= approval.height()
    bar = approval.details_scroll.verticalScrollBar()
    assert bar.maximum() > 0 and bar.isVisible()  # the rest of the details is reachable


def test_floating_surfaces_have_no_graphics_effect(ui: Ui) -> None:
    # A blinking caret inside a surface with a graphics-effect shadow cost ~1 % of a core.
    for surface in (
        ui.window.home.composer,
        ui.window.overlay.frame,
        ui.window.reminder_popup.card,
    ):
        assert surface.graphicsEffect() is None


class _WindowShowSpy(QObject):
    """Records every top-level widget that is shown while installed on the application."""

    def __init__(self) -> None:
        super().__init__()
        self.shown: list[str] = []

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show and isinstance(watched, QWidget) and watched.isWindow():
            self.shown.append(type(watched).__name__)
        return False


def test_building_eva_shows_no_stray_windows(ui: Ui, qtbot: QtBot) -> None:
    # A label made visible before it had a parent became a window of its own: 23 of them
    # flashed on the desktop while Eva started.
    from eva.desktop.ui.onboarding import OnboardingDialog

    app = QApplication.instance()
    assert app is not None
    spy = _WindowShowSpy()
    app.installEventFilter(spy)
    try:
        window = MainWindow(ui.controller, ui.fonts)
        OnboardingDialog(ui.controller, "Win+Alt+E", window)
        ConfirmDialog(window, Confirmation("Delete everything?", "Gone.", "Delete", "delete"))
        built = list(spy.shown)
        for page in ui.window.pages():
            ui.window.show_page(page)
        open_approval(ui, qtbot)
        qtbot.wait(20)
    finally:
        app.removeEventFilter(spy)
        window.close_all_popups()
        window.deleteLater()
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert built == []
    assert [name for name in spy.shown if name != "ApprovalWindow"] == []


def test_resume_is_not_offered_while_locked(ui: Ui) -> None:
    # Resume while locked is refused by the core; offering it raised "Something went wrong".
    from eva.desktop.ui.tray import EvaTray

    tray = EvaTray(ui.controller, lambda: None, lambda: None, lambda: None)
    try:
        ui.controller.toggle_pause()
        ui.controller.lock()
        assert ui.window.topbar.pause_button.isHidden()
        offered = [a.text() for a in tray.contextMenu().actions() if a.isVisible()]
        assert "Resume" not in offered
        ui.controller.toggle_pause()  # e.g. from a menu opened just before the lock
        assert ui.core.paused
        assert ui.controller.presence is not OrbState.ERROR
        ui.controller.unlock()
        assert not ui.window.topbar.pause_button.isHidden()
    finally:
        tray.hide()
        tray.deleteLater()


def test_history_actions_while_locked_explain_instead_of_failing(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to stretch in 10 minutes")
    page = ui.window.activity_page
    page.ask = lambda _c: True  # the dialog was answered just as Eva was locked
    ui.controller.lock()
    page.verify()
    assert "Unlock Eva" in page.verify_label.text()
    qtbot.mouseClick(page.delete_button, Qt.MouseButton.LeftButton)
    assert "Unlock Eva" in page.verify_label.text()
    ui.controller.unlock()
    assert len(ui.core.activity()) > 1  # nothing was deleted


def test_eva_avatars_follow_high_contrast(ui: Ui, qtbot: QtBot) -> None:
    from PySide6.QtWidgets import QApplication, QLabel

    from eva.desktop.ui.theme import install_theme

    ui.say(qtbot, "hello")
    avatars = ui.window.home.findChildren(QLabel, "evaAvatar")
    assert avatars
    before = avatars[-1].pixmap().toImage()
    app = QApplication.instance()
    assert isinstance(app, QApplication)
    try:
        install_theme(app, ui.fonts, high_contrast=True)
        assert avatars[-1].pixmap().toImage() != before  # a flat system-coloured disc
    finally:
        install_theme(app, ui.fonts, mode="dark")
    assert avatars[-1].pixmap().toImage() == before


def test_a_long_data_folder_is_shown_whole_and_never_cut_off(ui: Ui, qtbot: QtBot) -> None:
    # A path has no spaces, so a word-wrapping label can't break it: a long custom data
    # folder (run.ps1 -DataDir) was cut off at the window's edge.
    from PySide6.QtWidgets import QApplication, QLabel, QWidget

    from eva.desktop.ui.pages.settings import SettingsPage

    path = "D:\\" + "\\".join(["a-rather-long-folder-name"] * 8) + "\\Eva"
    page = SettingsPage(ui.controller, path)
    qtbot.addWidget(page)
    page.resize(760, 600)
    page.show()
    QApplication.processEvents()
    folder = next(w for w in page.findChildren(QWidget) if w.accessibleName() == "Data folder")
    assert folder.text() == path  # whole, so selecting and copying it gives the real path
    assert folder.toolTip() == path
    assert folder.geometry().right() < page.width()
    about = "Eva's encrypted database, key and logs."
    detail = next(w for w in page.findChildren(QLabel) if w.text() == about)
    assert detail.width() >= 200  # the path scrolls; it does not squeeze the row's description
    cut_off = [
        w.text()
        for w in page.findChildren(QLabel)
        if w.isVisible() and w.text() and not w.wordWrap() and w.width() + 1 < w.sizeHint().width()
    ]
    assert cut_off == []


def test_new_conversation_clears_the_composer_and_the_question(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to call the bank at 5")
    assert ui.core.awaiting_answer
    ui.window.home.input.setText("5 pm")  # typed but not sent
    overlay = ui.window.overlay
    overlay.input.setText("call the bank")  # quick ask shares the conversation
    overlay.reply_label.setText("5 AM or 5 PM?")
    qtbot.mouseClick(ui.window.sidebar.new_conversation_button, Qt.MouseButton.LeftButton)
    assert not ui.core.awaiting_answer
    assert ui.window.home.input.text() == ""
    assert overlay.input.text() == "" and overlay.reply_label.text() == ""
    assert ui.controller.messages == []
    ui.say(qtbot, "5 pm")
    assert ui.core.pending() == []  # the old question no longer completes


# -- E0.2: what stays on screen while locked, paused or cleared ---------------------------------


def _type_drafts(ui: Ui) -> None:
    ui.window.home.input.setText("remind me to call the bank at 5 pm")
    ui.window.overlay.toggle()
    ui.window.overlay.input.setText("remind me to pay the rent tomorrow")


def test_unsent_text_is_hidden_while_paused_and_returns_on_resume(ui: Ui, qtbot: QtBot) -> None:
    home, quick = ui.window.home, ui.window.overlay
    _type_drafts(ui)
    ui.controller.toggle_pause()
    assert home.input.text() == "" and quick.input.text() == ""
    assert "unsent" in home.input.placeholderText().lower()
    assert "unsent" in quick.input.placeholderText().lower()
    ui.controller.toggle_pause()
    assert home.input.text() == "remind me to call the bank at 5 pm"
    assert quick.input.text() == "remind me to pay the rent tomorrow"
    assert "unsent" not in home.input.placeholderText().lower()


def test_unsent_text_is_hidden_while_locked_and_returns_on_unlock(ui: Ui, qtbot: QtBot) -> None:
    home, quick = ui.window.home, ui.window.overlay
    _type_drafts(ui)
    ui.controller.lock()
    assert home.input.text() == "" and quick.input.text() == ""
    ui.controller.unlock()
    assert home.input.text() == "remind me to call the bank at 5 pm"
    assert quick.input.text() == "remind me to pay the rent tomorrow"


def test_text_typed_while_paused_is_kept_with_the_held_text(ui: Ui, qtbot: QtBot) -> None:
    home = ui.window.home
    home.input.setText("first thought")
    ui.controller.toggle_pause()
    home.input.setText("second thought")
    ui.controller.toggle_pause()
    assert home.input.text() == "first thought\nsecond thought"


def test_clearing_personal_data_empties_every_open_surface(ui: Ui, qtbot: QtBot) -> None:
    window, quick = ui.window, ui.window.overlay
    assert ui.controller.set_display_name("Kavi")
    _approve(ui, qtbot, "remind me to water the plants in 10 minutes")
    ui.clock.advance(600)
    ui.controller.tick()
    assert window.reminder_popup.isVisible()
    ui.say(qtbot, "remind me to call the bank at 5 pm")
    assert window.approval_windows()
    quick.toggle()
    quick.input.setText("what can you do")
    qtbot.keyClick(quick.input, Qt.Key.Key_Return)
    assert quick.reply_label.isVisibleTo(quick)
    quick.input.setText("remind me about the dentist")
    window.home.input.setText("call the bank about the loan")
    assert ui.controller.clear_personal_data() is not None
    qtbot.wait(20)
    assert window.home.input.text() == "" and quick.input.text() == ""
    assert not quick.reply_label.isVisibleTo(quick) and quick.reply_label.text() == ""
    assert ui.controller.messages == []
    assert "Kavi" not in window.home.greeting_label.text()
    assert window.settings_page.name_input.text() == ""
    assert not window.reminder_popup.isVisible()
    assert not window.approval_windows()
    for surface in (window.home, quick, window.reminders_page, window.activity_page):
        text = _visible_text(surface).lower()
        for word in ("plants", "bank", "dentist", "kavi"):
            assert word not in text, (type(surface).__name__, word)


def test_clearing_personal_data_drops_text_held_during_pause(ui: Ui, qtbot: QtBot) -> None:
    _type_drafts(ui)
    ui.controller.toggle_pause()
    assert ui.controller.clear_personal_data() is not None
    ui.controller.toggle_pause()
    assert ui.window.home.input.text() == "" and ui.window.overlay.input.text() == ""


def test_reminder_due_while_paused_shows_details_after_resume(ui: Ui, qtbot: QtBot) -> None:
    # Q8: due reminders are still tracked while paused; their details wait for Resume.
    _approve(ui, qtbot, "remind me to water the plants in 10 minutes")
    ui.controller.toggle_pause()
    ui.clock.advance(600)
    ui.controller.tick()
    popup = ui.window.reminder_popup
    assert popup.isVisible() and "plants" not in _visible_text(popup).lower()
    ui.controller.toggle_pause()
    assert "Water the plants" in _visible_text(popup)


# -- E0.2: narrow widths and small screens (1366x768 at 200 % leaves about 683 x 336) ------------

SHORT_SCREEN = (683, 305)  # the work area at 200 % less the window's title bar


def _reachable(widget: QWidget, window: QWidget) -> bool:
    if not widget.isVisibleTo(window):
        return False
    top_left = widget.mapTo(window, QPoint(0, 0))
    return window.rect().contains(QRect(top_left, widget.size()))


def test_state_is_shown_in_words_at_every_width(ui: Ui, qtbot: QtBot) -> None:
    bar = ui.window.topbar
    ui.window.setMinimumSize(0, 0)
    for width in (1280, 900, 760, 683, 560, 480):
        ui.window.resize(width, 600)
        qtbot.wait(5)
        assert _reachable(bar.status_label, ui.window), width
        assert bar.status_label.text() == ui.controller.presence.label, width
        assert bar.orb.toolTip() == f"Eva status: {ui.controller.presence.label}"
        assert _reachable(bar.pause_button, ui.window) and _reachable(bar.lock_button, ui.window)


def test_window_fits_683_by_305_with_every_control_reachable(ui: Ui, qtbot: QtBot) -> None:
    window = ui.window
    assert window.minimumWidth() <= SHORT_SCREEN[0] and window.minimumHeight() <= SHORT_SCREEN[1]
    window.resize(*SHORT_SCREEN)
    qtbot.wait(10)
    assert window.size().toTuple() == SHORT_SCREEN
    home = window.home
    for widget in (window.topbar.pause_button, window.topbar.lock_button, home.input):
        assert _reachable(widget, window), widget.accessibleName()
    home.input.setText("remind me to stretch in 10 minutes")
    assert _reachable(home.send_button, window)
    ui.controller.toggle_pause()
    qtbot.wait(5)
    assert window.topbar.pause_button.text() == "Resume"
    assert _reachable(window.topbar.pause_button, window)
    ui.controller.toggle_pause()
    ui.controller.lock()
    qtbot.wait(5)
    assert _reachable(window.unlock_button, window)


def _fits_short_screen(dialog: Any, buttons: list[QWidget], qtbot: QtBot) -> None:
    hint = dialog.minimumSizeHint().expandedTo(dialog.minimumSize())
    assert hint.width() <= SHORT_SCREEN[0] and hint.height() <= SHORT_SCREEN[1], hint
    dialog.show()
    qtbot.wait(10)
    area = QRect(0, 0, 683, 336)  # 1366x768 at 200 %, less the taskbar
    dialog.fit_to(area)
    qtbot.wait(10)
    assert area.contains(dialog.frameGeometry()), dialog.frameGeometry()
    for widget in buttons:
        assert _reachable(widget, dialog), widget.accessibleName() or widget.text()


def test_dialogs_fit_a_short_screen(ui: Ui, qtbot: QtBot) -> None:
    from eva.desktop.ui.onboarding import OnboardingDialog
    from eva.desktop.ui.pages.privacy import FACTORY_RESET

    welcome = OnboardingDialog(ui.controller, "Win+Alt+E", ui.window)
    qtbot.addWidget(welcome)
    _fits_short_screen(welcome, [welcome.next_button, welcome.skip_button], qtbot)
    welcome.close()
    confirm = ConfirmDialog(ui.window, FACTORY_RESET)
    qtbot.addWidget(confirm)
    _fits_short_screen(confirm, [confirm.cancel_button, confirm.confirm_button], qtbot)
    confirm.close()
    approval = open_approval(ui, qtbot)
    _fits_short_screen(approval, [approval.deny_button, approval.approve_button], qtbot)


def test_top_bar_drops_nothing_it_has_room_for(ui: Ui, qtbot: QtBot) -> None:
    # The row measured a chip's old width after its words were hidden, so the bar gave up
    # the page title and the privacy chips although they fitted.
    bar = ui.window.topbar
    ui.window.setMinimumSize(0, 0)
    ui.say(qtbot, "remind me to call the bank at 5 pm")  # the longest status words
    for width in (1000, 860, 760, 683, 600, 520):
        ui.window.resize(width, 600)
        qtbot.wait(10)
        level = bar._compact
        assert bar._row.sizeHint().width() <= bar.width(), width
        if level:
            bar.set_compact(level - 1)
            qtbot.wait(10)  # let every size settle, then measure
            assert bar._row.sizeHint().width() > bar.width(), (width, level)
            bar.fit()


def test_top_bar_fits_again_when_the_page_title_changes(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to call the bank at 5 pm")
    for width in (1000, 781, 683, 560):
        ui.window.resize(width, 600)
        ui.window.show_page(ui.window.home)
        qtbot.wait(10)
        for page in (ui.window.settings_page, ui.window.privacy_page):
            ui.window.show_page(page)
            qtbot.wait(10)
            assert _clipped(ui.window.topbar) == [], (width, type(page).__name__)
