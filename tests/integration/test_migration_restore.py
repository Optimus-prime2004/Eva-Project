"""Moving an E0 folder to E1a, and putting copies back afterwards. Synthetic folders only: the E0
one was made by the released E0 code (tests/fixtures/e0_folder.sql)."""

from __future__ import annotations

import shutil
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.application import (
    ENROL_AGAIN,
    NEW_RECOVERY_CODE,
    EvaCore,
    IdentityState,
    LockedError,
    NotVerifiedError,
    SetupNeededError,
)
from eva.core.clock import ManualClock
from eva.infra.security.keyring import KeyMismatchError
from tests.helpers import T0, Env, make_env, reopen
from tests.integration.test_recovery import e0_folder
from tests.owner import core_for, enrol, proof_for, public_bytes, rsa_key

TITLES = ["Stretch", "Water the plants"]


def _dump(path: Path) -> list[str]:
    conn = sqlite3.connect(path)
    try:
        return list(conn.iterdump())
    finally:
        conn.close()


def _upgraded(tmp_path: Path) -> tuple[Env, ManualClock, EvaCore]:
    env = make_env(e0_folder(tmp_path / "Eva"), demo=False)
    clock = ManualClock(T0 + timedelta(hours=1))
    core = core_for(env, clock)
    core.startup()
    return env, clock, core


def _with_code(core: EvaCore) -> str:
    code = core.new_recovery_code()
    core.confirm_recovery_code(code, proof_for(core, NEW_RECOVERY_CODE))
    return code


def _put_back(env: Env, copy: Path) -> None:
    """What docs/SECURITY.md tells an owner to do: Eva closed, the copy in place of the database,
    and nothing left of the newer one."""
    env.store.close()
    for part in ("eva.db", "eva.db-wal", "eva.db-shm"):
        (env.data_dir / part).unlink(missing_ok=True)
    shutil.copyfile(copy, env.data_dir / "eva.db")


def _the_copy(env: Env, tmp_path: Path) -> Path:
    (kept,) = (env.data_dir / "backups").glob("eva.db.bak-v2-*")
    return Path(shutil.copyfile(kept, tmp_path / "copy.db"))


def _holds_everything(core: EvaCore) -> None:
    assert sorted(r.title for r in core.reminders()) == TITLES
    assert core.display_name() == "Asha" and core.verify_history().ok


def test_the_upgrade_keeps_everything_through_set_up_a_restart_and_a_key_change(
    tmp_path: Path,
) -> None:
    env, clock, core = _upgraded(tmp_path)
    enrol(core)
    _with_code(core)
    _holds_everything(core)
    env = reopen(env)
    core = core_for(env, clock)
    assert core.locked and core.identity is IdentityState.READY
    core.unlock(proof_for(core, core.unlock_action()))
    _with_code(core)  # replaces the first one, and the data key with it
    _holds_everything(core)
    assert env.store.backup_count() == 0  # the old key opened it


def test_the_copy_from_before_the_upgrade_is_exactly_the_e0_database(tmp_path: Path) -> None:
    before = _dump(e0_folder(tmp_path / "same") / "eva.db")
    env, _clock, _core = _upgraded(tmp_path)
    assert _dump(_the_copy(env, tmp_path)) == before


def test_a_copy_put_back_before_set_up_upgrades_again_and_stays_closed(tmp_path: Path) -> None:
    env, clock, _core = _upgraded(tmp_path)
    _put_back(env, _the_copy(env, tmp_path))
    core = core_for(make_env(env.data_dir, demo=False), clock)
    core.startup()
    assert core.identity is IdentityState.NOT_SET_UP and not core.demo
    for private in (core.reminders, core.activity, core.display_name):
        with pytest.raises(SetupNeededError):
            private()
    enrol(core)
    _holds_everything(core)


def test_a_copy_put_back_over_an_owners_data_opens_only_with_the_code(tmp_path: Path) -> None:
    env, clock, core = _upgraded(tmp_path)
    copy = _the_copy(env, tmp_path)
    enrol(core)
    code = _with_code(core)
    _put_back(env, copy)
    core = core_for(make_env(env.data_dir, demo=False), clock)
    core.startup()
    assert core.identity is IdentityState.DAMAGED and core.locked and not core.may_enrol
    with pytest.raises(LockedError):
        core.reminders()
    with pytest.raises(NotVerifiedError):
        core.begin_enrolment()
    assert core.use_recovery_code(code).ok and core.locked
    enrol(core, rsa_key(1), "second")
    _holds_everything(core)


def test_a_copy_from_before_a_key_change_is_refused_and_left_alone(tmp_path: Path) -> None:
    env, _clock, core = _upgraded(tmp_path)
    copy = _the_copy(env, tmp_path)
    enrol(core)
    _with_code(core)
    _with_code(core)
    _put_back(env, copy)
    keys = {p.name: p.read_bytes() for p in (env.data_dir / "keys").iterdir()}
    with pytest.raises(KeyMismatchError):
        make_env(env.data_dir, demo=False)
    assert _dump(env.data_dir / "eva.db") == _dump(copy)
    assert {p.name: p.read_bytes() for p in (env.data_dir / "keys").iterdir()} == keys


def test_a_copy_of_the_whole_folder_opens_locked_as_it_was(tmp_path: Path) -> None:
    env, clock, core = _upgraded(tmp_path)
    enrol(core)
    code = _with_code(core)
    assert not core.locked  # it was open when it was copied
    env.store.close()
    shutil.copytree(env.data_dir, tmp_path / "saved")
    core = core_for(make_env(env.data_dir, demo=False), clock)
    core.unlock(proof_for(core, core.unlock_action()))
    core.set_display_name("Ravi")
    restored = core_for(make_env(tmp_path / "saved", demo=False), clock)
    assert restored.locked and restored.identity is IdentityState.READY
    with pytest.raises(LockedError):
        restored.reminders()
    restored.unlock(proof_for(restored, restored.unlock_action()))
    _holds_everything(restored)
    assert restored.use_recovery_code(code).ok


@pytest.mark.parametrize("state", ["open", "windows lock", "lockdown", "no code", "damaged"])
def test_restarting_never_opens_an_eva_that_has_an_owner(tmp_path: Path, state: str) -> None:
    env, clock, core = _upgraded(tmp_path)
    enrol(core)
    if state != "no code":
        _with_code(core)
    if state == "lockdown":
        core.start_lockdown()
    else:
        core.lock(by_windows=True)
    unused = proof_for(core, core.unlock_action())
    if state not in ("windows lock", "lockdown"):
        core.unlock(proof_for(core, core.unlock_action()))
    db = env.store.connection
    if state == "damaged":
        db.execute("DELETE FROM auth_credentials")
    # The saved lock is not what decides: someone may have edited it.
    db.execute("UPDATE settings SET value_json='false' WHERE key='control.locked'")
    again = core_for(reopen(env), clock)
    report = again.startup()
    assert again.locked and "Stretch" not in str(report) and "plants" not in str(report)
    with pytest.raises(LockedError):
        again.reminders()
    with pytest.raises(NotVerifiedError):  # a signature made before the restart is worth nothing
        again.unlock(unused)
    assert again.locked


def test_a_windows_lock_ends_setting_up_again_too(tmp_path: Path) -> None:
    _env, _clock, core = _upgraded(tmp_path)
    core.begin_enrolment()
    core.lock(by_windows=True)
    with pytest.raises(NotVerifiedError, match="enrol_interrupted"):
        core.enrolment_challenge(public_bytes(rsa_key()))
    enrol(core)
    _with_code(core)
    core.allow_enrolment(proof_for(core, ENROL_AGAIN))
    core.begin_enrolment()
    core.lock(by_windows=True)
    with pytest.raises(NotVerifiedError, match="enrol_ended"):
        core.enrolment_challenge(public_bytes(rsa_key(1)))


def test_an_attempt_to_set_up_runs_out(tmp_path: Path) -> None:
    _env, clock, core = _upgraded(tmp_path)
    core.begin_enrolment()
    clock.advance(5 * 60)
    with pytest.raises(NotVerifiedError, match="enrol_expired"):
        core.enrolment_challenge(public_bytes(rsa_key()))
    enrol(core)
    assert core.identity is IdentityState.UNFINISHED
