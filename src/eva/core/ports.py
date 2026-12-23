"""Ports: the interfaces the core needs from the outside world. Infrastructure implements them."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from eva.core.audit.events import ChainedEvent, MacFn
from eva.core.domain.models import (
    ActionRequest,
    Approval,
    Credential,
    JsonValue,
    Occurrence,
    Reminder,
    ReminderLifecycle,
    ReminderState,
    RequestLifecycle,
)
from eva.core.domain.states import RequestState


class Tx(Protocol):
    """One atomic unit of work. Everything done through a Tx commits together or not at all."""

    # Action requests
    def insert_request(self, request: ActionRequest) -> None: ...
    def get_request(self, request_id: str) -> ActionRequest | None: ...
    def requests_in_states(self, states: Iterable[RequestState]) -> list[ActionRequest]: ...
    def update_request(
        self,
        request_id: str,
        expected_version: int,
        state: RequestState,
        *,
        closed_at: datetime | None = None,
        outcome_code: str | None = None,
        error_code: str | None = None,
        receipt_id: str | None = None,
    ) -> bool:
        """Compare-and-set on state_version. Returns False if another change won."""
        ...

    # Approvals (one decision per request)
    def insert_approval(self, approval: Approval) -> bool: ...
    def get_approval(self, request_id: str) -> Approval | None: ...
    def consume_approval(self, request_id: str, at: datetime) -> bool: ...

    # Reminders and occurrences
    def insert_reminder(self, reminder: Reminder) -> None: ...
    def get_reminder(self, reminder_id: str) -> Reminder | None: ...
    def reminder_for_request(self, request_id: str) -> Reminder | None: ...
    def reminders_in_states(self, states: Iterable[ReminderState]) -> list[Reminder]: ...
    def due_reminders(self, now: datetime) -> list[Reminder]: ...
    def set_reminder_state(
        self, reminder_id: str, expected: ReminderState, state: ReminderState, at: datetime
    ) -> bool: ...
    def insert_occurrence(self, occurrence: Occurrence) -> bool: ...
    def undismissed_occurrences(self) -> list[tuple[Occurrence, Reminder]]: ...
    def dismiss_occurrence(self, occurrence_id: str, at: datetime) -> bool: ...

    # Activity (append-only)
    def append_activity(self, row: ChainedEvent) -> int: ...
    def last_activity_mac(self) -> bytes | None: ...
    def last_activity(self) -> tuple[int, bytes] | None: ...  # its number and MAC
    def activity_rows(self) -> list[ChainedEvent]: ...
    def set_activity_macs(self, seq: int, prev_mac: bytes, row_mac: bytes) -> None:
        """Only for a change of the data key: the entry itself can never be changed."""
        ...

    def purge_activity_through(self, seq: int) -> int: ...

    # Retention and deletion (no personal text is read)
    def reminder_lifecycles(self) -> list[ReminderLifecycle]: ...
    def request_lifecycles(self) -> list[RequestLifecycle]: ...
    def delete_reminder(self, reminder_id: str) -> None:
        """Delete a reminder and its occurrences."""
        ...

    def delete_request(self, request_id: str) -> None:
        """Delete a request and its approval. Refused while a reminder still references it."""
        ...

    def delete_personal_records(self) -> None:
        """Delete every reminder, occurrence, request, approval and encrypted personal setting."""
        ...

    def personal_data_counts(self) -> dict[str, int]:
        """Rows left in each table that holds personal data: reminders, requests,
        private_settings and activity."""
        ...

    # Settings (non-secret flags), personal settings (encrypted) and devices
    def get_setting(self, key: str) -> JsonValue: ...
    def set_setting(self, key: str, value: JsonValue) -> None: ...
    def delete_setting(self, key: str) -> None: ...
    def get_private_setting(self, key: str) -> JsonValue: ...
    def set_private_setting(self, key: str, value: JsonValue) -> None:
        """Store an encrypted personal setting; None deletes it."""
        ...

    # The owner's Windows Hello credential, each with its seal
    def credentials(self) -> list[tuple[Credential, bytes]]: ...
    def insert_credential(self, credential: Credential, mac: bytes) -> None: ...
    def revoke_credential(self, credential_id: str, at: datetime, mac: bytes) -> None: ...
    def set_credential_mac(self, credential_id: str, mac: bytes) -> None: ...

    def insert_device(self, device_id: str, kind: str, name: str, at: datetime) -> None: ...
    def device_exists(self, device_id: str) -> bool: ...


class Store(Protocol):
    def transaction(self) -> AbstractContextManager[Tx]: ...
    def delete_backups(self, older_than: datetime | None = None) -> int:
        """Remove the copies taken before upgrades (all, or those taken before older_than);
        returns how many went. A file that stays locked is left for next time."""
        ...

    def backup_count(self) -> int:
        """How many copies taken before upgrades are still on disk."""
        ...

    def compact(self) -> bool:
        """Write recent changes into the database and empty the write-ahead log, so deleted
        rows' old page images leave the disk file; False if it could not finish."""
        ...


@dataclass(frozen=True)
class CodeCheck:
    ok: bool
    wait_seconds: int = 0  # before another try is accepted


class RecoveryVault(Protocol):
    """The recovery code: a second way to open the data key. Never keeps the code itself."""

    def exists(self) -> bool: ...
    def new_code(self) -> str:
        """A fresh random code. Nothing is stored until save or replace."""
        ...

    def same(self, typed: str, code: str) -> bool:
        """Whether the owner copied a code correctly, whatever the case or the dashes."""
        ...

    def save(self, code: str) -> None:
        """Wrap the current data key with the first code."""
        ...

    def withdraw(self) -> None:
        """Take back what save just wrote, because the rest of that step failed."""
        ...

    def replace(self, code: str, reseal: Callable[[Tx, MacFn, MacFn], None]) -> None:
        """Make a new data key, move everything over to it, and wrap it with the new code. An
        interruption leaves the old key and code, or the new ones, never a mixture."""
        ...

    def check(self, code: str) -> CodeCheck:
        """Try a code. Each wrong one is counted before the answer is known."""
        ...

    def wait_seconds(self) -> int: ...
    def unreported_failures(self) -> int:
        """Wrong codes since the owner last heard about them."""
        ...

    def mark_reported(self) -> None: ...


class HelloStatus(StrEnum):
    OK = "ok"
    CANCELED = "canceled"
    NOT_FOUND = "not_found"  # Windows no longer has the credential
    UNAVAILABLE = "unavailable"  # Windows Hello is not set up, or is switched off
    BLOCKED = "blocked"  # too many wrong PINs, or the security chip refused
    BUSY = "busy"  # an earlier prompt is still open
    FAILED = "failed"


@dataclass(frozen=True)
class HelloReply:
    status: HelloStatus
    data: bytes = b""  # a public key or a signature


class OwnerVerifier(Protocol):
    """Windows Hello. ``done`` is called once, later, on the thread that asked; no call blocks.
    ``window`` is the window the prompt belongs to."""

    @property
    def busy(self) -> bool: ...
    def available(self) -> bool: ...
    def create(self, name: str, window: int, done: Callable[[HelloReply], None]) -> None:
        """Create a credential and use up the one signature Windows then gives without asking.
        Replies with the public key."""
        ...

    def sign(
        self, name: str, message: bytes, window: int, done: Callable[[HelloReply], None]
    ) -> None: ...
    def forget(self, name: str) -> None: ...
