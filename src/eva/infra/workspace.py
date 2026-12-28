"""Reading a workspace folder. Every path is resolved first, so links can't lead outside it."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

from eva.core.services.workspaces import FileEntry, FolderError

MAX_FILE = 1_000_000  # bytes
MAX_FILES = 2_000
MAX_DEPTH = 8
TEXT_TYPES = frozenset(
    """
    .txt .md .rst .csv .tsv .log .json .yaml .yml .toml .ini .cfg .xml .html .css .scss .sql .py
    .pyi .js .jsx .ts .tsx .java .kt .c .h .cpp .hpp .cs .go .rs .rb .php .sh .ps1 .bat .swift
    .dart .r .lua .vue .svelte .gradle .properties .tex
    """.split()
)
SKIP_FOLDERS = frozenset(
    """
    node_modules __pycache__ venv dist build target bin obj site-packages
    """.split()
)
# These exist to hold secrets, so Eva doesn't offer them at all.
SECRET_NAMES = ("secret", "credential", "password", "id_rsa", "id_ed25519", ".env", "token")
OUTSIDE = "That file is outside the workspace, so Eva did not open it."


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _secret_name(path: Path) -> bool:
    return any(word in path.name.casefold() for word in SECRET_NAMES)


class LocalFolders:
    def __init__(self, private: Callable[[], list[Path]] = lambda: []) -> None:
        """``private``: folders that must not be opened, nor any folder that holds them, such as
        Eva's own data."""
        self._private = private

    def check_folder(self, path: str) -> str:
        if path.startswith(("\\\\", "//")):
            raise FolderError("Eva only opens folders on this PC, not on a network.")
        try:
            real = Path(path).resolve(strict=True)
        except OSError:
            raise FolderError("Eva can't open that folder.") from None
        if not real.is_dir() or str(real).startswith("\\\\"):
            raise FolderError("Choose a folder on this PC.")
        home = Path.home().resolve()
        system = [
            Path(os.environ[name]).resolve()
            for name in ("SYSTEMROOT", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA")
            if os.environ.get(name)
        ]
        if real.parent == real or real == home or home.is_relative_to(real):
            raise FolderError("That is too much to open at once. Choose one project's folder.")
        if any(real.is_relative_to(s) for s in system):
            raise FolderError("That folder belongs to Windows or a program. Choose another.")
        for hidden in (home / "AppData", *self._private()):
            hidden = hidden.resolve()
            temporary = hidden / "Local" / "Temp"
            if real.is_relative_to(hidden) and not real.is_relative_to(temporary):
                raise FolderError("That folder holds programs' private data. Choose another.")
            if hidden.is_relative_to(real):
                raise FolderError("That folder also holds private data. Choose one inside it.")
        return str(real)

    def files(self, root: str) -> list[FileEntry]:
        base, found = Path(root), list[FileEntry]()
        for folder, folders, names in os.walk(base, followlinks=False):
            here = Path(folder)
            deep = len(here.relative_to(base).parts) >= MAX_DEPTH
            folders[:] = sorted(
                f for f in folders
                if not deep and f not in SKIP_FOLDERS and f[0] != "." and not _is_link(here / f)
            )  # fmt: skip
            for name in sorted(names):
                file = here / name
                if file.suffix.casefold() not in TEXT_TYPES or _secret_name(file):
                    continue
                try:
                    if _is_link(file) or (size := file.stat().st_size) > MAX_FILE:
                        continue
                except OSError:
                    continue
                found.append(FileEntry(file.relative_to(base).as_posix(), size))
                if len(found) >= MAX_FILES:
                    return found
        return found

    def read(self, root: str, path: str) -> str:
        base = Path(self.check_folder(root))
        if os.path.normcase(base) != os.path.normcase(root):
            raise FolderError("The workspace folder was moved or replaced. Add it again.")
        try:
            file = (base / path).resolve(strict=True)
        except OSError:
            raise FolderError("Eva can't find that file any more.") from None
        if not file.is_relative_to(base) or not file.is_file():
            raise FolderError(OUTSIDE)
        if file.suffix.casefold() not in TEXT_TYPES or _secret_name(file):
            raise FolderError("Eva doesn't open that kind of file.")
        try:
            with file.open("rb") as handle:
                data = handle.read(MAX_FILE + 1)
        except OSError:
            raise FolderError(
                "Eva can't read that file. Another program may be using it."
            ) from None
        if len(data) > MAX_FILE:
            raise FolderError("That file is too large.")
        if b"\0" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise FolderError("That file isn't text.")
        utf16 = data.startswith((b"\xff\xfe", b"\xfe\xff"))
        return data.decode("utf-16" if utf16 else "utf-8-sig", errors="replace")
