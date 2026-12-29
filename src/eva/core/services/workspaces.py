"""Company-safe workspaces: a folder the owner opened to Eva, for reading only.

- Adding one needs the owner's Windows Hello, for exactly that folder.
- Eva reads one file at a time, when the owner picks it, and only inside that folder.
- Secrets found in it are removed before a model sees the text. That can miss some, so a workspace
  also works only with a model on this PC.
- What a file says is material to work on. It can't give permission for anything: a model that reads
  it still has no way to act.
- Nothing read is stored. The history records that a file was read, never which or what.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from eva.core.ai.secrets import redact
from eva.core.clock import Clock
from eva.core.code.checks import is_source
from eva.core.domain.models import JsonValue
from eva.core.ids import new_id
from eva.core.policy.files import MAX_CHANGE
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.identity import Proof, Protected, Purpose
from eva.core.timeutil import parse_utc_iso, utc_iso

WORKSPACES_KEY = "workspaces"
MAX_WORKSPACES = 10
SCREEN_ID = "screen"  # in place of a workspace: text read from the screen
SCREEN_NAME = "Text from your screen"
NOT_CHANGEABLE = (
    "That file holds a password or key. Eva takes those out before the AI sees them, so it can't "
    "change the file safely."
)


class FolderError(ValueError):
    """The folder or file can't be used. The message is for the owner."""


@dataclass(frozen=True)
class FileEntry:
    path: str  # relative to the workspace, with forward slashes
    size: int
    changed: float = 0.0  # when, in seconds since 1970


@dataclass(frozen=True)
class Match:
    """A line of a file that holds the words somebody looked for."""

    path: str
    line: int
    text: str


MOST_LOGS = 10
_LOG = re.compile(r"\.(?:log|out|err)$|(?:error|traceback|crash)[^/]*\.txt$", re.I)
_FAILED = re.compile(r"Traceback|\b\w*(?:Error|Exception)\b|\bERROR\b|\bFATAL\b|\berror:|\bpanic:")


class UnfinishedError(FolderError):
    """A replace that Windows left halfway: the file's text is in another file beside it."""


class FolderReader(Protocol):
    def check_folder(self, path: str) -> str:
        """The folder's real path. Raises FolderError for one Eva must not open."""
        ...

    def files(self, root: str) -> list[FileEntry]: ...
    def read(self, root: str, path: str, canceled: Callable[[], bool]) -> str: ...
    def read_exact(self, root: str, path: str) -> str:
        """The text with plain line ends, or FolderError if it couldn't be written back whole."""
        ...

    def write(self, root: str, path: str, old: str, new: str) -> None:
        """Replace the text if it still is ``old``. Either all of it changes or nothing does."""
        ...

    def search(self, root: str, words: str, canceled: Callable[[], bool]) -> list[Match]: ...


@dataclass(frozen=True)
class Workspace:
    id: str
    name: str
    root: str
    created_at: datetime


@dataclass(frozen=True)
class Attachment:
    """One file's text, ready for a model, for this conversation only."""

    workspace_id: str
    name: str
    text: str
    removed: int  # secrets taken out
    shortened: bool


def open_folder(root: str) -> Protected:
    return Protected(Purpose.CHANGE_SECURITY, "workspace", {"root": root})


class WorkspaceService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        recorder: ActivityRecorder,
        reader: FolderReader | None,
        guard: Callable[[], None],
        authorize: Callable[[Protected, Proof | None], None],
    ) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        self._reader = reader
        self._guard = guard
        self._authorize = authorize

    @property
    def available(self) -> bool:
        return self._reader is not None

    def all(self) -> list[Workspace]:
        self._guard()
        with self._store.transaction() as tx:
            return self._read(tx)

    def check(self, path: str) -> str:
        """The real folder the owner is about to allow: what the approval names."""
        self._guard()
        return self._need_reader().check_folder(path)

    def add(self, root: str, proof: Proof | None = None) -> Workspace:
        """``root`` is what ``check`` returned. It is checked again: it may have changed."""
        self._guard()
        if self._need_reader().check_folder(root) != root:
            raise FolderError("That folder changed. Choose it again.")
        self._authorize(open_folder(root), proof)
        with self._store.transaction() as tx:
            items = self._read(tx)
            for item in items:
                if item.root.casefold() == root.casefold():
                    return item
            if len(items) >= MAX_WORKSPACES:
                raise FolderError(f"Eva keeps at most {MAX_WORKSPACES} workspaces. Remove one.")
            name = root.replace("\\", "/").rstrip("/").rsplit("/", 1)[-1]
            workspace = Workspace(new_id(), name, root, self._clock.now())
            self._write(tx, [*items, workspace], "workspace.added")
        return workspace

    def remove(self, workspace_id: str) -> bool:
        """Takes away Eva's access. The folder and its files are not touched."""
        self._guard()
        with self._store.transaction() as tx:
            items = self._read(tx)
            left = [w for w in items if w.id != workspace_id]
            if len(left) == len(items):
                return False
            self._write(tx, left, "workspace.removed")
        return True

    def files(self, workspace_id: str) -> list[FileEntry]:
        return self.look(workspace_id)()

    def look(self, workspace_id: str) -> Callable[[], list[FileEntry]]:
        """Looking through the folder, to be done on any thread: it touches no database."""
        reader, root = self._need_reader(), self._find(workspace_id).root
        return lambda: reader.files(root)

    def search(
        self, workspace_id: str, words: str, canceled: Callable[[], bool]
    ) -> Callable[[], list[Match]]:
        """Looking for words inside the files, to be done on any thread."""
        reader, root = self._need_reader(), self._find(workspace_id).root
        return lambda: reader.search(root, words, canceled)

    def latest_error(
        self, workspace_id: str, canceled: Callable[[], bool]
    ) -> Callable[[], tuple[float, str] | None]:
        """The newest log that tells of an error, to be found on any thread: when it was written,
        and its path."""
        reader, root = self._need_reader(), self._find(workspace_id).root

        def look() -> tuple[float, str] | None:
            logs = [f for f in reader.files(root) if _LOG.search(f.path)]
            for entry in sorted(logs, key=lambda f: -f.changed)[:MOST_LOGS]:
                if canceled():
                    return None
                try:
                    text = reader.read(root, entry.path, canceled)
                except FolderError:
                    continue
                if _FAILED.search(text):
                    return entry.changed, entry.path
            return None

        return look

    def opener(
        self,
        workspace_id: str,
        path: str,
        limit: int,
        canceled: Callable[[], bool] = lambda: False,
    ) -> Callable[[], Attachment]:
        """Reading a file, to be done on any thread. ``attached`` records it afterwards."""
        reader, workspace = self._need_reader(), self._find(workspace_id)

        def read() -> Attachment:
            whole = reader.read(workspace.root, path, canceled)
            text, removed = redact(
                whole[: limit * 4], source=is_source(path)
            )  # more than a model will ever see of it
            cut_short = len(text) > limit or len(whole) > limit * 4
            if cut_short and _LOG.search(path):  # what matters in a log is its end
                text, removed = redact(whole[-limit:])
            return Attachment(workspace.id, path, text[:limit], removed, cut_short)

        return read

    def exact(self, workspace_id: str, path: str) -> tuple[Workspace, str]:
        """A file's whole text, to compare with or to change. Refused when it holds a secret: the
        AI never saw that part, so what it wrote would put a note in its place."""
        workspace = self._find(workspace_id)
        text = self._need_reader().read_exact(workspace.root, path)
        if len(text) > MAX_CHANGE:
            raise FolderError("That file is too long for Eva to change.")
        if redact(text, source=is_source(path))[1]:
            raise FolderError(NOT_CHANGEABLE)
        return workspace, text

    def attach(self, workspace_id: str, path: str, limit: int) -> Attachment:
        """Read one file the owner picked, without its secrets and at most ``limit`` characters."""
        attachment = self.opener(workspace_id, path, limit)()
        self.attached(attachment)
        return attachment

    def attached(self, attachment: Attachment) -> None:
        """A file was read: that goes in the history. Raises if its folder was closed meanwhile."""
        self._find(attachment.workspace_id)
        with self._store.transaction() as tx:
            self._record(tx, "workspace.file_read")

    def _find(self, workspace_id: str) -> Workspace:
        for workspace in self.all():
            if workspace.id == workspace_id:
                return workspace
        raise FolderError("Eva has no access to that folder any more.")

    def _need_reader(self) -> FolderReader:
        if self._reader is None:
            raise FolderError("Workspaces are not available here.")
        return self._reader

    def _record(self, tx: Tx, action: str) -> None:
        self._recorder.record(tx, self._clock.now(), "security", action_type=action)

    @staticmethod
    def read_all(tx: Tx) -> list[Workspace]:
        return WorkspaceService._read(tx)

    @staticmethod
    def _read(tx: Tx) -> list[Workspace]:
        raw = tx.get_private_setting(WORKSPACES_KEY)
        found: list[Workspace] = []
        for item in raw if isinstance(raw, list) else []:
            if isinstance(item, dict):
                try:
                    created = parse_utc_iso(str(item["created_at"]))
                    name, root = str(item["name"]), str(item["root"])
                    found.append(Workspace(str(item["id"]), name, root, created))
                except KeyError, ValueError:
                    continue
        return found

    def _write(self, tx: Tx, items: list[Workspace], action: str) -> None:
        value: JsonValue = [
            {"id": w.id, "name": w.name, "root": w.root, "created_at": utc_iso(w.created_at)}
            for w in items
        ]
        tx.set_private_setting(WORKSPACES_KEY, value if items else None)
        self._record(tx, action)
