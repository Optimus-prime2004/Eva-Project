"""What can be said to Eva in Tamil and Tanglish, as patterns the recogniser listens for.

The Tamil recogniser writes English words by ear and often wrong, so guessing from its text comes
too late. Here it is told beforehand which sentences there are: Eva's commands, with the programs
on this PC, and beside them "anything else". Only a sentence that sounds more like a command than
like anything else becomes one, and then in words Eva's ordinary rules read. Nothing is decided
here: whatever changes something still shows its details and waits for the approval.

A pattern is made of words, (one|or another), an optional part? and {slots}. Words in English
letters are turned into the ways they are written in Tamil letters. ``{...}`` in the meaning is
filled with what was said there. A meaning of "" is a refusal or something Eva must not guess: the
sentence is then left as it was heard.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field

_DO = "(பண்ணு|பண்ண|பண்ணுங்க|பண்ணிடு|பண்ணிரு|பன்யூ|பண்ணேன்|பண்ணி (குடு|கொடு|விடு|வை|தா))"
_THIRA = ("(திற|தொற|தெற|திறங்க|தொறங்க|திறக்கவும்|(திறந்து|தொறந்து|தெறந்து) (வை|விடு|காட்டு|குடு)|"
          "திறக்கணும்|தொறக்கணும்|திறக்கனும்)")  # fmt: skip
_AH = "(ஆ|அ|ஐ|ஏ)?"
_BIT = "(கொஞ்சம்|கொஞ்சோ)?"
_FOR_ME = "(எனக்கு|இப்போ|கொஞ்சம்|ஈவா)?"
_SHOW = "(காட்டு|காட்டுங்க|காட்டவும்|சொல்லு|சொல்லுங்க|சொல்|open பண்ணு|படி|என்ன)"
_VOLUME = "(volume|sound|சத்தம்|சத்தத்தை|சத்தத்த|ஒலி|ஒலியை)"
_LIGHT = "((screen)? brightness|வெளிச்சம்|வெளிச்சத்தை|வெளிச்சத்த)"
_MORE = ("(கூட்டு|கூட்டுங்க|கூட்டிடு|கூட்டவும்|கூட்டணும்|ஏத்து|ஏத்திடு|ஏத்துங்க|ஏற்று|(ஜாஸ்தி|அதிகம்|"
         "increase|raise) பண்ணு|அதிகமாக்கு|அதிகப்படுத்து)")  # fmt: skip
_LESS = ("(குறை|கொற|குறைச்சிடு|கொறச்சிடு|குறைச்சுடு|கொறச்சுடு|குறைங்க|கொறைங்க|குறைக்கவும்|குறைக்கணும்|"
         "கொறைக்கணும்|(கம்மி|reduce|decrease|low) பண்ணு)")  # fmt: skip
_SONG = "(பாட்டு|பாட்டை|பாட்ட|song|music|video)"
_NO = "(வேண்டாம்|வேணாம்|வேண்டா|வேணா)"
_NOT = "(பண்ணாதே|பண்ணாத|பண்ணாதீங்க|பண்ண வேண்டாம்|பண்ண வேணாம்|திறக்காதே|தொறக்காத|திறக்க வேண்டாம்|செய்யாதே)"
_IN = "(ல|லே|இல்|யில்)"
_LOOK = ("(search பண்ணு|search பண்ணுங்க|search பண்ணி (காட்டு|குடு|சொல்லு)|தேடு|தேடுங்க|தேடி (குடு|காட்டு)|"
         "பாரு|find பண்ணு)")  # fmt: skip
_REMIND = ("(remind (பண்ணு|பண்ண|பண்ணுங்க|பண்ணிடு|பன்யூ)|(என்று|ன்னு|னு)? reminder (வை|போடு|வைங்க|set பண்ணு)|"
           "நினைவூட்டு|நினைவூட்டவும்|நினைவு படுத்து|(ஞாபகம்|ஞாபக|நியாபகம்) படுத்து|(ஞாபகம்|நியாபகம்) படுத்துங்க)")  # fmt: skip
_DAY = "({day}|{weekday})"
_PART = "{part}"
_HOUR = "({hour} மணிக்கு|{hour} மணி {minute} க்கு|{hour} (o'clock)? க்கு)"
_IN_A_WHILE = "((இன்னும்)? {count} (நிமிஷத்துல|நிமிஷத்தில்|நிமிடத்தில்|minutes ல|நிமிஷம் கழிச்சு))"
_HOURS = "((இன்னும்)? {count} மணி (நேரத்துல|நேரத்தில்|நேரம் கழிச்சு))"
_LIST = "((to do)? list|task list|task|tasks)"
_HOW_MUCH = "(எவ்வளவு|எவ்ளோ|எவ்வளோ|எத்தனை)"
_IS = "(இருக்கு|இருக்கிறது|இருக்குன்னு சொல்லு|இருக்கும்|உள்ளது)"
_WORK = "(வேலை|வேலைகள்|work|task|tasks)"

_PATTERNS: tuple[tuple[str, str], ...] = (
    # programs
    (f"{_FOR_ME} {{app}} {_AH} {_BIT} (open|start|launch) {_DO}", "open {app}"),
    (f"{_FOR_ME} {{app}} {_AH} {_BIT} {_THIRA}", "open {app}"),
    ("open {app}", "open {app}"),
    (f"{{app}} (window)? {_AH} (close {_DO}|மூடு|மூடிடு|மூடவும்)", "close {app}"),
    (f"{{app}} (window)? {_AH} minimise {_DO}", "minimise {app}"),
    (f"{{app}} (window)? {_AH} (restore|maximise) {_DO}", "restore {app}"),
    ("{app} (க்கு|window க்கு) (போ|மாறு|switch பண்ணு)", "switch to {app}"),
    (f"{{app}} {_AH} (open|start|close)? ({_NO}|{_NOT})", ""),
    # sound and light
    (f"{_BIT} {_VOLUME} {_AH} {_BIT} {_MORE}", "volume up"),
    (f"{_BIT} {_VOLUME} {_AH} {_BIT} {_LESS}", "volume down"),
    (f"{_VOLUME} {_AH} {{percent}} (percent)? (க்கு)? (வை|மாத்து|மாற்று|set பண்ணு|பண்ணு)",
     "set the volume to {percent}"),
    (f"({_VOLUME} {_AH})? (mute|off) {_DO}", "mute the sound"),
    (f"({_VOLUME} {_AH})? (unmute|on) {_DO}", "unmute the sound"),
    ("mute (ஆ|அ|ஐ)? (எடுத்துடு|எடு)", "unmute the sound"),
    (f"{_BIT} {_LIGHT} {_AH} {_BIT} {_MORE}", "brightness up"),
    (f"{_BIT} {_LIGHT} {_AH} {_BIT} {_LESS}", "brightness down"),
    (f"{_LIGHT} {_AH} {{percent}} (percent)? (க்கு)? (வை|மாத்து|மாற்று|set பண்ணு|பண்ணு)",
     "set the brightness to {percent}"),
    # music
    (f"{_SONG} {_AH} {_BIT} (நிறுத்து|நிப்பாட்டு|(stop|pause) பண்ணு)", "pause the music"),
    (f"{_SONG} {_AH} (play பண்ணு|போடு)", "play the music"),
    (f"(அடுத்த|next) {_SONG} (போடு|play பண்ணு|க்கு போ|வை|மாத்து)?", "next song"),
    (f"(முந்தைய|முந்தின|previous|பழைய) {_SONG} (போடு|play பண்ணு|க்கு போ|வை)?", "previous song"),
    # windows and settings
    (f"(எல்லா|எல்லாத்தையும்|எல்லாவற்றையும்) (window|windows)? {_AH} minimise {_DO}",
     "minimise all windows"),
    (f"{{page}} settings (page)? {_AH} (open {_DO}|{_THIRA}|காட்டு)", "open {page} settings"),
    # the web
    (f"{{site}} (open {_DO}|{_THIRA}|க்கு போ)", "open {site}"),
    (f"{{site}} {_IN} {{words}} ({_LOOK}|போடு|play பண்ணு)", "search {site} for {words}"),
    # reminders
    (f"({_DAY} {_PART}? {_HOUR}|{_PART} {_HOUR}|{_DAY}? {_HOUR}) {{words}} {_REMIND}",
     "{day} {part} {hour}{minute} மணிக்கு {words} remind பண்ணு"),
    (f"{_IN_A_WHILE} {{words}} {_REMIND}", "{count} நிமிஷத்துல {words} remind பண்ணு"),
    (f"{_HOURS} {{words}} {_REMIND}", "{count} மணி நேரத்துல {words} remind பண்ணு"),
    (f"{{words}} {_REMIND} {_NO}", ""),
    (f"(என்|எந்|என்னோட)? reminders {_AH} (எல்லாம்|list)? {_SHOW}", "show my reminders"),
    (f"(என்|என்னோட) (நினைவூட்டல்களை|நினைவூட்டல்கள்) {_SHOW}", "show my reminders"),
    # the day
    (f"(இன்னைக்கு|இன்று|இப்போ)? என்ன (என்ன)? {_WORK} (pending|பாக்கி)? {_AH}? (இருக்கு|உள்ளது|உள்ளன)",
     "what work is pending"),
    (f"(pending {_WORK}|பாக்கி வேலை) {_SHOW}", "what work is pending"),
    ("(இன்னைக்கு|இன்று) (என்|என்னோட)? (schedule|plan|program) (என்ன|சொல்லு|காட்டு)",
     "what is my day like"),
    ("(இன்னைக்கு|இன்று) என்ன (plan|program|schedule) இருக்கு", "what is my day like"),
    ("(இப்போ|இப்ப)? (மணி|time) (என்ன|என்ன ஆச்சு|எவ்வளவு ஆச்சு|சொல்லு)", "what time is it"),
    ("(இன்னைக்கு|இன்று) என்ன (date|தேதி|day|கிழமை)", "what is the date today"),
    ("(இன்னைக்கு|இன்று) (date|தேதி) என்ன", "what is the date today"),
    # this PC
    (f"(என்|என்னோட)? (laptop|phone|computer|system)? {_IN}? (battery|charge) {_HOW_MUCH} (percent)? {_IS}",
     "how much battery is left"),
    (f"(RAM|memory) {_HOW_MUCH} (free)? {_AH}? {_IS}", "how much memory is free"),
    # lists
    (f"{{words}} (என்று|ன்னு|னு|நு)? {_LIST} {_IN} (போடு|வை|சேர்|add பண்ணு|எழுது)",
     "add {words} to my tasks"),
    (f"(என்|என்னோட)? {_LIST} {_AH} (எல்லாம்)? {_SHOW}", "show my tasks"),
    (f"(என்|என்னோட)? (notes|குறிப்புகளை|குறிப்புகள்) {_AH} (எல்லாம்)? {_SHOW}", "show my notes"),
    ("{count} (நிமிஷம்|நிமிடம்|minutes) (focus (timer)? (போடு|வை|பண்ணணும்|பண்ணனும்|(mode)? start பண்ணு)|"
     "கவனம் செலுத்த timer வை)", "focus for {count} minutes"),
    # files
    (f"{{words}} (file) {_AH} (எங்க இருக்கு|எங்கே இருக்கு|தேடு|தேடி குடு|கண்டுபிடி|கண்டுபிடிச்சு குடு|find பண்ணு)",
     "find the {words} file"),
    # never guessed: what steers Eva, and what must be heard exactly
    ("(ஈவா)? (stop|நிறுத்து|நிறுத்துங்க|எல்லாத்தையும் நிறுத்து|எல்லாவற்றையும் நிறுத்து|pause|lock|cancel) "
     "(பண்ணு|பண்ணிக்கோ)?", ""),
    (f"(இந்த|அந்த|அது|இது|அத|எல்லாம்)? (reminder|request)? {_NO} (விடு|cancel பண்ணு)?", ""),
    (f"{{words}} க்கு (call|phone|message|mail|email|WhatsApp) {_DO}", ""),
    (f"{{words}} ({_NOT})", ""),
)  # fmt: skip

_NUMBERS: dict[int, str] = {
    1: "ஒரு|ஒன்று|ஒண்ணு|one", 2: "ரெண்டு|இரண்டு|two", 3: "மூணு|மூன்று|three", 4: "நாலு|நான்கு|four",
    5: "அஞ்சு|ஐந்து|five", 6: "ஆறு|six", 7: "ஏழு|seven", 8: "எட்டு|eight", 9: "ஒன்பது|ஒம்பது|nine",
    10: "பத்து|ten", 11: "பதினொன்று|பதினொண்ணு|eleven", 12: "பன்னிரண்டு|பன்னெண்டு|பனிரெண்டு|twelve",
    15: "பதினைந்து|பதினஞ்சு|fifteen", 20: "இருபது|twenty", 25: "இருபத்தி (அஞ்சு|ஐந்து)|twenty five",
    30: "முப்பது|thirty", 35: "முப்பத்தி (அஞ்சு|ஐந்து)|thirty five", 40: "நாற்பது|forty",
    45: "நாற்பத்தி (அஞ்சு|ஐந்து)|நாற்பத்து ஐந்து|forty five", 50: "ஐம்பது|அம்பது|fifty",
    55: "ஐம்பத்தி (அஞ்சு|ஐந்து)|fifty five", 60: "அறுபது|sixty", 70: "எழுபது|seventy",
    75: "எழுபத்தி (அஞ்சு|ஐந்து)|seventy five", 80: "எண்பது|eighty", 90: "தொண்ணூறு|தொண்ணூறு|ninety",
    100: "நூறு|hundred",
}  # fmt: skip
_PARTS = {
    "காலையில்": "காலையில்|காலைல|காலை", "மதியம்": "மதியம்|மத்தியானம்",
    "சாயங்காலம்": "சாயங்காலம்|சாயந்திரம்|மாலை|evening", "night": "night|இரவு|ராத்திரி",
}  # fmt: skip
_DAYS = {
    "நாளைக்கு": "நாளைக்கு|நாளை|tomorrow", "இன்னைக்கு": "இன்னைக்கு|இன்றைக்கு|இன்று|இன்னிக்கு|today",
}  # fmt: skip
_WEEKDAYS = {
    day: f"{day}|{tamil}|{tamil}கிழமை"
    for day, tamil in (
        ("Monday", "திங்கள்"), ("Tuesday", "செவ்வாய்"), ("Wednesday", "புதன்"),
        ("Thursday", "வியாழன்"), ("Friday", "வெள்ளி"), ("Saturday", "சனி"), ("Sunday", "ஞாயிறு"),
    )
}  # fmt: skip
_SITES = {"youtube": "youtube|யூடியூப்", "google": "google|கூகுள்", "github": "github|கிட்ஹப்"}
_PAGES = {
    "wifi": "wifi", "bluetooth": "bluetooth", "sound": "sound", "display": "display",
    "battery": "battery", "notification": "notification", "privacy": "privacy",
}  # fmt: skip
_SHORTER = re.compile(r"^(?:microsoft|google|mozilla|adobe)\s+(?=\S)|\s+(?:ide|app|desktop)$", re.I)
MOST_PROGRAMS = 150


@dataclass
class Net:
    """States and what leads from one to the next. An edge says a word (all its spellings), one of
    a "name" (a program, a day, a number), notes a label, leaves an open part, or nothing."""

    edges: list[list[tuple[int, str, object]]] = field(default_factory=lambda: [[], []])
    labels: list[tuple[str, str]] = field(default_factory=list)

    START, END = 0, 1

    def state(self) -> int:
        self.edges.append([])
        return len(self.edges) - 1

    def join(self, a: int, b: int, kind: str = "", what: object = None) -> None:
        self.edges[a].append((b, kind, what))

    def label(self, name: str, value: str) -> int:
        self.labels.append((name, value))
        return len(self.labels) - 1


type Spell = Callable[[str], tuple[str, ...]]


class _Reader:
    """Reads one pattern into the net."""

    _PIECES = re.compile(r"\(|\)\??|\||\{\w+\}\??|[^\s()|{}?]+")

    def __init__(self, net: Net, slots: dict[str, dict[str, str]], spell: Spell) -> None:
        self._net, self._slots, self._spell = net, slots, spell
        self._kind = "word"

    def add(self, pattern: str, start: int, end: int) -> None:
        self._tokens = self._PIECES.findall(pattern)
        self._at = 0
        self._any(start, end)
        if self._at != len(self._tokens):
            raise ValueError(pattern)

    def _peek(self) -> str:
        return self._tokens[self._at] if self._at < len(self._tokens) else ""

    def _any(self, start: int, end: int) -> None:
        while True:
            self._row(start, end)
            if self._peek() != "|":
                return
            self._at += 1

    def _row(self, start: int, end: int) -> None:
        here = start
        while (token := self._peek()) and token != "|" and not token.startswith(")"):  # noqa: S105
            self._at += 1
            after = self._net.state()
            if token == "(":  # noqa: S105
                self._any(here, after)
                closed = self._peek()
                self._at += 1
                if closed == ")?":
                    self._net.join(here, after)
            elif token.startswith("{"):
                self._slot(token.strip("{}?"), here, after)
                if token.endswith("?"):
                    self._net.join(here, after)
            else:
                self._word(token, here, after)
            here = after
        self._net.join(here, end)

    def _word(self, word: str, start: int, end: int) -> None:
        self._net.join(start, end, self._kind, self._spell(word))

    def _slot(self, name: str, start: int, end: int) -> None:
        net = self._net
        if name == "words":
            net.join(start, end, "open")
            return
        if name != "part":  # it may be something else, and then nothing is put in its place
            net.join(start, end, "open")
        tokens, at = self._tokens, self._at
        self._kind = "name"
        for value, ways in self._slots[name].items():
            said = net.state()
            net.join(start, said, "label", net.label(name, value))
            self.add(ways, said, end)
        self._tokens, self._at = tokens, at
        self._kind = "word"


def _programs(names: Iterable[str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for name in list(names)[:MOST_PROGRAMS]:
        short = _SHORTER.sub("", _SHORTER.sub("", name))
        plain = " ".join(re.findall(r"[^\W_]+", short))
        if len(plain) > 2 and len(plain.split()) <= 3:
            full = " ".join(re.findall(r"[^\W_]+", name))
            found[name] = plain if plain == full or len(full.split()) > 3 else f"{plain}|{full}"
    return found


def net_of(programs: Iterable[str], spell: Spell) -> Net:
    """Everything that can be said, with these programs."""
    numbers = {str(n): ways for n, ways in _NUMBERS.items()}
    slots = {
        "app": _programs(programs), "site": _SITES, "page": _PAGES, "part": _PARTS,
        "day": _DAYS, "weekday": _WEEKDAYS, "count": numbers, "percent": numbers,
        "hour": {n: w for n, w in numbers.items() if int(n) <= 12},
        "minute": {n: w for n, w in numbers.items() if int(n) in (15, 30, 45)},
    }  # fmt: skip
    net = Net()
    reader = _Reader(net, slots, spell)
    begun: dict[str, int] = {}  # sentences that begin with a program share its names
    for number, (pattern, _) in enumerate(_PATTERNS):
        said = net.state()  # its label comes last: two labels need a sound between them
        start, app, rest = pattern.partition("{app}")
        if app and rest:
            if start not in begun:
                begun[start] = net.state()
                reader.add(start + app, net.START, begun[start])
            reader.add(rest, begun[start], said)
        else:
            reader.add(pattern, net.START, said)
        net.join(said, net.END, "label", net.label("pattern", str(number)))
    return net


_MAYBE = ("day", "part", "minute")  # may be left out


def meaning(found: Iterable[tuple[str, str]]) -> str | None:
    """The sentence Eva's rules read. ``found`` are the labels passed, in order; an open part comes
    as ("text", what was heard). None when it was no command, "" when it must not be guessed."""
    values: dict[str, str] = {}
    pattern = None
    for name, value in found:
        if name == "pattern":
            pattern = int(value)
        elif name == "text":
            values["words"] = f"{values.get('words', '')} {value}".strip()
        else:
            values[name] = value
    if pattern is None:
        return None
    text = _PATTERNS[pattern][1]
    if "{app}" in text and "app" not in values:  # close names are asked about, by Eva's rules
        values["app"] = values.get("words", "")
    if any(not values.get(slot) for slot in re.findall(r"\{(\w+)\}", text) if slot not in _MAYBE):
        return None
    if "minute" in values:
        values["minute"] = f":{values['minute']}"
    values["day"] = values.get("weekday") or values.get("day", "")
    filled = re.sub(r"\{(\w+)\}", lambda m: values.get(m[1], ""), text)
    return " ".join(filled.split())
