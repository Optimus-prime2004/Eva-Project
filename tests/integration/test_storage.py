from __future__ import annotations

import sqlite3
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from eva.core.audit.events import GENESIS, ActivityEvent, chain
from eva.core.domain.models import (
    Approval,
    ApprovalMethod,
    Decision,
    Lateness,
    Occurrence,
    Reminder,
    ReminderState,
)
from eva.core.domain.states import RequestState
from eva.core.ids import new_id
from eva.infra.storage.migrator import MigrationError, migrate
from eva.infra.storage.store import open_database
from tests.helpers import MARKER, T0, ZONE, make_env, make_request, reopen

DEVICE = "D" * 26


def _seed_device(env) -> None:  # type: ignore[no-untyped-def]
    with env.store.transaction() as tx:
        if not tx.device_exists(DEVICE):
            tx.insert_device(DEVICE, "desktop", "This PC", T0)


def test_fresh_database_is_migrated_once(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env = reopen(env)
    rows = env.store.connection.execute("SELECT version FROM schema_migrations").fetchall()
    assert rows == [(1,), (2,), (3,)]  # E0, private settings (E0.1), identity (E1a)


def test_modified_migration_checksum_refuses_startup(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.store.connection.execute("UPDATE schema_migrations SET checksum='tampered'")
    env.store.close()
    with pytest.raises(MigrationError):
        make_env(tmp_path)


def test_newer_schema_refused(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.store.connection.execute(
        "INSERT INTO schema_migrations VALUES (99, 'x', '2027-01-01T00:00:00.000000Z')"
    )
    env.store.close()
    with pytest.raises(MigrationError):
        make_env(tmp_path)


def test_upgrade_takes_backup_first(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    env.store.close()
    conn = open_database(tmp_path / "eva.db")
    extra = [(4, "CREATE TABLE extra_test (id INTEGER PRIMARY KEY) STRICT;")]
    try:
        migrate(conn, tmp_path / "backups", extra_migrations=extra, clock_now=T0)
    finally:
        conn.close()
    assert list((tmp_path / "backups").glob("eva.db.bak-v3*"))


def test_request_round_trip_with_tamil(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE, text="அம்மாவை அழை")
    with env.store.transaction() as tx:
        tx.insert_request(req)
    with env.store.transaction() as tx:
        loaded = tx.get_request(req.id)
    assert loaded == req


def test_update_request_is_compare_and_set(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE)
    with env.store.transaction() as tx:
        tx.insert_request(req)
        assert tx.update_request(req.id, 0, RequestState.DENIED, closed_at=T0)
        assert not tx.update_request(req.id, 0, RequestState.AUTHORIZED)
        loaded = tx.get_request(req.id)
    assert loaded is not None
    assert loaded.state is RequestState.DENIED and loaded.state_version == 1


def test_one_approval_per_request_and_single_consume(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE)
    appr = Approval(
        req.id, Decision.APPROVE, ApprovalMethod.LOCAL_DEMO, DEVICE, req.content_digest, T0
    )
    with env.store.transaction() as tx:
        tx.insert_request(req)
        assert tx.insert_approval(appr)
        assert not tx.insert_approval(replace(appr, decision=Decision.DENY))
        assert tx.consume_approval(req.id, T0)
        assert not tx.consume_approval(req.id, T0)
        got = tx.get_approval(req.id)
    assert got is not None and got.consumed_at == T0 and got.decision is Decision.APPROVE


def test_transaction_rolls_back_on_error(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE)
    with pytest.raises(RuntimeError), env.store.transaction() as tx:
        tx.insert_request(req)
        raise RuntimeError("boom")
    with env.store.transaction() as tx:
        assert tx.get_request(req.id) is None


def _reminder(req_id: str, title: str = "Call the bank") -> Reminder:
    return Reminder(
        new_id(), req_id, title, T0 + timedelta(hours=5), ZONE, ReminderState.SCHEDULED, T0
    )


def test_tamil_reminder_round_trip(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE)
    rem = _reminder(req.id, "காலை 6 மணிக்கு மருந்து")
    with env.store.transaction() as tx:
        tx.insert_request(req)
        tx.insert_reminder(rem)
    env = reopen(env)
    with env.store.transaction() as tx:
        assert tx.get_reminder(rem.id) == rem
        assert tx.reminder_for_request(req.id) == rem


def test_reminder_effect_is_unique_per_request(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE)
    with pytest.raises(sqlite3.IntegrityError), env.store.transaction() as tx:
        tx.insert_request(req)
        tx.insert_reminder(_reminder(req.id))
        tx.insert_reminder(_reminder(req.id))


def test_occurrence_unique_and_dismiss(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE)
    rem = _reminder(req.id)
    occ = Occurrence(new_id(), rem.id, rem.due_at_utc, rem.due_at_utc, Lateness.ON_TIME)
    with env.store.transaction() as tx:
        tx.insert_request(req)
        tx.insert_reminder(rem)
        assert tx.insert_occurrence(occ)
        assert not tx.insert_occurrence(replace(occ, id=new_id()))
        assert [o.id for o, _ in tx.undismissed_occurrences()] == [occ.id]
        assert tx.dismiss_occurrence(occ.id, T0)
        assert tx.undismissed_occurrences() == []


def test_due_reminders_and_state_cas(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE)
    rem = _reminder(req.id)
    with env.store.transaction() as tx:
        tx.insert_request(req)
        tx.insert_reminder(rem)
        assert tx.due_reminders(T0) == []
        assert [r.id for r in tx.due_reminders(rem.due_at_utc)] == [rem.id]
        assert tx.set_reminder_state(rem.id, ReminderState.SCHEDULED, ReminderState.DELIVERED, T0)
        assert not tx.set_reminder_state(
            rem.id, ReminderState.SCHEDULED, ReminderState.CANCELED, T0
        )


def test_activity_append_only(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    event = ActivityEvent(T0, DEVICE, "system", "app.start")
    with env.store.transaction() as tx:
        tx.append_activity(chain(event, GENESIS, env.keyring.audit_mac))
    conn = env.store.connection
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("UPDATE activity_log SET category='security'")
    with pytest.raises(sqlite3.DatabaseError):
        conn.execute("DELETE FROM activity_log")
    with env.store.transaction() as tx:
        rows = tx.activity_rows()
        assert len(rows) == 1 and rows[0].event == event
        assert tx.last_activity_mac() == rows[0].row_mac
        assert tx.purge_activity_through(rows[0].seq or 0) == 1
        assert tx.activity_rows() == []


def test_settings_round_trip(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    with env.store.transaction() as tx:
        assert tx.get_setting("paused") is None
        tx.set_setting("paused", True)
        tx.set_setting("retention_days", 90)
    with env.store.transaction() as tx:
        assert tx.get_setting("paused") is True
        assert tx.get_setting("retention_days") == 90


def test_raw_db_contains_no_plaintext_marker(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    _seed_device(env)
    req = make_request(DEVICE, text=f"Pay {MARKER} invoice")
    with env.store.transaction() as tx:
        tx.insert_request(req)
        tx.insert_reminder(_reminder(req.id, f"Pay {MARKER} invoice"))
    blobs = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert MARKER.encode() not in blobs
    assert MARKER.encode("utf-16-le") not in blobs
