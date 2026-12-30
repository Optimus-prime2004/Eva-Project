"""Activity history: allow-listed events in a keyed MAC chain (SECURITY.md §9).

Deleting history removes every row and stores the last removed row's MAC as the new anchor,
with its own MAC tag, so the remaining chain still verifies and a forged anchor does not.
Retention removes the oldest prefix the same way once entries are older than RETENTION.

An end mark, sealed the same way and written with every entry, holds the newest entry's number
and MAC, so entries cut off the end are noticed too. It is checked before each new entry: if it
does not hold, an entry saying so goes in first. That entry is part of the chain itself, so nothing
recorded later makes the history look whole again; only deleting the history does.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import datetime, timedelta

from eva.core.audit.events import (
    GENESIS,
    UNREADABLE_EVENT,
    ActivityEvent,
    ChainedEvent,
    ChainResult,
    MacFn,
    chain,
    event_mac,
    verify_chain,
)
from eva.core.clock import Clock
from eva.core.domain.models import JsonValue
from eva.core.ports import Store, Tx

ANCHOR_KEY = "activity.anchor"
END_KEY = "activity.end"
GAP = "history.gap"  # entries before this one were changed or removed outside Eva
RETENTION = timedelta(days=90)  # ARCHITECTURE.md §14 D9
_ANCHOR_CONTEXT = b"eva:v1:activity-anchor:"
_END_CONTEXT = b"eva:v1:activity-end:"


def _anchor_value(mac: MacFn, anchor: bytes) -> dict[str, JsonValue]:
    return {"mac": anchor.hex(), "tag": mac(_ANCHOR_CONTEXT + anchor).hex()}


def _read_anchor(raw: JsonValue) -> tuple[bytes, bytes] | None:
    if not isinstance(raw, dict):
        return None
    mac_hex, tag_hex = raw.get("mac"), raw.get("tag")
    if not isinstance(mac_hex, str) or not isinstance(tag_hex, str):
        return None
    try:
        return bytes.fromhex(mac_hex), bytes.fromhex(tag_hex)
    except ValueError:
        return None


def _end_value(mac: MacFn, seq: int, row_mac: bytes) -> dict[str, JsonValue]:
    tag = mac(_END_CONTEXT + str(seq).encode() + b":" + row_mac)
    return {"seq": seq, "mac": row_mac.hex(), "tag": tag.hex()}


def _is_gap(row: ChainedEvent) -> bool:
    return row.event.category == "security" and row.event.action_type == GAP


def seal_end(tx: Tx, mac: MacFn) -> None:
    """Write the end mark for the entries as they are now."""
    tx.set_setting(END_KEY, _end_value(mac, *(tx.last_activity() or (0, GENESIS))))


def _end_holds(raw: JsonValue, last_entry: tuple[int, bytes] | None, mac: MacFn) -> bool:
    seq, last = last_entry or (0, GENESIS)
    if not isinstance(raw, dict) or not isinstance(raw.get("tag"), str):
        return False
    wanted = _end_value(mac, seq, last)
    same = raw.get("seq") == wanted["seq"] and raw.get("mac") == wanted["mac"]
    return same and hmac.compare_digest(str(raw["tag"]).encode(), str(wanted["tag"]).encode())


def reseal_activity(tx: Tx, old: MacFn, new: MacFn) -> None:
    """Carry the history over to a new data key. An entry, anchor or end mark that was not
    genuine under the old key is not made genuine: Verify still reports it."""
    rows = tx.activity_rows()
    end_held = _end_holds(tx.get_setting(END_KEY), tx.last_activity(), old)
    raw = tx.get_setting(ANCHOR_KEY)
    stored = _read_anchor(raw)
    old_prev = new_prev = GENESIS if raw is None or stored is None else stored[0]
    if stored is not None and hmac.compare_digest(stored[1], old(_ANCHOR_CONTEXT + stored[0])):
        tx.set_setting(ANCHOR_KEY, _anchor_value(new, stored[0]))
    for row in rows:
        good = verify_chain([row], old_prev, old).ok
        old_prev = row.row_mac
        row_mac = event_mac(row.event, new_prev, new) if good else row.row_mac
        tx.set_activity_macs(row.seq or 0, new_prev if good else row.prev_mac, row_mac)
        new_prev = row_mac
    if end_held:
        seal_end(tx, new)


class ActivityRecorder:
    def __init__(self, mac: MacFn, device_id: str) -> None:
        self._mac = mac
        self._device_id = device_id

    @staticmethod
    def anchor(tx: Tx) -> bytes:
        stored = _read_anchor(tx.get_setting(ANCHOR_KEY))
        return GENESIS if stored is None else stored[0]

    def record(
        self,
        tx: Tx,
        ts: datetime,
        category: str,
        *,
        action_type: str | None = None,
        decision: str | None = None,
        outcome: str | None = None,
        receipt_id: str | None = None,
        error_code: str | None = None,
    ) -> int:
        event = ActivityEvent(
            ts, self._device_id, category, action_type, decision, outcome, receipt_id, error_code
        )
        self.check_end(tx, ts)
        return self._append(tx, event)

    def check_end(self, tx: Tx, ts: datetime) -> None:
        """Before anything is added: a new entry must not cover up that older ones are gone."""
        if not _end_holds(tx.get_setting(END_KEY), tx.last_activity(), self._mac):
            self.note_gap(tx, ts)

    def note_gap(self, tx: Tx, ts: datetime) -> None:
        self._append(tx, ActivityEvent(ts, self._device_id, "security", GAP))

    def _append(self, tx: Tx, event: ActivityEvent) -> int:
        last = tx.last_activity()
        row = chain(event, self.anchor(tx) if last is None else last[1], self._mac)
        seq = tx.append_activity(row)
        tx.set_setting(END_KEY, _end_value(self._mac, seq, row.row_mac))
        return seq


@dataclass(frozen=True)
class ActivityEntry:
    ts: datetime
    category: str
    action_type: str | None
    decision: str | None
    outcome: str | None
    receipt_id: str | None
    error_code: str | None
    summary: str


class ActivityService:
    def __init__(self, store: Store, clock: Clock, recorder: ActivityRecorder, mac: MacFn) -> None:
        self._store = store
        self._clock = clock
        self._recorder = recorder
        self._mac = mac

    def entries(self, limit: int = 200) -> list[ActivityEntry]:
        with self._store.transaction() as tx:
            rows = tx.activity_rows()
        newest = list(reversed(rows))[: max(limit, 0)]
        return [_entry(r.event) for r in newest]

    def verify(self) -> ChainResult:
        with self._store.transaction() as tx:
            rows = tx.activity_rows()
            anchor = self._genuine_anchor(tx)
            end_holds = _end_holds(tx.get_setting(END_KEY), tx.last_activity(), self._mac)
        if anchor is None:
            return ChainResult(False, 0, 0)
        result = verify_chain(rows, anchor, self._mac)
        if not result.ok:
            return result
        gap = next((i for i, row in enumerate(rows) if _is_gap(row)), None)
        if gap is not None:
            return ChainResult(False, gap, gap)  # entries before this one are missing
        if not end_holds:
            return ChainResult(False, len(rows), len(rows))  # the newest entries are missing
        return result

    def _genuine_anchor(self, tx: Tx) -> bytes | None:
        """Where the chain begins, or None if that was changed outside Eva."""
        raw = tx.get_setting(ANCHOR_KEY)
        if raw is None:
            return GENESIS
        stored = _read_anchor(raw)
        if stored is None or not hmac.compare_digest(
            stored[1], self._mac(_ANCHOR_CONTEXT + stored[0])
        ):
            return None
        return stored[0]

    def check_end(self) -> None:
        """At start-up, so a cut shows even if nothing else is recorded."""
        with self._store.transaction() as tx:
            self._recorder.check_end(tx, self._clock.now())

    def delete_all(self, action: str = "history.delete") -> int:
        """Delete every row, keep the chain verifiable, and record that history was deleted."""
        with self._store.transaction() as tx:
            return self.clear_in(tx, self._clock.now(), action)

    def clear_in(self, tx: Tx, now: datetime, action: str) -> int:
        """Inside the caller's transaction: delete every row, anchor the chain so Verify still
        passes, and record ``action`` as the first entry of the new history."""
        rows = tx.activity_rows()
        removed = 0
        if rows:
            last = rows[-1]
            removed = tx.purge_activity_through(last.seq or 0)
            tx.set_setting(ANCHOR_KEY, _anchor_value(self._mac, last.row_mac))
        seal_end(tx, self._mac)  # the owner deleted these: nothing is missing
        self._recorder.record(tx, now, "security", action_type=action)
        return removed

    def count_older_than(self, cutoff: datetime) -> int:
        """How many entries retention would remove now (the oldest contiguous prefix)."""
        with self._store.transaction() as tx:
            rows = tx.activity_rows()
        count = 0
        for row in rows:
            if row.event.ts >= cutoff:
                break
            count += 1
        return count

    def apply_retention(self, now: datetime, retention: timedelta = RETENTION) -> int:
        """Remove the oldest entries once they are older than the retention period. Only a
        prefix is removed (stopping at the first newer row), so the chain stays contiguous."""
        cutoff = now - retention
        with self._store.transaction() as tx:
            self._recorder.check_end(tx, now)
            rows = tx.activity_rows()
            prefix = []
            for row in rows:
                if row.event.ts >= cutoff:
                    break
                prefix.append(row)
            if not prefix:
                return 0
            last = prefix[-1]
            anchor = self._genuine_anchor(tx)
            whole = anchor is not None and verify_chain(prefix, anchor, self._mac).ok
            removed = tx.purge_activity_through(last.seq or 0)
            tx.set_setting(ANCHOR_KEY, _anchor_value(self._mac, last.row_mac))
            seal_end(tx, self._mac)
            if not whole or any(_is_gap(row) for row in prefix):
                self._recorder.note_gap(tx, now)  # clean-up doesn't make the history whole
            self._recorder.record(tx, now, "security", action_type="history.retention")
        return removed


_NAMES = {
    "reminder.create": "Reminder",
    "reminder.cancel": "Reminder cancellation",
    "app.open": "Opening a program",
    "file.change": "File change",
    "pc.control": "Control of this PC",
    "web.open": "Opening a web page",
}
_DECISIONS = {
    "requested": "requested",
    "approved": "approved",
    "denied": "declined",
    "expired": "expired before approval",
    "canceled": "canceled",
}
_OUTCOMES = {"completed": "done", "failed": "failed", "unknown": "outcome unknown"}
_REMINDER_OUTCOMES = {
    "delivered": "Reminder shown",
    "late": "Reminder shown late",
    "missed": "Reminder missed while Eva was closed",
}
_SECURITY = {
    "control.pause": "Eva paused",
    "control.resume": "Eva resumed",
    "control.lock": "Eva locked",
    "control.unlock": "Eva unlocked",
    "control.lock_windows": "Eva locked with Windows",
    "control.private_on": "Private mode switched on",
    "control.private_off": "Private mode switched off",
    "control.lockdown_on": "Lockdown started",
    "control.lockdown_off": "Lockdown ended",
    "identity.enrolled": "Windows Hello set up",
    "identity.replaced": "Windows Hello set up again",
    "identity.code_created": "Recovery code created",
    "identity.code_replaced": "Recovery code replaced",
    "identity.code_used": "Recovery code used",
    "identity.code_wrong": "Wrong recovery code entered",
    "session.not_watched": "Windows did not report screen locks, so Eva locked",
    "session.watched": "Windows reports screen locks again",
    GAP: "The history before this point was changed outside Eva",
    "history.delete": "Activity history deleted",
    "history.retention": "Old activity history removed",
    "data.retention": "Old reminders and requests removed",
    "data.delete_reminders": "Reminder history deleted",
    "data.delete_all": "All local data deleted",
    "data.clear_personal": "Personal data cleared",
    "memory.saved": "Something you chose was remembered",
    "memory.changed": "A memory was changed",
    "memory.deleted": "Memories deleted",
    "workspace.added": "A workspace folder was opened to Eva",
    "workspace.removed": "A workspace folder was closed to Eva",
    "workspace.file_read": "A workspace file was read on this PC",
    "planner.saved": "A note, task or calendar entry was saved",
    "planner.changed": "A note, task or calendar entry was changed",
    "planner.deleted": "Notes, tasks or calendar entries deleted",
    "app.added": "A program was added to Eva's list",
    "app.removed": "A program was taken off Eva's list",
    "screen.on": "Reading a part of the screen you pick switched on",
    "screen.off": "Reading a part of the screen you pick switched off",
    "screen.read": "A part of the screen you picked was read on this PC",
    "voice.microphone_on": "Push to talk switched on",
    "voice.microphone_off": "Push to talk switched off",
    "hands.wake_on": "Listening for the wake phrase switched on",
    "hands.wake_off": "Listening for the wake phrase switched off",
    "hands.clap_on": "Listening for two claps switched on",
    "hands.clap_off": "Listening for two claps switched off",
    "hands.owner_on": "Answering only the owner's voice switched on",
    "hands.owner_off": "Answering only the owner's voice switched off",
    "voice.profile_saved": "The voice profile was made",
    "voice.profile_deleted": "The voice profile was deleted",
    "pc.quick_on": "Quick controls without asking switched on",
    "pc.quick_off": "Quick controls without asking switched off",
    "ai.local_on": "Local AI switched on",
    "ai.off": "AI switched off",
}


def describe(event: ActivityEvent) -> str:
    """Plain-language summary built only from allow-listed fields."""
    if event is UNREADABLE_EVENT:
        return "Entry can't be read"
    if event.category == "reminder":
        return _REMINDER_OUTCOMES.get(event.outcome or "", "Reminder event")
    if event.category == "security":
        return _SECURITY.get(event.action_type or "", "Security event")
    if event.category == "policy":
        return "Request refused"
    if event.category == "action":
        name = _NAMES.get(event.action_type or "", "Request")
        if event.action_type == "reminder.create" and event.outcome == "completed":
            return "Reminder created"
        if event.action_type == "reminder.cancel" and event.outcome == "completed":
            return "Reminder canceled"
        if event.decision is not None:
            return f"{name} {_DECISIONS.get(event.decision, event.decision)}"
        if event.outcome is not None:
            return f"{name} {_OUTCOMES.get(event.outcome, event.outcome)}"
    return "Eva event"


def _entry(event: ActivityEvent) -> ActivityEntry:
    return ActivityEntry(
        event.ts,
        event.category,
        event.action_type,
        event.decision,
        event.outcome,
        event.receipt_id,
        event.error_code,
        describe(event),
    )
