"""Executors: the only code that changes owner data, and only for an authorized request.

Each executor runs inside the same transaction that consumes the approval and records the
outcome, so a local effect and its COMPLETED state commit together or not at all.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import datetime
from typing import Protocol

from eva.core.canonical import canonical_json
from eva.core.domain.models import ActionRequest, JsonValue, Reminder, ReminderState
from eva.core.ids import new_id
from eva.core.policy.decisions import Deny
from eva.core.ports import Tx
from eva.core.timeutil import parse_utc_iso, utc_iso


class Executor(Protocol):
    @property
    def external(self) -> bool:
        """Whether ``apply`` does something outside the database, which can't be rolled back."""
        ...

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        """Check the target when the request is created. Returns the resource version the
        approval binds to (None when the action has no existing target), or a Deny."""
        ...

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        """Error code if the action can no longer run exactly as approved, else None."""
        ...

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None: ...

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        """Whether this request's effect is already in the store (used after a crash)."""
        ...


def reminder_resource_version(reminder: Reminder) -> str:
    """Changes whenever the reminder's state or any shown detail changes."""
    material: dict[str, JsonValue] = {
        "id": reminder.id,
        "state": reminder.state.value,
        "title": reminder.title,
        "due_at_utc": utc_iso(reminder.due_at_utc),
        "zone": reminder.zone,
    }
    return hashlib.sha256(canonical_json(material)).hexdigest()


def _str(params: Mapping[str, JsonValue], key: str) -> str:
    value = params[key]
    if not isinstance(value, str):
        raise TypeError(f"parameter {key!r} must be a string")
    return value


class ReminderCreateExecutor:
    external = False

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        return None

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        if parse_utc_iso(_str(request.params, "due_at_utc")) <= now:
            return "due_time_passed"
        return None

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        p = request.params
        tx.insert_reminder(
            Reminder(
                id=new_id(),
                source_request_id=request.id,
                title=_str(p, "text"),
                due_at_utc=parse_utc_iso(_str(p, "due_at_utc")),
                zone=_str(p, "zone"),
                state=ReminderState.SCHEDULED,
                created_at=now,
            )
        )

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        return tx.reminder_for_request(request.id) is not None


class ReminderCancelExecutor:
    external = False

    def prepare(self, tx: Tx, params: Mapping[str, JsonValue]) -> str | Deny | None:
        reminder = tx.get_reminder(_str(params, "reminder_id"))
        if reminder is None or reminder.state is not ReminderState.SCHEDULED:
            return Deny("not_found", "That reminder is not scheduled any more.")
        shown = (_str(params, "title"), _str(params, "due_at_utc"), _str(params, "zone"))
        if shown != (reminder.title, utc_iso(reminder.due_at_utc), reminder.zone):
            return Deny("invalid_params", "Those details don't match the reminder.")
        return reminder_resource_version(reminder)

    def precondition(self, tx: Tx, request: ActionRequest, now: datetime) -> str | None:
        reminder = tx.get_reminder(_str(request.params, "reminder_id"))
        if reminder is None or reminder_resource_version(reminder) != request.resource_version:
            return "resource_changed"
        return None

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        rid = _str(request.params, "reminder_id")
        if not tx.set_reminder_state(rid, ReminderState.SCHEDULED, ReminderState.CANCELED, now):
            raise RuntimeError("reminder changed during cancel")

    def effect_exists(self, tx: Tx, request: ActionRequest) -> bool:
        reminder = tx.get_reminder(_str(request.params, "reminder_id"))
        return reminder is not None and reminder.state is ReminderState.CANCELED


def default_executors() -> dict[str, Executor]:
    return {
        "reminder.create": ReminderCreateExecutor(),
        "reminder.cancel": ReminderCancelExecutor(),
    }
