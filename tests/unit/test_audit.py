from __future__ import annotations

import hashlib
import hmac
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from eva.core.audit.events import GENESIS, ActivityEvent, ChainedEvent, chain, verify_chain

KEY = b"k" * 32
DEVICE = "A" * 26
T0 = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)


def mac(data: bytes) -> bytes:
    return hmac.new(KEY, data, hashlib.sha256).digest()


def ev(**kw: object) -> ActivityEvent:
    base: dict[str, object] = {
        "ts": T0,
        "device_id": DEVICE,
        "category": "action",
        "action_type": "reminder.create",
        "decision": "requested",
    }
    base.update(kw)
    return ActivityEvent(**base)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "field,value",
    [
        ("category", "Call the bank"),
        ("action_type", "remind me to call the bank"),
        ("decision", "approved by owner because"),
        ("outcome", "finished: Call the bank"),
        ("error_code", "Reminder 'Call the bank' failed"),
        ("receipt_id", "R-lowercase"),
        ("device_id", "my laptop"),
    ],
)
def test_free_text_rejected_in_every_field(field: str, value: str) -> None:
    with pytest.raises(ValueError):
        ev(**{field: value})


def test_valid_event_record_has_only_allow_listed_keys() -> None:
    e = ev(outcome="completed", receipt_id="R-ABCDEFGH", error_code=None)
    assert set(e.to_record()) == {
        "ts",
        "device_id",
        "category",
        "action_type",
        "decision",
        "outcome",
        "receipt_id",
        "error_code",
    }


def test_naive_timestamp_rejected() -> None:
    with pytest.raises(ValueError):
        ev(ts=datetime(2026, 1, 1))


def _build(n: int) -> list[ChainedEvent]:
    rows: list[ChainedEvent] = []
    prev = GENESIS
    for i in range(n):
        c = chain(ev(decision="requested" if i % 2 else "approved"), prev, mac)
        rows.append(c)
        prev = c.row_mac
    return rows


def test_chain_verifies() -> None:
    result = verify_chain(_build(5), GENESIS, mac)
    assert result.ok and result.count == 5 and result.broken_at is None


def test_modified_row_breaks_chain_at_its_index() -> None:
    rows = _build(5)
    rows[2] = replace(rows[2], event=replace(rows[2].event, decision="denied"))
    result = verify_chain(rows, GENESIS, mac)
    assert not result.ok and result.broken_at == 2


def test_deleted_row_breaks_chain() -> None:
    rows = _build(4)
    del rows[1]
    result = verify_chain(rows, GENESIS, mac)
    assert not result.ok and result.broken_at == 1


def test_anchor_continuation_after_purge() -> None:
    rows = _build(6)
    anchor = rows[2].row_mac  # rows 0..2 purged; anchor recorded
    assert verify_chain(rows[3:], anchor, mac).ok
    assert not verify_chain(rows[3:], GENESIS, mac).ok


def test_wrong_key_fails() -> None:
    rows = _build(3)

    def other(data: bytes) -> bytes:
        return hmac.new(b"x" * 32, data, hashlib.sha256).digest()

    assert not verify_chain(rows, GENESIS, other).ok
