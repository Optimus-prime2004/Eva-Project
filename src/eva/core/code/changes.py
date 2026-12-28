"""Before and after: comparing two texts, and putting a corrected piece back where it belongs."""

from __future__ import annotations

import difflib
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Difference:
    lines: tuple[str, ...]  # as in a unified diff: " kept", "-taken out", "+put in", "@@ ... @@"
    added: int
    removed: int

    @property
    def summary(self) -> str:
        return f"{self.added} lines added, {self.removed} removed".replace("1 lines", "1 line")


def compare(before: str, after: str, around: int = 3) -> Difference:
    # Split at line ends only: another character that some programs treat as one stays visible.
    old, new = (text.replace("\r\n", "\n").split("\n") for text in (before, after))
    found = list(difflib.unified_diff(old, new, lineterm="", n=around))[2:]
    added = sum(line.startswith("+") for line in found)
    removed = sum(line.startswith("-") for line in found)
    return Difference(tuple(found), added, removed)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip())


_START = re.compile(
    r"^\s*(?:(?:export|default|public|private|protected|static|final|async|abstract|override)\s+)*"
    r"(?:(?:def|class|function|interface|type|const|let|var|create|select)\b|"
    r"\w+(?:<[^>]*>)?\s+\w+\s*\()",
    re.I,
)


def _end_of(lines: list[str], start: int) -> int:
    """The line after the function or class that starts at ``start``."""
    depth, opened = 0, False
    if "{" in lines[start] or (start + 1 < len(lines) and lines[start + 1].strip() == "{"):
        for i in range(start, len(lines)):
            depth += lines[i].count("{") - lines[i].count("}")
            opened = opened or "{" in lines[i]
            if opened and depth <= 0:
                return i + 1
        return len(lines)
    base = _indent(lines[start])
    end = start + 1
    for i in range(start + 1, len(lines)):
        if lines[i].strip() and _indent(lines[i]) <= base and lines[i].strip()[0] not in ")]}":
            break
        if lines[i].strip():
            end = i + 1
    return end


def put_back(before: str, piece: str) -> str | None:
    """``before`` with ``piece`` in place of what it corrects: the whole text, or the one function
    or class with the same first line. None when that isn't certain; Eva doesn't guess."""
    old, new = before.splitlines(), piece.strip("\n").splitlines()
    if not old or not new:
        return None
    ending = "\r\n" if "\r\n" in before else "\n"
    tail = ending if before.endswith(("\n", "\r")) else ""
    alike = difflib.SequenceMatcher(None, old, new, autojunk=False)
    same = sum(block.size for block in alike.get_matching_blocks())
    whole = same >= 0.5 * len(old) and len(new) >= 0.7 * len(old)
    if whole or (len(old) <= 3 and len(new) <= 12):
        return ending.join(new) + tail
    first = next(line for line in new if line.strip())
    if not _START.match(first):
        return None
    name = re.split(r"[({:=]", first, maxsplit=1)[0].strip()
    places = [
        i for i, line in enumerate(old) if re.split(r"[({:=]", line, maxsplit=1)[0].strip() == name
    ]
    if len(places) != 1 or not name:
        return None
    at = places[0]
    shift = _indent(old[at]) - _indent(first)
    if shift:
        pad = (old[at][:1] or " ") * abs(shift)
        new = [
            (pad + line if shift > 0 else line.removeprefix(pad)) if line.strip() else line
            for line in new
        ]
    return ending.join([*old[:at], *new, *old[_end_of(old, at) :]]) + tail
