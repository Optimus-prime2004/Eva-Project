"""Fixed wording used in approval previews. Locale-independent English for E0."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from eva.core.domain.models import Origin

MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")

ORIGIN_LABELS = {
    Origin.LOCAL_UI: "Typed on this PC",
    Origin.LOCAL_VOICE: "Spoken at this PC",
    Origin.PAIRED_DEVICE: "Paired phone",
    Origin.REMOTE_CALL: "Phone call",
}


def clock_text(local: datetime) -> str:
    hour12 = local.hour % 12 or 12
    suffix = "AM" if local.hour < 12 else "PM"
    return f"{hour12}:{local.minute:02d} {suffix}"


def date_text(local: datetime) -> str:
    return f"{local.day} {MONTHS[local.month - 1]} {local.year}"


def format_when(due_utc: datetime, zone: str, now_utc: datetime) -> str:
    """e.g. "Today, 21 Dec 2026, 5:00 PM (Asia/Kolkata)"."""
    tz = ZoneInfo(zone)
    local = due_utc.astimezone(tz)
    today = now_utc.astimezone(tz).date()
    if local.date() == today:
        day = "Today"
    elif local.date() == today + timedelta(days=1):
        day = "Tomorrow"
    else:
        day = WEEKDAYS[local.weekday()]
    return f"{day}, {date_text(local)}, {clock_text(local)} ({zone})"
