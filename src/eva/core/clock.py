"""Time sources. Everything in Eva reads time through a Clock so tests can control it."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime:
        """Current wall-clock time, timezone-aware UTC."""
        ...

    def monotonic(self) -> float:
        """Seconds from an arbitrary origin; never goes backwards."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    def monotonic(self) -> float:
        return time.monotonic()


class ManualClock:
    """Deterministic clock for tests and demos. Wall time and monotonic time move separately."""

    def __init__(self, start: datetime) -> None:
        if start.tzinfo is not UTC:
            raise ValueError("ManualClock needs an aware UTC datetime")
        self._wall = start
        self._mono = 1000.0

    def now(self) -> datetime:
        return self._wall

    def monotonic(self) -> float:
        return self._mono

    def advance(self, seconds: float) -> None:
        self._wall += timedelta(seconds=seconds)
        self._mono += seconds

    def set_wall(self, when: datetime) -> None:
        """Change only the wall clock, as when someone changes the system time."""
        if when.tzinfo is not UTC:
            raise ValueError("wall time must be aware UTC")
        self._wall = when
