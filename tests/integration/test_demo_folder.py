"""A demo never shares a folder with real data."""

from __future__ import annotations

from pathlib import Path

import pytest

from eva.infra.paths import DemoFolderError, data_dir


def test_a_demo_has_a_folder_of_its_own(tmp_path: Path) -> None:
    env = {"LOCALAPPDATA": str(tmp_path)}
    assert data_dir(env) == tmp_path / "Eva"
    assert data_dir(env, demo=True) == tmp_path / "Eva-Demo"


@pytest.mark.parametrize("spelling", ["Eva", "EVA", "x/../Eva", "Eva/"])
@pytest.mark.parametrize("exists", [True, False])
def test_a_demo_refuses_the_normal_folder_however_it_is_written(
    tmp_path: Path, spelling: str, exists: bool
) -> None:
    if exists:
        (tmp_path / "Eva").mkdir()
    env = {"LOCALAPPDATA": str(tmp_path), "EVA_DATA_DIR": str(tmp_path) + "/" + spelling}
    with pytest.raises(DemoFolderError):
        data_dir(env, demo=True)
    assert data_dir(env) == Path(env["EVA_DATA_DIR"])  # a normal start may name it


def test_a_demo_may_use_any_other_folder(tmp_path: Path) -> None:
    env = {"LOCALAPPDATA": str(tmp_path), "EVA_DATA_DIR": str(tmp_path / "elsewhere")}
    assert data_dir(env, demo=True) == tmp_path / "elsewhere"
