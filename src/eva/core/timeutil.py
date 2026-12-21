"""UTC timestamp helpers. Stored and hashed timestamps always use this exact format."""

from __future__ import annotations

from datetime import UTC, datetime

_FMT = "%Y-%m-%dT%H:%M:%S.%fZ"


def utc_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        raise ValueError("naive datetime")
    return dt.astimezone(UTC).strftime(_FMT)


def parse_utc_iso(text: str) -> datetime:
    return datetime.strptime(text, _FMT).replace(tzinfo=UTC)
