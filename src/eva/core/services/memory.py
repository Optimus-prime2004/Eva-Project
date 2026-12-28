"""What Eva remembers about the owner: short facts they chose to save, and nothing else.

A fact is saved only through ``add``, which the desktop calls from a Save button. The conversation,
a voice and a model can suggest one; none of them can save it. Anything that holds or is about a
secret is refused. Facts are stored encrypted with the other personal settings, so locking,
clearing personal data and a change of the data key already cover them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime

from eva.core.ai.secrets import is_sensitive
from eva.core.clock import Clock
from eva.core.domain.models import JsonValue
from eva.core.ids import new_id
from eva.core.policy.decisions import Deny
from eva.core.policy.reminders import clean_text
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.timeutil import parse_utc_iso, utc_iso

MEMORY_KEY = "memory.items"
MAX_MEMORIES = 100
MAX_LENGTH = 200


class MemoryRefusedError(ValueError):
    """Eva won't remember this. The message is for the owner."""


SENSITIVE = (
    "I don't remember passwords, PINs, keys, codes, card or identity numbers. Nothing was saved."
)
FULL = f"I already remember {MAX_MEMORIES} things. Delete one you don't need first."


@dataclass(frozen=True)
class Memory:
    id: str
    text: str
    created_at: datetime
    project: str = ""  # a workspace's id: used only while working in it


def check_memory(text: str) -> str:
    """The text as it would be saved. Raises MemoryRefusedError."""
    cleaned = clean_text(" ".join(text.split()))
    if isinstance(cleaned, Deny):
        raise MemoryRefusedError(cleaned.message.replace("Reminder text", "That"))
    if is_sensitive(cleaned):
        raise MemoryRefusedError(SENSITIVE)
    return cleaned


def _to_json(memory: Memory) -> dict[str, JsonValue]:
    return {
        "id": memory.id,
        "text": memory.text,
        "created_at": utc_iso(memory.created_at),
        "project": memory.project,
    }


def _from_json(raw: JsonValue) -> Memory | None:
    if not isinstance(raw, dict):
        return None
    try:
        return Memory(
            str(raw["id"]),
            str(raw["text"]),
            parse_utc_iso(str(raw["created_at"])),
            str(raw.get("project") or ""),
        )
    except KeyError, ValueError:
        return None  # one damaged entry must not hide the others


class MemoryService:
    """``guard`` raises while private data is closed: locked, or nobody is set up yet."""

    def __init__(
        self, store: Store, clock: Clock, recorder: ActivityRecorder, guard: Callable[[], None]
    ) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        self._guard = guard

    def all(self) -> list[Memory]:
        self._guard()
        with self._store.transaction() as tx:
            return self._read(tx)

    def add(self, text: str, project: str = "") -> Memory:
        self._guard()
        text = check_memory(text)
        with self._store.transaction() as tx:
            items = self._read(tx)
            for item in items:
                same = item.text.casefold() == text.casefold()
                if same and item.project == project:
                    return item
            if len(items) >= MAX_MEMORIES:
                raise MemoryRefusedError(FULL)
            memory = Memory(new_id(), text, self._clock.now(), project)
            self._write(tx, [*items, memory], "memory.saved")
        return memory

    def edit(self, memory_id: str, text: str) -> bool:
        self._guard()
        text = check_memory(text)
        with self._store.transaction() as tx:
            items = self._read(tx)
            changed = [replace(m, text=text) if m.id == memory_id else m for m in items]
            if changed == items:
                return any(m.id == memory_id for m in items)
            self._write(tx, changed, "memory.changed")
        return True

    def delete(self, memory_id: str) -> bool:
        return self._remove(lambda m: m.id == memory_id) > 0

    def delete_all(self) -> int:
        return self._remove(lambda _m: True)

    def delete_project(self, project: str) -> int:
        return self._remove(lambda m: m.project == project)

    def _remove(self, wanted: Callable[[Memory], bool]) -> int:
        self._guard()
        with self._store.transaction() as tx:
            items = self._read(tx)
            left = [m for m in items if not wanted(m)]
            if len(left) != len(items):
                self._write(tx, left, "memory.deleted")
        return len(items) - len(left)

    @staticmethod
    def _read(tx: Tx) -> list[Memory]:
        raw = tx.get_private_setting(MEMORY_KEY)
        found = [_from_json(item) for item in raw] if isinstance(raw, list) else []
        return [m for m in found if m is not None]

    def _write(self, tx: Tx, items: list[Memory], action: str) -> None:
        value: JsonValue = [_to_json(m) for m in items]
        tx.set_private_setting(MEMORY_KEY, value if items else None)
        self._recorder.record(tx, self._clock.now(), "security", action_type=action)
