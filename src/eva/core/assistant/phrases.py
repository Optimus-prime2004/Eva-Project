"""Reminders asked for in Tamil, in Tanglish, or in looser English, put into the plain form that
the rule interpreter reads: "remind me to <what> tomorrow at 8:00 am".

Only words for days, times and "remind" are recognised; everything else is kept as typed, and is
shown in the approval window. Anything unclear stays unclear, so the interpreter asks.
"""

from __future__ import annotations

import re

from eva.core.assistant.timeparse import MONTHS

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
_YESTERDAY = re.compile(
    r"ne(?:t|th|tr|tt)h?u(?:k+[ui]?)?|nethi?k+u|yesterday|நேற்று|நேத்து|நேற்றைக்கு", re.I
)
_ARTICLES = frozenset({"a", "an", "the", "me"})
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
_HALF = re.compile(r"araa?i?|half|அரை|அர", re.I)
_NEXT = re.compile(r"next|adutha|அடுத்த", re.I)
# Said after a day: "friday ku", "வெள்ளிக்கிழமை அன்று".
_ON_DAY = re.compile(r"ku|kku|annaikku|annikku|andru|anru|அன்று|அன்னைக்கு", re.I)
_KIZHAMAI = r"\s*(?:ki(?:zh|l|z)amai)(?:k+[ui]?)?"
_KIZHAMAI_TA = r"(?:க்)?\s*கிழமை\S*"
_WEEKDAYS = (
    ("monday", re.compile(rf"monday|thingal(?:{_KIZHAMAI})?|திங்கட்?(?:ள்)?(?:{_KIZHAMAI_TA})?", re.I)),
    ("tuesday", re.compile(rf"tuesday|sevvaa?i(?:{_KIZHAMAI})?|செவ்வாய்(?:{_KIZHAMAI_TA})?", re.I)),
    ("wednesday", re.compile(rf"wednesday|[bp]u(?:dh|th)an(?:{_KIZHAMAI})?|புதன்(?:{_KIZHAMAI_TA})?", re.I)),
    ("thursday", re.compile(rf"thursday|v(?:i|y)y?aa?(?:zh|l)a[nk]?(?:{_KIZHAMAI})?|வியாழ(?:ன்)?(?:{_KIZHAMAI_TA})?", re.I)),
    ("friday", re.compile(rf"friday|velli(?:{_KIZHAMAI})?|வெள்ளி(?:{_KIZHAMAI_TA})?", re.I)),
    ("saturday", re.compile(rf"saturday|sani(?:{_KIZHAMAI})?|சனி(?:{_KIZHAMAI_TA})?", re.I)),
    ("sunday", re.compile(rf"sunday|(?:ny|gn|nj)aa?yi?(?:r|tr|ttr)[ui]k?(?:{_KIZHAMAI})?|ஞாயிறு|ஞாயிற்று{_KIZHAMAI_TA}", re.I)),
)  # fmt: skip
_MONTHS_TA = ("ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்",
              "அக்டோபர்", "நவம்பர்", "டிசம்பர்")  # fmt: skip
_DAY_NUMBER = re.compile(r"(\d{1,2})(?:st|nd|rd|th|ஆம்)?", re.I)
_CLOCK = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?(am|pm|a\.m\.?|p\.m\.?)?", re.I)
_MERIDIEM = re.compile(r"(a|p)\.?m\.?", re.I)
_SKIP = frozenset({"at", "on", "in", "by"})


def _month(word: str) -> str | None:
    """The English month, with any ending taken off: "டிசம்பர்", "december"."""
    low = word.casefold()
    for index, name in enumerate(MONTHS):
        tamil = _MONTHS_TA[index]
        if low in (name, name[:3]) or word == tamil or (len(tamil) > 2 and word.startswith(tamil)):
            return name
    return None


# "calculator open பண்ணு", "bread list ல போடு": Tanglish in both scripts at once. The small Tamil
# words right after an English one are read as if typed in English letters; nothing else changes.
_SMALL = {
    "பண்ணு": "pannu", "பண்ணுங்க": "pannunga", "பண்ண": "panna", "பண்ணிடு": "pannidu",
    "காட்டு": "kaattu", "சொல்லு": "sollu", "போடு": "podu", "தேடு": "thedu", "வை": "vai",
    "அனுப்பு": "anuppu", "எழுது": "ezhudhu", "எழுதி": "ezhudhi", "குடு": "kudu", "எடு": "edu",
    "எடுத்துக்கோ": "eduthuko", "ஆ": "ah", "ஐ": "ah", "ல": "la", "க்கு": "ku", "னு": "nu", "என்ன": "enna",
    "வேண்டாம்": "vendam", "வேணாம்": "venam", "எப்படி": "eppadi", "சேர்": "add", "திற": "open pannu",
}  # fmt: skip
_AFTER_ENGLISH = re.compile(
    r"(?<=[A-Za-z0-9])(\s+|(?=[\u0b80-\u0bff]))([\u0b80-\u0bff]+)(?=[\s.,!?:]|$)"
)


def in_one_script(text: str) -> str:
    def small(match: re.Match[str]) -> str:
        said = _SMALL.get(match[2])
        return match[0] if said is None else f" {said}"

    for _ in range(4):  # "list ல போடு": the second word follows the first
        again = _AFTER_ENGLISH.sub(small, text)
        if again == text:
            break
        text = again
    return text


# Not wanting something done: "don't remind me", "alarm vaika vendam", "திறக்க வேண்டாம்".
_ASKED = (
    r"(?:remind|open|launch|start|lock|pause|set|schedule|send|e-?mail|text|message|book|"
    r"save|note|wake|run|alarm)"
)
_REFUSED = (
    re.compile(
        r"^(?:please |eva,? )*(?:don'?t|do not|never|no need to|(?:you )?(?:don'?t|do not) (?:have|need) to)"
        rf" {_ASKED}\b(?!.*\b{_ASKED} me\b)[^?.!,;]*$",
        re.I,
    ),
    re.compile(
        r"^(?:please |eva,? )*i (?:don'?t|do not) (?:want|need) (?:(?:a|an|any|the) (?:reminder|alarm)|"
        rf"(?:you )?to (?:be reminded|{_ASKED}))\b[^?.!,;]*$",
        re.I,
    ),
    re.compile(
        rf"(?:\bpanna|\bseiya|{_ASKED}\w*|\bvaik+a|\bpoda|\banuppa|\bthirak+a|திறக்க|நினைவூட்ட|"
        r"பண்ண|செய்ய|வைக்க|அனுப்ப|பூட்ட|நிறுத்த|அழைக்க|அலாரம்|நினைவூட்டல்)"
        r"\s+(?:v[ae]e?ndaa?m|venaa?m|வேண்டாம்|வேணாம்)(?: (?:da|di|pa|eva))?$",
        re.I,
    ),
    re.compile(
        r"\b(?:pann?aa?dh?[ae]y?|thirak+aadh?[ae]y?|vaik+aadh?[ae]y?|anuppaadh?[ae]y?)$|"
        r"(?:பண்ணாதே|செய்யாதே|திறக்காதே|பூட்டாதே|வைக்காதே|அனுப்பாதே|நினைவூட்டாதே)$",
        re.I,
    ),
)


def refused(text: str) -> bool:
    """Whether the owner asks for something not to be done."""
    said = _squeeze(text).replace("\u2019", "'").rstrip(".! ")
    said = re.sub(r",\s*eva$", "", said, flags=re.I)
    if re.match(r"never \w+ (?!me\b|it\b|this\b|that\b|the\b|my\b)", said, re.I):
        return False  # "never save passwords in plain text": a rule somebody talks about
    return len(said) <= 160 and any(p.search(said) for p in _REFUSED)


# "Don't ..." and more after it: "don't remind me at 5 pm, remind me at 6 pm". What belongs to the
# refusal can't be told apart safely, so none of it may become something to approve.
_NO = r"(?:don'?t|do not|dont|never|no need (?:to|for)|not)"
_REFUSING = (
    re.compile(
        rf"^(?:please |eva,? |ok(?:ay)?,? |no,? )*{_NO}\s+(?:ever\s+)?"
        r"(?!(?:you )?(?:ever )?(?:let (?:me|us) )?(?:forget|miss|mind)\b)",
        re.I,
    ),
    re.compile(
        r"^(?:please |eva,? |no,? )*(?:i|you|we) (?:don'?t|do not|dont|no longer) "
        rf"(?:(?:want|need|have|like)\b(?=.{{0,40}}\b(?:reminders?|alarms?|{_ASKED})\b)|{_ASKED}\b)",
        re.I,
    ),
    re.compile(
        rf"^(?!remind |add |note|task|make a |take a |create ).*\b(?:don'?t|do not|dont|never) "
        rf"(?:you )?(?:ever )?{_ASKED}\b",
        re.I,
    ),
    re.compile(
        rf"(?:\bpanna|\bseiya|{_ASKED}\w*|\bvaik+a|\bpoda|\banuppa|\bthirak+a|திறக்க|நினைவூட்ட|"
        r"பண்ண|செய்ய|வைக்க|அனுப்ப|பூட்ட|நிறுத்த|அழைக்க|அலாரம்|நினைவூட்டல்)"
        r"\s+(?:v[ae]e?ndaa?m|venaa?m|வேண்டாம்|வேணாம்)(?=\s*(?:[,.;!]|$)|\s+(?:da|di|pa|eva)\b)|"
        r"\b(?:pann?aa?dh?[ae]y?|thirak+aadh?[ae]y?|vaik+aadh?[ae]y?|anuppaadh?[ae]y?)\b|"
        r"(?:பண்ணாதே|செய்யாதே|திறக்காதே|பூட்டாதே|வைக்காதே|அனுப்பாதே|நினைவூட்டாதே)",
        re.I,
    ),
)


def refusing(text: str) -> bool:
    """Whether the owner refuses something, whatever else they say with it."""
    said = _squeeze(text).replace("\u2019", "'")
    return refused(text) or any(p.search(said) for p in _REFUSING)


# "set a reminder for 5 pm to call mum", "reminder: call mum at 5 pm"
_SET = re.compile(
    r"(?:set|create|make|add|put|give me|i need|i want)\s+(?:me\s+)?(?:a|an|one|the)?\s*reminder\b[\s:,-]*"
    r"(?:to|for|about|that says)?\s*(?P<rest>.*)",
    re.I | re.S,
)
_LABEL = re.compile(r"reminder\s*[:,-]\s*(?P<rest>.+)", re.I | re.S)
_ALARM = re.compile(
    r"(?:set|create|make|put|add)\s+(?:me\s+)?(?:an?|the|my)?\s*alarm\b\s*(?:for|to)?\s*(?P<rest>.*)",
    re.I | re.S,
)
_WAKE = re.compile(r"wake me(?: up)?\b\s*(?P<rest>.*)", re.I | re.S)
_ALARM_WORD = re.compile(r"alarm|அலாரம்", re.I)
_WAKE_WORD = re.compile(r"ezhup+i?|elup+i?|எழுப்பு|எழுப்பி", re.I)
_ALARM_FILLERS = frozenset("ah vidu vidunga vei vechidu on விடு விடுங்க செட் போடு".split())
_TELL = re.compile(
    r"(?P<rest>.+?)\s+(?:marak+aa?ma?l?u?|மறக்காம(?:ல்)?)\s+(?:sollu\w*|சொல்லு\S*|சொல்)", re.I | re.S
)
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
        if (used := self._date(words, i, word, after)) or (used := self._half(word, after)):
            return used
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
                used = 1 + bool(said or _OCLOCK.fullmatch(after[0]))
                return used + bool(_ON_DAY.fullmatch(after[used - 1]))  # "5 pm ku"
        part_of_day = any(p.fullmatch(word) for p in (_MORNING, _LATER, _NIGHT))
        if part_of_day and not _beside_a_time(words, i):  # "the morning meeting"
            self.rest.append(words[i])
            return 1
        for pattern, name, value in (
            (_YESTERDAY, "day", "yesterday"),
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

    def _date(self, words: list[str], i: int, word: str, after: list[str]) -> int:
        """A weekday or a date. A weekday counts only beside a time: "the Friday report"."""
        if self.day:
            return 0
        used, day = 0, ""
        number = _DAY_NUMBER.fullmatch(word)
        if number and (month := _month(after[0])):
            used, day = 2, f"on {number.group(1)} {month}"
        elif (month := _month(word)) and (number := _DAY_NUMBER.fullmatch(after[0])):
            if not _OCLOCK.fullmatch(after[1]):
                used, day = 2, f"on {number.group(1)} {month}"
        else:
            for name, pattern in _WEEKDAYS:
                for length in (2, 1):  # "velli kizhamai" is two words
                    said = " ".join([word, *after][:length]).strip()
                    if pattern.fullmatch(said) and _beside_a_time(words, i, length):
                        follows = i > 0 and _NEXT.fullmatch(words[i - 1])
                        if follows and self.rest:
                            self.rest.pop()
                        used, day = (
                            min(length, len(said.split())),
                            ("next " if follows else "") + name,
                        )
                        break
                if used:
                    break
        if used:
            self.day = day
            used += bool(_ON_DAY.fullmatch([word, *after, ""][used]))
        return used

    def _half(self, word: str, after: list[str]) -> int:
        """ "half an hour", "arai mani nerathil"."""
        if self.relative or not _HALF.fullmatch(word):
            return 0
        used = 0
        if after[0].casefold() == "an" and _HOURS.fullmatch(after[1]):
            used = 3
        elif _HOURS.fullmatch(after[0]):
            used = 2
        elif re.fullmatch(r"(?:mani|மணி) ?(?:ner|நேர)\S*", f"{after[0]} {after[1]}", re.I):
            used = 3
        if not used:
            return 0
        self.relative = "in half an hour"
        return used + bool(used < 4 and _AFTER.fullmatch(after[used - 1]))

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


def _beside_a_time(words: list[str], i: int, length: int = 1) -> bool:
    """Whether "morning" at ``i`` says when: it ends the words, or stands next to a day or time."""
    near = [w.strip(".,!?\"'“”") for w in words]
    rest = near[i + length : i + length + 3]
    after = [w for w in rest if w.casefold() not in _SKIP and not _ON_DAY.fullmatch(w)][:1]
    before = [w for w in near[max(0, i - 3) : i] if w.casefold() not in (*_SKIP, "the")][-1:]
    times = (_CLOCK, _OCLOCK, _TODAY, _TOMORROW, _MERIDIEM, _MORNING, _LATER, _NIGHT)
    return not after or any(p.fullmatch(w) for p in times for w in (*after, *before))


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def reminder_in_english(text: str) -> str | None:
    """A looser reminder in the interpreter's form, or None if this isn't one."""
    text = _squeeze(text).rstrip(".!? ")
    for pattern in (_SET, _LABEL, _FORGET):
        if match := pattern.fullmatch(text):
            return _form(match.group("rest").split(), plain=True)
    for pattern, name in ((_ALARM, "alarm"), (_WAKE, "wake up")):
        if match := pattern.fullmatch(text):
            return _form(match.group("rest").split(), name, plain=True)
    if match := _TELL.fullmatch(text):
        return _form(match.group("rest").split())
    words = text.split()
    for word, name in ((_ALARM_WORD, "alarm"), (_WAKE_WORD, "wake up")):
        if any(word.fullmatch(w) for w in words):
            left = [w for w in words if not word.fullmatch(w)]
            return _form([w for w in left if w.casefold() not in _ALARM_FILLERS], name)
    kept = [w for w in words if not _REMIND_WORD.fullmatch(w.strip(".,!?"))]
    if len(kept) == len(words):
        return None
    if "remind me" in text.casefold():  # looser words around a plain request
        head, _, tail = text.partition(text[text.casefold().index("remind me") :][:9])
        rest = tail.split()
        if rest[:1] and rest[0].casefold() in ("to", "about", "that"):
            rest = rest[1:]
        return _form([*rest, *_Times(head.split()).phrase().split()])
    return _form(kept)


def without_time(text: str) -> tuple[str, str]:
    """What the words say apart from a day or time, and that day or time as the rules read it."""
    times = _Times(_squeeze(text).rstrip(".!? ").split())
    rest = times.rest
    while times.found and rest and rest[-1].casefold() in _SKIP:
        rest.pop()
    return " ".join(rest), times.phrase()


def _form(words: list[str], unnamed: str = "", *, plain: bool = False) -> str:
    """``plain``: English words, whose articles stay."""
    times = _Times(words)
    fillers = _FILLERS - _ARTICLES if plain else _FILLERS
    rest = [w for w in times.rest if w.strip(".,!?").casefold() not in fillers]
    when = times.phrase()
    if times.found:  # words that only led to the time: "at", "on"
        while rest and rest[-1].casefold() in _SKIP:
            rest.pop()
        while rest and rest[0].casefold() in (*_SKIP, "to", "for"):
            rest.pop(0)
    what = " ".join(rest).strip(" ,.-") or unnamed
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
