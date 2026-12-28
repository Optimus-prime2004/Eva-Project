"""Validation and preview for file.change v1: replacing the text of one workspace file.

The request holds the whole text before and after, so the approval is for exactly that change, and
undoing it is the same action the other way round. Every changed line is in the preview.
"""

from __future__ import annotations

import re
from collections.abc import Mapping

from eva.core.code.changes import compare
from eva.core.domain.models import JsonValue, Preview
from eva.core.policy.decisions import Deny, Offer, PolicyContext
from eva.core.policy.preview import ORIGIN_LABELS
from eva.core.policy.reminders import THIS_PC, safe_to_display

MAX_CHANGE = 60_000  # characters of the file, before or after
MAX_SHOWN = 400  # lines of the change: more can't be checked by anyone in one window
LINES = "Lines"  # the preview row that holds the change itself
_ID = re.compile(r"[A-Z2-7]{26}")


def _bad(message: str) -> Deny:
    return Deny("invalid_params", message)


def validate_change(params: Mapping[str, JsonValue], ctx: PolicyContext) -> Offer | Deny:
    keys = ("workspace_id", "folder", "path", "old", "new")
    values = [params.get(k) for k in keys]
    if set(params) != set(keys) or not all(isinstance(v, str) for v in values):
        return _bad("Unexpected or missing fields.")
    workspace_id, folder, path, old, new = (str(v) for v in values)
    parts = path.split("/")
    if not _ID.fullmatch(workspace_id) or not folder or len(folder) > 400 or len(path) > 400:
        return _bad("Unknown file.")
    if any(p in ("", ".", "..") for p in parts) or re.search(r'[\\:*?"<>|]', path):
        return _bad("Unknown file.")
    if not safe_to_display(folder) or not safe_to_display(path):
        return _bad("That file's name can't be shown safely.")
    if old == new:
        return _bad("There is nothing to change.")
    if max(len(old), len(new)) > MAX_CHANGE:
        return _bad("That file is too long for Eva to change.")
    if "\r" in old + new or "\0" in old + new:
        return _bad("That change can't be shown safely.")
    change = compare(old, new)
    if len(change.lines) > MAX_SHOWN:
        return _bad(f"That changes more than {MAX_SHOWN} lines. Make it in smaller steps.")
    for line in change.lines:
        text = line[1:].replace("\t", "    ")
        if text.strip() and not safe_to_display(text):
            return _bad("That change has characters that can't be shown safely.")
    preview = Preview(
        title="Change a file?",
        rows=(
            ("File", path),
            ("Workspace", folder),
            ("Change", change.summary),
            (LINES, "\n".join(change.lines)),
            ("Effect", "Replaces the file's text. You can undo it on the Workspaces page."),
            ("Data shared", "Nothing leaves this PC"),
            ("Cost", "None"),
            ("Requested from", ORIGIN_LABELS[ctx.origin]),
        ),
    )
    clean: dict[str, JsonValue] = {
        "workspace_id": workspace_id, "folder": folder, "path": path, "old": old, "new": new,
    }  # fmt: skip
    return Offer("file.change", 1, clean, preview, THIS_PC)
