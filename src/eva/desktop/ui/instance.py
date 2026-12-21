"""Single instance: a lock file in the data folder.

A second Eva exits instead of racing the first."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QLockFile


def acquire_instance_lock(path: Path) -> QLockFile | None:
    """Return a held lock, or None if another Eva holds it. Stale locks from crashes are taken."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path))
    lock.setStaleLockTime(0)  # never treat a live holder as stale by age; dead PIDs still are
    if lock.tryLock(0):
        return lock
    return None
