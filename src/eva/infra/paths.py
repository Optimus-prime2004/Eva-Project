"""Where Eva keeps its data: %LOCALAPPDATA%\\Eva, or EVA_DATA_DIR for tests and demos."""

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


def data_dir(env: Mapping[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    override = env.get("EVA_DATA_DIR")
    if override:
        path = Path(override)
        if not path.is_absolute():
            raise ValueError("EVA_DATA_DIR must be an absolute path")
        return path
    base = env.get("LOCALAPPDATA")
    if not base:
        raise RuntimeError("LOCALAPPDATA is not set; set EVA_DATA_DIR to choose a data folder")
    return Path(base) / "Eva"


def ensure_layout(root: Path) -> DataLayout:
    layout = DataLayout(root)
    for directory in (layout.root, layout.keys, layout.logs, layout.backups):
        directory.mkdir(parents=True, exist_ok=True)
    return layout
