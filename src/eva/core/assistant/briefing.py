"""The daily briefing: what is left of today, or what tomorrow holds, in the owner's language.

Everything in it is on this PC already. The weather is added only when the owner switched both that
and looking things up online on. In Private mode it says how many things there are, and not what.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from eva.core.ai.language import Language
from eva.core.policy.preview import clock_text

PARTS = ("calendar", "reminders", "overdue", "tasks", "focus", "battery", "weather")
USUAL = [p for p in PARTS if p != "weather"]
MOST = 12  # lines of one kind

type Timed = tuple[str, datetime]


@dataclass(frozen=True)
class Day:
    """What there is. ``overdue``: reminders whose time came while
    Eva wasn't running."""

    events: list[Timed] = field(default_factory=list)
    reminders: list[Timed] = field(default_factory=list)
    overdue: list[Timed] = field(default_factory=list)
    tasks: list[str] = field(default_factory=list)
    focus: int | None = None  # minutes left
    battery: str = ""
    weather: str = ""


_ENGLISH = {
    "calendar": ("1 calendar entry", "{} calendar entries"),
    "reminders": ("1 reminder", "{} reminders"),
    "overdue": ("1 missed reminder", "{} missed reminders"),
    "tasks": ("1 open task", "{} open tasks"),
    "still": "{} still today:", "tomorrow": "{} tomorrow:", "focus": "Focus time: {} min left.",
    "battery": "Battery: {}", "more": "and {} more",
    "none": "Nothing more is planned for today, and you have no open tasks.",
    "none tomorrow": "Nothing is planned for tomorrow.",
    "private": "Still today: {}. Private mode hides the details.",
    "private tomorrow": "Tomorrow: {}. Private mode hides the details.",
}  # fmt: skip
_TAMIL = {
    "calendar": ("1 நிகழ்ச்சி", "{} நிகழ்ச்சிகள்"),
    "reminders": ("1 நினைவூட்டல்", "{} நினைவூட்டல்கள்"),
    "overdue": ("தவறிய 1 நினைவூட்டல்", "தவறிய {} நினைவூட்டல்கள்"),
    "tasks": ("முடிக்காத 1 வேலை", "முடிக்காத {} வேலைகள்"),
    "still": "இன்று இன்னும் {}:", "tomorrow": "நாளை {}:",
    "focus": "கவன நேரம்: இன்னும் {} நிமிடம்.", "battery": "பேட்டரி: {}", "more": "மேலும் {}",
    "none": "இன்று வேறு எதுவும் இல்லை. முடிக்காத வேலையும் இல்லை.",
    "none tomorrow": "நாளைக்கு எதுவும் இல்லை.",
    "private": "இன்று இன்னும்: {}. தனிப்பட்ட பயன்முறையில் விவரங்களைக் காட்டமாட்டேன்.",
    "private tomorrow": "நாளை: {}. தனிப்பட்ட பயன்முறையில் விவரங்களைக் காட்டமாட்டேன்.",
}  # fmt: skip
_TANGLISH = {
    "calendar": ("1 calendar entry", "{} calendar entries"),
    "reminders": ("1 reminder", "{} reminders"),
    "overdue": ("1 missed reminder", "{} missed reminders"),
    "tasks": ("1 pending task", "{} pending tasks"),
    "still": "Innaiku innum {} irukku:", "tomorrow": "Naalaiku {} irukku:",
    "focus": "Focus time innum {} min irukku.", "battery": "Battery: {}", "more": "innum {}",
    "none": "Innaiku vera edhuvum illa. Pending task-um illa.",
    "none tomorrow": "Naalaiku edhuvum illa.",
    "private": "Innaiku innum: {}. Private mode-la details kaata maatten.",
    "private tomorrow": "Naalaiku: {}. Private mode-la details kaata maatten.",
}  # fmt: skip
_WORDS = {Language.ENGLISH: _ENGLISH, Language.TAMIL: _TAMIL, Language.TANGLISH: _TANGLISH}


def on_day(entries: Iterable[Timed], now: datetime, zone: str, *, tomorrow: bool) -> list[Timed]:
    """Those of today that are still to come, or all of tomorrow's."""
    tz = ZoneInfo(zone)
    day = now.astimezone(tz).date() + timedelta(days=int(tomorrow))
    return [(t, at) for t, at in entries if at >= now and at.astimezone(tz).date() == day]


def briefing(
    day: Day, zone: str, language: Language = Language.ENGLISH, *,
    tomorrow: bool = False, private: bool = False,
) -> str:  # fmt: skip
    words = _WORDS[language]

    def say(what: str) -> str:
        text = words[what]
        assert isinstance(text, str)  # noqa: S101 - a line of the table above
        return text

    def count(what: str, number: int) -> str:
        return words[what][0] if number == 1 else words[what][1].format(number)

    timed = [("calendar", day.events), ("reminders", day.reminders)]
    if private:
        counts = [count(name, len(entries)) for name, entries in timed]
        if not tomorrow:
            counts.append(count("tasks", len(day.tasks)))
        return say("private tomorrow" if tomorrow else "private").format(", ".join(counts))
    lines: list[str] = []

    def listed(head: str, entries: list[str]) -> None:
        if entries:
            lines.append(head)
            lines.extend(f"- {e}" for e in entries[:MOST])
            if len(entries) > MOST:
                lines.append(f"- {say('more').format(len(entries) - MOST)}")

    tz = ZoneInfo(zone)
    if day.weather:
        lines.append(day.weather)
    if not tomorrow:
        listed(f"{count('overdue', len(day.overdue))}:", [t for t, _ in day.overdue])
    for name, entries in timed:
        head = say("tomorrow" if tomorrow else "still").format(count(name, len(entries)))
        listed(head, [f"{clock_text(at.astimezone(tz))} {text}" for text, at in entries])
    if not tomorrow:
        listed(f"{count('tasks', len(day.tasks))}:", day.tasks)
    if not (day.events or day.reminders or (not tomorrow and (day.tasks or day.overdue))):
        lines.append(say("none tomorrow" if tomorrow else "none"))
    if not tomorrow:
        if day.focus is not None:
            lines.append(say("focus").format(day.focus))
        if day.battery:
            lines.append(say("battery").format(day.battery))
    return "\n".join(lines)
