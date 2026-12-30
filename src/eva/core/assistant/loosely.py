"""Requests worded the way people talk: "satham adhigama irukku, konjam korachidu".

Nothing is guessed. A control is only taken from a sentence in which every word is known; one word
that isn't, or two that disagree, and it is left alone. A complaint ("the sound is too loud") says
what is wrong and not what to do, so it comes back apart, and is never done without asking.
"""

from __future__ import annotations

import re

from eva.core.assistant.controls import Level, MinimiseAll, Press
from eva.core.assistant.phrases import NUMBERS

type Control = Level | Press | MinimiseAll

_VOLUME = "volume|sound|audio|sat+h?(?:th)?ama?|வால்யூம்|வால்யும்|சவுண்ட்|சத்தம்|சத்தத்தை|ஒலி|ஒலியை"
_LIGHT = "brightness|light|velicham|பிரைட்னஸ்|பிரைட்னெஸ்|வெளிச்சம்|வெளிச்சத்தை"
_SCREEN = "screen|display|thirai|ஸ்கிரீன்|திரை"
_MUSIC = "song|music|track|paatt?[ua]|paatt?ukku|paatt?uku|paadal|padal|பாட்டு|பாட்டை|பாடல்|பாடலை"
_WINDOW = "windows?|விண்டோ|விண்டோஸ்"
# "pannu", "pannunga", "pannidu" ask for something; "pannadha", "pannanuma" and "pannitten" don't.
PANNU = r"pann(?:u|unga|unge|uda|udi|upa|idu|idunga|iru|irunga)"
_PANNU = rf"(?:{PANNU}|pannen)"  # that one may also say it is done
_ASK = r"(?:u|unga|idu|idunga|i|udu)"
_KINDS = {
    "volume": _VOLUME,
    "light": _LIGHT,
    "screen": _SCREEN,
    "music": _MUSIC,
    "window": _WINDOW,
    # What to do. Every ending is listed: "yethadha" and "korachiya" are not "yethu" and "korai".
    "up": rf"increase|raise|(?:yet?th?|koott?){_ASK}|(?:ஏத்து|ஏற்று|கூட்டு)(?:ங்க)?",
    "down": rf"decrease|reduce|k[ou]rai(?:yunga)?|k[ou]ra(?:ch|i?chi?ch){_ASK}|"
    r"குறை(?:ங்க|ச்சிடு|த்துவிடு)?",
    "all": r"ella|ellaa|ellam|ellaa?th(?:ai|aiy|a)?(?:yum|um)|all|எல்லா|எல்லாம்|எல்லாத்தையும்",
    "below": r"minimi[sz]e|keezha|keela|கீழ|மினிமைஸ்",
    "send": r"anupp?u(?:nga)?|irakku|அனுப்பு",
    "next": r"next|adut?th?a|adut?th?adh?u|vera|அடுத்த|அடுத்தது|வேற",
    "previous": r"previous|pona|munnadi|mundh?ina|munthina|முந்தின|முந்தைய|முன்னாடி",
    "halt": rf"pause|niru(?:t?th|dh){_ASK}|nikk?att?um|நிறுத்து(?:ங்க)?|நிக்கட்டும்",
    "set": r"maath?t?h?u|set|vai|vei|v[ae]chidu|po|மாத்து|மாற்று|வை",
    # How it is
    "much": r"velichama|வெளிச்சமா|(?:adhigam|athigam)(?:aa?|ah)?|jaa?s?th?i(?:yaa?)?|bright|loud|"
    r"(?:அதிகம்|அதிகமா|அதிகமாக|ஜாஸ்தி|ஜாஸ்தியா)",
    "little": r"iruttaa?|இருட்டா|kammi(?:yaa?)?|low|dim|dull|கம்மி|கம்மியா",
    "lacking": r"kekk?ala|kekk?alai|pathala|paththala|கேக்கல|கேட்கல|பத்தல|பத்தலை",
    "is": r"iruk(?:ku|u|kudhu|kuthu|udhu)|இருக்கு|இருக்குது",
    "do": rf"{_PANNU}|podu|podunga|பண்ணு|பண்ணுங்க|பண்ணிடு|போடு",
    # What somebody doesn't want, before what they do want
    "not this": r"pidikk?ala|venda(?:a?m)?|வேண்டாம்|வேணாம்|பிடிக்கல",
    # Words that change nothing
    "": r"konjam|romba|please|pls|ippo|indha|intha|andha|en|ennoda|laptop|pc|system|ah|a|la|ku|kku|"
    r"vidu|thirumba|vandh?a|percent|poi|"
    r"கொஞ்சம்|ரொம்ப|இந்த|அந்த|திரும்ப|இப்போ|விடு|வந்த",
    "joined": r"um|ayum|உம்",
}  # fmt: skip
_WORD = [(kind, re.compile(words, re.I)) for kind, words in _KINDS.items()]
_NUMBER = re.compile(r"\d{1,3}%?")


_ACTS = frozenset({"up", "down", "next", "previous", "halt", "number", "much", "little"})


def _kinds(said: str) -> set[str] | None:
    """What kinds of word it is made of. None: it has a word that isn't known here, or what is not
    wanted isn't followed by what is ("next song vendam")."""
    found: set[str] = set()
    unwanted = False
    words = re.findall(r"[^\s,.!?]+", said)
    if not 2 <= len(words) <= 9:
        return None
    for word in words:
        if _NUMBER.fullmatch(word) or word.casefold() in NUMBERS:
            if "number" in found:
                return None
            found.add("number")
            unwanted = False
            continue
        kind = next((k for k, pattern in _WORD if pattern.fullmatch(word)), None)
        if kind is None:
            return None
        if kind == "not this":
            if found & _ACTS:
                return None
            unwanted = True
        elif kind in _ACTS:
            unwanted = False
        found.add(kind)
    return None if unwanted else found - {"", "joined", "not this"}


_LIGHT_NUMBER = re.compile(r"brightness|பிரைட்ன|%|percent", re.I)


def _amount(said: str) -> int:
    for word in re.findall(r"\w+", said):
        if word.isdecimal() or word.casefold() in NUMBERS:
            return int(word) if word.isdecimal() else NUMBERS[word.casefold()]
    return 0


def _of(kinds: set[str]) -> str | None:
    """Volume or brightness, if it is about one of them and nothing else."""
    about = kinds & {"volume", "light", "screen", "music", "window"}
    if about == {"volume"}:
        return "volume"
    return "brightness" if about in ({"light"}, {"screen"}, {"light", "screen"}) else None


def loose(said: str) -> Control | None:
    """The control that was asked for outright. Only ever a suggestion, like everything here."""
    kinds = _kinds(said)
    if kinds is None:
        return None
    if "window" in kinds:
        left = kinds - {"window", "all", "below", "send", "do"}
        return MinimiseAll() if not left and {"all", "below"} <= kinds else None
    if kinds == {"all", "below"} or kinds == {"all", "below", "do"}:
        return MinimiseAll()
    if "music" in kinds:
        asked = kinds & {"next", "previous", "halt"}
        if len(asked) != 1 or kinds - {"music", "next", "previous", "halt", "do", "set"}:
            return None
        key = asked.pop()
        return Press("play_pause" if key == "halt" else key)
    if (what := _of(kinds)) is None:
        return None
    way = kinds & {"up", "down"}
    rest = kinds - {"volume", "light", "screen", "up", "down"}
    if "number" in kinds:
        if what == "brightness" and not _LIGHT_NUMBER.search(said):
            return None  # "screen 2 la podu" is about another screen
        amount = _amount(said)
        if way or rest - {"number", "set", "do"} or not rest & {"set", "do"}:
            return None
        return Level(what, amount) if amount <= 100 else None
    if len(way) == 1 and not rest - {"much", "little", "lacking", "is", "do", "set"}:
        return Level(what, None, 10 if way == {"up"} else -10)
    if rest in ({"much", "do"}, {"little", "do"}):  # "kammi pannidu": make it so
        return Level(what, None, 10 if "much" in rest else -10)
    return None


def hinted(said: str) -> Level | None:
    """What a complaint about the sound or the light would be mended by."""
    kinds = _kinds(said)
    what = _of(kinds) if kinds else None
    if not kinds or what is None:
        return None
    rest = kinds - {"volume", "light", "screen"}
    if rest in ({"much", "is"}, {"much"}) and "is" in rest:
        return Level(what, None, -10)
    if rest in ({"little", "is"}, {"lacking"}, {"lacking", "is"}):
        return Level(what, None, 10)
    return None


# "pannidu", "pannen", "pannitu vaa": all of them ask for the same.
_POLITE = re.compile(
    rf"\b(?:{_PANNU}|pann(?:i\s+(?:vidu|vai|kudu)|i?t{{1,2}}u(?:\s+(?:vaa?|vai))?|anum|a\s+mudiyumaa?))$",
    re.I,
)
_SHUT = re.compile(r"\bmood(?:u|idu|idunga|i\s+vidu|unga)$", re.I)
_LITTLE = re.compile(r"\s+(?:konjam|கொஞ்சம்)(?=\s)", re.I)
# A time or a condition says when, and that would be lost: "5 manikku poganum, ...".
_WHEN = (
    r"(?!.*(?:\d|\bmani|\bif\b|\bwhen|\bunless\b|\bonce\b|\bafter\b|\bbefore\b|\buntil\b|\bminute|"
    r"\bhour|\bmood|\bclose|\bniruth|\bstop|\bkitta\b)[^,]*,)"
)
# "wifi settings enga irukku, open pannu": what it is about, and then what to do with it.
_REASON = re.compile(
    _WHEN + r"(?P<about>.+?)\s+(?P<why>thevai(?:ye)?\s*(?:illa|illai)|enga\s+iruk(?:ku|u)|"
    r"on\s+pannanum|off\s+pannanum|\w{2,}anum|venum|vendum)\s*,\s*(?P<do>[^,]+)",
    re.I,
)
# "thalai valikuthu, volume kammi pannidu": a feeling, from a short list, and then the request.
_FEELING = re.compile(
    _WHEN + r"[^\s,]+(?:\s+[^\s,]+){0,3}\s+(?:valikk?u(?:th|dh)h?u|kekk?ala|theriyala|"
    r"p[iu]dikk?ala|iruk(?:ku|u)|varu(?:th|dh)u)\s*,(?P<do>[^,]+)",
    re.I,
)
_BARE = re.compile(
    r"(?:(?:settings?)\s+)?(?:(?:open|close|start|launch|minimi[sz]e)\s+pann\w*|mood\w+|"
    r"th[io]ra\w*|kaa?ttu)",
    re.I,
)


def plainer(said: str) -> str:
    """The same request in the plain form the rules know, or as it was."""
    text = " ".join(said.split()).rstrip(".!? ")
    if (match := _FEELING.fullmatch(text)) is not None and loose(match["do"].strip()):
        text = match["do"].strip()
    elif (match := _REASON.fullmatch(text)) is not None:
        act = match["do"].strip()
        text = f"{match['about']} {act}" if _BARE.fullmatch(act) else act
    simple = _SHUT.sub("moodu", _POLITE.sub("pannu", text))
    if simple == " ".join(said.split()).rstrip(".!? "):
        return said
    return _LITTLE.sub("", simple)


_WISHES = (
    re.compile(r"(?:naan\s+)?(?P<a>.+?)(?:\s+(?:ah|ai))?\s+use\s+pann?a(?:num|nu)", re.I),
    re.compile(
        r"(?P<a>.+?)(?:\s+(?:ah|ai))?\s+(?:aarambi(?:nga)?|start\s+(?:"
        + _PANNU
        + r"|pannitu\s+vaa?))",
        re.I,
    ),
    re.compile(r"(?:konjam\s+)?(?P<a>.+?)(?:\s+(?:ah|ai))?\s+(?:eduthu\s+)?kudu", re.I),
    re.compile(r"(?P<a>.+?)\s+la\s+.+\s\w{2,}anum", re.I),
    re.compile(r"(?:enn?akku|எனக்கு)\s+(?:ippo\s+)?(?P<a>.+?)\s+(?:venum|வேணும்|வேண்டும்)", re.I),
)


def wished_for(said: str) -> str | None:
    """What somebody says they want, use or start. Whether that is a program is asked elsewhere."""
    text = " ".join(said.split()).rstrip(".! ")
    return next((m["a"] for p in _WISHES if (m := p.fullmatch(text))), None)
