"""Fresh start: set the present data folder aside, whole, so Eva can begin again.

For an owner who has lost both Windows Hello and the recovery code. Nothing is deleted or
changed: Eva's files move into a new folder beside the old one. It is all or nothing. If a file
can't be moved, or Eva is stopped halfway, what did move goes back.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from eva.infra.paths import DataLayout
from eva.infra.security.keyring import write_durably

MARKER = "fresh-start.txt"
# The key goes first: a new Eva must never find an old key and write data that needs it.
PARTS = ("keys", "eva.db", "eva.db-wal", "eva.db-shm", "eva.db-journal", "backups", "logs")


@dataclass(frozen=True)
class FreshStartReport:
    target: Path | None  # where the old data is now; None if it stayed where it was
    stuck: str = ""  # the first part that would not move
    split: bool = False  # some of it could not go back either: both folders are needed


def set_aside(layout: DataLayout, now: datetime) -> FreshStartReport:
    """Call only while holding the folder's lock, with the database and the log closed."""
    root = layout.root
    target = _free_name(root, now)
    target.mkdir()
    marker = root / MARKER
    try:
        write_durably(marker, target.name.encode())  # whole, or not there at all
    except BaseException:
        target.rmdir()
        raise
    for name in PARTS:
        source = root / name
        if not os.path.lexists(source):
            continue
        try:
            os.rename(source, target / name)
        except OSError:
            return FreshStartReport(None, name, split=not put_back(layout))
    marker.unlink()
    return FreshStartReport(target)


def put_back(layout: DataLayout) -> bool:
    """Undo a fresh start that did not finish. True when there is nothing (left) to undo."""
    marker = layout.root / MARKER
    if not marker.exists():
        return True
    name = marker.read_text(encoding="utf-8", errors="replace").strip("\0 \r\n")
    if not name and layout.database.exists() and layout.keys.exists():
        marker.unlink()  # cut short while it was written, so before anything had moved
        return True
    if Path(name).name != name or not name.startswith(f"{layout.root.name}-old-"):
        return False  # not a name this module gives: the marker was changed
    target = layout.root.parent / name
    done = True
    for part in reversed(PARTS):
        moved, home = target / part, layout.root / part
        if not os.path.lexists(moved):
            continue
        try:
            os.rename(moved, home)  # refuses to replace anything
        except OSError:
            done = False
    if done:
        marker.unlink()
        if target.exists() and not any(target.iterdir()):
            target.rmdir()
    return done


def _free_name(root: Path, now: datetime) -> Path:
    stem = f"{root.name}-old-{now:%Y%m%d-%H%M%S}"
    names = [stem, *(f"{stem}-{n}" for n in range(2, 100))]
    return next(p for p in (root.parent / n for n in names) if not os.path.lexists(p))
