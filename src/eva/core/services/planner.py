"""The owner's notes, tasks and calendar entries, on this PC only.

Like memories, an item is saved only through ``add``, which the desktop calls from a Save button: a
message, a voice or a model can suggest one and can't save it. Items are stored encrypted with the
other personal settings, so locking, clearing personal data and a change of the data key cover them.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from eva.core.ai.secrets import is_sensitive
from eva.core.clock import Clock
from eva.core.domain.models import JsonValue
from eva.core.ids import new_id
from eva.core.policy.decisions import Deny
from eva.core.policy.reminders import clean_text
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.timeutil import parse_utc_iso, utc_iso

PLANNER_KEY = "planner.items"
MAX_ITEMS = 500
MAX_NOTE = 4000
MAX_LINE = 200


class PlannerError(ValueError):
    """It can't be saved. The message is for the owner."""


class Kind(StrEnum):
    NOTE = "note"
    TASK = "task"
    EVENT = "event"


SENSITIVE = (
    "I don't keep passwords, PINs, keys, codes, card or identity numbers in notes. Nothing was "
    "saved. A password manager is the right place for them."
)


@dataclass(frozen=True)
class Item:
    id: str
    kind: Kind
    text: str
    created_at: datetime
    at: datetime | None = None  # when a calendar entry starts
    done_at: datetime | None = None


def check_item(kind: Kind, text: str) -> str:
    """The text as it would be saved. A note keeps its lines; anything else is one line."""
    if kind is not Kind.NOTE:
        text = " ".join(text.split())
    lines = text.replace("\r\n", "\n").replace("\t", "    ").strip().split("\n")
    if len(text) > (MAX_NOTE if kind is Kind.NOTE else MAX_LINE):
        most = MAX_NOTE if kind is Kind.NOTE else MAX_LINE
        raise PlannerError(f"That is longer than {most} characters.")
    if not any(line.strip() for line in lines):
        raise PlannerError("That is empty.")
    for line in lines:
        for start in range(0, len(line), MAX_LINE):
            part = clean_text(line[start : start + MAX_LINE] or "-")
            if isinstance(part, Deny) and line[start : start + MAX_LINE].strip():
                raise PlannerError("That contains characters that can't be shown safely.")
    joined = "\n".join(line.rstrip() for line in lines)
    if is_sensitive(joined):
        raise PlannerError(SENSITIVE)
    return joined


def _to_json(item: Item) -> dict[str, JsonValue]:
    return {
        "id": item.id,
        "kind": item.kind.value,
        "text": item.text,
        "created_at": utc_iso(item.created_at),
        "at": None if item.at is None else utc_iso(item.at),
        "done_at": None if item.done_at is None else utc_iso(item.done_at),
    }


def _from_json(raw: JsonValue) -> Item | None:
    if not isinstance(raw, dict):
        return None
    try:
        at, done = raw.get("at"), raw.get("done_at")
        return Item(
            str(raw["id"]),
            Kind(str(raw["kind"])),
            str(raw["text"]),
            parse_utc_iso(str(raw["created_at"])),
            parse_utc_iso(at) if isinstance(at, str) else None,
            parse_utc_iso(done) if isinstance(done, str) else None,
        )
    except KeyError, ValueError:
        return None  # one damaged entry must not hide the others


class PlannerService:
    """``guard`` raises while private data is closed: locked, paused, or nobody is set up yet."""

    def __init__(
        self, store: Store, clock: Clock, recorder: ActivityRecorder, guard: Callable[[], None]
    ) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        self._guard = guard

    def all(self, kind: Kind) -> list[Item]:
        """Notes and finished tasks newest first, open tasks in order, entries by their time."""
        self._guard()
        with self._store.transaction() as tx:
            items = [i for i in self._read(tx) if i.kind is kind]
        if kind is Kind.NOTE:
            return items[::-1]
        if kind is Kind.EVENT:
            return sorted(items, key=lambda i: i.at or i.created_at)
        done = sorted((i for i in items if i.done_at), key=lambda i: str(i.done_at), reverse=True)
        return [i for i in items if i.done_at is None] + done

    def add(self, kind: Kind, text: str, at: datetime | None = None) -> Item:
        self._guard()
        text = check_item(kind, text)
        if (kind is Kind.EVENT) != (at is not None):
            raise PlannerError("A calendar entry needs a day and a time.")
        with self._store.transaction() as tx:
            items = self._read(tx)
            if len(items) >= MAX_ITEMS:
                raise PlannerError(f"Eva keeps at most {MAX_ITEMS} items. Delete some first.")
            item = Item(new_id(), kind, text, self._clock.now(), at)
            self._write(tx, [*items, item], "planner.saved")
        return item

    def edit(self, item_id: str, text: str) -> bool:
        return self._change(item_id, lambda i: replace(i, text=check_item(i.kind, text)))

    def set_done(self, item_id: str, done: bool) -> bool:
        now = self._clock.now()
        return self._change(
            item_id, lambda i: replace(i, done_at=(i.done_at or now) if done else None)
        )

    def delete(self, item_id: str) -> bool:
        return self._remove(lambda i: i.id == item_id) > 0

    def delete_done(self) -> int:
        return self._remove(lambda i: i.kind is Kind.TASK and i.done_at is not None)

    def _change(self, item_id: str, change: Callable[[Item], Item]) -> bool:
        self._guard()
        with self._store.transaction() as tx:
            items = self._read(tx)
            if not any(i.id == item_id for i in items):
                return False
            changed = [change(i) if i.id == item_id else i for i in items]
            if changed != items:
                self._write(tx, changed, "planner.changed")
        return True

    def _remove(self, wanted: Callable[[Item], bool]) -> int:
        self._guard()
        with self._store.transaction() as tx:
            items = self._read(tx)
            left = [i for i in items if not wanted(i)]
            if len(left) != len(items):
                self._write(tx, left, "planner.deleted")
        return len(items) - len(left)

    @staticmethod
    def _read(tx: Tx) -> list[Item]:
        raw = tx.get_private_setting(PLANNER_KEY)
        found = [_from_json(item) for item in raw] if isinstance(raw, list) else []
        return [i for i in found if i is not None]

    def _write(self, tx: Tx, items: list[Item], action: str) -> None:
        value: JsonValue = [_to_json(i) for i in items]
        tx.set_private_setting(PLANNER_KEY, value if items else None)
        self._recorder.record(tx, self._clock.now(), "security", action_type=action)
