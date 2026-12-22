"""Lock and pause are enforced by EvaCore itself, not only by the widgets (E0.1 §9)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from eva.core.application import EvaCore, LockedError
from eva.core.clock import ManualClock
from eva.core.domain.states import RequestState
from tests.helpers import T0, ZONE, Env, make_env, reopen


def core_for(env: Env, clock: ManualClock) -> EvaCore:
    core = EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE, "Test PC")
    core.startup()
    return core


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return make_env(tmp_path)


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(T0)


def scheduled(core: EvaCore, text: str = "remind me to stretch in 10 minutes") -> str:
    turn = core.submit_text(text)
    assert turn.request is not None, turn.reply_text
    view = core.request_view(turn.request.id)
    assert view is not None
    assert core.approve(view.id, view.digest).ok
    return view.id


def test_lock_survives_a_restart(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.lock()
    again = core_for(reopen(env), clock)
    assert again.locked
    again.unlock()
    assert not core_for(reopen(env), clock).locked


GUARDED: list[tuple[str, Callable[[EvaCore], object]]] = [
    ("reminders", lambda c: c.reminders()),
    ("activity", lambda c: c.activity()),
    ("verify_history", lambda c: c.verify_history()),
    ("delete_history", lambda c: c.delete_history()),
    ("pending", lambda c: c.pending()),
    ("request_view", lambda c: c.request_view("anything")),
    ("dismiss", lambda c: c.dismiss("anything")),
    ("resume", lambda c: c.resume()),
    ("settings.set", lambda c: c.settings.set("ui.reduce_motion", True)),
]


@pytest.mark.parametrize(("name", "call"), GUARDED, ids=[g[0] for g in GUARDED])
def test_private_reads_and_changes_are_refused_while_locked(
    env: Env, clock: ManualClock, name: str, call: Callable[[EvaCore], object]
) -> None:
    core = core_for(env, clock)
    scheduled(core)
    core.lock()
    with pytest.raises(LockedError):
        call(core)


def test_locking_controls_stay_available_while_locked(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.lock()
    core.pause()  # reducing what Eva may do is always allowed
    assert core.paused
    assert core.stop() == 0
    assert core.capabilities()
    with pytest.raises(LockedError):
        core.resume()


def test_reminder_cards_hide_their_text_while_locked(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    scheduled(core)
    core.lock()
    clock.advance(600)
    (card,) = core.tick().delivered
    assert card.hidden and card.title == ""
    core.unlock()
    (shown,) = core.undismissed_cards()
    assert not shown.hidden and shown.title == "Stretch"


def test_cards_due_while_closed_and_locked_stay_hidden_at_startup(
    env: Env, clock: ManualClock
) -> None:
    core = core_for(env, clock)
    scheduled(core)
    core.lock()
    clock.advance(3600)
    report = EvaCore.create(reopen(env).store, clock, env.keyring.audit_mac, ZONE).startup()
    (card,) = report.missed
    assert card.hidden and card.title == ""


def test_reminder_text_is_hidden_while_paused(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    scheduled(core)
    core.pause()
    (view,) = core.reminders()
    assert view.hidden and view.title == ""
    clock.advance(600)
    (card,) = core.tick().delivered
    assert card.hidden and card.title == ""
    core.resume()
    assert core.reminders()[0].title == "Stretch"
    assert core.undismissed_cards()[0].title == "Stretch"


def test_closing_the_approval_window_cancels_the_request(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    turn = core.submit_text("remind me to call the bank at 5 pm")
    assert turn.request is not None
    assert core.cancel_request(turn.request.id)
    view = core.request_view(turn.request.id)
    assert view is not None and view.state is RequestState.CANCELED
    assert not core.cancel_request(turn.request.id)  # already closed
    assert core.reminders() == []
    assert any(e.decision == "canceled" and e.error_code == "closed" for e in core.activity())
