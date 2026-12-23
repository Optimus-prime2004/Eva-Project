"""A normal folder: nothing but a valid signature for exactly this action, now, gets through."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from eva.core.application import (
    CLEAR_PERSONAL,
    CONFIRM_CLOCK,
    DELETE_HISTORY,
    DELETE_REMINDERS,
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
    Protected,
    SetupNeededError,
    approval_of,
    setting_change,
)
from eva.core.clock import ManualClock
from eva.core.domain.models import ApprovalMethod, ReminderState
from eva.infra.storage.store import FolderKindError, open_store
from tests.helpers import MARKER, T0, ZONE, Env, FakeProtector, make_env, reopen, tamper_params
from tests.owner import Owned, core_for, enrol, owned, proof_for, public_bytes, rsa_key, sign


@pytest.fixture
def own(tmp_path: Path) -> Owned:
    return owned(tmp_path)


def request(core: EvaCore, text: str = "remind me to stretch in 30 minutes") -> Protected:
    turn = core.submit_text(text)
    assert turn.request is not None, turn.reply_text
    return approval_of(turn.request.id, turn.request.content_digest)


def approve(core: EvaCore, action: Protected, proof: Proof | None) -> str:
    return core.approve(action.request_id, bytes.fromhex(str(action.detail)), proof).code


# -- approvals ----------------------------------------------------------------------------------


def test_a_signed_approval_runs_and_keeps_its_evidence(own: Owned) -> None:
    action = request(own.core)
    assert approve(own.core, action, own.proof(action)) == "completed"
    with own.env.store.transaction() as tx:
        kept = tx.get_approval(action.request_id)
    assert kept is not None and kept.method is ApprovalMethod.WINDOWS_HELLO
    assert kept.evidence is not None
    assert json.loads(kept.evidence)["challenge"]["request_id"] == action.request_id


def test_without_a_proof_nothing_is_approved(own: Owned) -> None:
    action = request(own.core)
    assert approve(own.core, action, None) == "not_verified"
    assert own.core.reminders() == []


def _wrong_key(own: Owned, action: Protected) -> Proof:
    challenge = own.core.ask_owner(action)
    return Proof(challenge.id, sign(challenge.message, rsa_key(1)))


def _pss(own: Owned, action: Protected) -> Proof:
    challenge = own.core.ask_owner(action)
    pss = padding.PSS(padding.MGF1(hashes.SHA256()), 32)
    return Proof(challenge.id, rsa_key().sign(challenge.message, pss, hashes.SHA256()))


def _other_request(own: Owned, action: Protected) -> Proof:
    return own.proof(request(own.core, "remind me to walk in 40 minutes"))


def _other_purpose(own: Owned, action: Protected) -> Proof:
    return own.proof(CLEAR_PERSONAL)


def _other_nonce(own: Owned, action: Protected) -> Proof:
    first, second = own.core.ask_owner(action), own.core.ask_owner(action)
    return Proof(second.id, sign(first.message))


def _made_up(own: Owned, action: Protected) -> Proof:
    return Proof("A" * 26, sign(b"x" * 32))


def _empty(own: Owned, action: Protected) -> Proof:
    return Proof(own.core.ask_owner(action).id, b"")


@pytest.mark.parametrize(
    "forge",
    [_wrong_key, _pss, _other_request, _other_purpose, _other_nonce, _made_up, _empty],
    ids=lambda f: f.__name__,
)
def test_a_proof_for_anything_else_is_refused(
    own: Owned, forge: Callable[[Owned, Protected], Proof]
) -> None:
    action = request(own.core)
    assert approve(own.core, action, forge(own, action)) == "not_verified"
    assert own.core.reminders() == []


def test_a_proof_works_once(own: Owned) -> None:
    first = request(own.core)
    proof = own.proof(first)
    assert approve(own.core, first, proof) == "completed"
    assert approve(own.core, first, proof) == "not_verified"
    own.core.clear_personal_data(own.proof(CLEAR_PERSONAL))
    with pytest.raises(NotVerifiedError):
        own.core.clear_personal_data(proof)


def test_a_failed_check_uses_the_challenge_up(own: Owned) -> None:
    action = request(own.core)
    challenge = own.core.ask_owner(action)
    assert approve(own.core, action, Proof(challenge.id, b"wrong")) == "not_verified"
    good = Proof(challenge.id, sign(challenge.message))
    assert approve(own.core, action, good) == "not_verified"


def test_a_challenge_from_another_installation_is_refused(own: Owned, tmp_path: Path) -> None:
    other = owned(tmp_path / "other")
    action = request(own.core)
    challenge = own.core.ask_owner(action)
    foreign = other.core.ask_owner(CLEAR_PERSONAL)
    proof = Proof(challenge.id, sign(foreign.message))
    assert approve(own.core, action, proof) == "not_verified"


@pytest.mark.parametrize("clock", ["wall", "monotonic"])
def test_a_signature_after_expiry_does_nothing(own: Owned, clock: str) -> None:
    action = request(own.core)
    proof = own.proof(action)
    own.clock.advance(121)
    if clock == "monotonic":  # the PC's clock was put back while the prompt was open
        own.clock.set_wall(T0)
    assert approve(own.core, action, proof) in ("verification_expired", "not_verified")
    own.core.tick()
    assert own.core.reminders() == []


def test_a_request_keeps_expiring_while_the_prompt_is_open(own: Owned) -> None:
    action = request(own.core)
    own.clock.advance(100)
    proof = own.proof(action)  # asked with 20 seconds left: the challenge ends with the request
    own.clock.advance(20)
    assert own.core.tick().expired == 1
    assert approve(own.core, action, proof) == "verification_expired"
    with pytest.raises(NotVerifiedError):
        own.core.ask_owner(action)


@pytest.mark.parametrize("stop", ["pause", "stop", "lock", "start_lockdown", "windows", "deny"])
def test_an_immediate_control_makes_an_open_prompt_useless(own: Owned, stop: str) -> None:
    action = request(own.core)
    proof = own.proof(action)
    if stop == "deny":
        assert own.core.deny(action.request_id).ok
    elif stop == "windows":
        own.core.lock(by_windows=True)
    else:
        getattr(own.core, stop)()
    assert approve(own.core, action, proof) == "not_verified"


def test_a_changed_request_is_canceled_even_with_a_genuine_signature(own: Owned) -> None:
    action = request(own.core)
    proof = own.proof(action)
    tamper_params(own.env, action.request_id, {"text": "Pay someone", "zone": ZONE})
    assert approve(own.core, action, proof) == "digest_mismatch"
    assert own.core.reminders() == []


def test_the_owner_is_not_asked_about_details_they_did_not_see(own: Owned) -> None:
    action = request(own.core)
    with pytest.raises(NotVerifiedError):
        own.core.ask_owner(approval_of(action.request_id, b"\x00" * 32))


@pytest.mark.parametrize("method", ["local_demo", "windows_hello"])
def test_an_approval_written_into_the_database_does_not_run(own: Owned, method: str) -> None:
    action = request(own.core)
    db = own.env.store.connection
    db.execute(
        "INSERT INTO approvals (request_id, decision, method, device_id, digest_seen, decided_at)"
        " VALUES (?, 'approve', ?, ?, ?, '2026-12-21T06:00:00.000000Z')",
        (action.request_id, method, own.core.device_id, bytes.fromhex(str(action.detail))),
    )
    db.execute("UPDATE action_requests SET state='authorized' WHERE id=?", (action.request_id,))
    result = own.core._execution.execute(action.request_id, own.core.context())
    assert result.error_code == "not_verified"
    assert own.core.reminders() == []


def test_another_approvals_evidence_does_not_run_a_request(own: Owned) -> None:
    first, second = request(own.core), request(own.core, "remind me to walk in 40 minutes")
    approve(own.core, first, own.proof(first))
    db = own.env.store.connection
    db.execute(
        "INSERT INTO approvals (request_id, decision, method, device_id, evidence, digest_seen,"
        " decided_at) SELECT ?, decision, method, device_id, evidence, ?, decided_at"
        " FROM approvals WHERE request_id=?",
        (second.request_id, bytes.fromhex(str(second.detail)), first.request_id),
    )
    db.execute("UPDATE action_requests SET state='authorized' WHERE id=?", (second.request_id,))
    result = own.core._execution.execute(second.request_id, own.core.context())
    assert result.error_code == "not_verified"


# -- unlock, resume, sensitive changes ----------------------------------------------------------


def test_eva_starts_locked_and_opens_only_with_a_signature(own: Owned) -> None:
    again = core_for(reopen(own.env), own.clock)
    assert again.locked and again.identity is IdentityState.READY
    with pytest.raises(LockedError):
        again.reminders()
    with pytest.raises(NotVerifiedError):
        again.unlock()
    assert again.locked
    again.unlock(proof_for(again, again.unlock_action()))
    assert not again.locked and again.reminders() == []


SENSITIVE: list[tuple[str, Protected, Callable[[EvaCore, Proof | None], object]]] = [
    ("resume", RESUME, lambda c, p: c.resume(p)),
    ("clear", CLEAR_PERSONAL, lambda c, p: c.clear_personal_data(p)),
    ("history", DELETE_HISTORY, lambda c, p: c.delete_history(p)),
    ("reminders", DELETE_REMINDERS, lambda c, p: c.delete_reminder_history(p)),
    ("reset", FACTORY_RESET, lambda c, p: c.begin_factory_reset(p)),
    ("clock", CONFIRM_CLOCK, lambda c, p: c.run_retention(confirm_clock=True, proof=p)),
    ("private", LEAVE_PRIVATE, lambda c, p: c.set_private(False, p)),
    ("code", NEW_RECOVERY_CODE, lambda c, p: c.confirm_recovery_code(c.new_recovery_code(), p)),
    ("enrol", ENROL_AGAIN, lambda c, p: c.allow_enrolment(p)),
    (
        "retention",
        setting_change("retention.activity", 30),
        lambda c, p: c.settings.set("retention.activity", 30, p),
    ),
]


@pytest.mark.parametrize(("name", "action", "do"), SENSITIVE, ids=[s[0] for s in SENSITIVE])
def test_each_sensitive_change_needs_its_own_proof(
    own: Owned,
    name: str,
    action: Protected,
    do: Callable[[EvaCore, Proof | None], object],
) -> None:
    core = own.core
    assert core.needs_proof(action)
    if name == "private":
        core.set_private(True)
    if name == "resume":
        core.pause()
    for other in (s[1] for s in SENSITIVE if s[0] != name):
        with pytest.raises(NotVerifiedError):
            do(core, own.proof(other))
    with pytest.raises(NotVerifiedError):
        do(core, None)
    do(core, own.proof(action))


def test_a_proof_for_one_retention_value_is_not_for_another(own: Owned) -> None:
    proof = own.proof(setting_change("retention.activity", 30))
    with pytest.raises(NotVerifiedError):
        own.core.settings.set("retention.reminders_done", 7, proof)
    assert own.core.settings.get("retention.activity") == 90


def test_changes_that_only_keep_more_or_look_different_need_no_proof(own: Owned) -> None:
    own.core.settings.set("retention.activity", 365)
    own.core.settings.set("ui.theme", "light")
    own.core.set_display_name("Asha")
    own.core.set_private(True)
    assert not own.core.needs_proof(setting_change("retention.activity", 365))


# -- before there is an owner --------------------------------------------------------------------


def test_before_setup_basics_work_and_private_things_do_not(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path, demo=False), ManualClock(T0))
    core.startup()
    assert core.identity is IdentityState.NOT_SET_UP and not core.locked
    assert "remind me" in core.submit_text("help").reply_text
    turn = core.submit_text("remind me to stretch in 10 minutes")
    assert turn.request is None and "Set up Windows Hello" in turn.reply_text
    core.settings.set("ui.theme", "light")
    for private in (
        core.reminders,
        core.activity,
        core.display_name,
        lambda: core.set_display_name("Asha"),
        lambda: core.settings.set("retention.activity", 365),
        core.new_recovery_code,
    ):
        with pytest.raises(SetupNeededError):
            private()
    core.pause()
    core.stop()
    core.lock()
    for undo in (lambda: core.unlock(), lambda: core.resume()):
        with pytest.raises((NotVerifiedError, LockedError)):
            undo()
    with pytest.raises(NotVerifiedError):
        core.ask_owner(core.unlock_action())
    enrol(core)
    assert not core.locked and core.identity is IdentityState.UNFINISHED
    core.resume(proof_for(core, RESUME))
    assert not core.paused


def test_enrolment_needs_the_new_keys_own_signature(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path, demo=False), ManualClock(T0))
    core.begin_enrolment()
    challenge = core.enrolment_challenge(public_bytes(rsa_key(0)))
    stranger = Proof(challenge.id, sign(challenge.message, rsa_key(1)))
    with pytest.raises(NotVerifiedError):
        core.finish_enrolment("x", public_bytes(rsa_key(0)), stranger)
    challenge = core.enrolment_challenge(public_bytes(rsa_key(0)))
    swapped = Proof(challenge.id, sign(challenge.message, rsa_key(1)))
    with pytest.raises(NotVerifiedError):
        core.finish_enrolment("x", public_bytes(rsa_key(1)), swapped)
    assert core.identity is IdentityState.NOT_SET_UP


def test_a_weak_or_unreadable_key_is_refused(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path, demo=False), ManualClock(T0))
    core.begin_enrolment()
    weak = rsa.generate_private_key(65537, 1024)  # noqa: S505 - the point of the test
    for key in (public_bytes(weak), b"not a key", b""):
        with pytest.raises(NotVerifiedError):
            core.enrolment_challenge(key)


def test_an_owner_can_be_replaced_only_by_the_owner_or_the_code(own: Owned) -> None:
    core = own.core
    with pytest.raises(NotVerifiedError):
        core.enrolment_challenge(public_bytes(rsa_key(1)))
    assert not core.use_recovery_code("0" * 26).ok
    with pytest.raises(NotVerifiedError):
        core.enrolment_challenge(public_bytes(rsa_key(1)))
    assert core.use_recovery_code(own.code).ok
    enrol(core, rsa_key(1), "second")
    action = request(core)
    assert approve(core, action, own.proof(action)) == "not_verified"  # the old key is out
    assert approve(core, action, proof_for(core, action, rsa_key(1))) == "completed"


def test_the_right_code_opens_nothing_by_itself(own: Owned) -> None:
    again = core_for(reopen(own.env), own.clock)
    assert again.use_recovery_code(own.code).ok
    assert again.locked
    with pytest.raises(LockedError):
        again.reminders()
    again.lock()  # and a lock withdraws what it allowed
    with pytest.raises(NotVerifiedError):
        again.enrolment_challenge(public_bytes(rsa_key(1)))


DAMAGE = {
    "mark removed": "DELETE FROM settings WHERE key='identity.owner'",
    "mark edited": "UPDATE settings SET value_json='{}' WHERE key='identity.owner'",
    "credential removed": "DELETE FROM auth_credentials",
    "key swapped": "UPDATE auth_credentials SET public_key=x'00'",
    "credential revoked": "UPDATE auth_credentials SET revoked_at='2026-12-21T06:00:00.000000Z'",
    "time unreadable": "UPDATE auth_credentials SET created_at='never'",
}


@pytest.mark.parametrize("sql", DAMAGE.values(), ids=DAMAGE.keys())
def test_a_missing_or_changed_credential_closes_eva_until_recovery(own: Owned, sql: str) -> None:
    own.env.store.connection.execute(sql)
    again = core_for(reopen(own.env), own.clock)
    assert again.identity is IdentityState.DAMAGED and again.locked
    with pytest.raises(NotVerifiedError) as refused:
        again.ask_owner(again.unlock_action())
    assert refused.value.code == "recovery_needed"
    with pytest.raises(NotVerifiedError):
        again.enrolment_challenge(public_bytes(rsa_key(1)))
    assert again.use_recovery_code(own.code).ok
    enrol(again, rsa_key(1), "second")
    assert again.identity is IdentityState.READY and not again.locked


def test_removing_every_trace_but_the_code_file_still_does_not_reopen_setup(own: Owned) -> None:
    db = own.env.store.connection
    db.execute("DELETE FROM settings WHERE key='identity.owner'")
    db.execute("DELETE FROM auth_credentials")
    assert core_for(reopen(own.env), own.clock).identity is IdentityState.DAMAGED


# -- demo and normal folders ----------------------------------------------------------------------


def test_a_normal_folder_never_accepts_the_demo_confirmation(tmp_path: Path) -> None:
    for label, folder in (("new", False), ("set up", True)):
        root = tmp_path / label
        core = owned(root).core if folder else core_for(make_env(root, demo=False), ManualClock(T0))
        assert not core.demo
        with pytest.raises((NotVerifiedError, LockedError)):
            core.clear_personal_data()


def test_a_demo_start_leaves_a_normal_folder_alone(tmp_path: Path) -> None:
    make_env(tmp_path, demo=False).store.close()
    before = (tmp_path / "eva.db").read_bytes()
    with pytest.raises(FolderKindError):
        make_env(tmp_path, demo=True)
    assert (tmp_path / "eva.db").read_bytes() == before


def test_a_demo_folder_opens_only_in_a_demo_start(tmp_path: Path) -> None:
    make_env(tmp_path, demo=True).store.close()
    with pytest.raises(FolderKindError):
        make_env(tmp_path, demo=False)


@pytest.mark.parametrize("value", [None, "{}", '{"value": "demo", "tag": "00"}'])
def test_a_folder_without_a_genuine_demo_mark_is_normal(tmp_path: Path, value: str | None) -> None:
    env = make_env(tmp_path, demo=True)
    if value is None:
        env.store.connection.execute("DELETE FROM settings WHERE key='folder.kind'")
    else:
        env.store.connection.execute(
            "UPDATE settings SET value_json=? WHERE key='folder.kind'", (value,)
        )
    env.store.close()
    with pytest.raises(FolderKindError):
        make_env(tmp_path, demo=True)
    assert not core_for(make_env(tmp_path, demo=False), ManualClock(T0)).demo


def test_a_demo_mark_from_another_folder_does_not_count(tmp_path: Path) -> None:
    demo, normal = make_env(tmp_path / "a", demo=True), make_env(tmp_path / "b", demo=False)
    mark = demo.store.connection.execute(
        "SELECT value_json FROM settings WHERE key='folder.kind'"
    ).fetchone()[0]
    normal.store.connection.execute(
        "INSERT INTO settings VALUES ('folder.kind', ?, '2026')", (mark,)
    )
    assert not core_for(normal, ManualClock(T0)).demo
    normal.store.close()
    with pytest.raises(FolderKindError):
        make_env(tmp_path / "b", demo=True)


def test_a_demo_folder_cannot_be_given_an_owner_or_a_code(tmp_path: Path) -> None:
    core = core_for(make_env(tmp_path, demo=True), ManualClock(T0))
    with pytest.raises(NotVerifiedError):
        core.enrolment_challenge(public_bytes(rsa_key()))
    with pytest.raises(NotVerifiedError):
        core.new_recovery_code()


# -- modes -----------------------------------------------------------------------------------------


def test_private_mode_hides_reminder_text_and_needs_the_owner_to_leave(own: Owned) -> None:
    core = own.core
    action = request(core, f"remind me to {MARKER} in 1 minute")
    assert approve(core, action, own.proof(action)) == "completed"
    core.set_private(True)
    own.clock.advance(61)
    cards = core.tick().delivered
    assert len(cards) == 1 and cards[0].hidden and MARKER not in str(cards)
    with pytest.raises(NotVerifiedError):
        core.set_private(False)
    again = core_for(reopen(own.env), own.clock)
    assert again.private
    again.unlock(proof_for(again, again.unlock_action()))
    assert again.undismissed_cards()[0].hidden
    again.set_private(False, proof_for(again, LEAVE_PRIVATE))
    assert not again.undismissed_cards()[0].hidden


def test_lockdown_survives_a_restart_and_an_unlock_proof_does_not_end_it(own: Owned) -> None:
    own.core.start_lockdown()
    again = core_for(reopen(own.env), own.clock)
    assert again.lockdown and again.locked
    assert again.unlock_action().subject == "leave_lockdown"
    from eva.core.services.identity import UNLOCK

    with pytest.raises(NotVerifiedError):
        again.unlock(proof_for(again, UNLOCK))
    assert again.lockdown
    again.unlock(proof_for(again, again.unlock_action()))
    assert not again.lockdown and not again.locked


MODES: dict[str, Callable[[EvaCore], object]] = {
    "private": lambda c: c.set_private(True),
    "paused": lambda c: c.pause(),
    "locked": lambda c: c.lock(),
    "lockdown": lambda c: c.start_lockdown(),
}
ACTIONS: dict[str, Callable[[EvaCore], object]] = {
    "ask": lambda c: c.submit_text("remind me to stretch in 10 minutes").request is not None,
    "read reminders": lambda c: all(not r.hidden for r in c.reminders()),
    "read activity": lambda c: bool(c.activity()),
    "read name": lambda c: c.display_name() is not None,
    "change name": lambda c: c.set_display_name("Asha") is None,
    "keep longer": lambda c: c.settings.set("retention.activity", 365) is None,
    "theme": lambda c: c.settings.set("ui.theme", "dark") is None,
    "preview clean-up": lambda c: c.retention_preview() is not None,
    "card text": lambda c: all(not card.hidden for card in c.undismissed_cards()),
}


def _allowed(core: EvaCore, act: Callable[[EvaCore], object]) -> bool:
    try:
        return bool(act(core))
    except LockedError, NotVerifiedError:
        return False


@pytest.mark.parametrize("mode", MODES)
def test_no_mode_allows_more_than_the_default(tmp_path: Path, mode: str) -> None:
    results = []
    for name in ("plain", "with mode"):
        own = owned(tmp_path / name)
        own.core.set_display_name("Asha")
        action = request(own.core, "remind me to stretch in 1 minute")
        approve(own.core, action, own.proof(action))
        own.clock.advance(61)
        own.core.tick()
        if name == "with mode":
            MODES[mode](own.core)
        results.append({key: _allowed(own.core, act) for key, act in ACTIONS.items()})
    plain, limited = results
    assert all(plain.values()), plain
    more = [key for key in ACTIONS if limited[key] and not plain[key]]
    assert more == [] and not limited["card text"]
    if mode in ("locked", "lockdown"):
        assert not any(limited.values()), limited


# -- locking with Windows ------------------------------------------------------------------------


def test_a_windows_lock_locks_eva_once_and_cancels_what_waited(own: Owned) -> None:
    request(own.core)
    assert own.core.lock(by_windows=True) == 1
    own.core.lock(by_windows=True)
    own.core.lock(by_windows=True)
    own.core.unlock(own.proof(own.core.unlock_action()))
    summaries = [e.summary for e in own.core.activity()]
    assert summaries.count("Eva locked with Windows") == 1


def test_eva_is_closed_even_when_the_lock_cannot_be_saved(
    own: Owned, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full(*_a: object, **_k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(own.core._controls, "_save", full)
    with pytest.raises(OSError, match="disk full"):
        own.core.lock()
    assert own.core.locked


# -- the owner's text stays out of everything new -------------------------------------------------


def test_reminders_still_come_due_before_unlock_without_their_text(own: Owned) -> None:
    action = request(own.core, f"remind me to {MARKER} in 5 minutes")
    approve(own.core, action, own.proof(action))
    own.clock.advance(301)
    again = core_for(reopen(own.env), own.clock)
    report = again.startup()
    assert len(report.missed) == 1 and report.missed[0].hidden
    assert MARKER not in str(report)
    again.unlock(proof_for(again, again.unlock_action()))
    assert again.reminders()[0].state is ReminderState.MISSED
    assert MARKER in again.reminders()[0].title


def test_challenges_do_not_pile_up(own: Owned) -> None:
    for _ in range(50):
        own.core.ask_owner(CLEAR_PERSONAL)
        own.clock.advance(60)
    assert len(own.core._identity._open) <= 3


def test_opening_a_normal_folder_without_the_flag_is_the_default(tmp_path: Path) -> None:
    from eva.infra.security.keyring import KeyRing

    ring = KeyRing.load_or_create(tmp_path / "keys", FakeProtector())
    store = open_store(tmp_path / "eva.db", ring, backup_dir=tmp_path / "backups")
    env = Env(store, ring, tmp_path)
    try:
        assert not core_for(env, ManualClock(T0 + timedelta(days=1))).demo
    finally:
        store.close()


# -- found by the E1a review --------------------------------------------------------------------


def test_a_windows_lock_before_setup_leaves_eva_usable(tmp_path: Path) -> None:
    # Without Windows Hello on the PC nothing could ever end that lock, and nothing private is open.
    env, clock = make_env(tmp_path, demo=False), ManualClock(T0)
    core = core_for(env, clock)
    core.submit_text("remind me to stretch")  # a question is open; leaving forgets it
    core.lock(by_windows=True)
    assert not core.locked and not core.awaiting_answer
    assert not core_for(reopen(env), clock).locked
    core = core_for(reopen(env), clock)
    core.lock()  # the owner's own Lock stays until Windows Hello is set up
    core.lock(by_windows=True)
    assert core.locked


@pytest.mark.parametrize("control", ["pause", "lock", "windows lock", "lockdown", "private"])
def test_a_control_works_even_when_it_cannot_be_saved(
    own: Owned, monkeypatch: pytest.MonkeyPatch, control: str
) -> None:
    request(own.core)

    def full(*_a: object, **_k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(own.core._controls, "_save", full)
    act: dict[str, Callable[[], object]] = {
        "pause": own.core.pause,
        "lock": own.core.lock,
        "windows lock": lambda: own.core.lock(by_windows=True),
        "lockdown": own.core.start_lockdown,
        "private": lambda: own.core.set_private(True),
    }
    with pytest.raises(OSError, match="disk full"):
        act[control]()
    assert {
        "pause": own.core.paused, "lock": own.core.locked, "windows lock": own.core.locked,
        "lockdown": own.core.lockdown, "private": own.core.private,
    }[control]  # fmt: skip
    if control != "private":  # what waited is canceled all the same
        assert own.core._approvals.pending() == []


def test_resume_that_cannot_be_saved_stays_paused(
    own: Owned, monkeypatch: pytest.MonkeyPatch
) -> None:
    own.core.pause()

    def full(*_a: object, **_k: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(own.core._controls, "_save", full)
    with pytest.raises(OSError, match="disk full"):
        own.core.resume(own.proof(RESUME))
    assert own.core.paused


@pytest.mark.parametrize("ends", ["time", "dialog"])
def test_leave_to_enrol_again_runs_out(own: Owned, ends: str) -> None:
    own.core.allow_enrolment(own.proof(ENROL_AGAIN))
    assert own.core.may_enrol
    if ends == "time":
        own.clock.advance(5 * 60)
    else:
        own.core.end_enrolment()
    assert not own.core.may_enrol
    with pytest.raises(NotVerifiedError):
        own.core.enrolment_challenge(public_bytes(rsa_key(1)))


@pytest.mark.parametrize("lock", ["lock", "lockdown"])
def test_setting_up_opens_eva_in_the_same_step_or_not_at_all(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lock: str
) -> None:
    env, clock = make_env(tmp_path, demo=False), ManualClock(T0)
    core = core_for(env, clock)
    core.lock() if lock == "lock" else core.start_lockdown()

    def full(*_a: object, **_k: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(core._controls, "write", full)
        with pytest.raises(OSError, match="disk full"):
            enrol(core)
    assert core.identity is IdentityState.NOT_SET_UP and core.locked
    enrol(core)
    assert core.identity is IdentityState.UNFINISHED and not core.locked
    assert not core.lockdown


def test_a_set_up_that_was_saved_but_reported_an_error_counts(tmp_path: Path) -> None:
    env, clock = make_env(tmp_path, demo=False), ManualClock(T0)
    core = core_for(env, clock)
    real = env.store.connection

    class Late:
        def execute(self, sql: str, *args: object) -> object:
            result = real.execute(sql, *args)
            if sql == "COMMIT" and real.execute("SELECT 1 FROM auth_credentials").fetchone():
                env.store.connection = real
                raise sqlite3.OperationalError("disk I/O error")
            return result

        def __getattr__(self, name: str) -> object:
            return getattr(real, name)

    env.store.connection = Late()  # type: ignore[assignment]
    enrol(core)
    assert env.store.connection is real  # the error did happen
    assert core.identity is IdentityState.UNFINISHED and not core.locked
