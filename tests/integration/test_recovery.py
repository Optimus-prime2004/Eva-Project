"""The recovery code, changing the data key, and what a power cut may leave behind."""

from __future__ import annotations

import json
import logging
import shutil
import sqlite3
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import pytest

import eva.infra.security.recovery as recovery
from eva.core.application import (
    CLEAR_PERSONAL,
    CONFIRM_CLOCK,
    DELETE_HISTORY,
    NEW_RECOVERY_CODE,
    EvaCore,
    IdentityState,
    NotVerifiedError,
    approval_of,
)
from eva.core.clock import ManualClock
from eva.infra.security.keyring import KeyRing
from eva.infra.security.recovery import (
    AttemptLimiter,
    clean_code,
    make_code,
    recovery_file,
    settle_key_change,
    try_code,
    unwrap,
    wrap,
)
from eva.infra.storage.store import SqliteTx, open_store, stored_key_check
from tests.helpers import MARKER, T0, FakeProtector, make_env, reopen
from tests.owner import Owned, core_for, owned, proof_for


@pytest.fixture
def own(tmp_path: Path) -> Owned:
    made = owned(tmp_path / "Eva")
    turn = made.core.submit_text(f"remind me to {MARKER} in 5 hours")
    assert turn.request is not None
    action = approval_of(turn.request.id, turn.request.content_digest)
    done = made.core.approve(turn.request.id, turn.request.content_digest, made.proof(action))
    assert done.ok
    made.core.set_display_name("Asha")
    return made


def replace_code(own: Owned) -> str:
    code = own.core.new_recovery_code()
    own.core.confirm_recovery_code(code, own.proof(NEW_RECOVERY_CODE))
    return code


# -- the code itself ------------------------------------------------------------------------------


def test_a_code_is_long_random_and_forgiving_to_type() -> None:
    codes = {make_code() for _ in range(200)}
    assert len(codes) == 200
    code = codes.pop()
    raw = clean_code(code)
    assert raw is not None and len(raw) == 26  # 26 characters of 5 bits: 130 bits
    typed = code.lower().replace("-", " ").replace("0", "o").replace("1", "l")
    assert clean_code(f"  {typed}\n") == raw
    assert clean_code(code[:-1]) is None and clean_code(code + "7") is None
    assert clean_code(code[:-1] + "U") is None


def test_the_wrap_opens_only_with_its_code_and_holds_neither_code_nor_key() -> None:
    ring, code = KeyRing(b"k" * 32), make_code()
    blob = wrap(code, ring)
    assert unwrap(code, blob) == b"k" * 32
    assert unwrap(make_code(), blob) is None
    assert code.encode() not in blob and code.replace("-", "").encode() not in blob
    assert b"k" * 32 not in blob
    for at in range(0, len(blob), 7):
        changed = bytearray(blob)
        changed[at] ^= 1
        assert unwrap(code, bytes(changed)) is None, at


@pytest.mark.parametrize("field", ["memory_kib", "passes", "lanes"])
def test_an_edited_cost_cannot_exhaust_the_pc(field: str) -> None:
    code = make_code()
    blob = wrap(code, KeyRing(b"k" * 32))
    parts = recovery._split(blob)
    assert parts is not None
    fields, _header, sealed = parts
    for value in (10**9, -1, 0, "x", None):
        header = json.dumps({**fields, field: value}, sort_keys=True).encode()
        edited = recovery.WRAP_MAGIC + len(header).to_bytes(2, "big") + header + sealed
        assert unwrap(code, edited) is None


def test_the_code_is_in_no_file_and_no_log(own: Owned, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.DEBUG):
        code = replace_code(own)
        own.core.use_recovery_code(make_code())
        assert own.core.use_recovery_code(code).ok
    raw = code.replace("-", "")
    own.env.store.close()
    for path in own.env.data_dir.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            for form in (code, raw, raw.lower()):
                assert form.encode() not in data, path.name
    assert raw not in caplog.text and code not in caplog.text


# -- guessing -------------------------------------------------------------------------------------


def _wrong(core_try: Callable[[str], object], times: int) -> None:
    for _ in range(times):
        core_try(make_code())


def test_waits_start_after_five_wrong_codes_and_double(own: Owned) -> None:
    waits = []
    for _ in range(18):
        assert not own.core.use_recovery_code(make_code()).ok
        waits.append(own.core.recovery_wait())
        own.clock.advance(waits[-1])
    assert waits[:5] == [0, 0, 0, 0, 1]
    assert waits[5:9] == [2, 4, 8, 16]
    assert waits[-1] == 900 and max(waits) == 900


def test_during_a_wait_even_the_right_code_is_not_looked_at(own: Owned) -> None:
    _wrong(own.core.use_recovery_code, 5)
    result = own.core.use_recovery_code(own.code)
    assert not result.ok and result.wait_seconds == 1
    own.clock.advance(1)
    assert own.core.use_recovery_code(own.code).ok
    assert own.core.recovery_wait() == 0


def test_neither_a_restart_nor_the_clock_shortens_a_wait(own: Owned) -> None:
    for _ in range(9):
        own.core.use_recovery_code(make_code())
        own.clock.advance(own.core.recovery_wait())
    assert own.core.recovery_wait() == 0
    again = core_for(reopen(own.env), own.clock)
    assert again.recovery_wait() == 16  # in full
    own.clock.set_wall(T0.replace(year=2030))
    assert again.recovery_wait() == 16


def test_a_try_is_counted_before_the_code_is_checked(
    own: Owned, monkeypatch: pytest.MonkeyPatch
) -> None:
    def killed(*_a: object) -> bytes:
        raise KeyboardInterrupt

    monkeypatch.setattr(recovery, "unwrap", killed)
    with pytest.raises(KeyboardInterrupt):
        own.core.use_recovery_code(make_code())
    saved = json.loads((own.env.data_dir / "keys" / recovery.ATTEMPTS_FILE).read_text())
    assert saved["failures"] == 1


def test_no_try_when_it_cannot_be_counted(own: Owned, monkeypatch: pytest.MonkeyPatch) -> None:
    def full(*_a: object) -> None:
        raise OSError("disk full")

    looked: list[int] = []
    monkeypatch.setattr(recovery, "write_durably", full)
    monkeypatch.setattr(recovery, "unwrap", lambda *_a: looked.append(1))
    with pytest.raises(OSError, match="disk full"):
        own.core.use_recovery_code(own.code)
    assert looked == []


@pytest.mark.parametrize("text", ["", "{}", "null", '{"failures": "x", "unreported": 0}'])
def test_a_damaged_count_means_the_longest_kind_of_wait(tmp_path: Path, text: str) -> None:
    (tmp_path / recovery.ATTEMPTS_FILE).write_text(text)
    assert AttemptLimiter(tmp_path, ManualClock(T0)).wait_seconds() == 900


def test_something_that_cannot_be_a_code_costs_no_try(own: Owned) -> None:
    _wrong(lambda _c: own.core.use_recovery_code("ABC"), 20)
    assert own.core.recovery_wait() == 0


def test_the_owner_hears_about_wrong_codes_once(own: Owned) -> None:
    _wrong(own.core.use_recovery_code, 3)
    assert own.core.take_recovery_warnings() == 3
    assert own.core.take_recovery_warnings() == 0
    texts = [e.summary for e in own.core.activity()]
    assert texts.count("Wrong recovery code entered") == 3


# -- replacing the code changes the data key ------------------------------------------------------


def _reads_everything(own: Owned) -> None:
    core = core_for(reopen(own.env), own.clock)
    assert core.identity is IdentityState.READY
    core.unlock(proof_for(core, core.unlock_action()))
    assert [MARKER in r.title for r in core.reminders()] == [True]
    assert core.display_name() == "Asha"
    assert core.verify_history().ok
    own.core = core


def test_replacing_the_code_changes_the_key_and_keeps_all_data(own: Owned) -> None:
    keys = own.env.data_dir / "keys"
    old_dek, old_wrap = own.env.keyring.dek, (keys / recovery.RECOVERY_FILE).read_bytes()
    code = replace_code(own)
    assert own.env.keyring.dek != old_dek
    assert own.core.verify_history().ok and own.core.display_name() == "Asha"
    assert not own.core.use_recovery_code(own.code).ok
    # An old copy of the wrap with the old code gives the old key, which opens nothing now.
    opened = unwrap(own.code, old_wrap)
    assert opened == old_dek and KeyRing(opened).key_check() != own.env.store.key_check()
    assert own.core.use_recovery_code(code).ok
    _reads_everything(own)
    assert not (keys / "dek.next.bin").exists() and not (keys / "recovery.next.bin").exists()


def test_pending_requests_and_past_approvals_survive_the_key_change(own: Owned) -> None:
    turn = own.core.submit_text("remind me to stretch in 10 minutes")
    assert turn.request is not None
    replace_code(own)
    action = approval_of(turn.request.id, turn.request.content_digest)
    assert own.core.approve(turn.request.id, turn.request.content_digest, own.proof(action)).ok
    assert own.core.verify_history().ok


def _snapshots(own: Owned, monkeypatch: pytest.MonkeyPatch, into: Path) -> list[tuple[str, Path]]:
    """Copies of the whole folder as it is on disk before and after every step of the change:
    what a power cut at that moment would leave."""
    taken: list[tuple[str, Path]] = []

    def snap(label: str) -> None:
        target = into / f"{len(taken):02}"
        shutil.copytree(own.env.data_dir, target)
        taken.append((label, target))

    write, rekey, move = recovery.write_durably, type(own.env.store).rekey, Path.replace

    def spy_write(path: Path, data: bytes) -> None:
        snap(f"before {path.name}")
        write(path, data)
        snap(f"after {path.name}")

    def spy_rekey(self: object, *args: object) -> None:
        snap("before the database")
        rekey(self, *args)  # type: ignore[arg-type]
        snap("after the database")

    def spy_move(self: Path, target: Path) -> Path:
        snap(f"before renaming {self.name}")
        done = move(self, target)
        snap(f"after renaming {self.name}")
        return done

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "write_durably", spy_write)
        patch.setattr(type(own.env.store), "rekey", spy_rekey)
        patch.setattr(Path, "replace", spy_move)
        taken_code = replace_code(own)
    own.code = taken_code
    return taken


def test_a_key_change_cut_short_anywhere_loses_nothing(
    own: Owned, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    old_code = own.code
    shots = _snapshots(own, monkeypatch, tmp_path / "shots")
    assert len(shots) == 10, [label for label, _ in shots]
    seen = set()
    for label, folder in shots:
        keys = folder / "keys"
        need = stored_key_check(folder / "eva.db")
        # The code that belongs to the database opens it, even before anything is settled.
        path = recovery_file(keys, need)
        assert path is not None, label
        works = [
            c
            for c in (old_code, own.code)
            if try_code(c, path, AttemptLimiter(keys, own.clock))[0].ok
        ]
        assert len(works) == 1, label
        seen.add(works[0])
        settle_key_change(keys, need, FakeProtector())
        env = make_env(folder, demo=False)
        copy = Owned(env, own.clock, core_for(env, own.clock), works[0])
        _reads_everything(copy)
        assert sorted(p.name for p in keys.iterdir() if "next" in p.name) == [], label
        assert copy.core.use_recovery_code(works[0]).ok, label
    assert seen == {old_code, own.code}


@pytest.mark.parametrize("step", ["dek.next.bin", "recovery.next.bin", "database"])
def test_a_full_disk_during_the_change_leaves_the_old_code_working(
    own: Owned, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    write = recovery.write_durably

    def failing(path: Path, data: bytes) -> None:
        if path.name == step:
            raise OSError("disk full")
        write(path, data)

    def no_room(self: SqliteTx, _cipher: object) -> None:
        raise sqlite3.OperationalError("database or disk is full")

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "write_durably", failing)
        if step == "database":
            patch.setattr(SqliteTx, "reencrypt", no_room)
        with pytest.raises((OSError, sqlite3.OperationalError)):
            replace_code(own)
    assert own.core.display_name() == "Asha"
    assert own.core.use_recovery_code(own.code).ok
    _reads_everything(own)


class _LateError:
    """A connection whose next COMMIT works but still reports an error."""

    def __init__(self, real: sqlite3.Connection) -> None:
        self._real = real
        self.armed = True

    def execute(self, sql: str, *args: object) -> sqlite3.Cursor:
        result = self._real.execute(sql, *args)
        if sql == "COMMIT" and self.armed and self._rekeyed():
            self.armed = False
            raise sqlite3.OperationalError("disk I/O error")
        return result

    def _rekeyed(self) -> bool:
        row = self._real.execute(
            "SELECT value_json FROM settings WHERE key='crypto.key_check'"
        ).fetchone()
        first = getattr(self, "_first", None)
        if first is None:
            self._first = row
            return False
        return bool(row != first)

    def __getattr__(self, name: str) -> object:
        return getattr(self._real, name)


def test_a_commit_that_worked_but_reported_an_error_counts_as_done(own: Owned) -> None:
    store = own.env.store
    store.connection = _LateError(store.connection)  # type: ignore[assignment]
    store.key_check()  # remember the present key
    code = replace_code(own)
    assert not store.connection.armed  # the error did happen
    assert own.core.display_name() == "Asha"  # read with the new key, in this same process
    assert own.core.use_recovery_code(code).ok


def test_a_failed_commit_does_not_block_the_next_change(
    own: Owned, monkeypatch: pytest.MonkeyPatch
) -> None:
    class BusyError(_LateError):
        def execute(self, sql: str, *args: object) -> sqlite3.Cursor:
            if sql == "COMMIT" and self.armed:
                self.armed = False
                raise sqlite3.OperationalError("database is locked")
            return self._real.execute(sql, *args)

    store = own.env.store
    store.connection = BusyError(store.connection)  # type: ignore[assignment]
    with pytest.raises(sqlite3.OperationalError):
        own.core.set_display_name("Ravi")
    assert own.core.display_name() == "Asha"


# -- the history keeps its evidence ---------------------------------------------------------------


def test_cutting_the_newest_entries_off_is_noticed(own: Owned) -> None:
    db = own.env.store.connection
    assert own.core.verify_history().ok
    db.execute("INSERT INTO audit_purge_guard (active) VALUES (1)")
    db.execute("DELETE FROM activity_log WHERE seq=(SELECT MAX(seq) FROM activity_log)")
    db.execute("DELETE FROM audit_purge_guard")
    assert not own.core.verify_history().ok


def test_removing_everything_or_the_end_mark_is_noticed(own: Owned) -> None:
    db = own.env.store.connection
    db.execute("DELETE FROM settings WHERE key='activity.end'")
    assert not own.core.verify_history().ok
    db.execute("INSERT INTO audit_purge_guard (active) VALUES (1)")
    db.execute("DELETE FROM activity_log")
    db.execute("DELETE FROM audit_purge_guard")
    assert not own.core.verify_history().ok


def test_a_key_change_does_not_hide_tampering(own: Owned) -> None:
    db = own.env.store.connection
    db.execute("DROP TRIGGER activity_log_no_update")
    db.execute("UPDATE activity_log SET outcome='failed' WHERE seq=3")
    before = own.core.verify_history()
    assert not before.ok
    replace_code(own)
    after = own.core.verify_history()
    assert not after.ok and after.broken_at == before.broken_at


def test_a_key_change_does_not_make_a_forged_credential_genuine(own: Owned) -> None:
    own.env.store.connection.execute(
        "INSERT INTO auth_credentials SELECT 'X', kind, 'forged', public_key, created_at,"
        " revoked_at, zeroblob(32) FROM auth_credentials LIMIT 1"
    )
    replace_code(own)
    with own.env.store.transaction() as tx:
        macs = {c.id: mac for c, mac in tx.credentials()}
    assert macs["X"] == bytes(32)


# -- from E0 --------------------------------------------------------------------------------------


E0_SQL = Path(__file__).parents[1] / "fixtures" / "e0_folder.sql"


def e0_folder(root: Path) -> Path:
    """The synthetic folder that the released E0 made (see the head of the SQL file)."""
    sql = E0_SQL.read_text(encoding="utf-8")
    (root / "keys").mkdir(parents=True)
    key = next(line for line in sql.splitlines() if "test key" in line).rsplit(" ", 1)[1]
    (root / "keys" / "dek.v1.bin").write_bytes(bytes.fromhex(key))
    conn = sqlite3.connect(root / "eva.db")
    conn.executescript(sql)
    conn.close()
    return root


def test_an_e0_folder_moves_over_whole_and_closed(tmp_path: Path) -> None:
    from tests.owner import enrol

    root = e0_folder(tmp_path / "Eva")
    before = sqlite3.connect(root / "eva.db")
    approvals = before.execute("SELECT * FROM approvals ORDER BY request_id").fetchall()
    before.close()
    env, clock = make_env(root, demo=False), ManualClock(T0.replace(hour=T0.hour + 1))
    after = env.store.connection.execute("SELECT * FROM approvals ORDER BY request_id")
    assert after.fetchall() == approvals and len(approvals) == 3
    assert env.store.backup_count() == 1  # the copy from before the upgrade
    core = core_for(env, clock)
    report = core.startup()
    assert core.identity is IdentityState.NOT_SET_UP and not core.demo
    assert "Asha" not in str(report) and "stretch" not in str(report)
    with pytest.raises(PermissionError):
        core.reminders()
    for asked in ("show my reminders", "cancel my reminder", "what's my day"):
        said = core.submit_text(asked).reply_text
        assert "Stretch" not in said and "plants" not in said and "Windows Hello" in said
    enrol(core)
    assert "Stretch" in core.submit_text("show my reminders").reply_text
    assert sorted(r.title for r in core.reminders()) == ["Stretch", "Water the plants"]
    assert core.display_name() == "Asha" and core.settings.get("retention.activity") == 180
    assert core.verify_history().ok


def test_an_e0_request_that_was_waiting_cannot_be_approved_the_old_way(tmp_path: Path) -> None:
    env = make_env(e0_folder(tmp_path / "Eva"), demo=False)
    row = env.store.connection.execute(
        "SELECT id, content_digest FROM action_requests WHERE state='pending_approval'"
    ).fetchone()
    core = core_for(env, ManualClock(T0))
    assert not core.approve(row[0], row[1]).ok


def test_an_e0_approval_that_never_ran_does_not_run_after_the_upgrade(tmp_path: Path) -> None:
    env = make_env(e0_folder(tmp_path / "Eva"), demo=False)
    row = env.store.connection.execute(
        "SELECT id FROM action_requests WHERE state='completed' LIMIT 1"
    ).fetchone()
    with env.store.transaction() as tx:
        request, approval = tx.get_request(row[0]), tx.get_approval(row[0])
    assert request is not None and approval is not None
    assert not core_for(env, ManualClock(T0))._identity.authentic(approval, request)


def test_an_upgrade_that_fails_leaves_the_e0_database_as_it_was(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import eva.infra.storage.store as store_module

    root = e0_folder(tmp_path / "Eva")

    def broken(*_a: object) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(store_module, "seal_end", broken)
        ring = KeyRing.load_or_create(root / "keys", FakeProtector())
        with pytest.raises(OSError, match="disk full"):
            open_store(root / "eva.db", ring, backup_dir=root / "backups")
    conn = sqlite3.connect(root / "eva.db")
    versions = conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    conn.close()
    assert versions == (2,) and "auth_credentials" not in tables
    assert core_for(make_env(root, demo=False), ManualClock(T0)).identity


# -- found by the E1a review --------------------------------------------------------------------


def _cut(own: Owned, what: str) -> None:
    """Take entries off the end of the history the way someone with the file could."""
    db = own.env.store.connection
    if what == "end mark":
        db.execute("DELETE FROM settings WHERE key='activity.end'")
        return
    keep = "(SELECT MAX(seq) FROM activity_log) - 3" if what == "newest" else "0"
    db.execute("INSERT INTO audit_purge_guard (active) VALUES (1)")
    db.execute(f"DELETE FROM activity_log WHERE seq > {keep}")  # noqa: S608 - fixed text
    db.execute("DELETE FROM audit_purge_guard")


def _restart(own: Owned) -> EvaCore:
    """Close Eva, start it again and unlock it, as the owner would."""
    own.env = reopen(own.env)
    own.core = core_for(own.env, own.clock)
    own.core.startup()
    own.core.unlock(own.proof(own.core.unlock_action()))
    return own.core


@pytest.mark.parametrize("what", ["newest", "all", "end mark"])
def test_a_cut_made_while_eva_was_closed_is_still_noticed_after_unlocking(
    own: Owned, what: str
) -> None:
    for _ in range(3):
        own.core.lock()
        own.core.unlock(own.proof(own.core.unlock_action()))
    _cut(own, what)
    core = _restart(own)
    assert not core.verify_history().ok
    assert "The history before this point was changed outside Eva" in [
        e.summary for e in core.activity()
    ]
    # Later entries, another start, clean-up and a new data key don't make it look whole.
    assert not _restart(own).verify_history().ok
    own.clock.advance(100 * 86400)
    core = _restart(own)
    core.run_retention(confirm_clock=True, proof=own.proof(CONFIRM_CLOCK))
    assert not core.verify_history().ok
    replace_code(own)
    assert not core.verify_history().ok
    # Only the owner's own choice to delete the history starts a clean one.
    core.delete_history(own.proof(DELETE_HISTORY))
    assert core.verify_history().ok


def test_an_untouched_history_stays_whole_through_everything(own: Owned) -> None:
    core = _restart(own)
    own.clock.advance(100 * 86400)
    core = _restart(own)
    core.run_retention(confirm_clock=True, proof=own.proof(CONFIRM_CLOCK))
    assert core.verify_history().ok
    replace_code(own)
    core.delete_history(own.proof(DELETE_HISTORY))
    core.clear_personal_data(own.proof(CLEAR_PERSONAL))
    assert _restart(own).verify_history().ok


def test_the_first_code_needs_the_owner_too(tmp_path: Path) -> None:
    own = owned(tmp_path, code=False)
    code = own.core.new_recovery_code()
    with pytest.raises(NotVerifiedError):
        own.core.confirm_recovery_code(code)
    assert own.core.identity is IdentityState.UNFINISHED
    assert not own.core.use_recovery_code(code).ok
    own.core.confirm_recovery_code(code, own.proof(NEW_RECOVERY_CODE))
    assert own.core.identity is IdentityState.READY


def test_deleting_the_code_file_gives_nobody_a_new_code(own: Owned) -> None:
    (own.env.data_dir / "keys" / recovery.RECOVERY_FILE).unlink()
    core = _restart(own)
    assert core.identity is IdentityState.UNFINISHED
    with pytest.raises(NotVerifiedError):
        core.confirm_recovery_code(core.new_recovery_code())


@pytest.mark.parametrize("late", ["compact", "delete_backups"])
def test_trouble_after_the_change_does_not_hide_that_the_code_changed(
    own: Owned, monkeypatch: pytest.MonkeyPatch, late: str
) -> None:
    def trouble(*_a: object, **_k: object) -> None:
        raise sqlite3.OperationalError("disk I/O error")

    with monkeypatch.context() as patch:
        patch.setattr(type(own.env.store), late, trouble)
        code = replace_code(own)  # no error: the new code works, and that is what counts
    assert own.core.use_recovery_code(code).ok
    assert "Recovery code replaced" in [e.summary for e in own.core.activity()]


def test_a_code_changed_just_before_a_power_cut_is_told_at_the_next_start(
    own: Owned, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shots = dict(_snapshots(own, monkeypatch, tmp_path / "shots"))
    folder = shots["after the database"]
    settle_key_change(folder / "keys", stored_key_check(folder / "eva.db"), FakeProtector())
    env = make_env(folder, demo=False)
    copy = Owned(env, own.clock, core_for(env, own.clock), own.code)
    assert copy.core.code_change_untold
    copy.core.unlock(copy.proof(copy.core.unlock_action()))
    assert "Recovery code replaced" in [e.summary for e in copy.core.activity()]
    copy.core.code_change_told()
    assert not copy.core.code_change_untold
    before = shots["before the database"]
    settle_key_change(before / "keys", stored_key_check(before / "eva.db"), FakeProtector())
    assert not core_for(make_env(before, demo=False), own.clock).code_change_untold


def test_a_first_code_that_cannot_be_saved_is_not_recorded_as_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = owned(tmp_path, code=False)

    def full(_path: Path, _data: bytes) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr(recovery, "write_durably", full)
        with pytest.raises(OSError, match="disk full"):
            own.core.confirm_recovery_code(
                own.core.new_recovery_code(), own.proof(NEW_RECOVERY_CODE)
            )
    assert own.core.identity is IdentityState.UNFINISHED
    assert "Recovery code created" not in [e.summary for e in own.core.activity()]


def _gaps(own: Owned) -> int:
    with own.env.store.transaction() as tx:
        return sum(r.event.action_type == "history.gap" for r in tx.activity_rows())


@pytest.mark.parametrize("next_step", ["start-up", "entry", "clean-up"])
def test_each_step_that_touches_the_history_notices_a_cut(own: Owned, next_step: str) -> None:
    _cut(own, "newest")
    if next_step == "start-up":
        own.core._activity.check_end()
    elif next_step == "entry":
        own.core.lock()
    else:  # removes every entry that is left
        own.core._activity.apply_retention(own.clock.now() + timedelta(days=200))
    assert _gaps(own) == 1


@pytest.mark.parametrize("damage", ["changed", "cut in the middle", "cut at the front"])
def test_clean_up_does_not_make_a_changed_history_look_whole(own: Owned, damage: str) -> None:
    db = own.env.store.connection
    if damage == "changed":
        db.execute("DROP TRIGGER activity_log_no_update")
        db.execute("UPDATE activity_log SET outcome='failed' WHERE seq=3")
    else:
        db.execute("INSERT INTO audit_purge_guard (active) VALUES (1)")
        db.execute(f"DELETE FROM activity_log WHERE seq={3 if 'middle' in damage else 1}")  # noqa: S608
        db.execute("DELETE FROM audit_purge_guard")
    assert not own.core.verify_history().ok
    own.core._activity.apply_retention(own.clock.now() + timedelta(days=200))
    assert not own.core.verify_history().ok


def test_a_first_code_whose_entry_is_not_saved_can_be_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own = owned(tmp_path, code=False)
    code, proof = own.core.new_recovery_code(), own.proof(NEW_RECOVERY_CODE)

    class NoRoomError(_LateError):
        def execute(self, sql: str, *args: object) -> sqlite3.Cursor:
            if sql == "COMMIT" and self.armed:
                self.armed = False
                raise sqlite3.OperationalError("database or disk is full")
            return self._real.execute(sql, *args)

    store = own.env.store
    store.connection = NoRoomError(store.connection)  # type: ignore[assignment]
    with pytest.raises(sqlite3.OperationalError):
        own.core.confirm_recovery_code(code, proof)
    assert own.core.identity is IdentityState.UNFINISHED
    assert not own.core.use_recovery_code(code).ok
    second = own.core.new_recovery_code()
    own.core.confirm_recovery_code(second, own.proof(NEW_RECOVERY_CODE))
    assert own.core.use_recovery_code(second).ok


def test_old_copies_go_at_the_next_start_when_the_change_was_cut_short(
    own: Owned, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    backups = own.env.data_dir / "backups"
    backups.mkdir(exist_ok=True)
    (backups / "eva.db.bak-v2-20261221T060000").write_bytes(b"synthetic")
    folder = dict(_snapshots(own, monkeypatch, tmp_path / "shots"))["after the database"]
    settle_key_change(folder / "keys", stored_key_check(folder / "eva.db"), FakeProtector())
    core = core_for(make_env(folder, demo=False), own.clock)
    assert core.upgrade_copies() == 1
    core.startup()
    assert core.upgrade_copies() == 0
