"""SQLite implementation of the core Store/Tx ports. Encrypts personal text per field."""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from eva.core.audit.events import (
    GENESIS,
    UNREADABLE_EVENT,
    ActivityEvent,
    ChainedEvent,
    MacFn,
)
from eva.core.canonical import canonical_json
from eva.core.domain.models import (
    UNREADABLE_TITLE,
    ActionRequest,
    Approval,
    ApprovalMethod,
    Cost,
    Credential,
    Decision,
    JsonValue,
    Lateness,
    Occurrence,
    Origin,
    Preview,
    Reminder,
    ReminderLifecycle,
    ReminderState,
    RequestLifecycle,
)
from eva.core.domain.states import RequestState
from eva.core.ports import Tx
from eva.core.services.activity import seal_end
from eva.core.services.identity import KIND_KEY, demo_mark, is_demo_mark
from eva.core.timeutil import parse_utc_iso, utc_iso
from eva.infra.files import remove_file
from eva.infra.security.cipher import DecryptionError, FieldCipher
from eva.infra.security.keyring import KeyMismatchError, KeyRing
from eva.infra.storage.migrator import migrate

PRAGMAS = (
    "PRAGMA journal_mode=WAL",
    "PRAGMA foreign_keys=ON",
    "PRAGMA synchronous=FULL",
    "PRAGMA busy_timeout=5000",
    "PRAGMA secure_delete=ON",
    "PRAGMA trusted_schema=OFF",
)


def open_database(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, isolation_level=None, check_same_thread=True)
    for pragma in PRAGMAS:
        conn.execute(pragma)
    return conn


def open_store(
    path: Path,
    keyring: KeyRing,
    *,
    backup_dir: Path,
    now: datetime | None = None,
    demo: bool = False,
) -> SqliteStore:
    """Open the database, or create it. ``demo`` must match what the folder is: a new database
    becomes one or the other here, for good."""
    conn = open_database(path)
    store = SqliteStore(conn, FieldCipher(keyring.field_key), backup_dir)
    try:
        _check_key(conn, keyring)
        fresh = _check_kind(conn, keyring, demo)
        tx = SqliteTx(conn, FieldCipher(keyring.field_key))
        migrate(
            conn,
            backup_dir,
            clock_now=now or datetime.now(UTC),
            after={
                1: lambda: (
                    tx.set_setting(KIND_KEY, demo_mark(keyring.audit_mac))
                    if demo and fresh
                    else None
                ),
                3: lambda: seal_end(tx, keyring.audit_mac),
            },
        )
        _record_key(conn, keyring)
    except BaseException:
        conn.close()
        raise
    return store


class FolderKindError(Exception):
    """A demo start on a normal folder, or the reverse. Nothing in the folder was changed."""


def _check_kind(conn: sqlite3.Connection, keyring: KeyRing, demo: bool) -> bool:
    """Before anything is written: is this folder of the kind Eva was started for? Every folder
    without a genuine demo mark is normal. True for a database that is still new."""
    if not _has_settings(conn):
        return True
    row = conn.execute("SELECT value_json FROM settings WHERE key=?", (KIND_KEY,)).fetchone()
    if is_demo_mark(None if row is None else json.loads(row[0]), keyring.audit_mac) != demo:
        raise FolderKindError("demo" if not demo else "normal")
    return False


def _has_settings(conn: sqlite3.Connection) -> bool:
    found = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='settings'")
    return found.fetchone() is not None


KEY_CHECK = "crypto.key_check"
# Every encrypted column: table, key column, encrypted column.
ENCRYPTED = (
    ("devices", "id", "name_enc"),
    ("action_requests", "id", "params_enc"),
    ("action_requests", "id", "preview_enc"),
    ("reminders", "id", "title_enc"),
    ("private_settings", "key", "value_enc"),
)


def stored_key_check(path: Path) -> str | None:
    """Which data key the database at ``path`` needs, without opening it for Eva."""
    if not path.exists():
        return None
    conn = open_database(path)
    try:
        if not _has_settings(conn):
            return None
        row = conn.execute("SELECT value_json FROM settings WHERE key=?", (KEY_CHECK,)).fetchone()
        return None if row is None else str(json.loads(row[0]))
    finally:
        conn.close()


def _check_key(conn: sqlite3.Connection, keyring: KeyRing) -> None:
    """Refuse a key that belongs to another database, before anything is written."""
    if not _has_settings(conn):
        return  # a new database
    row = conn.execute("SELECT value_json FROM settings WHERE key=?", (KEY_CHECK,)).fetchone()
    if row is not None and json.loads(row[0]) != keyring.key_check():
        raise KeyMismatchError("the key does not belong to this database")
    if row is None and not _key_opens_old_rows(conn, keyring):
        # A database from before E0.1: prove the key on a row it already holds before
        # _record_key trusts it, or a wrong key would be recorded and the right one refused.
        raise KeyMismatchError("the key does not open this database's rows")


# One encrypted column per table that every older database may hold, tried in order.
_KEY_PROBES = (
    ("SELECT id, name_enc FROM devices LIMIT 1", "devices", "name_enc"),
    ("SELECT id, title_enc FROM reminders LIMIT 1", "reminders", "title_enc"),
    ("SELECT id, params_enc FROM action_requests LIMIT 1", "action_requests", "params_enc"),
)


def _key_opens_old_rows(conn: sqlite3.Connection, keyring: KeyRing) -> bool:
    cipher = FieldCipher(keyring.field_key)
    for query, table, column in _KEY_PROBES:
        try:
            found = conn.execute(query).fetchone()
        except sqlite3.OperationalError:  # the table does not exist yet
            continue
        if found is None:
            continue
        try:
            cipher.decrypt(found[1], f"eva:v1:{table}:{column}:{found[0]}")
        except DecryptionError:
            return False
        return True
    return True  # nothing encrypted yet: any key is right


def _record_key(conn: sqlite3.Connection, keyring: KeyRing) -> None:
    """Remember which key this database uses (databases from before E0.1 learn it now)."""
    conn.execute(
        "INSERT INTO settings (key, value_json, updated_at) VALUES (?,?,?)"
        " ON CONFLICT(key) DO NOTHING",
        (KEY_CHECK, json.dumps(keyring.key_check()), utc_iso(datetime.now(UTC))),
    )


def _ts(dt: datetime | None) -> str | None:
    return None if dt is None else utc_iso(dt)


def _dt(text: str | None) -> datetime | None:
    return None if text is None else parse_utc_iso(text)


def _req_dt(text: str) -> datetime:
    return parse_utc_iso(text)


def _mac_bytes(value: object) -> bytes:
    return value if isinstance(value, bytes) else GENESIS  # not a MAC: changed outside Eva


# The migrator names each backup eva.db.bak-v<old version>-<UTC time>.
_BACKUP_NAME = re.compile(r"eva\.db\.bak-v\d+-(\d{8}T\d{6})")


class SqliteStore:
    def __init__(
        self, conn: sqlite3.Connection, cipher: FieldCipher, backup_dir: Path | None = None
    ) -> None:
        self.connection = conn
        self._cipher = cipher
        self._backup_dir = backup_dir

    def _backups(self) -> list[Path]:
        if self._backup_dir is None or not self._backup_dir.is_dir():
            return []
        # Only Eva's own copies; anything else in the folder is left alone.
        return [
            path
            for path in self._backup_dir.iterdir()
            if path.name.startswith("eva.db.bak-") and path.is_file()
        ]

    def backup_count(self) -> int:
        return len(self._backups())

    def compact(self) -> bool:
        busy, _log, _done = self.connection.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()
        return int(busy) == 0

    def delete_backups(self, older_than: datetime | None = None) -> int:
        removed = 0
        for path in self._backups():
            if older_than is not None:
                found = _BACKUP_NAME.fullmatch(path.name)
                if found is None:
                    continue  # a leftover journal or a renamed copy: only delete-all takes it
                taken = datetime.strptime(found.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
                if taken >= older_than:
                    continue
            if remove_file(path):
                removed += 1
        return removed

    @contextmanager
    def transaction(self) -> Iterator[SqliteTx]:
        conn = self.connection
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield SqliteTx(conn, self._cipher)
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        else:
            try:
                conn.execute("COMMIT")
            except sqlite3.Error:
                if conn.in_transaction:  # left open, it would block every later change
                    conn.execute("ROLLBACK")
                raise

    def rekey(self, old: KeyRing, new: KeyRing, reseal: Callable[[Tx, MacFn, MacFn], None]) -> None:
        """Move every encrypted field and every seal to another data key, in one transaction.
        The stored key check changes with it, so the database itself says which key it needs.
        Once it does, call use_key."""
        cipher = FieldCipher(new.field_key)
        with self.transaction() as tx:
            tx.reencrypt(cipher)
            reseal(tx, old.audit_mac, new.audit_mac)
            tx.set_setting(KEY_CHECK, new.key_check())

    def use_key(self, keyring: KeyRing) -> None:
        self._cipher = FieldCipher(keyring.field_key)

    def key_check(self) -> str | None:
        with self.transaction() as tx:
            value = tx.get_setting(KEY_CHECK)
        return value if isinstance(value, str) else None

    def close(self) -> None:
        self.connection.close()


class SqliteTx:
    def __init__(self, conn: sqlite3.Connection, cipher: FieldCipher) -> None:
        self._c = conn
        self._cipher = cipher

    # -- encryption helpers -------------------------------------------------------------
    def _enc(self, table: str, column: str, row_id: str, value: JsonValue) -> bytes:
        return self._cipher.encrypt(canonical_json(value), f"eva:v1:{table}:{column}:{row_id}")

    def _dec(self, table: str, column: str, row_id: str, blob: bytes) -> Any:
        raw = self._cipher.decrypt(blob, f"eva:v1:{table}:{column}:{row_id}")
        return json.loads(raw.decode("utf-8"))

    def reencrypt(self, cipher: FieldCipher) -> None:
        """Every encrypted field under another key. One that can't be read stays as it is."""
        for table, key, column in ENCRYPTED:
            rows = self._c.execute(f"SELECT {key}, {column} FROM {table}").fetchall()  # noqa: S608
            for row_id, blob in rows:
                aad = f"eva:v1:{table}:{column}:{row_id}"
                try:
                    plain = self._cipher.decrypt(blob, aad)
                except DecryptionError:
                    continue
                self._c.execute(
                    f"UPDATE {table} SET {column}=? WHERE {key}=?",  # noqa: S608 - fixed names
                    (cipher.encrypt(plain, aad), row_id),
                )

    # -- action requests ------------------------------------------------------------------
    def insert_request(self, request: ActionRequest) -> None:
        r = request
        self._c.execute(
            "INSERT INTO action_requests (id, session_id, origin, device_id, action_type,"
            " action_version, params_enc, preview_enc, resource_version, destination,"
            " disclosure_json, cost_minor, cost_currency, content_digest, state, state_version,"
            " created_at, expires_at, closed_at, outcome_code, error_code, receipt_id)"
            " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                r.id, r.session_id, r.origin.value, r.device_id, r.action_type, r.action_version,
                self._enc("action_requests", "params_enc", r.id, dict(r.params)),
                self._enc("action_requests", "preview_enc", r.id, r.preview.to_dict()),
                r.resource_version, r.destination, json.dumps(list(r.disclosure)),
                None if r.cost is None else r.cost.minor_units,
                None if r.cost is None else r.cost.currency,
                r.content_digest, r.state.value, r.state_version, _ts(r.created_at),
                _ts(r.expires_at), _ts(r.closed_at), r.outcome_code, r.error_code, r.receipt_id,
            ),
        )  # fmt: skip

    def _row_to_request(self, row: sqlite3.Row | tuple[Any, ...]) -> ActionRequest:
        (rid, session_id, origin, device_id, action_type, action_version, params_enc,
         preview_enc, resource_version, destination, disclosure_json, cost_minor, cost_currency,
         digest, state, state_version, created_at, expires_at, closed_at, outcome_code,
         error_code, receipt_id) = row  # fmt: skip
        return ActionRequest(
            id=rid,
            session_id=session_id,
            origin=Origin(origin),
            device_id=device_id,
            action_type=action_type,
            action_version=action_version,
            params=self._dec("action_requests", "params_enc", rid, params_enc),
            resource_version=resource_version,
            destination=destination,
            disclosure=tuple(json.loads(disclosure_json)),
            cost=None if cost_minor is None else Cost(cost_minor, cost_currency),
            content_digest=digest,
            preview=Preview.from_dict(
                self._dec("action_requests", "preview_enc", rid, preview_enc)
            ),
            state=RequestState(state),
            state_version=state_version,
            created_at=_req_dt(created_at),
            expires_at=_req_dt(expires_at),
            closed_at=_dt(closed_at),
            outcome_code=outcome_code,
            error_code=error_code,
            receipt_id=receipt_id,
        )

    _REQ_COLS = (
        "id, session_id, origin, device_id, action_type, action_version, params_enc, preview_enc,"
        " resource_version, destination, disclosure_json, cost_minor, cost_currency,"
        " content_digest, state, state_version, created_at, expires_at, closed_at, outcome_code,"
        " error_code, receipt_id"
    )

    def get_request(self, request_id: str) -> ActionRequest | None:
        row = self._c.execute(
            f"SELECT {self._REQ_COLS} FROM action_requests WHERE id=?",  # noqa: S608 - constant
            (request_id,),
        ).fetchone()
        return None if row is None else self._row_to_request(row)

    def requests_in_states(self, states: Iterable[RequestState]) -> list[ActionRequest]:
        values = [s.value for s in states]
        if not values:
            return []
        marks = ",".join("?" * len(values))
        rows = self._c.execute(
            f"SELECT {self._REQ_COLS} FROM action_requests WHERE state IN ({marks})"  # noqa: S608
            " ORDER BY created_at",
            values,
        ).fetchall()
        return [self._row_to_request(r) for r in rows]

    def update_request(
        self,
        request_id: str,
        expected_version: int,
        state: RequestState,
        *,
        closed_at: datetime | None = None,
        outcome_code: str | None = None,
        error_code: str | None = None,
        receipt_id: str | None = None,
    ) -> bool:
        cur = self._c.execute(
            "UPDATE action_requests SET state=?, state_version=state_version+1,"
            " closed_at=COALESCE(?, closed_at), outcome_code=COALESCE(?, outcome_code),"
            " error_code=COALESCE(?, error_code), receipt_id=COALESCE(?, receipt_id)"
            " WHERE id=? AND state_version=?",
            (state.value, _ts(closed_at), outcome_code, error_code, receipt_id, request_id,
             expected_version),
        )  # fmt: skip
        return cur.rowcount == 1

    # -- approvals ------------------------------------------------------------------------
    def insert_approval(self, approval: Approval) -> bool:
        a = approval
        cur = self._c.execute(
            "INSERT OR IGNORE INTO approvals (request_id, decision, method, device_id, evidence,"
            " digest_seen, decided_at, consumed_at) VALUES (?,?,?,?,?,?,?,?)",
            (a.request_id, a.decision.value, a.method.value, a.device_id, a.evidence,
             a.digest_seen, _ts(a.decided_at), _ts(a.consumed_at)),
        )  # fmt: skip
        return cur.rowcount == 1

    def get_approval(self, request_id: str) -> Approval | None:
        row = self._c.execute(
            "SELECT request_id, decision, method, device_id, evidence, digest_seen, decided_at,"
            " consumed_at FROM approvals WHERE request_id=?",
            (request_id,),
        ).fetchone()
        if row is None:
            return None
        rid, decision, method, device_id, evidence, digest_seen, decided_at, consumed_at = row
        return Approval(rid, Decision(decision), ApprovalMethod(method), device_id, digest_seen,
                        _req_dt(decided_at), evidence, _dt(consumed_at))  # fmt: skip

    def consume_approval(self, request_id: str, at: datetime) -> bool:
        cur = self._c.execute(
            "UPDATE approvals SET consumed_at=? WHERE request_id=? AND decision='approve'"
            " AND consumed_at IS NULL",
            (_ts(at), request_id),
        )
        return cur.rowcount == 1

    # -- reminders ------------------------------------------------------------------------
    def insert_reminder(self, reminder: Reminder) -> None:
        r = reminder
        self._c.execute(
            "INSERT INTO reminders (id, source_request_id, title_enc, due_at_utc, zone, state,"
            " created_at, canceled_at) VALUES (?,?,?,?,?,?,?,?)",
            (r.id, r.source_request_id, self._enc("reminders", "title_enc", r.id, r.title),
             _ts(r.due_at_utc), r.zone, r.state.value, _ts(r.created_at), _ts(r.canceled_at)),
        )  # fmt: skip

    _REM_COLS = "id, source_request_id, title_enc, due_at_utc, zone, state, created_at, canceled_at"

    def _row_to_reminder(self, row: tuple[Any, ...]) -> Reminder:
        rid, source, title_enc, due, zone, state, created, canceled = row
        try:
            title = self._dec("reminders", "title_enc", rid, title_enc)
        except DecryptionError, ValueError:
            title = UNREADABLE_TITLE
        return Reminder(rid, source, title,
                        _req_dt(due), zone, ReminderState(state), _req_dt(created),
                        _dt(canceled))  # fmt: skip

    def _reminders(self, where: str, args: tuple[Any, ...]) -> list[Reminder]:
        rows = self._c.execute(
            f"SELECT {self._REM_COLS} FROM reminders WHERE {where} ORDER BY due_at_utc",  # noqa: S608
            args,
        ).fetchall()
        return [self._row_to_reminder(r) for r in rows]

    def get_reminder(self, reminder_id: str) -> Reminder | None:
        found = self._reminders("id=?", (reminder_id,))
        return found[0] if found else None

    def reminder_for_request(self, request_id: str) -> Reminder | None:
        found = self._reminders("source_request_id=?", (request_id,))
        return found[0] if found else None

    def reminders_in_states(self, states: Iterable[ReminderState]) -> list[Reminder]:
        values = tuple(s.value for s in states)
        if not values:
            return []
        return self._reminders(f"state IN ({','.join('?' * len(values))})", values)

    def due_reminders(self, now: datetime) -> list[Reminder]:
        return self._reminders("state='scheduled' AND due_at_utc<=?", (_ts(now),))

    def set_reminder_state(
        self, reminder_id: str, expected: ReminderState, state: ReminderState, at: datetime
    ) -> bool:
        canceled_at = _ts(at) if state is ReminderState.CANCELED else None
        cur = self._c.execute(
            "UPDATE reminders SET state=?, canceled_at=COALESCE(?, canceled_at)"
            " WHERE id=? AND state=?",
            (state.value, canceled_at, reminder_id, expected.value),
        )
        return cur.rowcount == 1

    def insert_occurrence(self, occurrence: Occurrence) -> bool:
        o = occurrence
        cur = self._c.execute(
            "INSERT OR IGNORE INTO reminder_occurrences (id, reminder_id, scheduled_for,"
            " delivered_at, lateness, dismissed_at) VALUES (?,?,?,?,?,?)",
            (o.id, o.reminder_id, _ts(o.scheduled_for), _ts(o.delivered_at), o.lateness.value,
             _ts(o.dismissed_at)),
        )  # fmt: skip
        return cur.rowcount == 1

    def undismissed_occurrences(self) -> list[tuple[Occurrence, Reminder]]:
        rows = self._c.execute(
            "SELECT o.id, o.reminder_id, o.scheduled_for, o.delivered_at, o.lateness,"
            " o.dismissed_at FROM reminder_occurrences o WHERE o.dismissed_at IS NULL"
            " ORDER BY o.scheduled_for"
        ).fetchall()
        result: list[tuple[Occurrence, Reminder]] = []
        for oid, rid, sched, delivered, lateness, dismissed in rows:
            reminder = self.get_reminder(rid)
            if reminder is None:  # pragma: no cover - foreign key guarantees presence
                continue
            occ = Occurrence(oid, rid, _req_dt(sched), _req_dt(delivered), Lateness(lateness),
                             _dt(dismissed))  # fmt: skip
            result.append((occ, reminder))
        return result

    def dismiss_occurrence(self, occurrence_id: str, at: datetime) -> bool:
        cur = self._c.execute(
            "UPDATE reminder_occurrences SET dismissed_at=? WHERE id=? AND dismissed_at IS NULL",
            (_ts(at), occurrence_id),
        )
        return cur.rowcount == 1

    # -- activity -------------------------------------------------------------------------
    def append_activity(self, row: ChainedEvent) -> int:
        e = row.event
        cur = self._c.execute(
            "INSERT INTO activity_log (ts, device_id, category, action_type, decision, outcome,"
            " receipt_id, error_code, prev_mac, row_mac) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (_ts(e.ts), e.device_id, e.category, e.action_type, e.decision, e.outcome,
             e.receipt_id, e.error_code, row.prev_mac, row.row_mac),
        )  # fmt: skip
        return int(cur.lastrowid or 0)

    def last_activity_mac(self) -> bytes | None:
        last = self.last_activity()
        return None if last is None else last[1]

    def last_activity(self) -> tuple[int, bytes] | None:
        row = self._c.execute(
            "SELECT seq, row_mac FROM activity_log ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        return None if row is None else (int(row[0]), _mac_bytes(row[1]))

    def activity_rows(self) -> list[ChainedEvent]:
        rows = self._c.execute(
            "SELECT seq, ts, device_id, category, action_type, decision, outcome, receipt_id,"
            " error_code, prev_mac, row_mac FROM activity_log ORDER BY seq"
        ).fetchall()
        out: list[ChainedEvent] = []
        for seq, ts, dev, cat, atype, dec, outc, rec, err, prev, mac in rows:
            try:
                event = ActivityEvent(_req_dt(ts), dev, cat, atype, dec, outc, rec, err)
            except ValueError, TypeError, AttributeError:
                event = UNREADABLE_EVENT  # its MAC cannot match, so Verify reports this entry
            out.append(ChainedEvent(event, _mac_bytes(prev), _mac_bytes(mac), seq))
        return out

    def purge_activity_through(self, seq: int) -> int:
        self._c.execute("INSERT INTO audit_purge_guard (active) VALUES (1)")
        try:
            cur = self._c.execute("DELETE FROM activity_log WHERE seq<=?", (seq,))
        finally:
            self._c.execute("DELETE FROM audit_purge_guard")
        return cur.rowcount

    def set_activity_macs(self, seq: int, prev_mac: bytes, row_mac: bytes) -> None:
        self._c.execute("INSERT INTO audit_purge_guard (active) VALUES (1)")
        try:
            self._c.execute(
                "UPDATE activity_log SET prev_mac=?, row_mac=? WHERE seq=?",
                (prev_mac, row_mac, seq),
            )
        finally:
            self._c.execute("DELETE FROM audit_purge_guard")

    # -- the owner's credential -------------------------------------------------------------
    def credentials(self) -> list[tuple[Credential, bytes]]:
        rows = self._c.execute(
            "SELECT id, kind, name, public_key, created_at, revoked_at, mac FROM auth_credentials"
            " ORDER BY created_at"
        ).fetchall()
        out: list[tuple[Credential, bytes]] = []
        for cid, kind, name, public_key, created, revoked, mac in rows:
            try:
                times = _req_dt(created), _dt(revoked)
            except ValueError:  # changed outside Eva: its seal can't match either
                times = datetime(1970, 1, 1, tzinfo=UTC), None
            out.append((Credential(cid, kind, name, public_key, *times), _mac_bytes(mac)))
        return out

    def insert_credential(self, credential: Credential, mac: bytes) -> None:
        c = credential
        self._c.execute(
            "INSERT INTO auth_credentials (id, kind, name, public_key, created_at, revoked_at,"
            " mac) VALUES (?,?,?,?,?,?,?)",
            (c.id, c.kind, c.name, c.public_key, _ts(c.created_at), _ts(c.revoked_at), mac),
        )

    def revoke_credential(self, credential_id: str, at: datetime, mac: bytes) -> None:
        self._c.execute(
            "UPDATE auth_credentials SET revoked_at=?, mac=? WHERE id=?",
            (_ts(at), mac, credential_id),
        )

    def set_credential_mac(self, credential_id: str, mac: bytes) -> None:
        self._c.execute("UPDATE auth_credentials SET mac=? WHERE id=?", (mac, credential_id))

    # -- retention and deletion -------------------------------------------------------------
    def reminder_lifecycles(self) -> list[ReminderLifecycle]:
        rows = self._c.execute(
            "SELECT r.id, r.source_request_id, r.state, r.due_at_utc, r.canceled_at,"
            " MAX(o.delivered_at),"
            " SUM(CASE WHEN o.id IS NOT NULL AND o.dismissed_at IS NULL THEN 1 ELSE 0 END)"
            " FROM reminders r LEFT JOIN reminder_occurrences o ON o.reminder_id = r.id"
            " GROUP BY r.id ORDER BY r.due_at_utc"
        ).fetchall()
        return [
            ReminderLifecycle(
                rid,
                source,
                ReminderState(state),
                _req_dt(due),
                _dt(canceled),
                _dt(delivered),
                bool(undismissed),
            )
            for rid, source, state, due, canceled, delivered, undismissed in rows
        ]

    def request_lifecycles(self) -> list[RequestLifecycle]:
        rows = self._c.execute(
            "SELECT id, state, created_at, closed_at FROM action_requests ORDER BY created_at"
        ).fetchall()
        return [
            RequestLifecycle(rid, RequestState(state), _req_dt(created), _dt(closed))
            for rid, state, created, closed in rows
        ]

    def delete_reminder(self, reminder_id: str) -> None:
        self._c.execute("DELETE FROM reminder_occurrences WHERE reminder_id=?", (reminder_id,))
        self._c.execute("DELETE FROM reminders WHERE id=?", (reminder_id,))

    def delete_request(self, request_id: str) -> None:
        # A reminder's source request is protected by a foreign key; the delete fails loudly.
        self._c.execute("DELETE FROM approvals WHERE request_id=?", (request_id,))
        self._c.execute("DELETE FROM action_requests WHERE id=?", (request_id,))

    def delete_personal_records(self) -> None:
        # Children before parents, so the foreign keys never object.
        for table in (
            "reminder_occurrences",
            "reminders",
            "approvals",
            "action_requests",
            "private_settings",
        ):
            self._c.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table names

    def personal_data_counts(self) -> dict[str, int]:
        tables = {
            "reminders": "reminders",
            "requests": "action_requests",
            "private_settings": "private_settings",
            "activity": "activity_log",
        }
        return {
            name: int(self._c.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])  # noqa: S608
            for name, table in tables.items()
        }

    # -- settings and devices ---------------------------------------------------------------
    def get_setting(self, key: str) -> JsonValue:
        row = self._c.execute("SELECT value_json FROM settings WHERE key=?", (key,)).fetchone()
        return None if row is None else json.loads(row[0])

    def set_setting(self, key: str, value: JsonValue) -> None:
        self._c.execute(
            "INSERT INTO settings (key, value_json, updated_at) VALUES (?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json,"
            " updated_at=excluded.updated_at",
            (key, json.dumps(value), utc_iso(datetime.now(UTC))),
        )

    def delete_setting(self, key: str) -> None:
        self._c.execute("DELETE FROM settings WHERE key=?", (key,))

    def get_private_setting(self, key: str) -> JsonValue:
        row = self._c.execute(
            "SELECT value_enc FROM private_settings WHERE key=?", (key,)
        ).fetchone()
        if row is None:
            return None
        value: JsonValue = self._dec("private_settings", "value_enc", key, row[0])
        return value

    def set_private_setting(self, key: str, value: JsonValue) -> None:
        if value is None:
            self._c.execute("DELETE FROM private_settings WHERE key=?", (key,))
            return
        self._c.execute(
            "INSERT INTO private_settings (key, value_enc, updated_at) VALUES (?,?,?)"
            " ON CONFLICT(key) DO UPDATE SET value_enc=excluded.value_enc,"
            " updated_at=excluded.updated_at",
            (key, self._enc("private_settings", "value_enc", key, value),
             utc_iso(datetime.now(UTC))),
        )  # fmt: skip

    def insert_device(self, device_id: str, kind: str, name: str, at: datetime) -> None:
        self._c.execute(
            "INSERT INTO devices (id, kind, name_enc, paired_at) VALUES (?,?,?,?)",
            (device_id, kind, self._enc("devices", "name_enc", device_id, name), _ts(at)),
        )

    def device_exists(self, device_id: str) -> bool:
        row = self._c.execute("SELECT 1 FROM devices WHERE id=?", (device_id,)).fetchone()
        return row is not None
