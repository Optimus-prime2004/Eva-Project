"""Domain value objects. Plain frozen dataclasses: no I/O, no framework types."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from eva.core.domain.states import RequestState
from eva.core.timeutil import utc_iso

type JsonValue = str | int | bool | list[JsonValue] | dict[str, JsonValue] | None


class Origin(StrEnum):
    LOCAL_UI = "local_ui"
    LOCAL_VOICE = "local_voice"  # E1
    PAIRED_DEVICE = "paired_device"  # E3
    REMOTE_CALL = "remote_call"  # E5/E6


class Profile(StrEnum):
    """Deployment profile. The personal build has exactly one: company mode does not exist."""

    PERSONAL = "personal"


@dataclass(frozen=True)
class ActionProposal:
    """What an interpreter (rules today, a model later) may suggest. Carries no authority."""

    action_type: str
    action_version: int
    params: Mapping[str, JsonValue]
    markers: frozenset[str] = frozenset()
    data_classes: frozenset[str] = frozenset()
    route: str = "local"


@dataclass(frozen=True)
class Cost:
    minor_units: int
    currency: str


@dataclass(frozen=True)
class Preview:
    """Fixed-template preview shown in the approval window. Built only from typed fields."""

    title: str
    rows: tuple[tuple[str, str], ...]
    note: str | None = None

    def to_dict(self) -> dict[str, JsonValue]:
        return {
            "title": self.title,
            "rows": [[label, value] for label, value in self.rows],
            "note": self.note,
        }

    @staticmethod
    def from_dict(data: Mapping[str, object]) -> Preview:
        rows_raw = data["rows"]
        if not isinstance(rows_raw, list):
            raise ValueError("preview rows must be a list")
        rows = tuple((str(r[0]), str(r[1])) for r in rows_raw)
        note = data.get("note")
        return Preview(
            title=str(data["title"]), rows=rows, note=None if note is None else str(note)
        )


@dataclass(frozen=True)
class ActionRequest:
    id: str
    session_id: str
    origin: Origin
    device_id: str
    action_type: str
    action_version: int
    params: Mapping[str, JsonValue]
    resource_version: str | None
    destination: str
    disclosure: tuple[str, ...]
    cost: Cost | None
    content_digest: bytes
    preview: Preview
    state: RequestState
    state_version: int
    created_at: datetime
    expires_at: datetime
    closed_at: datetime | None = None
    outcome_code: str | None = None
    error_code: str | None = None
    receipt_id: str | None = None


def digest_material(
    *,
    request_id: str,
    session_id: str,
    origin: Origin,
    device_id: str,
    action_type: str,
    action_version: int,
    params: Mapping[str, JsonValue],
    resource_version: str | None,
    destination: str,
    disclosure: tuple[str, ...],
    cost: Cost | None,
    created_at: datetime,
    expires_at: datetime,
) -> dict[str, JsonValue]:
    """Every field an approval binds to (spec §4: action version and content digest)."""
    return {
        "request_id": request_id,
        "session_id": session_id,
        "origin": origin.value,
        "device_id": device_id,
        "action_type": action_type,
        "action_version": action_version,
        "params": dict(params),
        "resource_version": resource_version,
        "destination": destination,
        "disclosure": list(disclosure),
        "cost": None if cost is None else {"minor": cost.minor_units, "currency": cost.currency},
        "created_at": utc_iso(created_at),
        "expires_at": utc_iso(expires_at),
    }


class ReminderState(StrEnum):
    SCHEDULED = "scheduled"
    DELIVERED = "delivered"
    MISSED = "missed"
    CANCELED = "canceled"


class Lateness(StrEnum):
    ON_TIME = "on_time"
    LATE = "late"
    MISSED = "missed"


# Stands in for a title whose stored bytes are damaged, so one bad row never blocks the rest.
UNREADABLE_TITLE = "A reminder whose text can't be read"


@dataclass(frozen=True)
class Reminder:
    id: str
    source_request_id: str
    title: str
    due_at_utc: datetime
    zone: str
    state: ReminderState
    created_at: datetime
    canceled_at: datetime | None = None


@dataclass(frozen=True)
class Occurrence:
    id: str
    reminder_id: str
    scheduled_for: datetime
    delivered_at: datetime
    lateness: Lateness
    dismissed_at: datetime | None = None


@dataclass(frozen=True)
class ReminderLifecycle:
    """A reminder's dates and state, without its text: what retention needs to decide."""

    id: str
    source_request_id: str
    state: ReminderState
    due_at_utc: datetime
    canceled_at: datetime | None
    last_delivered_at: datetime | None
    undismissed: bool


@dataclass(frozen=True)
class RequestLifecycle:
    """A request's state and dates, without its content."""

    id: str
    state: RequestState
    created_at: datetime
    closed_at: datetime | None


class Decision(StrEnum):
    APPROVE = "approve"
    DENY = "deny"


class ApprovalMethod(StrEnum):
    LOCAL_DEMO = "local_demo"  # only in a demo folder
    WINDOWS_HELLO = "windows_hello"
    ANDROID_KEYSTORE = "android_keystore"  # E3
    NONE = "none"  # denying needs no proof, so none is claimed


@dataclass(frozen=True)
class Approval:
    request_id: str
    decision: Decision
    method: ApprovalMethod
    device_id: str
    digest_seen: bytes
    decided_at: datetime
    evidence: bytes | None = None
    consumed_at: datetime | None = None


@dataclass(frozen=True)
class Credential:
    """The owner's Windows Hello key, as Eva knows it: a name and a public key. The private key
    never leaves Windows."""

    id: str
    kind: str
    name: str
    public_key: bytes
    created_at: datetime
    revoked_at: datetime | None = None

    def revoked(self, at: datetime) -> Credential:
        return replace(self, revoked_at=at)
