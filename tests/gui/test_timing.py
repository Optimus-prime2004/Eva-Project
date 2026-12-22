"""Adaptive timers (E0.1 §11): Eva wakes once a second only while something needs it."""

from __future__ import annotations

from datetime import timedelta

import pytest
from PySide6.QtCore import Qt
from pytestqt.qtbot import QtBot

from eva.desktop.ui.controller import IDLE_TICK_MS
from tests.gui.conftest import Ui


def test_idle_eva_wakes_every_30_seconds(ui: Ui) -> None:
    assert ui.core.next_wakeup() is None
    assert ui.controller.next_interval_ms() == IDLE_TICK_MS == 30_000
    assert ui.controller.timer_type() is Qt.TimerType.VeryCoarseTimer


def test_pending_request_ticks_every_second(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to call the bank at 5 pm")
    (view,) = ui.core.pending()
    assert ui.core.next_wakeup() == view.expires_at
    assert ui.controller.next_interval_ms() == 1000


def test_reminder_due_soon_gets_a_precise_wake_up(ui: Ui, qtbot: QtBot) -> None:
    ui.say(qtbot, "remind me to stretch in 2 minutes")
    (view,) = ui.core.pending()
    assert ui.core.approve(view.id, view.digest).ok
    due = ui.clock.now() + timedelta(minutes=2)
    assert ui.core.next_wakeup() == due
    assert ui.controller.next_interval_ms() == IDLE_TICK_MS
    ui.clock.advance(100)  # 20 s left
    assert ui.controller.next_interval_ms() == 20_000
    assert ui.controller.timer_type() is Qt.TimerType.PreciseTimer
    ui.clock.advance(25)  # overdue: wake now
    assert ui.controller.next_interval_ms() == 0


def test_started_timer_follows_the_schedule(ui: Ui, qtbot: QtBot) -> None:
    ui.controller.start_timer()
    try:
        assert ui.controller.timer_interval() == IDLE_TICK_MS
        ui.say(qtbot, "remind me to call the bank at 5 pm")
        assert ui.controller.timer_interval() == 1000
        ui.controller.deny(ui.core.pending()[0].id)
        assert ui.controller.timer_interval() == IDLE_TICK_MS
    finally:
        ui.controller.shutdown()


def _fails_once(real, calls: list[int]):  # type: ignore[no-untyped-def]
    def call():  # type: ignore[no-untyped-def]
        calls.append(1)
        if len(calls) == 1:
            raise OSError("disk busy")
        return real()

    return call


def test_a_failing_tick_does_not_stop_the_timer(
    ui: Ui, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The timer is single-shot and re-armed by each tick; one storage error used to leave it
    # unarmed, so reminders and expiries stopped until something else changed.
    ui.say(qtbot, "remind me to call the bank at 5 pm")  # a waiting request: 1 s ticks
    calls: list[int] = []
    monkeypatch.setattr(ui.core, "tick", _fails_once(ui.core.tick, calls))
    ui.controller.start_timer()
    try:
        with qtbot.captureExceptions() as raised:  # the first tick, fired by the timer, fails
            qtbot.waitUntil(lambda: len(calls) >= 2, timeout=4000)
    finally:
        ui.controller.shutdown()
    assert [type(error) for _, error, _ in raised] == [OSError]


def test_an_unreadable_schedule_still_arms_the_timer(
    ui: Ui, qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[int] = []
    monkeypatch.setattr(ui.core, "next_wakeup", _fails_once(ui.core.next_wakeup, calls))
    try:
        with pytest.raises(OSError):
            ui.controller.start_timer()
        with qtbot.waitSignal(ui.controller.ticked, timeout=3000):
            pass
    finally:
        ui.controller.shutdown()
