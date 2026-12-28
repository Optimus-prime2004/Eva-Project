"""Reminders asked for in Tamil, in Tanglish, or in looser English, put into the plain form that
the rule interpreter reads: "remind me to <what> tomorrow at 8:00 am".

Only words for days, times and "remind" are recognised; everything else is kept as typed, and is
shown in the approval window. Anything unclear stays unclear, so the interpreter asks.
"""

from __future__ import annotations

import re

_REMIND_WORD = re.compile(
    r"(?:gn|ny|nj)[aiy]*bagam?\w*|remind(?:er|um)?|ஞாபக\S*|நினைவூட்ட\S*|நினைவு\S*", re.I
)
_FILLERS = frozenset(
    """
    paduthu paduthunga padutha paduthuda paduthanum pannu pannunga panni pannuda podu podunga vai
    vainga veinga set sollu sollunga kudu enakku enaku ennai enna's naa nu nnu endru enru endu eva
    konjam please pls oru me a an the ஈவா எனக்கு என்னை என்று னு ஒரு கொஞ்சம் படுத்து படுத்துங்க
    பண்ணு பண்ணுங்க வை வைக்கவும் செய் சொல்லு
    """.split()
)
_TODAY = re.compile(r"inn?[aiy]+k+u?i?|today|இன்று|இன்னைக்கு|இன்றைக்கு", re.I)
_TOMORROW = re.compile(r"naa?lai?k+[ui]?|naa?la[iy]|naalaki|tomorrow|tmrw?|நாளைக்கு|நாளை", re.I)
_MORNING = re.compile(r"kaa?lai(?:y?i?la|yil)?|morning|காலை(?:யில்|ல)?", re.I)
_LATER = re.compile(
    r"maa?lai(?:y?i?la|yil)?|saa?ya[nr]\w*|madhi?yam\w*|mathi?yam\w*|evening|afternoon|"
    r"மாலை(?:யில்|ல)?|சாயங்கால\S*|மதிய\S*|மத்தியான\S*",
    re.I,
)
_NIGHT = re.compile(r"raa?th?iri(?:y?i?la)?|night|இரவு|ராத்திரி\S*|நைட்", re.I)
_OCLOCK = re.compile(r"mani(?:k+[ui]?|ki)?|மணி(?:க்கு)?|o'?clock", re.I)
_MINUTES = re.compile(r"nimi(?:sh|d)a\w*|minutes?|mins?|நிமிட\S*|நிமிஷ\S*", re.I)
_HOURS = re.compile(r"mani ?neram|hours?|hrs?|மணிநேர\S*", re.I)
_AFTER = re.compile(r"kazhi(?:ch|th)\S*|kali(?:ch|th)\S*|apparam|aprom|la|later|கழித்து|பிறகு", re.I)
_CLOCK = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?(am|pm|a\.m\.?|p\.m\.?)?", re.I)
_MERIDIEM = re.compile(r"(a|p)\.?m\.?", re.I)
_SKIP = frozenset({"at", "on", "in", "by"})

# "set a reminder for 5 pm to call mum", "reminder: call mum at 5 pm"
_SET = re.compile(
    r"(?:set|create|make|add|put|give me)\s+(?:me\s+)?(?:a|an|one|the)?\s*reminder\b[\s:,-]*"
    r"(?:to|for|about|that says)?\s*(?P<rest>.*)",
    re.I | re.S,
)
_LABEL = re.compile(r"reminder\s*[:,-]\s*(?P<rest>.+)", re.I | re.S)
_FORGET = re.compile(
    r"(?:remember to|(?:don'?t|do not) (?:let me )?forget (?:to|about)) (?P<rest>.+)", re.I | re.S
)


class _Times:
    """What the words say about when, and the words that are left."""

    def __init__(self, words: list[str]) -> None:
        self.day = self.meridiem = self.clock = self.relative = ""
        self.night = False
        self.rest: list[str] = []
        index = 0
        while index < len(words):
            index += self._take(words, index)

    @property
    def found(self) -> bool:
        return bool(self.day or self.meridiem or self.clock or self.relative or self.night)

    def _take(self, words: list[str], i: int) -> int:
        """Use the word at ``i``, and those that go with it. Returns how many were used."""
        word = words[i].strip(".,!?\"'“”")
        after = [w.strip(".,!?\"'“”") for w in words[i + 1 : i + 4]] + ["", "", ""]
        if match := _CLOCK.fullmatch(word):
            hour, minute, mer = match.groups()
            pair = f"{after[0]} {after[1]}"
            if minute is None and mer is None and not self.relative:
                if _HOURS.fullmatch(pair) or _HOURS.fullmatch(after[0]):
                    used = 2 if _HOURS.fullmatch(after[0]) else 3
                    self.relative = f"in {hour} hours"
                    return used + bool(_AFTER.fullmatch(after[used - 1]))
                if _MINUTES.fullmatch(after[0]):
                    self.relative = f"in {hour} minutes"
                    return 2 + bool(_AFTER.fullmatch(after[1]))
            said = _MERIDIEM.fullmatch(after[0])
            plain = i > 0 and words[i - 1].casefold() == "at" and int(hour) <= 12
            if plain and after[0] and not _Times([after[0]]).found:
                plain = False  # "look at 8 houses"
            if (minute or mer or said or plain or _OCLOCK.fullmatch(after[0])) and not self.clock:
                self.clock = f"{hour}:{minute or '00'}"
                if mer or said:
                    self.meridiem = (mer or after[0])[0].lower() + "m"
                return 1 + bool(said or _OCLOCK.fullmatch(after[0]))
        part_of_day = any(p.fullmatch(word) for p in (_MORNING, _LATER, _NIGHT))
        if part_of_day and not _beside_a_time(words, i):  # "the morning meeting"
            self.rest.append(words[i])
            return 1
        for pattern, name, value in (
            (_TODAY, "day", "today"),
            (_TOMORROW, "day", "tomorrow"),
            (_MORNING, "meridiem", "am"),
            (_LATER, "meridiem", "pm"),
        ):
            if pattern.fullmatch(word):
                if not getattr(self, name):
                    setattr(self, name, value)
                return 1
        if _NIGHT.fullmatch(word):
            self.night = True
            return 1
        self.rest.append(words[i])
        return 1

    def phrase(self) -> str:
        """As the interpreter reads it: "tomorrow at 8:00 am"."""
        if self.relative:
            return self.relative
        meridiem = self.meridiem
        if not meridiem and self.night and self.clock:
            hour = int(self.clock.split(":")[0])
            meridiem = "pm" if 6 <= hour <= 11 else ""  # 12 or 2 "at night" could be either day
        clock = f"at {self.clock} {meridiem}".strip() if self.clock else ""
        return f"{self.day} {clock}".strip()


def _beside_a_time(words: list[str], i: int) -> bool:
    """Whether "morning" at ``i`` says when: it ends the words, or stands next to a day or time."""
    near = [w.strip(".,!?\"'“”") for w in words]
    after = [w for w in near[i + 1 : i + 3] if w.casefold() not in _SKIP][:1]
    before = [w for w in near[max(0, i - 3) : i] if w.casefold() not in (*_SKIP, "the")][-1:]
    times = (_CLOCK, _OCLOCK, _TODAY, _TOMORROW, _MERIDIEM)
    return not after or any(p.fullmatch(w) for p in times for w in (*after, *before))


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def reminder_in_english(text: str) -> str | None:
    """A looser reminder in the interpreter's form, or None if this isn't one."""
    text = _squeeze(text).rstrip(".!? ")
    for pattern in (_SET, _LABEL, _FORGET):
        if match := pattern.fullmatch(text):
            return _form(match.group("rest").split())
    words = text.split()
    kept = [w for w in words if not _REMIND_WORD.fullmatch(w.strip(".,!?"))]
    if len(kept) == len(words):
        return None
    if "remind me" in text.casefold():  # looser words around a plain request
        head, _, tail = text.partition(text[text.casefold().index("remind me") :][:9])
        rest = tail.split()
        if rest[:1] and rest[0].casefold() in ("to", "about", "that"):
            rest = rest[1:]
        return _form([*rest, *(w for w in head.split() if _is_time(w))])
    return _form(kept)


def without_time(text: str) -> tuple[str, str]:
    """What the words say apart from a day or time, and that day or time as the rules read it."""
    times = _Times(_squeeze(text).rstrip(".!? ").split())
    rest = times.rest
    while times.found and rest and rest[-1].casefold() in _SKIP:
        rest.pop()
    return " ".join(rest), times.phrase()


def _is_time(word: str) -> bool:
    return _Times([word]).found


def _form(words: list[str]) -> str:
    times = _Times(words)
    rest = [w for w in times.rest if w.strip(".,!?").casefold() not in _FILLERS]
    when = times.phrase()
    if times.found:  # words that only led to the time: "at", "on"
        while rest and rest[-1].casefold() in _SKIP:
            rest.pop()
        while rest and rest[0].casefold() in (*_SKIP, "to", "for"):
            rest.pop(0)
    what = " ".join(rest).strip(" ,.-")
    return _squeeze(f"remind me to {what} {when}") if what else _squeeze(f"remind me {when}")


def answer_in_english(text: str) -> str | None:
    """An answer to "what time?" in Tamil or Tanglish: "naalaiku kaalai 8 mani" as "tomorrow at
    8:00 am". None if it isn't one."""
    times = _Times(_squeeze(text).split())
    if times.rest or not times.found:
        return None
    if times.meridiem and not (times.clock or times.day or times.relative):
        return times.meridiem
    return times.phrase() or None
