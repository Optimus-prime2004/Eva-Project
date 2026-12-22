"""Single instance: a lock file in the data folder.

A second Eva exits instead of racing the first."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QLockFile, QSysInfo

RETRY_MS = 200


class LeftoverLockError(Exception):
    """The lock can't be taken, and nothing shows that a running Eva holds it."""


def acquire_instance_lock(path: Path) -> QLockFile | None:
    """Return a held lock, or None if another Eva holds it. Stale locks from crashes are taken.

    Raises LeftoverLockError when the holder can't be identified: a lock file that is empty,
    from another PC name, or not a file. Only the owner may delete it, because it could belong
    to an Eva that this one can't see. Raises OSError when the folder can't be written to."""
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(path))
    lock.setStaleLockTime(0)  # never treat a live holder as stale by age; dead PIDs still are
    if lock.tryLock(0):
        return lock
    if _held_here(lock):
        return None
    if lock.tryLock(RETRY_MS):  # the holder was just starting or just leaving
        return lock
    if _held_here(lock):
        return None
    if lock.error() == QLockFile.LockError.PermissionError and not path.exists():
        raise PermissionError(f"no lock file can be made in {path.parent}")
    raise LeftoverLockError


def _held_here(lock: QLockFile) -> bool:
    """Whether a process on this PC holds it. Qt has already taken over locks of dead ones."""
    process, host, _app = lock.getLockInfo()
    return process > 0 and host == QSysInfo.machineHostName()
