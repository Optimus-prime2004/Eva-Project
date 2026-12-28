"""Changing one workspace file, exactly as approved, or not at all."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import datetime

from eva.core.domain.models import ActionRequest, JsonValue
from eva.core.policy.decisions import Deny
from eva.core.ports import Tx
from eva.core.services.workspaces import FolderError, FolderReader, WorkspaceService


def _mark(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


class FileChangeExecutor:
    external = True

    def __init__(self, reader: FolderReader | None) -> None:
        self._reader = reader

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        try:
            now = self._now(tx, params)
        except FolderError as refused:
            return Deny("not_found", str(refused))
        if now != params["old"]:
            return Deny("resource_changed", "The file changed meanwhile. Open it again.")
        return _mark(now)

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        try:
            same = _mark(self._now(tx, request.params)) == request.resource_version
        except FolderError:
            same = False
        return None if same else "resource_changed"

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        p = request.params
        if self._reader is None:
            raise FolderError("Workspaces are not available here.")
        self._reader.write(str(p["folder"]), str(p["path"]), str(p["old"]), str(p["new"]))

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        try:
            return self._now(tx, request.params) == request.params["new"]
        except FolderError:
            return False

    def _now(self, tx: Tx, params: Mapping[str, JsonValue]) -> str:
        """The file's text now, if its folder is still open to Eva."""
        if self._reader is None:
            raise FolderError("Workspaces are not available here.")
        here = {(w.id, w.root) for w in WorkspaceService.read_all(tx)}
        if (params["workspace_id"], params["folder"]) not in here:
            raise FolderError("Eva has no access to that folder any more.")
        return self._reader.read_exact(str(params["folder"]), str(params["path"]))
