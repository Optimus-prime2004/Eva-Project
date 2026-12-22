"""Activity history: allow-listed metadata only, chained with a keyed MAC (SECURITY.md §9).

An ActivityEvent cannot hold free text: every field is an enum value or matches a narrow
pattern, so message text, reminder text, file names or transcripts cannot be recorded even by
mistake.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from eva.core.canonical import canonical_json
from eva.core.domain.models import JsonValue
from eva.core.timeutil import utc_iso

type MacFn = Callable[[bytes], bytes]

GENESIS = bytes(32)

CATEGORIES = frozenset({"action", "policy", "reminder", "security", "system"})
DECISIONS = frozenset({"requested", "approved", "denied", "expired", "canceled"})
OUTCOMES = frozenset({"completed", "failed", "unknown", "delivered", "late", "missed"})

_CODE_RE = re.compile(r"[a-z][a-z0-9_.]{0,63}")
_RECEIPT_RE = re.compile(r"R-[A-Z2-7]{8}")
_DEVICE_RE = re.compile(r"[A-Z2-7]{26}")


def _check(value: str | None, allowed: frozenset[str] | re.Pattern[str], name: str) -> None:
    if value is None:
        return
    ok = value in allowed if isinstance(allowed, frozenset) else bool(allowed.fullmatch(value))
    if not ok:
        raise ValueError(f"activity field {name!r} rejected")


@dataclass(frozen=True)
class ActivityEvent:
    ts: datetime
    device_id: str
    category: str
    action_type: str | None = None
    decision: str | None = None
    outcome: str | None = None
    receipt_id: str | None = None
    error_code: str | None = None

    def __post_init__(self) -> None:
        if self.ts.tzinfo is None:
            raise ValueError("activity timestamp must be timezone-aware")
        _check(self.device_id, _DEVICE_RE, "device_id")
        _check(self.category, CATEGORIES, "category")
        _check(self.action_type, _CODE_RE, "action_type")
        _check(self.decision, DECISIONS, "decision")
        _check(self.outcome, OUTCOMES, "outcome")
        _check(self.receipt_id, _RECEIPT_RE, "receipt_id")
        _check(self.error_code, _CODE_RE, "error_code")

    def to_record(self) -> dict[str, JsonValue]:
        return {
            "ts": utc_iso(self.ts),
            "device_id": self.device_id,
            "category": self.category,
            "action_type": self.action_type,
            "decision": self.decision,
            "outcome": self.outcome,
            "receipt_id": self.receipt_id,
            "error_code": self.error_code,
        }


# Stands in for a stored entry that no longer parses. The far date keeps clean-up from removing
# the evidence as an old entry.
UNREADABLE_EVENT = ActivityEvent(
    datetime(9999, 1, 1, tzinfo=UTC), "A" * 26, "system", error_code="entry.unreadable"
)


@dataclass(frozen=True)
class ChainedEvent:
    event: ActivityEvent
    prev_mac: bytes
    row_mac: bytes
    seq: int | None = None


@dataclass(frozen=True)
class ChainResult:
    ok: bool
    count: int
    broken_at: int | None


def event_mac(event: ActivityEvent, prev_mac: bytes, mac: MacFn) -> bytes:
    return mac(prev_mac + canonical_json(event.to_record()))


def chain(event: ActivityEvent, prev_mac: bytes, mac: MacFn) -> ChainedEvent:
    return ChainedEvent(event, prev_mac, event_mac(event, prev_mac, mac))


def verify_chain(rows: Sequence[ChainedEvent], anchor: bytes, mac: MacFn) -> ChainResult:
    expected_prev = anchor
    for index, row in enumerate(rows):
        if row.prev_mac != expected_prev or row.row_mac != event_mac(row.event, row.prev_mac, mac):
            return ChainResult(False, index, index)
        expected_prev = row.row_mac
    return ChainResult(True, len(rows), None)
