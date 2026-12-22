"""Local data retention (Q7), the clock guard (L11) and delete-data controls (E0.1 §8, §10)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.application import EvaCore, LockedError, SettingError
from eva.core.clock import ManualClock
from tests.helpers import T0, ZONE, Env, make_env, reopen

DAY = timedelta(days=1).total_seconds()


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


def approve_text(core: EvaCore, text: str) -> str:
    turn = core.submit_text(text)
    assert turn.request is not None, turn.reply_text
    view = core.request_view(turn.request.id)
    assert view is not None
    assert core.approve(view.id, view.digest).ok
    return view.id


def delivered_and_dismissed(core: EvaCore, clock: ManualClock, title: str = "stretch") -> None:
    approve_text(core, f"remind me to {title} in 10 minutes")
    clock.advance(600)
    for card in core.tick().delivered:
        core.dismiss(card.occurrence_id)


def titles(core: EvaCore) -> list[str]:
    return [r.title for r in core.reminders()]


def test_defaults_follow_the_owner_brief(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    assert core.settings.get("retention.reminders_done") == 30
    assert core.settings.get("retention.reminders_canceled") == 7
    assert core.settings.get("retention.requests_closed") == 7
    assert core.settings.get("retention.requests_completed") == 30
    assert core.settings.get("retention.activity") == 90
    with pytest.raises(SettingError):
        core.settings.set("retention.activity", 5)


def test_shown_reminder_is_removed_30_days_after_it_was_shown(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    delivered_and_dismissed(core, clock)
    clock.advance(29 * DAY)
    core.run_retention()
    assert titles(core) == ["Stretch"]
    clock.advance(2 * DAY)
    result = core.run_retention()
    assert result.removed["reminders_done"] == 1
    assert result.removed["requests_completed"] == 1  # its creating request goes with it
    assert titles(core) == []


def test_scheduled_reminder_and_its_request_are_kept(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve_text(core, "remind me to renew the passport on 2027-11-01 at 10 am")
    clock.advance(200 * DAY)
    result = core.run_retention()
    assert result.removed["requests_completed"] == 0  # still referenced by the reminder
    assert titles(core) == ["Renew the passport"]


def test_reminder_with_an_undismissed_card_is_kept(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve_text(core, "remind me to stretch in 10 minutes")
    clock.advance(600)
    assert core.tick().delivered
    clock.advance(60 * DAY)
    core.run_retention()
    assert titles(core) == ["Stretch"]


def test_canceled_reminder_is_removed_after_7_days(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve_text(core, "remind me to stretch in 10 minutes")
    (reminder,) = core.reminders()
    turn = core.request_cancel_reminder(reminder.id)
    assert turn.request is not None
    view = core.request_view(turn.request.id)
    assert view is not None and core.approve(view.id, view.digest).ok
    clock.advance(6 * DAY)
    assert core.run_retention().removed["reminders_canceled"] == 0
    clock.advance(2 * DAY)
    assert core.run_retention().removed["reminders_canceled"] == 1
    assert titles(core) == []


def test_denied_and_expired_requests_are_removed_after_7_days(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    denied = core.submit_text("remind me to call the bank at 5 pm").request
    assert denied is not None
    core.deny(denied.id)
    expired = core.submit_text("remind me to call the bank at 6 pm").request
    assert expired is not None
    clock.advance(121)
    core.tick()
    clock.advance(8 * DAY)
    assert core.retention_preview().counts["requests_closed"] == 2
    assert core.run_retention().removed["requests_closed"] == 2
    assert core.request_view(denied.id) is None and core.request_view(expired.id) is None


def test_preview_counts_what_a_run_removes(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    delivered_and_dismissed(core, clock)
    denied = core.submit_text("remind me to call the bank at 5 pm").request
    assert denied is not None
    core.deny(denied.id)
    clock.advance(95 * DAY)
    preview = core.retention_preview()
    result = core.run_retention()
    assert preview.counts == result.removed
    assert preview.total == sum(result.removed.values()) > 0


def test_history_still_verifies_and_records_the_clean_up(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    delivered_and_dismissed(core, clock)
    clock.advance(95 * DAY)
    core.run_retention()
    assert core.verify_history().ok
    summaries = [e.summary for e in core.activity()]
    assert "Old reminders and requests removed" in summaries


def test_owner_can_keep_canceled_reminders_longer(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.settings.set("retention.reminders_canceled", 30)
    approve_text(core, "remind me to stretch in 10 minutes")
    (reminder,) = core.reminders()
    turn = core.request_cancel_reminder(reminder.id)
    assert turn.request is not None
    view = core.request_view(turn.request.id)
    assert view is not None and core.approve(view.id, view.digest).ok
    clock.advance(8 * DAY)
    assert core.run_retention().removed["reminders_canceled"] == 0


# -- clock guard ----------------------------------------------------------------------------------


def test_clock_jump_while_running_holds_clean_up_until_confirmed(
    env: Env, clock: ManualClock
) -> None:
    core = core_for(env, clock)
    delivered_and_dismissed(core, clock)
    clock.set_wall(clock.now() + timedelta(days=400))  # wall clock only: a wrong system time
    result = core.run_retention()
    assert result.held and result.reason == "clock_jump" and sum(result.removed.values()) == 0
    assert core.retention_status().held
    assert titles(core) == ["Stretch"]
    confirmed = core.run_retention(confirm_clock=True)
    assert not confirmed.held and confirmed.removed["reminders_done"] == 1
    assert not core.retention_status().held


def test_long_gap_since_last_run_holds_clean_up(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    delivered_and_dismissed(core, clock)
    clock.advance(40 * DAY)  # Eva closed (or the clock wrong) for 40 days
    later = core_for(reopen(env), clock)
    status = later.retention_status()
    assert status.held and status.reason == "clock_ahead" and status.gap_days == 40
    assert [r.title for r in later.reminders()] == ["Stretch"]
    assert later.run_retention(confirm_clock=True).removed["reminders_done"] == 1


def _held_after(env: Env, clock: ManualClock, seconds: float) -> bool:
    """Start Eva (which marks the clock), close it, and start it again ``seconds`` later."""
    core_for(env, clock)
    clock.advance(seconds)
    return core_for(reopen(env), clock).retention_status().held


def test_clock_guard_holds_at_exactly_seven_days(env: Env, clock: ManualClock) -> None:
    # The documented rule: a gap of 7 days or more holds clean-up until confirmed.
    assert _held_after(env, clock, 7 * DAY)


def test_clock_guard_does_not_hold_one_second_before_seven_days(
    env: Env, clock: ManualClock
) -> None:
    assert not _held_after(env, clock, 7 * DAY - 1)


def test_clock_guard_holds_one_second_after_seven_days(env: Env, clock: ManualClock) -> None:
    assert _held_after(env, clock, 7 * DAY + 1)


def test_short_gap_since_last_run_cleans_up_automatically(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    delivered_and_dismissed(core, clock)
    clock.advance(25 * DAY)
    core.run_retention()  # Eva was running at day 25
    clock.advance(6 * DAY)
    later = core_for(reopen(env), clock)  # restarted 6 days later: day 31
    assert not later.retention_status().held
    assert [r.title for r in later.reminders()] == []


def test_clean_up_is_refused_while_locked(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.lock()
    with pytest.raises(LockedError):
        core.retention_preview()
    with pytest.raises(LockedError):
        core.run_retention()
    with pytest.raises(LockedError):
        core.delete_reminder_history()
    with pytest.raises(LockedError):
        core.clear_personal_data()


# -- delete local data ----------------------------------------------------------------------------


def test_delete_reminder_history_keeps_scheduled_reminders(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    delivered_and_dismissed(core, clock)
    approve_text(core, "remind me to call the bank in 2 hours")
    removed = core.delete_reminder_history()
    assert removed == 1
    assert titles(core) == ["Call the bank"]
    assert core.verify_history().ok


def _backup(env: Env, at: timedelta, name: str = "eva.db.bak-v1-{}") -> Path:
    """A migration backup written `at` before T0 (the migrator stamps names in UTC)."""
    folder = env.data_dir / "backups"
    folder.mkdir(exist_ok=True)
    path = folder / name.format((T0 - at).strftime("%Y%m%dT%H%M%S"))
    path.write_bytes(b"an older copy of the database")
    return path


def test_clear_personal_data_removes_migration_backups(env: Env, clock: ManualClock) -> None:
    # A backup is a full copy of the database from before an upgrade: clearing personal
    # data must take it too.
    core = core_for(env, clock)
    old, recent = _backup(env, timedelta(days=30)), _backup(env, timedelta(hours=1))
    other = env.data_dir / "backups" / "notes.txt"  # not Eva's: left alone
    other.write_bytes(b"x")
    assert core.clear_personal_data().complete
    assert not old.exists() and not recent.exists()
    assert other.exists()


def test_clean_up_removes_migration_backups_after_seven_days(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    old, recent = _backup(env, timedelta(days=8)), _backup(env, timedelta(days=2))
    core.run_retention()
    assert not old.exists()
    assert recent.exists()


def test_held_clean_up_keeps_migration_backups(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.run_retention()
    clock.advance(40 * DAY)  # the clock jumps: nothing is removed until the owner checks it
    later = core_for(reopen(env), clock)
    old = _backup(env, timedelta(days=-30))  # 10 days old by the jumped clock
    assert later.run_retention().held
    assert old.exists()
