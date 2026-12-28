"""Parsing of time expressions in typed reminders. Pure functions, no clock access.

Input is lower-cased with single spaces. Each parser matches the whole string or returns None.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

_TIME = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s?(?P<mer>am|pm|a\.m\.?|p\.m\.?)?"
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
MONTHS = (
    "january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december",
)  # fmt: skip
_MONTH = "|".join(f"{m}|{m[:3]}" for m in MONTHS) + "|sept"
_DAY = (
    r"(?P<day>yesterday|today|tomorrow|on (?P<date>\d{4}-\d{2}-\d{2})|"
    rf"(?:on |next )?(?:{'|'.join(WEEKDAYS)})|"
    rf"(?:on )?(?:the )?(?:(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<mo1>{_MONTH})|"
    rf"(?P<mo2>{_MONTH}) (?P<d2>\d{{1,2}})(?:st|nd|rd|th)?)(?:,? (?P<year>\d{{4}}))?)"
)

_HALF_HOUR = re.compile(r"in (?:a )?half (?:an )?hour")
_RELATIVE = re.compile(r"in (?P<n>\d{1,6}|an|a|one) (?P<unit>minutes?|mins?|hours?|hrs?)", re.ASCII)
_CLOCK_DAY_FIRST = re.compile(rf"(?:{_DAY} )?at {_TIME}", re.ASCII)
_CLOCK_DAY_LAST = re.compile(rf"at {_TIME} {_DAY}", re.ASCII)
_WORD_TIME = re.compile(
    rf"(?:{_DAY} )?(?:at (?P<word>noon|midnight|night|dawn|dusk)|tonight|"
    r"this (?:morning|afternoon|evening)|in the (?:morning|afternoon|evening))"
)
_DAY_ONLY = re.compile(_DAY, re.ASCII)


@dataclass(frozen=True)
class MonthDay:
    """A date without a year: the next one."""

    month: int
    day: int


# "yesterday", "today", "tomorrow", "friday", "next friday" or a calendar date
type DayRef = str | date | MonthDay


@dataclass(frozen=True)
class Relative:
    minutes: int


@dataclass(frozen=True)
class ClockTime:
    day: DayRef | None
    hour: int
    minute: int
    meridiem: str | None  # "am", "pm" or None
    padded: bool  # hour written with a leading zero, e.g. 05:30, which reads as 24-hour


@dataclass(frozen=True)
class WordTime:
    """A time in words (noon, tonight): asked again for numbers, never guessed."""

    day: DayRef | None


@dataclass(frozen=True)
class DayOnly:
    day: DayRef


@dataclass(frozen=True)
class BadTime:
    """Looks like a time or date but isn't a valid one."""


type When = Relative | ClockTime | WordTime | DayOnly | BadTime


def _day(match: re.Match[str]) -> DayRef | BadTime | None:
    if match.group("date"):
        try:
            return date.fromisoformat(match.group("date"))
        except ValueError:
            return BadTime()
    if month := match.group("mo1") or match.group("mo2"):
        number = [m[:3] for m in MONTHS].index(month[:3]) + 1
        day_number = int(match.group("d1") or match.group("d2"))
        try:
            if match.group("year"):
                return date(int(match.group("year")), number, day_number)
            date(2000, number, day_number)  # a leap year: 29 February exists
        except ValueError:
            return BadTime()
        return MonthDay(number, day_number)
    day = match.group("day")
    return None if day is None else day.removeprefix("on ")


def parse_when(text: str) -> When | None:
    if _HALF_HOUR.fullmatch(text):
        return Relative(30)
    if m := _RELATIVE.fullmatch(text):
        raw = m.group("n")
        n = 1 if raw in ("a", "an", "one") else int(raw)
        return Relative(n * 60 if m.group("unit").startswith("h") else n)
    for pattern in (_CLOCK_DAY_FIRST, _CLOCK_DAY_LAST):
        if m := pattern.fullmatch(text):
            day = _day(m)
            if isinstance(day, BadTime):
                return day
            mer = m.group("mer")
            meridiem = None if mer is None else ("am" if mer.startswith("a") else "pm")
            hour_text = m.group("h")
            return ClockTime(
                day,
                int(hour_text),
                int(m.group("m") or 0),
                meridiem,
                padded=len(hour_text) == 2 and hour_text.startswith("0"),
            )
    if m := _WORD_TIME.fullmatch(text):
        word_day = _day(m)
        return word_day if isinstance(word_day, BadTime) else WordTime(word_day)
    if m := _DAY_ONLY.fullmatch(text):
        only = _day(m)
        if isinstance(only, BadTime) or only is None:
            return only
        return DayOnly(only)
    return None
