"""Which of Eva's short commands a misheard sentence was, by the sound of all of it.

"செல்ல open பண்ணு" is no word anybody types, but among the commands there are it sounds most like
"excel ah open pannu". That is a guess, so Eva asks "Did you mean: open Excel?" and does nothing by
itself. Commands that stop, close or delete something are not among them: what sounds most like one
of those is left alone.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache

_CONSONANTS = {
    "க": "k", "ச": "s", "ஸ": "s", "ஷ": "s", "ஜ": "s", "ட": "t", "த": "t", "ப": "p", "ம": "m",
    "ந": "n", "ன": "n", "ண": "n", "ங": "n", "ஞ": "n", "ல": "l", "ள": "l", "ழ": "l", "ர": "r",
    "ற": "r", "வ": "v", "ய": "y", "ஹ": "", "ஃ": "",
}  # fmt: skip
_SIGNS = {
    "ா": "a", "ி": "i", "ீ": "i", "ு": "u", "ூ": "u", "ெ": "e", "ே": "e", "ை": "e", "ொ": "o",
    "ோ": "o", "ௌ": "o", "்": "",
}  # fmt: skip
_VOWELS = {
    "அ": "a", "ஆ": "a", "இ": "i", "ஈ": "i", "உ": "u", "ஊ": "u", "எ": "e", "ஏ": "e", "ஐ": "e",
    "ஒ": "o", "ஓ": "o", "ஔ": "o",
}  # fmt: skip
_SPELLED = (
    ("whats", "vats"), ("chr", "kr"), ("tion", "san"), ("ph", "p"), ("ck", "k"), ("ch", "s"),
    ("sh", "s"), ("th", "t"), ("gh", ""), ("x", "ks"), ("qu", "kv"), ("aa", "a"), ("ee", "i"),
    ("oo", "u"), ("ai", "e"), ("ay", "e"), ("ight", "et"), ("ow", "o"), ("ou", "a"),
)  # fmt: skip
_LETTERS = str.maketrans({
    "c": "k", "g": "k", "q": "k", "b": "p", "f": "p", "d": "t", "w": "v", "z": "s", "j": "s",
    "h": None,
})  # fmt: skip
_SOFT = frozenset("aeiou")
_NAME = re.compile(r"^(?:(?:hey|hi|hello|ok)\s+)?(?:eva|ஈவாஸ்?|ஈவ)[\s,.]+", re.I)


@lru_cache(maxsize=8192)
def sound(text: str) -> str:
    """How it sounds, as one word: the breaks between words are what recognisers get wrong most."""
    out: list[str] = []
    for word in _NAME.sub("", text.casefold()).split():
        if any("\u0b80" <= c <= "\u0bff" for c in word):
            for i, char in enumerate(word):
                if char in _CONSONANTS:
                    out.append(_CONSONANTS[char])
                    if word[i + 1 : i + 2] not in _SIGNS:
                        out.append("a")
                else:
                    out.append(_SIGNS.get(char) or _VOWELS.get(char, ""))
        else:
            for written, said in _SPELLED:
                word = word.replace(written, said)
            word = re.sub(r"c(?=[eiy])", "s", word)
            word = re.sub(r"(?<=[^aeiou])e$", "", word).translate(_LETTERS)
            out.append(re.sub(r"[^a-z]", "", word))
    return re.sub(r"(.)\1+", r"\1", "".join(out))


def _cost(a: str, b: str) -> float:
    if a == b:
        return 0.0
    if a in _SOFT and b in _SOFT:
        return 0.35
    if a in _SOFT or b in _SOFT:
        return 1.0
    return 0.6 if {a, b} <= {"m", "n"} or {a, b} <= {"l", "r"} or {a, b} <= {"t", "r"} else 1.0


@lru_cache(maxsize=8192)
def _weight(sounds: str) -> float:
    return sum(0.35 if c in _SOFT else 1.0 for c in sounds)


_ALIKE = str.maketrans({"n": "m", "l": "r", "t": "r"})


@lru_cache(maxsize=8192)
def _counted(sounds: str) -> dict[str, int]:
    """How often each consonant is in it, those that are easily mixed up taken as one."""
    found: dict[str, int] = {}
    for c in sounds.translate(_ALIKE):
        if c not in _SOFT:
            found[c] = found.get(c, 0) + 1
    return found


def _at_least(a: str, b: str) -> int:
    """What the difference costs at the very least: each consonant only one of them has."""
    one, other = _counted(a), _counted(b)
    return max(
        sum(max(0, n - other.get(c, 0)) for c, n in one.items()),
        sum(max(0, n - one.get(c, 0)) for c, n in other.items()),
    )


def distance(a: str, b: str, far: float = 1.0) -> float:
    """0 the same, 1 nothing in common. A lost vowel counts little, a lost consonant fully.
    Nothing beyond ``far`` is worked out: that is 1."""
    if not a or not b:
        return 1.0
    weight = max(_weight(a), _weight(b))
    if abs(_weight(a) - _weight(b)) > far * weight or _at_least(a, b) > far * weight:
        return 1.0
    row = [0.0]
    for y in b:
        row.append(row[-1] + (0.35 if y in _SOFT else 1.0))
    for x in a:
        gone = 0.35 if x in _SOFT else 1.0
        last, row[0] = row[0], row[0] + gone
        for j, y in enumerate(b, 1):
            new = 0.35 if y in _SOFT else 1.0
            last, row[j] = row[j], min(row[j] + gone, row[j - 1] + new, last + _cost(x, y))
        if min(row) > far * weight:
            return 1.0
    return row[-1] / weight


@dataclass(frozen=True)
class Command:
    text: str  # what Eva does after a yes, in words its rules know. "": never guessed
    sounds: tuple[str, ...]


_FIXED = {
    "volume up": "volume ah kootu|volume jaasthi pannu|volume konjam jaasthi pannu|"
                 "konjam volume jaasthi pannu|"
                 "sound ah kootu|sound jaasthi pannu|satthatha kootu|சத்தத்தை கூட்டு|volume up",
    "volume down": "volume ah kammi pannu|volume koraichidu|volume ah korai|"
                   "konjam volume kammi pannu|"
                   "sound ah kammi pannu|sound koraichidu|சத்தத்தை குறை|volume down|"
                   "turn the volume down",
    "mute the sound": "sound ah mute pannu|volume mute pannu|mute pannu|சத்தத்தை நிறுத்து",
    "unmute the sound": "sound ah unmute pannu|unmute pannu",
    "brightness up": "brightness ah kootu|brightness jaasthi pannu|வெளிச்சத்தை கூட்டு",
    "brightness down": "brightness ah kammi pannu|brightness koraichidu|வெளிச்சத்தை குறை",
    "pause the music": "paatta niruthu|paattu ah niruthu|music stop pannu|பாட்டை நிறுத்து",
    "play the music": "paattu podu|music play pannu|பாட்டு போடு",
    "next song": "adutha paattu podu|next song podu|அடுத்த பாட்டு போடு",
    "previous song": "mundhina paattu podu|previous song podu|முந்தைய பாட்டு போடு",
    "minimise all windows": "ella window vum minimise pannu|ellathaiyum minimise pannu|"
                            "எல்லா விண்டோவையும் சிறிதாக்கு",
    "what work is pending": "enna work pending irukku|enna velai pending irukku|"
                            "pending work enna|என்ன வேலை பாக்கி இருக்கு",
    "show my tasks": "ennoda tasks ah kaattu|en tasks ah kaattu|task list ah kaattu|"
                     "என் பணிகளை காட்டு",
    "show my notes": "en notes ah kaattu|ennoda notes ah kaattu|என் குறிப்புகளை காட்டு",
    "show my reminders": "en reminders ah kaattu|en reminders ellam sollu|reminders list pannu|"
                         "என் நினைவூட்டல்களை காட்டு",
    "what is my day like": "innaiku enna plan irukku|innaiku enna velai irukku|"
                           "innaiku en schedule enna|இன்னைக்கு என்ன வேலை இருக்கு",
    "what time is it": "ippo mani enna|ippo time enna|time enna|இப்போ மணி என்ன",
    "how much battery is left": "battery evlo irukku|charge evlo irukku|பேட்டரி எவ்வளவு இருக்கு",
    "open youtube": "youtube open pannu|youtube thora|யூடியூப் திற",
    "open google": "google open pannu|google thora|கூகுள் திற",
}  # fmt: skip
_PAGES = ("wifi", "bluetooth", "sound", "display", "battery")
_OPENING = ("{} open pannu", "{} ah open pannu", "{} start pannu", "{} thora", "{} open panni kudu",
            "{} திற", "open {}")  # fmt: skip
_CLOSING = ("{} close pannu", "{} ah close pannu", "{} minimise pannu", "{} ah minimise pannu",
            "close {}", "{} மூடு")  # fmt: skip
_NEVER = ("stop pannu", "niruthu", "ellathaiyum niruthu", "ellathaiyum pause pannu", "pause pannu",
          "lock pannu", "eva lock pannu", "cancel pannu", "delete pannu", "mail pannu",
          "phone pannu", "call pannu", "message pannu", "whatsapp pannu", "shutdown pannu",
          "restart pannu")  # fmt: skip
_SHORTER = re.compile(r"^(?:microsoft|google|mozilla|adobe)\s+(?=\S)|\s+(?:ide|app|desktop)$", re.I)
MOST_PROGRAMS = 200


@lru_cache(maxsize=4)
def commands(programs: tuple[str, ...]) -> tuple[Command, ...]:
    """Everything that may be guessed, with these programs."""
    found = [Command(text, tuple(map(sound, ways.split("|")))) for text, ways in _FIXED.items()]
    for page in _PAGES:
        ways = [f"{page} settings {end}" for end in ("open pannu", "kaattu", "thora")]
        found.append(Command(f"open {page} settings", tuple(map(sound, ways))))
    found.append(Command("", tuple(map(sound, _NEVER))))
    for name in programs[:MOST_PROGRAMS]:
        short = _SHORTER.sub("", _SHORTER.sub("", name))
        if len(sound(short)) >= 3:
            found.append(Command(f"open {name}", tuple(sound(w.format(short)) for w in _OPENING)))
            found.append(Command("", tuple(sound(w.format(short)) for w in _CLOSING)))
    return tuple(found)


def _apart(a: str, b: str) -> float:
    """How far the parts are they don't both end with: "open pannu" makes no two names alike."""
    while a and b and a[-1] == b[-1]:
        a, b = a[:-1], b[:-1]
    if a and b:
        return distance(a, b)
    return 0.0 if _weight(a + b) < 1 else 1.0  # a vowel more or less is nothing


FAR = 0.30
FAR_ITSELF = 0.42  # the same without the end they share
CLEARLY = 0.05  # by how much the second nearest must be further away


def nearest(heard: str, among: Iterable[Command]) -> str | None:
    """The command this most likely was. None when it is far from all of them, or near to two."""
    said = sound(heard)
    if len(said) < 5 or len(heard.split()) > 8:
        return None
    ranked = sorted(
        (*min((distance(said, way, FAR + CLEARLY), way) for way in command.sounds), command.text)
        for command in among
    )[:2]
    if not ranked or ranked[0][0] > FAR:
        return None
    if len(ranked) > 1 and ranked[1][0] - ranked[0][0] < CLEARLY:
        return None
    if _apart(said, ranked[0][1]) > FAR_ITSELF:
        return None
    return ranked[0][2] or None
