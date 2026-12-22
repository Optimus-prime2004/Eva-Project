"""Factory reset: remove every file Eva keeps in its data folder, and nothing else.

Runs after Eva has closed its database, log file and instance lock. The database goes first;
if any part of it stays, the key is kept, because a database without its key could never be
opened again and would still hold the data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from eva.infra.files import ATTEMPTS, WAIT, remove_file
from eva.infra.paths import DataLayout

DATABASE_FILES = ("eva.db", "eva.db-wal", "eva.db-shm", "eva.db-journal")


@dataclass(frozen=True)
class ResetReport:
    removed: tuple[str, ...]
    failed: tuple[str, ...]  # files that would not go, relative to the data folder
    kept: tuple[str, ...]  # parts left on purpose because an earlier part failed

    @property
    def complete(self) -> bool:
        return not self.failed and not self.kept


def factory_reset(layout: DataLayout, *, wait: float = WAIT) -> ResetReport:
    removed: list[str] = []
    failed: list[str] = []

    def remove(path: Path) -> bool:
        name = path.relative_to(layout.root).as_posix()
        if not path.exists():
            return True
        if remove_file(path, attempts=ATTEMPTS, wait=wait):
            removed.append(name)
            return True
        failed.append(name)
        return False

    database_gone = all([remove(layout.root / name) for name in DATABASE_FILES])
    for path in sorted(layout.backups.glob("eva.db.bak-*")):
        remove(path)
    kept: list[str] = []
    if database_gone:
        for path in sorted(p for p in layout.keys.glob("*") if p.is_file()):
            remove(path)
    else:
        kept.append("keys")
    for path in sorted(layout.logs.glob("eva.log*")):
        remove(path)
    remove(layout.instance_lock)
    for folder in (layout.keys, layout.backups, layout.logs):
        if folder.is_dir() and not any(folder.iterdir()):
            folder.rmdir()
    return ResetReport(tuple(removed), tuple(failed), tuple(kept))
