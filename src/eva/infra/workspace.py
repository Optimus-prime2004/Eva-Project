"""Reading a workspace folder. Every path is resolved first, so links can't lead outside it."""

from __future__ import annotations

import ctypes
import os
import secrets
from collections.abc import Callable
from contextlib import suppress
from pathlib import Path

from eva.core.services.workspaces import FileEntry, FolderError, Match, UnfinishedError
from eva.infra.document_process import DocumentReader
from eva.infra.documents import MAX_DOCUMENT, DocumentError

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
DOCUMENTS = frozenset({".pdf", ".docx"})  # read as text, never changed
READABLE = TEXT_TYPES | DOCUMENTS
MAX_FOUND = 60  # lines in one search
SEARCH_BYTES = 40_000_000
SEARCH_SECONDS = 3.0  # for one document; a slow one is passed over
SKIP_FOLDERS = frozenset(
    """
    node_modules __pycache__ venv dist build target bin obj site-packages
    """.split()
)
# These exist to hold secrets, so Eva doesn't offer them at all.
SECRET_NAMES = ("secret", "credential", "password", "id_rsa", "id_ed25519", ".env", "token")
# Folders that hold keys and passwords. A folder whose name starts with a dot isn't read either.
SECRET_FOLDERS = frozenset(
    """
    secret secrets credential credentials passwords private-keys .ssh .gnupg .aws .azure .kube
    .docker .password-store
    """.split()
)
MAX_VISITED = 20_000  # files looked at, whatever their kind: a huge folder must not take minutes
OUTSIDE = "That file is outside the workspace, so Eva did not open it."


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def _secret_name(path: Path) -> bool:
    return any(word in path.name.casefold() for word in SECRET_NAMES)


def _most(path: Path) -> int:
    return MAX_DOCUMENT if path.suffix.casefold() in DOCUMENTS else MAX_FILE


def _closed_folder(name: str) -> bool:
    return name[:1] == "." or name.casefold() in SECRET_FOLDERS or name in SKIP_FOLDERS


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
        if any(part.casefold() in SECRET_FOLDERS for part in real.parts):
            raise FolderError("That folder holds keys or passwords. Choose another.")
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
        base, found, visited = Path(root), list[FileEntry](), 0
        for folder, folders, names in os.walk(base, followlinks=False):
            here = Path(folder)
            deep = len(here.relative_to(base).parts) >= MAX_DEPTH
            folders[:] = sorted(
                f for f in folders
                if not deep and not _closed_folder(f) and not _is_link(here / f)
            )  # fmt: skip
            for name in sorted(names):
                visited += 1
                if visited > MAX_VISITED:
                    return found
                file = here / name
                if file.suffix.casefold() not in READABLE or _secret_name(file):
                    continue
                try:
                    if _is_link(file):
                        continue
                    facts = file.stat()
                    if facts.st_size > _most(file) or facts.st_nlink > 1:
                        continue
                except OSError:
                    continue
                found.append(
                    FileEntry(file.relative_to(base).as_posix(), facts.st_size, facts.st_mtime)
                )
                if len(found) >= MAX_FILES:
                    return found
        return found

    def _file(self, root: str, path: str) -> Path:
        """The real file, if it lies inside the folder and Eva may open its kind."""
        base = Path(self.check_folder(root))
        if os.path.normcase(base) != os.path.normcase(root):
            raise FolderError("The workspace folder was moved or replaced. Add it again.")
        if ":" in path:  # another drive, or a hidden part of a file
            raise FolderError(OUTSIDE)
        try:
            file = (base / path).resolve(strict=True)
        except OSError:
            raise FolderError("Eva can't find that file any more.") from None
        if not file.is_relative_to(base) or not file.is_file():
            raise FolderError(OUTSIDE)
        inside = file.relative_to(base).parts[:-1]
        if any(_closed_folder(part) for part in inside):
            raise FolderError("Eva doesn't open files in that folder.")
        if file.stat().st_nlink > 1:  # the same file may also live outside the workspace
            raise FolderError(OUTSIDE)
        if file.suffix.casefold() not in READABLE or _secret_name(file):
            raise FolderError("Eva doesn't open that kind of file.")
        return file

    @staticmethod
    def _bytes(file: Path) -> bytes:
        most = _most(file)
        try:
            with file.open("rb") as handle:
                data = handle.read(most + 1)
        except OSError:
            raise FolderError(
                "Eva can't read that file. Another program may be using it."
            ) from None
        if len(data) > most:
            raise FolderError("That file is too large.")
        return data

    def read(self, root: str, path: str, canceled: Callable[[], bool] = lambda: False) -> str:
        with DocumentReader() as documents:
            return self._text(root, path, documents, canceled)

    def _text(
        self, root: str, path: str, documents: DocumentReader, canceled: Callable[[], bool]
    ) -> str:
        file = self._file(root, path)
        data = self._bytes(file)
        if (kind := file.suffix.casefold()) in DOCUMENTS:
            try:
                return documents.read(kind, data, canceled)
            except DocumentError as problem:
                raise FolderError(str(problem)) from None
        if b"\0" in data and not data.startswith((b"\xff\xfe", b"\xfe\xff")):
            raise FolderError("That file isn't text.")
        utf16 = data.startswith((b"\xff\xfe", b"\xfe\xff"))
        return data.decode("utf-16" if utf16 else "utf-8-sig", errors="replace")

    # -- changing a file --------------------------------------------------------------------------

    def read_exact(self, root: str, path: str) -> str:
        file = self._file(root, path)
        if file.suffix.casefold() not in TEXT_TYPES:
            raise FolderError("Eva can only change plain text files.")
        return _whole(self._bytes(file))[0]

    def write(self, root: str, path: str, old: str, new: str) -> None:
        """The new text goes into a file beside the old one, which then takes its place in one
        step: a crash or a full disk leaves the old file as it was."""
        file = self._file(root, path)
        if file.suffix.casefold() not in TEXT_TYPES:
            raise FolderError("Eva can only change plain text files.")
        before = self._bytes(file)
        now, encoding, ending = _whole(before)
        if now != old:
            raise FolderError("The file changed meanwhile, so Eva left it alone.")
        try:
            data = new.replace("\n", ending).encode(encoding)
        except UnicodeEncodeError:
            raise FolderError("That change doesn't fit the file's encoding.") from None
        mark = secrets.token_hex(6)
        beside = file.with_name(f".{file.name}.{mark}.eva-tmp")
        backup = file.with_name(f".{file.name}.{mark}.eva-old")
        try:
            with beside.open("xb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
            if self._bytes(file) != before:
                raise FolderError("The file changed meanwhile, so Eva left it alone.")
            _swap(file, beside, backup)
        except OSError:
            _put_back(file, beside, backup)
            raise FolderError("Eva couldn't write that file. It is as it was.") from None
        finally:
            if file.exists():  # otherwise one of these is all that is left of it
                beside.unlink(missing_ok=True)
                with suppress(OSError):
                    backup.unlink(missing_ok=True)

    # -- searching --------------------------------------------------------------------------------

    def search(self, root: str, words: str, canceled: Callable[[], bool]) -> list[Match]:
        """Lines that hold ``words``, in any case. For the owner's eyes: no model sees them."""
        wanted, found, left = " ".join(words.split()).casefold(), list[Match](), SEARCH_BYTES
        if len(wanted) < 2:
            raise FolderError("Type at least two letters to look for.")
        with DocumentReader(SEARCH_SECONDS) as documents:
            for entry in self.files(root):
                left -= entry.size
                if canceled() or left < 0 or len(found) >= MAX_FOUND:
                    break
                try:
                    text = self._text(root, entry.path, documents, canceled)
                except FolderError:
                    continue
                for number, line in enumerate(text.splitlines(), 1):
                    at = line.casefold().find(wanted)
                    if at >= 0:
                        start = max(0, at - 60)
                        found.append(Match(entry.path, number, line[start : start + 200].strip()))
                        if len(found) >= MAX_FOUND:
                            break
        return found


def _whole(data: bytes) -> tuple[str, str, str]:
    """Text with plain line ends, its encoding and its line end, if all of it can be put back."""
    encoding = "utf-8-sig" if data.startswith(b"\xef\xbb\xbf") else "utf-8"
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        raise FolderError("Eva can only change files saved as UTF-8.")
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        raise FolderError("Eva can only change files saved as UTF-8.") from None
    ending = "\r\n" if "\r\n" in text else "\n"
    plain = text.replace("\r\n", "\n")
    if "\r" in plain or "\0" in plain or plain.replace("\n", ending).encode(encoding) != data:
        raise FolderError("That file mixes different line ends, so Eva can't change it safely.")
    return plain, encoding, ending


def _put_back(file: Path, new: Path, backup: Path) -> None:
    """After a replace that Windows didn't finish: the old file may be under its other name."""
    if file.exists():
        return
    with suppress(OSError):
        os.rename(backup, file)
    if not file.exists():
        left = backup if backup.exists() else new
        raise UnfinishedError(
            f"Windows didn't finish replacing that file. Its text is in {left.name}, in the "
            "same folder."
        )


def _swap(file: Path, new: Path, backup: Path) -> None:
    """Put ``new`` in the place of ``file``, which keeps its permissions and other attributes.
    ``backup``: where the old one stands meanwhile, so it exists at every moment."""
    if os.name == "nt":
        swap = ctypes.WinDLL("kernel32", use_last_error=True).ReplaceFileW
        swap.argtypes = (ctypes.c_wchar_p,) * 3 + (
            ctypes.c_uint32,
            ctypes.c_void_p,
            ctypes.c_void_p,
        )
        if not swap(str(file), str(new), str(backup), 0, None, None):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.replace(new, file)
