from __future__ import annotations

from datetime import UTC, datetime

import pytest

from eva.core.domain.models import Preview
from eva.core.domain.states import (
    TERMINAL,
    TRANSITIONS,
    IllegalTransitionError,
    RequestState,
    check_transition,
)
from eva.core.timeutil import parse_utc_iso, utc_iso

S = RequestState

EXPECTED_EDGES = {
    (S.DRAFT, S.CLARIFICATION),
    (S.DRAFT, S.PREVIEW),
    (S.DRAFT, S.CANCELED),
    (S.DRAFT, S.DENIED),
    (S.CLARIFICATION, S.DRAFT),
    (S.CLARIFICATION, S.CANCELED),
    (S.PREVIEW, S.PENDING_APPROVAL),
    (S.PREVIEW, S.CANCELED),
    (S.PREVIEW, S.DENIED),
    (S.PENDING_APPROVAL, S.AUTHORIZED),
    (S.PENDING_APPROVAL, S.DENIED),
    (S.PENDING_APPROVAL, S.EXPIRED),
    (S.PENDING_APPROVAL, S.CANCELED),
    (S.AUTHORIZED, S.EXECUTING),
    (S.AUTHORIZED, S.FAILED),
    (S.AUTHORIZED, S.CANCELED),
    (S.EXECUTING, S.COMPLETED),
    (S.EXECUTING, S.FAILED),
    (S.EXECUTING, S.UNKNOWN),
    (S.UNKNOWN, S.COMPLETED),
    (S.UNKNOWN, S.FAILED),
}


@pytest.mark.parametrize("a", list(S))
@pytest.mark.parametrize("b", list(S))
def test_transition_table_is_exactly_the_spec(a: RequestState, b: RequestState) -> None:
    if (a, b) in EXPECTED_EDGES:
        check_transition(a, b)
    else:
        with pytest.raises(IllegalTransitionError):
            check_transition(a, b)


def test_terminal_states_have_no_exits() -> None:
    assert {S.COMPLETED, S.FAILED, S.DENIED, S.CANCELED, S.EXPIRED} == TERMINAL
    for state in TERMINAL:
        assert TRANSITIONS[state] == frozenset()


@pytest.mark.parametrize("dead", [S.DENIED, S.CANCELED, S.EXPIRED])
def test_denied_canceled_expired_can_never_execute(dead: RequestState) -> None:
    for target in (S.AUTHORIZED, S.EXECUTING, S.COMPLETED):
        with pytest.raises(IllegalTransitionError):
            check_transition(dead, target)


def test_preview_round_trips_through_dict() -> None:
    p = Preview(title="Create a reminder?", rows=(("Reminder", "Call the bank"),), note="n")
    assert Preview.from_dict(p.to_dict()) == p


def test_utc_iso_round_trip_and_format() -> None:
    dt = datetime(2026, 12, 21, 11, 30, 5, 123456, tzinfo=UTC)
    s = utc_iso(dt)
    assert s == "2026-12-21T11:30:05.123456Z"
    assert parse_utc_iso(s) == dt


def test_utc_iso_rejects_naive() -> None:
    with pytest.raises(ValueError):
        utc_iso(datetime(2026, 1, 1))
