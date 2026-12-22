"""Factory reset: remove every file Eva keeps in its data folder, and nothing else.

Runs after Eva has closed its database and log file, while it still holds the instance lock, so
no other Eva can start in the middle. The lock file is not touched here: its holder removes it
by letting go, and nobody else may.

Copies from before upgrades go first, so a reset cut short never leaves one behind an Eva that
looks new. The key goes only once the database is gone, because a database without its key could
never be opened again and would still hold the data. Only Eva's own file names are touched, and a
folder that is a link to somewhere else is reported, never followed."""

from __future__ import annotations

import contextlib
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

    def remove_all(folder: Path, *patterns: str) -> None:
        if folder.is_symlink() or folder.is_junction():
            failed.append(f"{folder.name} (a link to another folder)")
            return
        for pattern in patterns:
            for path in sorted(folder.glob(pattern)):
                remove(path)

    remove_all(layout.backups, "eva.db.bak-*")
    kept: list[str] = []
    if all([remove(layout.root / name) for name in DATABASE_FILES]):
        # The recovery wrap goes before the key it opens; the count of wrong codes goes last.
        remove_all(layout.keys, "recovery.*", "dek.*", "attempts.*")
    else:
        kept.append("keys")
    remove_all(layout.logs, "eva.log*")
    for folder in (layout.keys, layout.backups, layout.logs):
        with contextlib.suppress(OSError):  # not empty, or in use: an empty folder is harmless
            folder.rmdir()
    return ResetReport(tuple(removed), tuple(failed), tuple(kept))
