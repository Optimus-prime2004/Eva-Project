"""Versioned SQL migrations with checksums. Refuses tampered, unknown or newer schemas."""

from __future__ import annotations

import hashlib
import sqlite3
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from importlib import resources
from pathlib import Path

from eva.core.timeutil import utc_iso


class MigrationError(Exception):
    pass


def _checksum(sql: str) -> str:
    return hashlib.sha256(sql.replace("\r\n", "\n").encode("utf-8")).hexdigest()


def bundled_migrations() -> list[tuple[int, str]]:
    folder = resources.files("eva.infra.storage") / "migrations"
    found: list[tuple[int, str]] = []
    for entry in folder.iterdir():
        name = entry.name
        if name.endswith(".sql") and name[:4].isdigit():
            found.append((int(name[:4]), entry.read_text(encoding="utf-8")))
    return sorted(found)


def migrate(
    conn: sqlite3.Connection,
    backup_dir: Path,
    *,
    clock_now: datetime,
    extra_migrations: Sequence[tuple[int, str]] = (),
    after: Mapping[int, Callable[[], None]] | None = None,
) -> int:
    """Apply pending migrations. Returns the resulting schema version. ``after`` holds work that
    belongs to a version and needs the data key; it commits with it or not at all."""
    migrations = sorted([*bundled_migrations(), *extra_migrations])
    known = {v: sql for v, sql in migrations}
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version INTEGER PRIMARY KEY, checksum TEXT NOT NULL, applied_at TEXT NOT NULL) STRICT"
    )
    applied = dict(conn.execute("SELECT version, checksum FROM schema_migrations").fetchall())
    for version, checksum in applied.items():
        if version not in known:
            raise MigrationError(f"database schema v{version} is newer than this build")
        if checksum != _checksum(known[version]):
            raise MigrationError(f"migration v{version} does not match the applied checksum")
    pending = [(v, sql) for v, sql in migrations if v not in applied]
    current = max(applied, default=0)
    if pending and applied:
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = clock_now.strftime("%Y%m%dT%H%M%S")
        target = sqlite3.connect(backup_dir / f"eva.db.bak-v{current}-{stamp}")
        try:
            conn.backup(target)
        finally:
            target.close()
    for version, sql in pending:
        try:
            # The script opens the transaction and leaves it open; the bookkeeping row is
            # written with bound parameters, then everything commits together.
            conn.executescript("BEGIN IMMEDIATE;\n" + sql)
            conn.execute(
                "INSERT INTO schema_migrations VALUES (?, ?, ?)",
                (version, _checksum(sql), utc_iso(clock_now)),
            )
            if after is not None and version in after:
                after[version]()
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise MigrationError(f"migration v{version} failed") from exc
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        current = version
    return current
