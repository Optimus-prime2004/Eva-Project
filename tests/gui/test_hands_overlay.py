"""Eva on the desktop during a conversation, its settings, and what shows that it can hear."""

from __future__ import annotations

import os

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QPushButton

from eva.core.voice.session import Stage
from eva.desktop.ui.hands_overlay import WAITING
from eva.desktop.ui.orb import OrbState
from eva.desktop.ui.pages.settings_hands import NO_WAKE
from eva.desktop.ui.tray import EvaTray
from tests.gui.fakes import CLAPS
from tests.gui.test_hands_free import (  # noqa: F401 - fixtures
    Until,
    ask_for_a_reminder,
    eva,
    listening,
    ready,
    until,
    waiting,
)
from tests.gui.test_talking import Talk


def talking(eva: Talk, until: Until) -> None:  # noqa: F811
    ready(eva, until)
    eva.controller.hands.activate("clap")
    until(lambda: listening(eva))


# -- on the desktop --------------------------------------------------------------------------------


def test_it_appears_for_a_conversation_and_goes_when_it_ends(eva: Talk, until: Until) -> None:  # noqa: F811
    window = eva.window.hands
    ready(eva, until)
    assert not window.isVisible()
    eva.room.clap_twice()
    until(window.isVisible)
    until(lambda: listening(eva))
    assert window.core.state is OrbState.LISTENING
    assert window.state_label.text() == OrbState.LISTENING.label
    eva.room.say("what time is it")
    until(lambda: "what time is it" in window.heard.text())
    until(lambda: listening(eva))
    assert window.answer.text().startswith("It's")
    eva.room.say("that's all")
    until(lambda: not window.isVisible())
    assert window.heard.text() == window.answer.text() == ""  # nothing of it is kept on show


def test_it_never_takes_the_keyboard(eva: Talk, until: Until) -> None:  # noqa: F811
    window = eva.window.hands
    assert window.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert window.windowFlags() & Qt.WindowType.Tool
    talking(eva, until)
    if os.environ.get("EVA_GUI_REAL"):  # the stand-in desktop activates every window
        assert not window.isActiveWindow()


@pytest.mark.parametrize("how", ["lock", "toggle_pause", "start_lockdown"])
def test_it_is_gone_at_once_when_eva_closes_up(eva: Talk, until: Until, how: str) -> None:  # noqa: F811
    talking(eva, until)
    eva.room.say("what time is it")
    until(lambda: bool(eva.window.hands.heard.text()))
    getattr(eva.controller, how)()
    assert not eva.window.hands.isVisible()
    assert eva.window.hands.heard.text() == ""


def test_escape_ends_the_conversation(eva: Talk, until: Until) -> None:  # noqa: F811
    talking(eva, until)
    QTest.keyClick(eva.window.hands, Qt.Key.Key_Escape)
    assert eva.controller.hands.stage is Stage.STANDBY
    until(lambda: not eva.window.hands.isVisible())


def test_it_leads_to_the_approval_window_and_approves_nothing(eva: Talk, until: Until) -> None:  # noqa: F811
    eva.set("hands.size", "full")
    ask_for_a_reminder(eva, until)
    window = eva.window.hands
    assert window.task.text() == WAITING
    assert window.size_name == "large"  # never over the approval window
    names = [b.accessibleName() or b.text() for b in window.findChildren(QPushButton)]
    assert not [n for n in names if n.lower().startswith("approve")]
    window.deny_button.click()
    until(lambda: not eva.controller.pending())
    until(lambda: window.task.isHidden())


def test_private_words_arent_shown(eva: Talk, until: Until) -> None:  # noqa: F811
    eva.controller.set_private(True)
    talking(eva, until)
    eva.room.say("what time is it")
    until(lambda: len(eva.controller.messages) == 2)
    assert eva.window.hands.heard.text() == ""
    assert eva.window.hands.answer.text() == ""


@pytest.mark.parametrize("size", ["compact", "large", "full"])
def test_every_size_fits_its_screen(eva: Talk, until: Until, size: str) -> None:  # noqa: F811
    eva.set("hands.size", size)
    talking(eva, until)
    window = eva.window.hands
    screen = QGuiApplication.primaryScreen()
    assert screen.geometry().contains(window.geometry())
    if size == "full":
        assert window.geometry() == screen.geometry()
    for button in (window.stop_button, window.mic_button, window.end_button):
        at = button.mapTo(window, button.rect().center())
        assert window.rect().contains(at)
        assert button.isVisible()


def test_the_owner_puts_it_somewhere_and_it_comes_back_there(eva: Talk, until: Until) -> None:  # noqa: F811
    eva.set("hands.size", "compact")
    eva.set("hands.pos", [400, 100])
    talking(eva, until)
    assert abs(eva.window.hands.geometry().center().x() - 400) <= 2
    assert eva.window.hands.geometry().top() == 100
    eva.set("hands.pos", [90_000, 90_000])  # that screen is gone
    screen = QGuiApplication.primaryScreen().geometry()
    assert screen.contains(eva.window.hands.geometry())


def test_its_microphone_button_switches_the_microphone_off(eva: Talk, until: Until) -> None:  # noqa: F811
    talking(eva, until)
    eva.window.hands.mic_button.click()
    until(lambda: not eva.room.microphone.open_now)
    assert eva.controller.hands.stage is Stage.OFF


# -- what shows that Eva can hear ------------------------------------------------------------------


def test_an_open_microphone_is_always_shown(eva: Talk, until: Until) -> None:  # noqa: F811
    tray = EvaTray(eva.controller, lambda: None, lambda: None, lambda: None)
    chip = eva.window.topbar.microphone_chip
    assert "off" in tray._microphone.text()
    ready(eva, until)
    until(lambda: "open" in tray._microphone.text())
    assert "microphone open" in tray.toolTip()
    assert "open" in chip.accessibleName().lower() or "open" in chip.toolTip().lower()
    assert eva.window.floating.grip.microphone_open
    eva.set("voice.microphone", False)
    assert "off" in tray._microphone.text()
    assert "microphone open" not in tray.toolTip()
    assert not eva.window.floating.grip.microphone_open


# -- settings --------------------------------------------------------------------------------------


def test_everything_that_listens_in_the_background_is_off_at_first(eva: Talk) -> None:  # noqa: F811
    for key in ("voice.microphone", "hands.wake", "hands.clap", "hands.follow"):
        assert eva.controller.setting(key) is False


def test_without_the_small_model_the_wake_phrase_cant_be_switched_on(eva: Talk) -> None:  # noqa: F811
    from dataclasses import replace

    eva.controller.voice._kit = replace(eva.controller.voice._kit, wake=None)
    page = eva.window.settings_page.hands
    page.load()
    assert not page.wake.isEnabled()
    assert page.wake_row.detail_label.text() == NO_WAKE
    assert not page.owner.isEnabled()
    assert all(row.isHidden() for row in page.wake_rows)


def test_the_owner_sets_how_the_wake_phrase_behaves(eva: Talk, until: Until) -> None:  # noqa: F811
    made: list[tuple[int, float]] = []
    kit = eva.controller.voice._kit
    object.__setattr__(kit, "wake", lambda _c, *how: made.append(how) or eva.room.wake)
    page = eva.window.settings_page.hands
    page.load()
    assert not any(row.isHidden() for row in page.wake_rows)
    eva.set("voice.microphone", True)
    eva.set("hands.wake", True)
    until(lambda: made == [(3, 1)])
    eva.set("hands.wake_level", 5)  # the line is opened again with it
    until(lambda: made == [(3, 1), (5, 1)])
    eva.set("hands.wake_rest", 4)
    until(lambda: made[-1] == (5, 4))


def test_trying_the_claps_starts_nothing_and_saves_what_fits(eva: Talk, until: Until) -> None:  # noqa: F811
    eva.set("voice.microphone", True)
    page = eva.window.settings_page.hands
    page.load()
    page.try_button.click()
    until(lambda: eva.room.microphone.open_now)
    for _ in range(2):
        eva.room.microphone.hears(CLAPS)
    until(page.use_button.isEnabled)
    assert not eva.controller.hands.active
    page.use_button.click()
    until(lambda: not eva.room.microphone.open_now)
    assert eva.controller.setting("hands.clap_gap") in range(400, 1201)


def test_leaving_the_page_ends_the_trial(eva: Talk, until: Until) -> None:  # noqa: F811
    eva.set("voice.microphone", True)
    page = eva.window.settings_page.hands
    page.load()
    page.try_button.click()
    until(lambda: eva.room.microphone.open_now)
    page.leave()
    until(lambda: not eva.room.microphone.open_now)


class Starts:
    def __init__(self) -> None:
        self.on, self.works = False, True

    def is_on(self) -> bool:
        return self.on

    def set(self, on: bool) -> bool:
        if self.works:
            self.on = on
        return self.works


def test_start_with_windows_is_off_until_chosen(eva: Talk) -> None:  # noqa: F811
    page, starts = eva.window.settings_page.hands, Starts()
    eva.controller.autostart = starts
    page.load()
    assert not page.autostart.isChecked()
    page.autostart.click()
    assert starts.on
    starts.works = False
    page.autostart.click()
    assert page.autostart.isChecked()  # shows how it is, not what was asked


def test_the_shortcut_starts_and_ends_it(eva: Talk, until: Until) -> None:  # noqa: F811
    eva.set("voice.microphone", True)
    eva.window.converse()
    until(lambda: listening(eva))
    eva.window.converse()
    assert eva.controller.hands.stage is Stage.OFF


def test_the_shortcut_leads_to_settings_while_the_microphone_is_off(eva: Talk) -> None:  # noqa: F811
    eva.window.converse()
    assert eva.controller.hands.stage is Stage.OFF
    assert eva.window._stack.currentWidget() is eva.window.settings_page
