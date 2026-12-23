"""Setting the data folder aside: all of it, or none of it, and never a deletion."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

import pytest

from eva.infra.paths import DataLayout
from eva.infra.storage import fresh_start
from eva.infra.storage.fresh_start import MARKER, put_back, set_aside

NOW = datetime(2026, 12, 22, 9, 30)


def _folder(tmp_path: Path) -> DataLayout:
    root = tmp_path / "Eva"
    for name in ("keys/dek.v1", "keys/recovery.v1", "backups/old.db", "logs/eva.log"):
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    for name in ("eva.db", "eva.db-wal", "eva.lock", "someone's notes.txt"):
        (root / name).write_text(name)
    return DataLayout(root)


def _files(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): p.read_text() for p in root.rglob("*") if p.is_file()}


def test_everything_of_evas_moves_and_nothing_is_deleted(tmp_path: Path) -> None:
    layout = _folder(tmp_path)
    before = _files(layout.root)
    report = set_aside(layout, NOW)
    assert report.target == tmp_path / "Eva-old-20261222-093000"
    # The lock is still held, and a file that isn't Eva's is not Eva's to move.
    assert _files(layout.root).keys() == {"eva.lock", "someone's notes.txt"}
    assert {**_files(report.target), **_files(layout.root)} == before
    assert put_back(layout) is True  # finished: there is nothing to undo
    assert (report.target / "eva.db").exists()


def test_an_earlier_folder_of_the_same_second_is_left_alone(tmp_path: Path) -> None:
    layout = _folder(tmp_path)
    (tmp_path / "Eva-old-20261222-093000").mkdir()
    report = set_aside(layout, NOW)
    assert report.target == tmp_path / "Eva-old-20261222-093000-2"


def test_a_file_that_will_not_move_puts_everything_back(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _folder(tmp_path)
    before = _files(layout.root)
    real = os.rename

    def rename(source: Path, target: Path) -> None:
        if Path(source).name == "eva.db":
            raise PermissionError(13, "in use")
        real(source, target)

    monkeypatch.setattr(fresh_start.os, "rename", rename)
    report = set_aside(layout, NOW)
    assert (report.target, report.stuck, report.split) == (None, "eva.db", False)
    assert _files(layout.root) == before
    assert [p.name for p in tmp_path.iterdir()] == ["Eva"]


def test_one_that_was_cut_short_is_undone_at_the_next_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _folder(tmp_path)
    before = _files(layout.root)
    real, moves = os.rename, []

    def rename(source: Path, target: Path) -> None:
        if len(moves) == 2:
            raise KeyboardInterrupt  # the power goes
        moves.append(source)
        real(source, target)

    monkeypatch.setattr(fresh_start.os, "rename", rename)
    with pytest.raises(KeyboardInterrupt):
        set_aside(layout, NOW)
    assert not (layout.root / "keys").exists()
    monkeypatch.setattr(fresh_start.os, "rename", real)
    assert put_back(layout) is True
    assert _files(layout.root) == before
    assert [p.name for p in tmp_path.iterdir()] == ["Eva"]


def test_putting_back_never_replaces_a_file(tmp_path: Path) -> None:
    layout = _folder(tmp_path)
    aside = tmp_path / "Eva-old-20261222-093000"
    (aside / "keys").mkdir(parents=True)
    (aside / "keys" / "dek.v1").write_text("the real one")
    (layout.root / MARKER).write_text(aside.name)
    assert put_back(layout) is False  # something new is in its place: say so, choose neither
    assert (layout.root / "keys" / "dek.v1").read_text() == "keys/dek.v1"
    assert (aside / "keys" / "dek.v1").read_text() == "the real one"
    assert (layout.root / MARKER).exists()


@pytest.mark.parametrize("name", ["..\\elsewhere", "../elsewhere", "C:\\Windows", ".."])
def test_an_edited_marker_cannot_reach_another_folder(tmp_path: Path, name: str) -> None:
    layout = _folder(tmp_path)
    before = _files(layout.root)
    (layout.root / MARKER).write_text(name)
    assert put_back(layout) is False
    assert _files(layout.root) == {**before, MARKER: name}


# -- found by the E1a review --------------------------------------------------------------------


def test_a_full_disk_leaves_no_trace_of_the_attempt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    layout = _folder(tmp_path)
    before = _files(layout.root)

    def full(_fd: int) -> None:
        raise OSError("disk full")

    with monkeypatch.context() as patch:
        patch.setattr("eva.infra.security.keyring.os.fsync", full)
        with pytest.raises(OSError, match="disk full"):
            set_aside(layout, NOW)
    assert _files(layout.root) == before
    assert [p.name for p in tmp_path.iterdir()] == ["Eva"]
    assert put_back(layout) is True


@pytest.mark.parametrize("left", [b"", b"\0" * 26])
def test_an_empty_marker_does_not_keep_eva_from_starting(tmp_path: Path, left: bytes) -> None:
    # What a full disk or a power cut can leave: a note without a name, and nothing moved.
    layout = _folder(tmp_path)
    before = _files(layout.root)
    (layout.root / MARKER).write_bytes(left)
    assert put_back(layout) is True
    assert _files(layout.root) == before


@pytest.mark.parametrize("gone", ["keys", "eva.db"])
def test_an_empty_marker_with_files_missing_is_not_ignored(tmp_path: Path, gone: str) -> None:
    layout = _folder(tmp_path)
    (layout.root / gone).rename(tmp_path / "elsewhere")
    (layout.root / MARKER).write_bytes(b"")
    assert put_back(layout) is False
    assert (layout.root / MARKER).exists()
