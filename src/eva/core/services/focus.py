"""One focus timer. It lives in memory only and says nothing about what the owner works on."""

from __future__ import annotations

from datetime import datetime, timedelta

LONGEST = 180


class FocusTimer:
    def __init__(self) -> None:
        self._end: datetime | None = None
        self.minutes = 0

    @property
    def running(self) -> bool:
        return self._end is not None

    def start(self, minutes: int, now: datetime) -> None:
        if not 1 <= minutes <= LONGEST:
            raise ValueError(f"A focus timer can run for 1 to {LONGEST} minutes.")
        self.minutes = minutes
        self._end = now + timedelta(minutes=minutes)

    def stop(self) -> None:
        self._end = None

    def left(self, now: datetime) -> timedelta | None:
        """None when it isn't running. Never more than was set, even if the clock is moved back."""
        if self._end is None:
            return None
        return max(timedelta(), min(self._end - now, timedelta(minutes=self.minutes)))

    def ended(self, now: datetime) -> bool:
        """True once, when the time is up."""
        if self._end is None or now < self._end:
            return False
        self._end = None
        return True
