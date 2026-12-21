"""Action request lifecycle (spec §7, ARCHITECTURE.md §6.1)."""

from __future__ import annotations

from enum import StrEnum


class RequestState(StrEnum):
    DRAFT = "draft"
    CLARIFICATION = "clarification"
    PREVIEW = "preview"
    PENDING_APPROVAL = "pending_approval"
    AUTHORIZED = "authorized"
    EXECUTING = "executing"
    COMPLETED = "completed"
    FAILED = "failed"
    UNKNOWN = "unknown"
    DENIED = "denied"
    CANCELED = "canceled"
    EXPIRED = "expired"


class IllegalTransitionError(Exception):
    def __init__(self, current: RequestState, target: RequestState) -> None:
        super().__init__(f"{current} -> {target} is not allowed")
        self.current = current
        self.target = target


_S = RequestState

TRANSITIONS: dict[RequestState, frozenset[RequestState]] = {
    _S.DRAFT: frozenset({_S.CLARIFICATION, _S.PREVIEW, _S.CANCELED, _S.DENIED}),
    _S.CLARIFICATION: frozenset({_S.DRAFT, _S.CANCELED}),
    _S.PREVIEW: frozenset({_S.PENDING_APPROVAL, _S.CANCELED, _S.DENIED}),
    _S.PENDING_APPROVAL: frozenset({_S.AUTHORIZED, _S.DENIED, _S.EXPIRED, _S.CANCELED}),
    _S.AUTHORIZED: frozenset({_S.EXECUTING, _S.FAILED, _S.CANCELED}),
    _S.EXECUTING: frozenset({_S.COMPLETED, _S.FAILED, _S.UNKNOWN}),
    _S.UNKNOWN: frozenset({_S.COMPLETED, _S.FAILED}),
    _S.COMPLETED: frozenset(),
    _S.FAILED: frozenset(),
    _S.DENIED: frozenset(),
    _S.CANCELED: frozenset(),
    _S.EXPIRED: frozenset(),
}

TERMINAL: frozenset[RequestState] = frozenset(s for s, nxt in TRANSITIONS.items() if not nxt)


def check_transition(current: RequestState, target: RequestState) -> None:
    if target not in TRANSITIONS[current]:
        raise IllegalTransitionError(current, target)
