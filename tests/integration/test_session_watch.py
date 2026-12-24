"""Windows can refuse to tell Eva when it locks. Eva then can't close itself behind the owner, so
it stays closed until Windows agrees, and opens only for a fresh answer from Windows Hello."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.application import (
    CLEAR_PERSONAL,
    DELETE_HISTORY,
    ENROL_AGAIN,
    FACTORY_RESET,
    LEAVE_PRIVATE,
    NEW_RECOVERY_CODE,
    RESUME,
    EvaCore,
    IdentityState,
    LockedError,
    NotVerifiedError,
    Proof,
    approval_of,
)
from eva.core.clock import ManualClock
from tests.helpers import T0, make_env, reopen
from tests.owner import (
    Owned,
    core_for,
    enrol,
    owned,
    proof_for,
    public_bytes,
    rsa_key,
    sign,
)

ASK = "remind me to call the clinic in 10 minutes"


@pytest.fixture
def own(tmp_path: Path) -> Owned:
    return owned(tmp_path)


def _unlock(core: EvaCore) -> None:
    core.unlock(proof_for(core, core.unlock_action()))


def _kinds(core: EvaCore) -> list[str]:
    return [entry.summary for entry in core.activity()]


def test_a_refusal_closes_eva_at_once_and_cancels_what_waits(own: Owned) -> None:
    core = own.core
    core.submit_text(ASK)
    (request,) = core.pending()
    action = approval_of(request.id, request.digest)
    proof = own.proof(action)
    core.set_watched(False)
    assert core.locked and not core.watched
    with pytest.raises(LockedError):
        core.reminders()
    assert not core.approve(request.id, request.digest, proof).ok
    core.set_watched(True)
    _unlock(core)
    assert core.pending() == [] and core.reminders() == []


PROTECTED: dict[str, Callable[[EvaCore], object]] = {
    "reminders": lambda c: c.reminders(),
    "activity": lambda c: c.activity(),
    "requests": lambda c: c.pending(),
    "name": lambda c: c.display_name(),
    "delete history": lambda c: c.delete_history(None),
    "clear data": lambda c: c.clear_personal_data(None),
    "resume": lambda c: c.resume(None),
    "new code": lambda c: c.new_recovery_code(),
    "set up again": lambda c: c.allow_enrolment(None),
    "confirm a code": lambda c: c.confirm_recovery_code("0" * 26),
    "leave private mode": lambda c: c.set_private(False),
    "factory reset": lambda c: c.begin_factory_reset(None),
    "delete reminders": lambda c: c.delete_reminder_history(None),
    "change the name": lambda c: c.set_display_name("Sam"),
    "check the history": lambda c: c.verify_history(),
}


@pytest.mark.parametrize("what", PROTECTED)
def test_nothing_protected_works_while_windows_refuses(own: Owned, what: str) -> None:
    own.core.set_watched(False)
    with pytest.raises(LockedError):
        PROTECTED[what](own.core)


def test_windows_hello_is_not_even_asked_while_windows_refuses(own: Owned) -> None:
    core = own.core
    core.set_watched(False)
    for action in (core.unlock_action(), RESUME, CLEAR_PERSONAL, DELETE_HISTORY, FACTORY_RESET,
                   LEAVE_PRIVATE, NEW_RECOVERY_CODE, ENROL_AGAIN):  # fmt: skip
        with pytest.raises(NotVerifiedError, match="unwatched"):
            core.ask_owner(action)
    with pytest.raises(NotVerifiedError, match="unwatched"):
        core.unlock(None)
    assert core.locked


def test_taking_things_away_still_works_while_windows_refuses(own: Owned) -> None:
    core = own.core
    core.set_watched(False)
    core.pause()
    core.stop()
    core.lock()
    core.set_private(True)
    core.start_lockdown()
    assert core.paused and core.private and core.lockdown
    assert core.submit_text(ASK).request is None


def test_eva_stays_locked_when_windows_agrees_again(own: Owned) -> None:
    core = own.core
    core.lock()
    before = own.proof(core.unlock_action())
    for _ in range(3):
        core.set_watched(False)  # refused again and again
    core.set_watched(True)
    assert core.watched and core.locked
    with pytest.raises(NotVerifiedError):
        core.unlock(before)  # an answer from before the refusal
    assert core.locked
    _unlock(core)
    assert not core.locked
    said = _kinds(core)
    assert said.count("Windows did not report screen locks, so Eva locked") == 1
    assert said.count("Windows reports screen locks again") == 1


def test_setting_up_works_while_windows_refuses_but_opens_nothing(tmp_path: Path) -> None:
    env, clock = make_env(tmp_path, demo=False), ManualClock(T0)
    core = core_for(env, clock)
    core.startup()
    core.set_watched(False)
    assert core.locked and core.may_enrol
    enrol(core)
    assert core.identity is IdentityState.UNFINISHED and core.locked
    with pytest.raises(LockedError):
        core.new_recovery_code()
    core.set_watched(True)
    assert core.locked  # the answer given while setting up does not count now
    _unlock(core)
    code = core.new_recovery_code()
    core.confirm_recovery_code(code, proof_for(core, NEW_RECOVERY_CODE))
    assert core.identity is IdentityState.READY


@pytest.mark.parametrize("again", [False, True])  # again: with the recovery code
def test_a_set_up_begun_while_windows_refused_never_opens_eva(tmp_path: Path, again: bool) -> None:
    if again:
        own = owned(tmp_path)
        core = own.core
        core.set_watched(False)
        assert core.use_recovery_code(own.code).ok
    else:
        core = core_for(make_env(tmp_path, demo=False), ManualClock(T0))
        core.set_watched(False)
    key = rsa_key(1)
    core.begin_enrolment()
    challenge = core.enrolment_challenge(public_bytes(key))
    core.set_watched(True)  # Windows agrees while its prompt is open
    core.finish_enrolment(
        "late", public_bytes(key), Proof(challenge.id, sign(challenge.message, key))
    )
    assert core.credential_name == "late" and core.locked
    core.unlock(proof_for(core, core.unlock_action(), key))
    assert not core.locked


def test_a_set_up_that_may_not_begin_changes_nothing_for_the_one_under_way(own: Owned) -> None:
    core, key = own.core, rsa_key(1)
    core.set_watched(False)
    assert core.use_recovery_code(own.code).ok
    own.clock.advance(299)
    core.begin_enrolment()
    challenge = core.enrolment_challenge(public_bytes(key))
    core.set_watched(True)
    own.clock.advance(2)
    with pytest.raises(NotVerifiedError, match="enrol_expired"):
        core.begin_enrolment()  # the leave has ended
    assert core.use_recovery_code(own.code).ok
    core.finish_enrolment(
        "new", public_bytes(key), Proof(challenge.id, sign(challenge.message, key))
    )
    assert core.locked  # it was begun while Windows refused


def test_an_answer_to_an_earlier_set_up_does_not_finish_a_new_one(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path, demo=False), ManualClock(T0))
    key = rsa_key(1)
    core.set_watched(False)
    core.begin_enrolment()
    old = core.enrolment_challenge(public_bytes(key))
    core.end_enrolment()  # the window was closed
    core.set_watched(True)
    core.begin_enrolment()
    with pytest.raises(NotVerifiedError, match="not_verified"):
        core.finish_enrolment("old", public_bytes(key), Proof(old.id, sign(old.message, key)))
    assert core.needs_setup


def test_before_setup_eva_returns_to_restricted_setup_mode(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path, demo=False), ManualClock(T0))
    core.set_watched(False)
    core.set_watched(True)
    assert not core.locked and core.needs_setup  # there is no owner whose lock could stay


def test_a_refusal_ends_a_set_up_under_way(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path, demo=False), ManualClock(T0))
    core.begin_enrolment()
    core.set_watched(False)
    with pytest.raises(NotVerifiedError, match="enrol_interrupted"):
        core.enrolment_challenge(public_bytes(rsa_key()))


@pytest.mark.parametrize("lockdown", [False, True])
def test_the_recovery_code_still_leads_back_but_opens_nothing(own: Owned, lockdown: bool) -> None:
    core = own.core
    if lockdown:
        core.start_lockdown()
    core.set_watched(False)
    assert core.use_recovery_code(own.code).ok
    enrol(core, rsa_key(1), "second")
    assert core_for(own.env, own.clock).lockdown is lockdown  # and what a restart would read
    core.set_watched(True)
    assert core.locked and core.lockdown is lockdown
    core.unlock(proof_for(core, core.unlock_action(), rsa_key(1)))
    assert not core.locked and not core.lockdown


def test_a_demo_folder_keeps_the_same_rule(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path), ManualClock(T0))
    core.set_watched(False)
    with pytest.raises(NotVerifiedError, match="unwatched"):
        core.unlock()
    core.set_watched(True)
    assert core.locked
    core.unlock()
    assert not core.locked


def test_a_reminder_still_arrives_without_its_text(own: Owned) -> None:
    core = own.core
    core.submit_text(ASK)
    (request,) = core.pending()
    assert core.approve(
        request.id, request.digest, own.proof(approval_of(request.id, request.digest))
    ).ok
    core.set_watched(False)
    own.clock.advance(timedelta(minutes=11).total_seconds())
    report = core.tick()
    assert len(report.delivered) == 1 and "clinic" not in str(report)


def test_a_full_disk_does_not_keep_eva_open(own: Owned, monkeypatch: pytest.MonkeyPatch) -> None:
    core = own.core
    core.submit_text(ASK)

    def full(*_a: object, **_k: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(core._store, "transaction", full)
        with pytest.raises(OSError, match="disk full"):
            core.set_watched(False)
    assert core.locked and not core.watched
    core.set_watched(True)
    assert core.locked
    _unlock(core)
    assert core.pending() == []  # it could not be canceled then, so it is canceled now


def test_a_restart_while_windows_refuses_starts_closed(own: Owned) -> None:
    own.core.set_watched(False)
    again = core_for(reopen(own.env), own.clock)
    again.set_watched(False)
    again.startup()
    assert again.locked
    again.set_watched(True)
    assert again.locked
