"""What was probably said, when what a recogniser wrote means nothing to Eva's rules.

Tanglish is hard for every recogniser: the Tamil one spells English words by ear, and Whisper, told
that it hears English, translates or makes sentences up. So this goes step by step, and stops at the
first reading that is a request Eva knows: the exact words, the same words read by their sound, and
only then what the second recogniser wrote. Nothing is decided here: whatever changes something
still shows its exact details and waits for the approval.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from functools import lru_cache

from eva.core.ai.intents import Intent, plain_request, recognise
from eva.core.assistant.desktop import desktop, search_here
from eva.core.assistant.finding import finding
from eva.core.assistant.interpreter import Answer, Control, RuleInterpreter, Unrecognized
from eva.core.assistant.phrases import in_one_script, reminder_in_english
from eva.core.assistant.planning import planned
from eva.core.assistant.small_talk import small_talk
from eva.core.voice.heard import as_typed

_THEN = datetime(2026, 1, 1, tzinfo=UTC)  # only whether it is a plan matters, not for when

# -- the same sound in both scripts ---------------------------------------------------------------

_TAMIL = str.maketrans({
    "க": "k", "ச": "s", "ஸ": "s", "ஷ": "s", "ஜ": "s", "ட": "t", "த": "t", "ப": "p", "ம": "m",
    "ந": "n", "ன": "n", "ண": "n", "ங": "n", "ஞ": "n", "ல": "l", "ள": "l", "ழ": "l", "ர": "r",
    "ற": "r", "வ": "v",
})  # fmt: skip
_SPELLED = (
    ("whats", "vats"), ("wr", "r"), ("tion", "sn"), ("ph", "p"), ("ck", "k"), ("sch", "s"),
    ("chr", "kr"), ("ch", "s"), ("sh", "s"), ("th", "t"), ("gh", ""), ("x", "ks"), ("qu", "kv"),
)  # fmt: skip
_LETTER = str.maketrans({
    "c": "k", "g": "k", "q": "k", "b": "p", "f": "p", "d": "t", "w": "v", "z": "s", "j": "s",
})  # fmt: skip


@lru_cache(maxsize=4096)
def by_sound(text: str) -> str:
    """The consonants, as both scripts have them: "chrome" and "க்ரோம்" are both "krm"."""
    text = text.casefold()
    if any("\u0b80" <= c <= "\u0bff" for c in text):
        sounds = "".join(c for c in text.translate(_TAMIL) if "a" <= c <= "z")
    else:
        for written, said in _SPELLED:
            text = text.replace(written, said)
        text = re.sub(r"c(?=[eiy])", "s", text).translate(_LETTER)
        sounds = re.sub(r"[^klmnprstv]", "", text)
    return re.sub(r"(.)\1+", r"\1", sounds)


def _apart(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


# Never "stop", "pause", "lock" or "approve" here: a guess mustn't steer Eva.
_MEANT = (
    "dentist", "doctor", "hospital", "medicine", "invoice", "passport", "standup", "timesheet",
    "appointment", "meeting", "reminder", "reminders", "calculator", "notepad", "browser",
    "file explorer", "settings", "calendar", "message", "whatsapp", "youtube", "google", "github",
    "volume", "brightness", "minimise", "window", "screenshot", "translate", "explain", "search",
    "submit", "download", "tutorials", "machine learning", "python", "project", "error", "budget",
    "report", "computer", "battery", "memory",
)  # fmt: skip
_SOUNDS = {word: by_sound(word) for word in _MEANT}
_ENDS = ("க்கு", "கு", "ல", "")
_STAYS = frozenset(
    """
    இது அது இந்த அந்த என்ன எப்படி எப்போ எங்க எங்கே யார் நான் நீ நீங்கள் எனக்கு உனக்கு என் உன் ஒரு இல்லை
    மற்றும் ஆனால் வேணும் வேண்டும் வேண்டாம் போடு சொல்லு சொல்ல பாரு காட்டு எடு திற தேடு மணி மணிக்கு நாளை
    நாளைக்கு இன்று இன்னைக்கு காலை காலையில் மாலை இரவு மதியம் சாயங்காலம் பண்ணு பண்ண பண்ணி பத்தி பற்றி
    ஈவா செய் செய்ய போக போகணும் நிமிஷம் நிமிஷத்துல நிமிடம் நேரம் நேரத்துல கழிச்சு அம்மா அப்பா வாங்க அனுப்பு
    அனுப்ப இருக்கு இருக்கா மறக்காம ஞாபகம் நினைவூட்டு எழுது எழுதி குடு கொடு கண்டுபிடி கடைசி பக்கத்து வீட்டு
    """.split()
)


def _word(tokens: list[str], most: float) -> str | None:
    """The word these tokens together sound like, with its Tamil ending."""
    joined = "".join(tokens)
    found: list[tuple[float, str]] = []
    for ending in _ENDS:
        if ending and not joined.endswith(ending):
            continue
        sound = by_sound(joined[: len(joined) - len(ending)] if ending else joined)
        if len(sound) < 4:
            continue
        for word, wanted in _SOUNDS.items():
            if len(wanted) < 4:
                if sound != wanted:
                    continue
                far = 0.0
            else:
                far = _apart(sound, wanted) / len(wanted)
            if far <= most:
                typed = {"க்கு": " க்கு", "கு": " க்கு", "ல": " ல", "": ""}[ending]
                found.append((far + (0.01 if not ending else 0), word + typed))
    return min(found)[1] if found else None


def loosely(text: str, most: float = 0.34) -> str:
    """The text with what sounds like a word of Eva's commands put in its place. ``most``: how far
    it may be from it, as a part of its consonants."""
    words, out, i = text.split(), [], 0
    while i < len(words):
        for size in (2, 1):
            part = words[i : i + size]
            tamil = all(re.fullmatch("[\u0b80-\u0bff]+", w) and w not in _STAYS for w in part)
            if len(part) == size and tamil and (word := _word(part, most)):
                out.append(word)
                i += size
                break
        else:
            out.append(words[i])
            i += 1
    return " ".join(out)


# -- Tanglish in English letters ------------------------------------------------------------------

_TANGLISH = """
    pannu panna pannunga manikku naalaiku kaalaila kaalaiyila saayangalam madhiyam innaiku nimisham
    nimishathula nerathula kazhichu sollu kaattu podu thedu thora anuppu marakkama nyabagam eppadi
    enakku irukku evlo velai kandupidi ezhudhu maathu vaanganum poganum
""".split()


def _plain(word: str) -> str:
    word = re.sub(r"(?<=[tdbgkpzn])h", "", word.casefold())
    for a, b in (("aa", "a"), ("ee", "i"), ("oo", "u"), ("zh", "l"), ("z", "l"), ("v", "w")):
        word = word.replace(a, b)
    return re.sub(r"(.)\1+", r"\1", word)


_PLAIN = {_plain(word): word for word in _TANGLISH}
_PANNU = re.compile(
    r"\b(?:[pfb][ao]n\s?(?:new|nu|yu|yew|n|you)|[pf]ann?[iy]?u|p[ao]nn)\b\W*$", re.I
)


def latin(text: str) -> str:
    """What Whisper wrote for Tanglish, spelled as people type it."""
    text = _PANNU.sub("pannu", text.strip().rstrip(".!? "))
    out = []
    for word in text.split():
        plain = _plain(word.strip(",.!?"))
        meant = _PLAIN.get(plain)
        if meant is None and len(plain) >= 6 and plain.isalpha():
            near = [w for p, w in _PLAIN.items() if p[0] == plain[0] and _apart(p, plain) == 1]
            meant = near[0] if len(near) == 1 else None
        out.append(meant or word)
    return " ".join(out)


# -- choosing -------------------------------------------------------------------------------------

_INTERPRETER = RuleInterpreter()
_NUMBER = re.compile(r"\d+")


# An English word, or what a request usually ends with.
_HINT = re.compile(r"[A-Za-z]{3}|(?:பண்ணு|போடு|காட்டு|தேடு|திற|அனுப்பு|வை)$")


_DONE = re.compile(r"(?:பண்ணு|போடு|காட்டு|தேடு|திற|வை|சொல்லு)$")


def _control(text: str) -> bool:
    found = _INTERPRETER.interpret(text, _THEN, "UTC", None)
    return isinstance(found, Control | Answer)  # an answer: "resume", and only there is a button


def known(text: str) -> bool:
    """Whether this is a request that Eva's rules know. Looks at the words only."""
    text = in_one_script(text)
    if not text.strip():
        return False
    if small_talk(text) or desktop(text) or search_here(text) or finding(text) is not None:
        return True
    if planned(text, _THEN, "UTC") is not None:
        return True
    if recognise(text) not in (Intent.CONVERSATION, Intent.REMINDER):
        return True
    asked = reminder_in_english(plain_request(text)) or text
    return not isinstance(_INTERPRETER.interpret(asked, _THEN, "UTC", None), Unrecognized)


def is_tanglish_request(tamil: str) -> bool:
    """A request Eva knows that ends the way Tamil ones do. No need to ask which language it is."""
    exact = as_typed(tamil)
    return _DONE.search(exact) is not None and known(loosely(exact, 0.2))


def best(tamil: str, english: Callable[[], str]) -> str:
    """The first reading Eva knows, else the exact words. ``english`` asks the other recogniser."""
    exact = as_typed(tamil)
    if known(exact):  # still a request with the plainly misspelled words put right?
        neat = loosely(exact, 0.2)
        return neat if known(neat) and not _control(neat) else exact
    loose = loosely(exact)
    if loose != exact and known(loose) and not _control(loose):
        return loose
    if not _HINT.search(exact):
        return exact  # talk, by all appearances: not worth seconds of waiting
    other = latin(english())
    both = set(_NUMBER.findall(other)) <= set(_NUMBER.findall(exact))
    return other if both and known(other) and not _control(other) else exact
