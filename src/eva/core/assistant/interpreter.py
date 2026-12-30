"""Rule interpreter for typed requests (E0).

It turns text into an answer, a clarifying question, a proposal or a control. A proposal is
only a suggestion: the policy engine decides whether it may be offered, and nothing happens
without the owner pressing Approve. Typed words never approve anything.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from enum import StrEnum
from zoneinfo import ZoneInfo

from eva.core.assistant.samples import (
    DEMO_LABEL,
    HELP_TEXT,
    sample_translation,
    unknown_phrase_reply,
)
from eva.core.assistant.timeparse import (
    WEEKDAYS,
    BadTime,
    ClockTime,
    DayOnly,
    DayRef,
    MonthDay,
    Relative,
    When,
    WordTime,
    parse_when,
)
from eva.core.domain.models import ActionProposal
from eva.core.timeutil import utc_iso

MAX_INPUT = 1000


def message_length(text: str) -> int:
    """How long Eva counts a message as: a run of spaces or line breaks is one character."""
    return len(_squeezed(text))


def without_long_gaps(text: str) -> str:
    """At most two empty lines in a row, and no run of more than 200 blanks. The length of a message
    is counted without them, and thousands of them made the rules take minutes."""
    if len(text) <= MAX_INPUT:
        return text
    lines, empty = [], 0
    for line in text.splitlines():
        empty = empty + 1 if not line.strip() else 0
        if empty <= 2:
            lines.append(re.sub(r"[^\S\n]{200,}", " " * 200, line) if line.strip() else "")
    return "\n".join(lines)


def _squeezed(text: str) -> str:
    return " ".join(text.split())


class ControlKind(StrEnum):
    STOP = "stop"
    PAUSE = "pause"
    LOCK = "lock"


class Need(StrEnum):
    MERIDIEM = "meridiem"
    TIME = "time"
    TOMORROW = "tomorrow"


@dataclass(frozen=True)
class Draft:
    """A reminder waiting for one more answer from the owner."""

    what: str
    need: Need
    day: date | None = None
    hour: int | None = None
    minute: int = 0


@dataclass(frozen=True)
class Answer:
    text: str
    label: str | None = None


@dataclass(frozen=True)
class Ask:
    question: str
    draft: Draft


@dataclass(frozen=True)
class Propose:
    proposal: ActionProposal


@dataclass(frozen=True)
class Control:
    kind: ControlKind


@dataclass(frozen=True)
class Unrecognized:
    reply: str


type Interpretation = Answer | Ask | Propose | Control | Unrecognized

EMPTY_REPLY = 'Type a request, or "help" to see what I can do.'
TOO_LONG_REPLY = "That message is too long. Keep it under 1,000 characters."
APPROVAL_REPLY = (
    "Typed messages can't approve anything. Use the Approve button in the approval window."
)
UNRECOGNIZED_REPLY = 'I didn\'t understand that. Type "help" to see what I can do.'
RESUME_REPLY = (
    "Use the Resume button at the top of Eva. Typed messages can pause Eva but not resume it."
)
NEEDS_WHAT_REPLY = "Tell me what to remind you about, like: remind me to call the bank at 5 pm."
TRANSLATE_HINT = 'Try: translate "good morning" to tamil.'
LANGUAGES_REPLY = "I only have sample phrases between English and Tamil."

Q_WHAT_TIME = "What time should I remind you?"
Q_INSTEAD = "What time should I use instead?"
Q_PASSED = "That time has already passed. What time should I use instead?"
Q_NUMBERS = "Please give the time in numbers, like 12 pm or 6:30 pm."
Q_INVALID = "That isn't a valid time. What time should I use?"
Q_UNREADABLE = "I couldn't read that date or time. What time should I use?"
Q_ZERO = "How many minutes from now? Use a number above zero."
Q_GAP = "That time doesn't exist on that day because the clocks change. What time should I use?"

_STOP = frozenset({"stop", "stop everything", "cancel", "never mind", "nevermind", "forget it"})
_PAUSE = frozenset({"pause", "pause everything", "pause eva", "emergency pause"})
# The same in Tamil and Tanglish, and with Eva's name. Whole messages only, not "lock the door".
_ALL = (
    r"(?:(?:eva(?:va|vai| ?va|h)?|everything|yourself|ellaa?th?[ai]+y?u?m?|ellaa?me?|"
    r"ஈவாவை|எல்லாவற்றையும்|எல்லாத்தையும்)\s+)?"
)
_PLEASE = r"(?:pannu|pannunga|pannuda|pannidu|panniko|பண்ணு|பண்ணுங்க|செய்|செய்யுங்க|செய்யவும்)"
_NAME = re.compile(r"^(?:(?:hey|ok|okay|please)\s+)*(?:eva|ஈவா)?[\s,!:]*(?:please\s+)?(?=\S)")
_CONTROLS = (
    ("lock", re.compile(
        rf"lock(?: (?:eva|yourself|now|everything))?|"
        rf"{_ALL}(?:lock {_PLEASE}|லாக் {_PLEASE}|பூட்டு(?:ங்க|ங்கள்)?)")),
    ("pause", re.compile(rf"{_ALL}(?:pause {_PLEASE}|பாஸ் {_PLEASE}|இடைநிறுத்து(?:ங்க|ங்கள்)?)")),
    ("stop", re.compile(
        rf"(?:(?:v[ae]e?ndaa?m?|venaa?m|no|வேண்டாம்|வேணாம்)\W+)?"
        rf"(?:(?:ath?a|adha|athai|adhai|idha|ithai|it|அதை|அத|இதை)\s+)?"
        rf"(?:stop|cancel|ஸ்டாப்|கேன்சல்) {_PLEASE}|"
        rf"(?:v[ae]e?ndaa?m?|no)\W+(?:stop|cancel)(?: (?:it|that|this))?|"
        rf"{_ALL}(?:stop {_PLEASE}|cancel {_PLEASE}|niruthu(?:nga)?|nippaa?tt?u(?:nga)?|"
        rf"po(?:dh|th)um|"
        rf"v[ae]e?ndaa?m|venaa?m|நிறுத்து(?:ங்க|ங்கள்)?|நிப்பாட்டு(?:ங்க)?|போதும்|வேண்டாம்|வேணாம்|"
        rf"ரத்து {_PLEASE})")),
)  # fmt: skip
_POINTERS = frozenset(
    {"it", "this", "that", "adhu", "idhu", "adha", "idha", "அது", "இது", "அதை", "இதை"}
)
_RESUME = frozenset({"resume", "unpause", "resume eva", "resume everything"})
_HELP = frozenset(
    {"help", "what can you do", "commands", "udhavi", "uthavi", "enna panna mudiyum",
     "unnaala enna panna mudiyum", "உதவி", "என்ன செய்ய முடியும்", "உன்னால் என்ன செய்ய முடியும்"}
)  # fmt: skip
_YES = frozenset({"yes", "y", "yes please", "yeah", "yep", "ok", "okay", "sure", "tomorrow"})
_NO = frozenset({"no", "n", "nope", "no thanks"})
_APPROVAL = _YES - {"tomorrow"} | frozenset(
    {"approve", "approved", "i approve", "approve it", "confirm", "confirmed", "go ahead",
     "do it", "accept", "allow", "authorize", "authorise"}
)  # fmt: skip
_MERIDIEM_WORDS = {
    "am": "am", "a.m": "am", "morning": "am", "in the morning": "am",
    "pm": "pm", "p.m": "pm", "afternoon": "pm", "in the afternoon": "pm",
    "evening": "pm", "in the evening": "pm",
}  # fmt: skip
_TWELVE_WORDS = {"noon": "pm", "midday": "pm", "midnight": "am"}
_QUOTES = "\"'“”‘’"
_TRANSLATE = re.compile(r"(?P<phrase>.+?)\s+(?:to|into)\s+(?P<lang>\S+?)[.!?]*", re.I | re.S)
_LANGS = {"tamil": "tamil", "தமிழ்": "tamil", "english": "english", "ஆங்கிலம்": "english"}
_AMBIGUOUS = -1


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold().rstrip(".!?").strip()


def control(text: str) -> ControlKind | None:
    """Stop, pause or lock, said as the whole message."""
    norm = _norm(text)
    for said in (norm, _NAME.sub("", norm)):
        if said in _STOP:
            return ControlKind.STOP
        if said in _PAUSE:
            return ControlKind.PAUSE
        for kind, pattern in _CONTROLS:
            if pattern.fullmatch(said):
                return ControlKind(kind)
    return None


def _fmt(hour: int, minute: int) -> str:
    return f"{hour % 12 or 12}:{minute:02d} {'AM' if hour < 12 else 'PM'}"


def _what(words: list[str]) -> str:
    text = " ".join(words).strip(_QUOTES + " ,")
    return text[0].upper() + text[1:] if text[:1].islower() else text


def _hour24(hour: int, meridiem: str | None, padded: bool) -> int | None:
    if meridiem is not None:
        return None if not 1 <= hour <= 12 else hour % 12 + (12 if meridiem == "pm" else 0)
    if hour > 23:
        return None
    if hour == 0 or hour >= 13 or padded:
        return hour
    return _AMBIGUOUS


def _local(day: date, hour: int, minute: int, zone: ZoneInfo) -> datetime | None:
    """Aware local time, or None if it falls in a daylight-saving gap.

    For a repeated hour the earlier occurrence is used (fold=0).
    """
    naive = datetime.combine(day, time(hour, minute))
    aware = naive.replace(tzinfo=zone)
    if aware.astimezone(UTC).astimezone(zone).replace(tzinfo=None) != naive:
        return None
    return aware


class RuleInterpreter:
    def interpret(
        self, text: str, now: datetime, zone: str, pending: Draft | None
    ) -> Interpretation:
        raw = _squeezed(text)
        if not raw:
            return Answer(EMPTY_REPLY)
        if len(raw) > MAX_INPUT:
            return Answer(TOO_LONG_REPLY)
        norm = _norm(raw)
        said = control(raw)
        if pending is not None and said is None:
            answered = self._answer(norm, pending, now, zone)
            if answered is not None:
                return answered
        if said is not None:
            return Control(said)
        if norm in _APPROVAL:
            return Unrecognized(APPROVAL_REPLY)
        if norm in _HELP:
            return Answer(HELP_TEXT)
        if norm in _RESUME:
            return Answer(RESUME_REPLY)
        head = raw[:10]
        if head.isascii() and head.lower() == "translate ":
            return self._translate(raw[10:])
        if raw[:9].isascii() and raw[:9].lower() == "remind me" and raw[9:10] in ("", " "):
            asked = self._remind(raw[9:], now, zone)
            what = ""
            if isinstance(asked, Propose):
                what = str(asked.proposal.params["text"])
            elif isinstance(asked, Ask):
                what = asked.draft.what
            return Answer(NEEDS_WHAT_REPLY) if what.casefold() in _POINTERS else asked
        return Unrecognized(UNRECOGNIZED_REPLY)

    # -- translation samples -----------------------------------------------------------------

    @staticmethod
    def _translate(rest: str) -> Answer:
        match = _TRANSLATE.fullmatch(rest.strip())
        if match is None:
            return Answer(TRANSLATE_HINT, DEMO_LABEL)
        target = _LANGS.get(match.group("lang").casefold().strip(_QUOTES))
        if target is None:
            return Answer(LANGUAGES_REPLY, DEMO_LABEL)
        result = sample_translation(match.group("phrase"), target)
        return Answer(unknown_phrase_reply() if result is None else result, DEMO_LABEL)

    # -- reminders ---------------------------------------------------------------------------

    def _remind(self, body: str, now: datetime, zone: str) -> Interpretation:
        words = body.strip().rstrip(".!?").split()
        if words and words[0].casefold() in ("to", "about", "that", "of"):
            words = words[1:]
        low = [w.casefold() for w in words]
        if not words or parse_when(" ".join(low)) is not None:
            return Answer(NEEDS_WHAT_REPLY)
        # "tomorrow to call mom at 5 pm": the day comes first, the time (if any) last.
        for k in range(1, min(len(words) - 2, 3) + 1):
            if low[k] == "to" and isinstance(first := parse_when(" ".join(low[:k])), DayOnly):
                return self._remind_on(first, words[k + 1 :], now, zone)
        # "... at 5 pm" (time last), longest time phrase first.
        for k in range(min(len(words) - 1, 8), 0, -1):
            when = parse_when(" ".join(low[-k:]))
            if when is not None:
                return self._resolve(_what(words[:-k]), when, None, now, zone)
        # "at 5 pm to ..." (time first).
        for k in range(1, min(len(words) - 2, 8) + 1):
            if low[k] == "to" and (when := parse_when(" ".join(low[:k]))) is not None:
                return self._resolve(_what(words[k + 1 :]), when, None, now, zone)
        return Ask(Q_WHAT_TIME, Draft(_what(words), Need.TIME))

    def _remind_on(
        self, first: DayOnly, words: list[str], now: datetime, zone: str
    ) -> Interpretation:
        day = day_of(first.day, now, zone)
        for k in range(min(len(words) - 1, 6), 0, -1):
            when = parse_when(" ".join(w.casefold() for w in words[-k:]))
            if isinstance(when, BadTime) or (
                isinstance(when, ClockTime | WordTime) and when.day in (None, first.day)
            ):
                return self._resolve(_what(words[:-k]), when, day, now, zone)
            if when is not None:
                break  # it names another day, or a length of time: ask rather than guess
        return self._resolve(_what(words), first, day, now, zone)

    def _answer(self, norm: str, draft: Draft, now: datetime, zone: str) -> Interpretation | None:
        """Interpret a reply to a clarifying question. None if it isn't an answer to it."""
        if draft.need is Need.TOMORROW and draft.hour is not None:
            if norm in _YES:
                return self._at(draft.what, draft.day, draft.hour, draft.minute, True, now, zone)
            if norm in _NO:
                return Ask(Q_INSTEAD, Draft(draft.what, Need.TIME))
        if draft.need is Need.MERIDIEM and draft.hour is not None:
            meridiem = _MERIDIEM_WORDS.get(norm)
            if draft.hour == 12:
                meridiem = meridiem or _TWELVE_WORDS.get(norm)
            if meridiem is not None:
                ct = ClockTime(None, draft.hour, draft.minute, meridiem, padded=False)
                return self._clock(draft.what, ct, draft.day, now, zone)
        when = parse_when(norm)
        if when is None and norm[:1].isdigit():
            when = parse_when("at " + norm)
        if when is None:
            return None
        return self._resolve(draft.what, when, draft.day, now, zone)

    def _resolve(
        self, what: str, when: When, draft_day: date | None, now: datetime, zone: str
    ) -> Interpretation:
        match when:
            case Relative(minutes=minutes):
                if minutes <= 0:
                    return Ask(Q_ZERO, Draft(what, Need.TIME))
                return _propose(what, now + timedelta(minutes=minutes), zone)
            case BadTime():
                return Ask(Q_UNREADABLE, Draft(what, Need.TIME, day=draft_day))
            case WordTime(day=ref):
                day = draft_day if ref is None else day_of(ref, now, zone)
                return Ask(Q_NUMBERS, Draft(what, Need.TIME, day=day))
            case DayOnly(day=ref):
                day = day_of(ref, now, zone)
                return Ask(f"What time {_day_phrase(ref, day)}?", Draft(what, Need.TIME, day=day))
            case ClockTime():
                return self._clock(what, when, draft_day, now, zone)

    def _clock(
        self, what: str, ct: ClockTime, draft_day: date | None, now: datetime, zone: str
    ) -> Interpretation:
        day = draft_day if ct.day is None else day_of(ct.day, now, zone)
        hour = _hour24(ct.hour, ct.meridiem, ct.padded)
        if hour is None or ct.minute > 59:
            return Ask(Q_INVALID, Draft(what, Need.TIME, day=day))
        if hour == _AMBIGUOUS:
            label = str(ct.hour) if ct.minute == 0 else f"{ct.hour}:{ct.minute:02d}"
            question = (
                f"{label} PM (noon) or {label} AM (midnight)?"
                if ct.hour == 12
                else f"{label} AM or {label} PM?"
            )
            draft = Draft(what, Need.MERIDIEM, day=day, hour=ct.hour, minute=ct.minute)
            return Ask(question, draft)
        return self._at(what, day, hour, ct.minute, day is not None, now, zone)

    @staticmethod
    def _at(
        what: str,
        day: date | None,
        hour: int,
        minute: int,
        explicit_day: bool,
        now: datetime,
        zone: str,
    ) -> Interpretation:
        zi = ZoneInfo(zone)
        local_now = now.astimezone(zi)
        target_day = day or local_now.date()
        local = _local(target_day, hour, minute, zi)
        if local is None:
            return Ask(Q_GAP, Draft(what, Need.TIME, day=target_day))
        if local > local_now:
            return _propose(what, local.astimezone(UTC), zone)
        if explicit_day:
            return Ask(Q_PASSED, Draft(what, Need.TIME))
        shown = _fmt(hour, minute)
        tomorrow = target_day + timedelta(days=1)
        return Ask(
            f"{shown} has already passed today. Remind you tomorrow at {shown}?",
            Draft(what, Need.TOMORROW, day=tomorrow, hour=hour, minute=minute),
        )


def day_of(ref: DayRef, now: datetime, zone: str) -> date:
    if isinstance(ref, date):
        return ref
    today = now.astimezone(ZoneInfo(zone)).date()
    if isinstance(ref, MonthDay):
        for year in range(today.year, today.year + 9):  # 29 February can be eight years away
            with contextlib.suppress(ValueError):
                if (found := date(year, ref.month, ref.day)) >= today:
                    return found
        return today
    if ref == "yesterday":
        return today - timedelta(days=1)
    name = ref.removeprefix("next ")
    if name in WEEKDAYS:  # today counts, unless "next" was said; the approval names the date
        ahead = (WEEKDAYS.index(name) - today.weekday()) % 7
        return today + timedelta(days=ahead or (7 if ref != name else 0))
    return today + timedelta(days=1) if ref == "tomorrow" else today


def _day_phrase(ref: DayRef, day: date) -> str:
    if isinstance(ref, str) and ref in ("today", "tomorrow"):
        return ref
    return f"on {day.day} {day:%b %Y}"


def _propose(what: str, due: datetime, zone: str) -> Propose:
    return Propose(
        ActionProposal(
            "reminder.create", 1, {"text": what, "due_at_utc": utc_iso(due), "zone": zone}
        )
    )
