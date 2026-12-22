"""Where Eva keeps its data: %LOCALAPPDATA%\\Eva, %LOCALAPPDATA%\\Eva-Demo for a demo, or the
folder in EVA_DATA_DIR."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class DataLayout:
    root: Path

    @property
    def database(self) -> Path:
        return self.root / "eva.db"

    @property
    def keys(self) -> Path:
        return self.root / "keys"

    @property
    def logs(self) -> Path:
        return self.root / "logs"

    @property
    def backups(self) -> Path:
        return self.root / "backups"

    @property
    def instance_lock(self) -> Path:
        return self.root / "eva.lock"


def data_dir(env: Mapping[str, str] | None = None, *, demo: bool = False) -> Path:
    """Where this start keeps its data. A demo has a folder of its own and refuses the normal
    one by its path, before anything in it is opened."""
    env = os.environ if env is None else env
    base = env.get("LOCALAPPDATA")
    override = env.get("EVA_DATA_DIR")
    if override:
        path = Path(override)
        if not path.is_absolute():
            raise ValueError("EVA_DATA_DIR must be an absolute path")
        if demo and base and _same_folder(path, Path(base) / "Eva"):
            raise DemoFolderError
        return path
    if not base:
        raise RuntimeError("LOCALAPPDATA is not set; set EVA_DATA_DIR to choose a data folder")
    return Path(base) / ("Eva-Demo" if demo else "Eva")


class DemoFolderError(Exception):
    """A demo start was pointed at the folder that holds real data."""


def _same_folder(first: Path, second: Path) -> bool:
    try:
        if first.samefile(second):  # also through a link or a short name
            return True
    except OSError:
        pass
    return os.path.normcase(first.resolve()) == os.path.normcase(second.resolve())


def ensure_layout(root: Path) -> DataLayout:
    layout = DataLayout(root)
    for directory in (layout.root, layout.keys, layout.logs, layout.backups):
        directory.mkdir(parents=True, exist_ok=True)
    return layout
