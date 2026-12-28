"""EvaCore facade: the E0 exit criteria end to end, against a real encrypted store."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.application import HELP_COMMANDS, EvaCore
from eva.core.capabilities import CapabilityState
from eva.core.clock import ManualClock
from eva.core.domain.models import Lateness, ReminderState
from eva.core.domain.states import RequestState
from eva.core.services.activity import ANCHOR_KEY
from eva.core.services.settings import SettingError
from tests.helpers import MARKER, T0, ZONE, Env, make_env, reopen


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


def ask_for_reminder(core: EvaCore, text: str = "remind me to call the bank at 5 pm") -> str:
    turn = core.submit_text(text)
    assert turn.request is not None, turn.reply_text
    return turn.request.id


def approve(core: EvaCore, request_id: str) -> None:
    view = core.request_view(request_id)
    assert view is not None
    outcome = core.approve(request_id, view.digest)
    assert outcome.ok, outcome


# -- E0 exit criteria ---------------------------------------------------------------------------


def test_decline_leaves_state_unchanged(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    request_id = ask_for_reminder(core)
    assert [v.id for v in core.pending()] == [request_id]
    assert core.deny(request_id).ok
    assert core.reminders() == []
    assert core.pending() == []
    assert "Reminder declined" in [a.summary for a in core.activity()]


def test_approved_reminder_survives_restart_and_fires_once(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve(core, ask_for_reminder(core))
    (rem,) = core.reminders()
    assert rem.title == "Call the bank" and rem.state is ReminderState.SCHEDULED

    env2 = reopen(env)
    core2 = core_for(env2, clock)
    assert [r.id for r in core2.reminders()] == [rem.id]
    clock.advance(5.5 * 3600)  # 17:00 IST
    report = core2.tick()
    assert [d.title for d in report.delivered] == ["Call the bank"]
    assert report.delivered[0].lateness is Lateness.ON_TIME
    assert core2.tick().delivered == []

    env3 = reopen(env2)
    core3 = EvaCore.create(env3.store, clock, env3.keyring.audit_mac, ZONE, "Test PC")
    startup = core3.startup()
    assert startup.missed == [] and [c.title for c in startup.undismissed] == ["Call the bank"]
    assert core3.tick().delivered == []
    assert core3.dismiss(startup.undismissed[0].occurrence_id)


def test_request_view_shows_preview_and_demo_label(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    view = core.request_view(ask_for_reminder(core))
    assert view is not None
    assert view.title == "Create a reminder?"
    assert ("Reminder", "Call the bank") in view.rows
    assert view.approval_label == (
        "Demo: synthetic data only, no real authentication. Anyone can approve this."
    )
    assert view.seconds_left == 120
    clock.advance(30)
    view2 = core.request_view(view.id)
    assert view2 is not None and view2.seconds_left == 90


def test_cancel_reminder_needs_approval(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve(core, ask_for_reminder(core))
    (rem,) = core.reminders()
    turn = core.request_cancel_reminder(rem.id)
    assert turn.request is not None
    assert core.reminders()[0].state is ReminderState.SCHEDULED  # nothing yet
    approve(core, turn.request.id)
    assert core.reminders()[0].state is ReminderState.CANCELED


# -- controls -------------------------------------------------------------------------------------


def test_pause_cancels_pending_persists_and_blocks(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    request_id = ask_for_reminder(core)
    assert core.pause() == 1
    assert core.paused and core.pending() == []
    view = core.request_view(request_id)
    assert view is not None and view.state is RequestState.CANCELED

    core2 = core_for(reopen(env), clock)
    assert core2.paused
    turn = core2.submit_text("remind me to call the bank at 5 pm")
    assert turn.request is None and "paused" in turn.reply_text
    core2.resume()
    assert not core2.paused
    assert core2.submit_text("remind me to call the bank at 5 pm").request is not None


def test_typed_pause_and_stop(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    ask_for_reminder(core)
    turn = core.submit_text("stop")
    assert "1" in turn.reply_text and core.pending() == []
    assert "paused" in core.submit_text("pause everything").reply_text.lower()
    assert core.paused


def test_lock_blocks_requests_and_approval(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    request_id = ask_for_reminder(core)
    view = core.request_view(request_id)
    assert view is not None
    core.lock()
    assert core.locked
    assert "locked" in core.submit_text("help").reply_text
    assert not core.approve(request_id, view.digest).ok
    core.unlock()
    assert "remind me to" in core.submit_text("help").reply_text


# -- settings and profile -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("profile", "company"),
        ("profile", "personal"),
        ("company.mode", True),
        ("cloud.enabled", True),
        ("activity.anchor", "00"),
        ("control.paused", False),
        ("ui.reduce_motion", "yes"),
        ("ui.hotkey", "Alt+F4"),
    ],
)
def test_settings_reject_unknown_profile_and_invalid(
    env: Env, clock: ManualClock, key: str, value: object
) -> None:
    core = core_for(env, clock)
    with pytest.raises(SettingError):
        core.settings.set(key, value)  # type: ignore[arg-type]


def test_settings_round_trip(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.settings.set("ui.reduce_motion", True)
    assert core_for(reopen(env), clock).settings.get("ui.reduce_motion") is True


def test_company_requests_are_refused(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    assert not hasattr(core, "enable_company_mode")
    turn = core.submit_text("sync my work email")
    assert turn.request is None


def test_capabilities_report_real_e0_states(env: Env, clock: ManualClock) -> None:
    states = {c.key: c.state for c in core_for(env, clock).capabilities()}
    on = {k for k, s in states.items() if s is CapabilityState.ON}
    demo = {k for k, s in states.items() if s is CapabilityState.DEMO}
    assert on == {"typed_chat", "reminders", "planner"}
    assert demo == {"translation", "approvals"}
    for key in ("voice", "camera", "screen", "files", "cloud_ai", "company_data", "local_model"):
        assert states[key] in (CapabilityState.OFF, CapabilityState.UNAVAILABLE)
    # Built, and closed until the owner opens them: never called missing, never called on.
    for key in ("voice", "screen", "files", "local_model"):
        assert states[key] is CapabilityState.OFF


def test_every_command_in_the_help_is_understood(env: Env, clock: ManualClock) -> None:
    for command, _note in HELP_COMMANDS:
        core = core_for(env, clock)
        if core.paused:
            core.resume()
        turn = core.submit_text(command)
        assert turn is not None and turn.understood, command
        assert "I can chat, translate and explain once" not in turn.reply_text, command


# -- activity history -----------------------------------------------------------------------------


def test_history_verifies_and_survives_delete(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve(core, ask_for_reminder(core, f"remind me to {MARKER} at 5 pm"))
    core.deny(ask_for_reminder(core))
    assert core.verify_history().ok
    assert MARKER not in repr(core.activity())
    assert core.delete_history() >= 5
    assert [a.summary for a in core.activity()] == ["Activity history deleted"]
    assert core.verify_history().ok
    approve(core, ask_for_reminder(core, "remind me to stretch in 10 minutes"))
    assert core.verify_history().ok
    assert core_for(reopen(env), clock).verify_history().ok


def test_history_tampering_detected(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve(core, ask_for_reminder(core))
    env.store.connection.execute("DROP TRIGGER activity_log_no_update")
    env.store.connection.execute(
        "UPDATE activity_log SET outcome='failed' WHERE outcome='completed'"
    )
    result = core.verify_history()
    assert not result.ok and result.broken_at is not None


def test_forged_anchor_detected(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve(core, ask_for_reminder(core))
    core.delete_history()
    with env.store.transaction() as tx:
        tx.set_setting(ANCHOR_KEY, {"mac": "00" * 32, "tag": "00" * 32})
    assert not core.verify_history().ok


def test_activity_newest_first_with_limit(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    approve(core, ask_for_reminder(core))
    entries = core.activity(limit=2)
    assert len(entries) == 2
    assert entries[0].summary == "Reminder created" and entries[0].receipt_id


def test_tick_expires_and_cancels_on_clock_change(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    first = ask_for_reminder(core)
    clock.advance(121)
    assert core.tick().expired == 1
    view = core.request_view(first)
    assert view is not None and view.state is RequestState.EXPIRED
    ask_for_reminder(core)
    clock.set_wall(clock.now() - timedelta(hours=1))
    assert core.tick().clock_canceled == 1


def test_device_identity_is_stable(env: Env, clock: ManualClock) -> None:
    first = core_for(env, clock).device_id
    assert core_for(reopen(env), clock).device_id == first


# -- retention (ARCHITECTURE.md §8.3, D9: 90 days) ---------------------------------------------


def test_activity_older_than_retention_is_purged_on_startup(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.pause()
    core.resume()
    old = len(core.activity())
    clock.advance(timedelta(days=60).total_seconds())
    core.lock()
    core.unlock()
    clock.advance(timedelta(days=31).total_seconds())  # first events are now 91 days old
    later = core_for(env, clock)
    # Eva last cleaned up 91 days ago, so the clock guard waits for the owner (L11).
    assert later.retention_status().held
    assert "Eva paused" in [e.summary for e in later.activity()]
    later.run_retention(confirm_clock=True)
    entries = later.activity()
    summaries = [e.summary for e in entries]
    assert "Eva paused" not in summaries and "Eva locked" in summaries
    assert summaries[0] == "Old activity history removed"
    assert len(entries) == (2 + 1)  # lock, unlock, the retention record
    assert later.verify_history().ok
    assert old >= 2


def test_retention_does_nothing_when_nothing_is_old(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.pause()
    before = [e.summary for e in core.activity()]
    clock.advance(timedelta(days=89).total_seconds())
    later = core_for(env, clock)
    assert [e.summary for e in later.activity()] == before


def test_retention_runs_on_tick_once_per_day(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    core.pause()
    core.resume()
    clock.advance(timedelta(days=91).total_seconds())
    core.tick()
    core.tick()
    summaries = [e.summary for e in core.activity()]
    assert summaries.count("Old activity history removed") == 1
    assert "Eva paused" not in summaries
    assert core.verify_history().ok


# -- conversation reset (E0.2) -----------------------------------------------------------------


def test_new_conversation_forgets_an_unanswered_question(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    first = core.submit_text("remind me to call the bank at 5")
    assert first.reply_text == "5 AM or 5 PM?" and core.awaiting_answer
    core.new_conversation()
    assert not core.awaiting_answer
    turn = core.submit_text("5 pm")  # a new message, not the old reminder's time
    assert turn.request is None
    assert core.pending() == []


def test_new_conversation_starts_a_new_session(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    before = core.submit_text("remind me to call the bank at 5 pm").request
    core.new_conversation()
    after = core.submit_text("remind me to stretch in 10 minutes").request
    assert before is not None and after is not None
    assert before.session_id != after.session_id
    assert core.session_id == after.session_id


def test_new_conversation_keeps_requests_waiting_for_approval(env: Env, clock: ManualClock) -> None:
    core = core_for(env, clock)
    request_id = ask_for_reminder(core)
    core.new_conversation()
    assert [view.id for view in core.pending()] == [request_id]
    approve(core, request_id)  # still approvable after the reset
