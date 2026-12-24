"""The smallest windows at the largest text size (E0.2 corrections): 1366x768 at 200 % leaves
about 683 x 305 for a window, and Eva's own minimum is 480 x 296."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, QRect
from PySide6.QtWidgets import QWidget
from pytestqt.qtbot import QtBot

from eva.desktop.ui.theme import ThemeManager
from eva.desktop.ui.widgets import ElidedLabel
from tests.gui.conftest import Ui

SIZES = [(480, 296), (683, 305)]


def _inside(widget: QWidget, window: QWidget) -> bool:
    """Wholly on show: no parent clips any of it."""
    area = QRect(widget.mapTo(window, QPoint(0, 0)), widget.size())
    clip, parent = window.rect(), widget.parentWidget()
    while parent is not None and parent is not window:
        clip = clip.intersected(QRect(parent.mapTo(window, QPoint(0, 0)), parent.size()))
        parent = parent.parentWidget()
    return widget.isVisibleTo(window) and clip.contains(area)


@pytest.fixture(params=SIZES, ids=lambda s: f"{s[0]}x{s[1]}")
def small(ui: Ui, qtbot: QtBot, request: pytest.FixtureRequest) -> Ui:
    manager = ThemeManager.instance()
    assert manager is not None
    manager.apply(text_scale=125)
    ui.window.resize(*request.param)
    qtbot.wait(20)
    assert ui.window.size().toTuple() == request.param
    return ui


def _composer_is_usable(ui: Ui) -> None:
    home = ui.window.home
    line = home.input.fontMetrics().lineSpacing()
    assert home.input.height() >= line, "less than one line of text"
    # The maximum is what the box asks for; Qt resets the minimum with the style sheet.
    assert home.input.height() == home.input.maximumHeight(), "squeezed: its text is cut off"
    for widget in (home.composer, home.input, home.send_button):
        assert _inside(widget, ui.window), widget.accessibleName() or widget.objectName()


def test_the_message_box_keeps_its_height_while_paused(small: Ui, qtbot: QtBot) -> None:
    small.controller.toggle_pause()
    qtbot.wait(20)
    _composer_is_usable(small)
    assert _inside(small.window.topbar.pause_button, small.window)


def test_the_message_box_keeps_its_height_with_a_request_waiting(small: Ui, qtbot: QtBot) -> None:
    small.say(qtbot, "remind me to call the bank in 10 minutes")
    small.window.show_error_notice()  # the most crowded this page gets
    small.window.home.input.setText("one\ntwo\nthree\nfour\nfive\nsix\nseven")
    qtbot.wait(20)
    _composer_is_usable(small)
    assert _inside(small.window.home.pending_strip.review_button, small.window)


def test_the_waiting_request_is_named_even_when_narrow(small: Ui, qtbot: QtBot) -> None:
    small.say(qtbot, "remind me to call the bank in 10 minutes")
    qtbot.wait(20)
    strip, bar = small.window.home.pending_strip, small.window.topbar
    text = strip.text_label
    assert "Create a reminder" in text.text()
    assert text.width() >= text.fontMetrics().horizontalAdvance("Create a reminder")
    assert "Waiting for your approval" in strip.accessibleName()
    # Too long for the narrowest bar at this size: it must say so with "…", not just stop.
    assert bar.status_label.text() == small.controller.presence.label
    assert isinstance(bar.status_label, ElidedLabel)
    assert small.controller.presence.label in bar.status_label.toolTip()


def test_every_line_can_be_reached_in_a_long_message(small: Ui, qtbot: QtBot) -> None:
    home = small.window.home
    home.input.setText("one\ntwo\nthree\nfour\nfive\nsix\nseven")
    qtbot.wait(20)
    _composer_is_usable(small)
    assert home.input.viewport().rect().contains(home.input.cursorRect())  # the last line shows
    assert home.transcript_scroll.height() > 0


def test_unlock_needs_no_scrolling(small: Ui, qtbot: QtBot) -> None:
    small.controller.lock()
    qtbot.wait(20)
    assert _inside(small.window.unlock_button, small.window)
    small.controller.unlock()


def test_the_reason_for_a_forced_lock_needs_no_scrolling(small: Ui, qtbot: QtBot) -> None:
    small.controller.set_watched(False)
    qtbot.wait(20)
    page = small.window.lock_page
    for widget in (page.note, page.detail, small.window.pause_button):
        assert _inside(widget, small.window)
    small.controller.set_watched(True)


@pytest.mark.parametrize("paused", [False, True])
def test_home_never_scrolls_sideways(small: Ui, qtbot: QtBot, paused: bool) -> None:
    long_title = "remind me to " + "carry on with the quarterly paperwork " * 4 + "in 10 minutes"
    turn = small.core.submit_text(long_title)
    assert turn.request is not None
    assert small.core.approve(turn.request.id, turn.request.content_digest).ok
    small.controller.set_display_name("Kavi " * 11)
    small.controller.reminders_changed.emit()
    if paused:
        small.say(qtbot, "help")
        small.controller.toggle_pause()
    qtbot.wait(20)
    assert small.window.home.transcript_scroll.horizontalScrollBar().maximum() == 0


def test_a_tall_window_shows_the_whole_notice_again(small: Ui, qtbot: QtBot) -> None:
    small.controller.toggle_pause()
    qtbot.wait(20)
    banner = small.window.paused_banner
    assert banner.isVisibleTo(small.window)
    assert not banner.text_label.isVisibleTo(small.window)
    assert "blocked" in banner.accessibleDescription()  # still there for a screen reader
    small.window.resize(1000, 700)
    qtbot.wait(20)
    assert banner.text_label.isVisibleTo(small.window)
    assert not small.window.home.hero_orb.isHidden()
