from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta

from eva.core.clock import ManualClock, SystemClock
from eva.core.ids import display_id, new_id, receipt_id

START = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)


def test_manual_clock_advance_moves_wall_and_monotonic() -> None:
    clock = ManualClock(START)
    m0 = clock.monotonic()
    clock.advance(90)
    assert clock.now() == START + timedelta(seconds=90)
    assert clock.monotonic() == m0 + 90


def test_manual_clock_set_wall_leaves_monotonic() -> None:
    clock = ManualClock(START)
    m0 = clock.monotonic()
    clock.set_wall(START - timedelta(hours=1))
    assert clock.now() == START - timedelta(hours=1)
    assert clock.monotonic() == m0


def test_manual_clock_requires_aware_utc() -> None:
    import pytest

    with pytest.raises(ValueError):
        ManualClock(datetime(2026, 1, 1))  # noqa: DTZ001 - deliberately naive


def test_system_clock_is_aware_utc() -> None:
    now = SystemClock().now()
    assert now.tzinfo is UTC


def test_new_id_is_26_char_base32_and_unique() -> None:
    ids = {new_id() for _ in range(200)}
    assert len(ids) == 200
    assert all(re.fullmatch(r"[A-Z2-7]{26}", i) for i in ids)


def test_display_id_groups_first_twelve() -> None:
    assert display_id("7F3K92QDW1M4ABCDEFGHIJKLMN".replace("1", "2")) == "7F3K-92QD-W2M4"


def test_receipt_id_format() -> None:
    assert re.fullmatch(r"R-[A-Z2-7]{8}", receipt_id())
