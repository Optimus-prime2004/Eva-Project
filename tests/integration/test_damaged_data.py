"""Damaged or tampered data must be reported, never fatal and never hidden (E0.2 review)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.domain.models import UNREADABLE_TITLE
from tests.helpers import T0, ZONE, Env, make_env


def _core(tmp_path: Path) -> tuple[Env, ManualClock, EvaCore]:
    env, clock = make_env(tmp_path), ManualClock(T0)
    core = EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE)
    core.startup()
    return env, clock, core


def _add(core: EvaCore, text: str, minutes: int = 1) -> None:
    turn = core.submit_text(f"remind me to {text} in {minutes} minutes")
    assert turn.request is not None
    core.approve(turn.request.id, turn.request.content_digest)


def _damage_title(env: Env) -> None:
    env.store.connection.execute(
        "UPDATE reminders SET title_enc=X'0100' WHERE id="
        "(SELECT id FROM reminders ORDER BY created_at LIMIT 1)"
    )


def _damage_history(env: Env, change: str) -> None:
    env.store.connection.execute("DROP TRIGGER activity_log_no_update")
    env.store.connection.execute("DROP TRIGGER activity_log_no_reseal")
    env.store.connection.execute(f"UPDATE activity_log SET {change} WHERE seq=2")  # noqa: S608


def test_an_unreadable_reminder_does_not_hold_back_the_others(tmp_path: Path) -> None:
    env, clock, core = _core(tmp_path)
    _add(core, "water plants")
    _add(core, "stretch")
    _damage_title(env)
    clock.advance(61)
    titles = sorted(card.title for card in core.tick().delivered)
    assert titles == sorted([UNREADABLE_TITLE, "Stretch"])
    assert core.tick().delivered == []  # each once, the damaged one too
    assert sorted(r.title for r in core.reminders()) == sorted([UNREADABLE_TITLE, "Stretch"])


def test_verify_reports_an_entry_that_cannot_be_read(tmp_path: Path) -> None:
    for number, change in enumerate(("category='Hacked!'", "ts='never'", "row_mac=X'00'")):
        env, _clock, core = _core(tmp_path / str(number))
        _add(core, "stretch")
        _damage_history(env, change)
        result = core.verify_history()
        assert not result.ok, change
        assert result.broken_at == 1, change
        assert len(core.activity()) >= 3


def test_a_damaged_entry_neither_stops_start_up_nor_is_cleaned_away(tmp_path: Path) -> None:
    env, _clock, core = _core(tmp_path)
    _add(core, "stretch")
    _damage_history(env, "category='Hacked!'")
    later = ManualClock(T0 + timedelta(days=200))
    again = EvaCore.create(env.store, later, env.keyring.audit_mac, ZONE)
    again.startup()
    again.run_retention(confirm_clock=True)
    assert not again.verify_history().ok  # clean-up must not erase the evidence
