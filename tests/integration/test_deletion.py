"""Clear personal data and factory reset (E0.2): the database part in one transaction, retried
steps, a read-back check and a report that names what failed. Temporary folders only."""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from eva.core.application import EvaCore, LockedError
from eva.core.clock import ManualClock
from eva.infra.paths import ensure_layout
from eva.infra.security.keyring import KeyRing
from eva.infra.storage.reset import factory_reset
from eva.infra.storage.store import SqliteStore, open_store
from tests.helpers import T0, ZONE, Env, FakeProtector, make_env

DAY = timedelta(days=1).total_seconds()


class FlakyStore:
    """The real store, with chosen operations failing a set number of times."""

    def __init__(self, store: SqliteStore, *, fail: str = "", times: int = 0) -> None:
        self._store = store
        self.fail, self.times = fail, times

    def take_failure(self, name: str) -> bool:
        if self.fail == name and self.times > 0:
            self.times -= 1
            return True
        return False

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        with self._store.transaction() as tx:
            yield _FlakyTx(tx, self)

    def delete_backups(self, older_than: datetime | None = None) -> int:
        if self.take_failure("delete_backups"):
            return 0  # as if Windows kept the file locked
        return self._store.delete_backups(older_than)

    def backup_count(self) -> int:
        return self._store.backup_count()

    def compact(self) -> bool:
        return self._store.compact()


class _FlakyTx:
    def __init__(self, tx: Any, owner: FlakyStore) -> None:
        self._tx, self._owner = tx, owner

    def __getattr__(self, name: str) -> Any:
        real = getattr(self._tx, name)
        if not callable(real):
            return real

        def call(*args: Any, **kwargs: Any) -> Any:
            if self._owner.take_failure(name):
                raise OSError("disk I/O error")
            return real(*args, **kwargs)

        return call


def core_on(store: Any, env: Env, clock: ManualClock) -> EvaCore:
    core = EvaCore.create(store, clock, env.keyring.audit_mac, ZONE, "Test PC")
    core.startup()
    return core


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return make_env(tmp_path)


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(T0)


def fill(core: EvaCore, clock: ManualClock) -> None:
    """Synthetic personal data of every kind."""
    for text in ("remind me to stretch in 10 minutes", "remind me to call the bank in 2 hours"):
        turn = core.submit_text(text)
        assert turn.request is not None
        view = core.request_view(turn.request.id)
        assert view is not None and core.approve(view.id, view.digest).ok
    clock.advance(600)
    for card in core.tick().delivered:
        core.dismiss(card.occurrence_id)
    assert core.submit_text("remind me to water the plants at 6 pm").request is not None
    core.set_display_name("Kavi")


def backup(env: Env) -> Path:
    folder = env.data_dir / "backups"
    folder.mkdir(exist_ok=True)
    path = folder / f"eva.db.bak-v1-{T0.strftime('%Y%m%dT%H%M%S')}"
    path.write_bytes(b"an older copy of the database")
    return path


# -- clear personal data ------------------------------------------------------------------------


def test_clear_personal_data_removes_everything_personal(env: Env, clock: ManualClock) -> None:
    core = core_on(env.store, env, clock)
    fill(core, clock)
    core.settings.set("ui.theme", "light")
    core.settings.set("ui.onboarded", True)
    copy = backup(env)
    device = core.device_id
    report = core.clear_personal_data()
    assert report.complete and report.failed == ()
    assert core.reminders() == [] and core.pending() == []
    assert core.display_name() is None
    assert [e.summary for e in core.activity()] == ["Personal data cleared"]
    assert core.verify_history().ok
    assert not copy.exists()
    # Kept: Eva's own setup.
    assert core.settings.get("ui.theme") == "light" and core.settings.get("ui.onboarded") is True
    assert core.device_id == device


def test_clear_personal_data_reports_a_backup_it_could_not_remove(
    env: Env, clock: ManualClock
) -> None:
    store = FlakyStore(env.store, fail="delete_backups", times=99)
    core = core_on(store, env, clock)
    fill(core, clock)
    copy = backup(env)
    report = core.clear_personal_data()
    assert not report.complete
    assert report.failed == ("backups", "verify")
    assert copy.exists()
    assert core.reminders() == []  # the rest went


def test_clear_personal_data_is_all_or_nothing_in_the_database(
    env: Env, clock: ManualClock
) -> None:
    store = FlakyStore(env.store, fail="purge_activity_through", times=99)
    core = core_on(store, env, clock)
    fill(core, clock)
    report = core.clear_personal_data()
    assert "records" in report.failed and "verify" in report.failed
    # The failure came after the reminders were deleted in the same transaction: rolled back.
    assert len(core.reminders()) == 2
    assert core.display_name() == "Kavi"
    assert len(core.activity()) > 1


def test_clear_personal_data_retries_a_step_that_fails_once(env: Env, clock: ManualClock) -> None:
    store = FlakyStore(env.store, fail="delete_personal_records", times=1)
    core = core_on(store, env, clock)
    fill(core, clock)
    assert core.clear_personal_data().complete


def test_running_clear_personal_data_again_finishes_the_job(env: Env, clock: ManualClock) -> None:
    store = FlakyStore(env.store, fail="delete_personal_records", times=3)
    core = core_on(store, env, clock)
    fill(core, clock)
    first = core.clear_personal_data()
    assert not first.complete and "records" in first.failed
    second = core.clear_personal_data()
    assert second.complete
    assert core.reminders() == []


def test_clear_personal_data_empties_the_write_ahead_log(env: Env, clock: ManualClock) -> None:
    # Old page images stay in eva.db-wal until a checkpoint.
    core = core_on(env.store, env, clock)
    fill(core, clock)
    assert core.clear_personal_data().complete
    assert (env.data_dir / "eva.db-wal").stat().st_size == 0


def test_clear_personal_data_is_refused_while_locked(env: Env, clock: ManualClock) -> None:
    core = core_on(env.store, env, clock)
    fill(core, clock)
    core.lock()
    with pytest.raises(LockedError):
        core.clear_personal_data()
    with pytest.raises(LockedError):
        core.begin_factory_reset()


def test_clear_personal_data_forgets_an_unanswered_question(env: Env, clock: ManualClock) -> None:
    core = core_on(env.store, env, clock)
    core.submit_text("remind me to call the bank at 5")
    assert core.awaiting_answer
    core.clear_personal_data()
    assert not core.awaiting_answer


# -- factory reset --------------------------------------------------------------------------------


def eva_folder(tmp_path: Path) -> tuple[Path, list[Path]]:
    """A demo data folder with synthetic data, plus files that are not Eva's."""
    layout = ensure_layout(tmp_path / "Eva")
    keyring = KeyRing.load_or_create(layout.keys, FakeProtector())
    store = open_store(layout.database, keyring, backup_dir=layout.backups, demo=True)
    core = EvaCore.create(store, ManualClock(T0), keyring.audit_mac, ZONE)
    core.startup()
    assert core.submit_text("remind me to stretch in 10 minutes").request is not None
    store.close()
    (layout.logs / "eva.log").write_text("{}\n")
    (layout.logs / "eva.log.1").write_text("{}\n")
    (layout.backups / "eva.db.bak-v1-20261201T000000").write_bytes(b"copy")
    layout.instance_lock.write_text("1")
    others = [
        layout.root / "notes.txt",
        layout.root / "photos" / "a.jpg",
        layout.backups / "mine.txt",
    ]
    for path in others:
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(b"not Eva's")
    return layout.root, others


def test_factory_reset_removes_only_evas_files(tmp_path: Path) -> None:
    root, others = eva_folder(tmp_path)
    layout = ensure_layout(root)
    report = factory_reset(layout, wait=0)
    assert report.complete and report.failed == () and report.kept == ()
    for name in ("eva.db", "eva.db-wal", "eva.db-shm"):
        assert not (root / name).exists(), name
    assert (root / "eva.lock").exists()  # belongs to whoever holds it, never deleted here
    assert not any(layout.keys.glob("*"))
    assert not any(layout.logs.glob("eva.log*"))
    assert not any(layout.backups.glob("eva.db.bak-*"))
    assert all(path.exists() for path in others)


def test_after_a_factory_reset_eva_starts_like_a_new_install(tmp_path: Path) -> None:
    root, _ = eva_folder(tmp_path)
    assert factory_reset(ensure_layout(root), wait=0).complete
    layout = ensure_layout(root)
    keyring = KeyRing.load_or_create(
        layout.keys, FakeProtector(), require_existing=layout.database.exists()
    )
    store = open_store(layout.database, keyring, backup_dir=layout.backups, demo=True)
    try:
        core = EvaCore.create(store, ManualClock(T0), keyring.audit_mac, ZONE)
        assert core.reminders() == [] and core.settings.get("ui.onboarded") is not True
    finally:
        store.close()


def _unlink_failing(monkeypatch: pytest.MonkeyPatch, name: str, times: int) -> list[int]:
    real = Path.unlink
    calls = [0]

    def unlink(self: Path, missing_ok: bool = False) -> None:
        if self.name == name and calls[0] < times:
            calls[0] += 1
            raise PermissionError("in use")
        real(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", unlink)
    return calls


def test_factory_reset_keeps_the_key_while_the_database_remains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Removing the key but not the database would leave data Eva can never open again.
    root, _ = eva_folder(tmp_path)
    layout = ensure_layout(root)
    _unlink_failing(monkeypatch, "eva.db", times=999)
    report = factory_reset(layout, wait=0)
    assert not report.complete
    assert "eva.db" in report.failed
    assert report.kept == ("keys",)
    assert (layout.keys / "dek.v1.bin").exists()
    assert (root / "eva.db").exists()


def test_factory_reset_retries_a_file_windows_holds_briefly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, _ = eva_folder(tmp_path)
    calls = _unlink_failing(monkeypatch, "eva.db", times=2)
    report = factory_reset(ensure_layout(root), wait=0)
    assert report.complete
    assert calls[0] == 2


def _link(link: Path, target: Path) -> None:
    link.rmdir()
    result = subprocess.run(
        [os.environ["COMSPEC"], "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(sys.platform != "win32", reason="junctions are a Windows feature")
def test_factory_reset_never_follows_a_linked_folder(tmp_path: Path) -> None:
    layout, elsewhere = ensure_layout(tmp_path / "Eva"), tmp_path / "elsewhere"
    elsewhere.mkdir()
    for name in ("dek.v1.bin", "photo.jpg", "eva.log", "eva.db.bak-v1-20261201T000000"):
        (elsewhere / name).write_bytes(b"mine")
    for folder in (layout.keys, layout.logs, layout.backups):
        _link(folder, elsewhere)
    report = factory_reset(layout, wait=0)
    assert len(list(elsewhere.iterdir())) == 4
    assert not report.complete
    assert {name.split(" ")[0] for name in report.failed} == {"keys", "logs", "backups"}


def test_factory_reset_leaves_other_files_in_the_keys_folder(tmp_path: Path) -> None:
    layout = ensure_layout(tmp_path / "Eva")
    (layout.keys / "dek.v1.bin").write_bytes(b"key")
    (layout.keys / "mine.txt").write_bytes(b"mine")
    assert factory_reset(layout, wait=0).complete
    assert [p.name for p in layout.keys.iterdir()] == ["mine.txt"]


def test_factory_reset_reports_even_when_an_empty_folder_is_in_use(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = ensure_layout(tmp_path / "Eva")
    (layout.logs / "eva.log").write_bytes(b"{}")

    def in_use(_self: Path) -> None:
        raise PermissionError("in use")

    monkeypatch.setattr(Path, "rmdir", in_use)
    report = factory_reset(layout, wait=0)
    assert report.complete and "logs/eva.log" in report.removed


def test_factory_reset_removes_old_copies_before_the_database(tmp_path: Path) -> None:
    # Killed part-way, a reset must not leave a copy behind an Eva that looks new.
    layout = ensure_layout(tmp_path / "Eva")
    layout.database.write_bytes(b"db")
    (layout.backups / "eva.db.bak-v1-20261201T000000").write_bytes(b"copy")
    removed = factory_reset(layout, wait=0).removed
    assert removed.index("backups/eva.db.bak-v1-20261201T000000") < removed.index("eva.db")


# -- what the report says -------------------------------------------------------------------------


class _NoCancel(FlakyStore):
    """Canceling the waiting requests fails; deleting every record still works."""

    def fail_cancel(self, core: EvaCore, monkeypatch: pytest.MonkeyPatch) -> None:
        def fail(_code: str) -> int:
            raise OSError("disk I/O error")

        monkeypatch.setattr(core._approvals, "cancel_all_pending", fail)


def test_requests_the_next_step_removed_are_not_reported_as_left(
    env: Env, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _NoCancel(env.store)
    core = core_on(store, env, clock)
    fill(core, clock)
    store.fail_cancel(core, monkeypatch)
    report = core.clear_personal_data()
    assert report.failed == () and report.complete
    assert core.pending() == []


def test_requests_are_reported_when_nothing_removed_them(
    env: Env, clock: ManualClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = _NoCancel(env.store, fail="delete_personal_records", times=99)
    core = core_on(store, env, clock)
    fill(core, clock)
    store.fail_cancel(core, monkeypatch)
    assert core.clear_personal_data().failed == ("requests", "records", "verify")
