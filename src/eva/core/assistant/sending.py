""" "Send Ravi a message that I'm late": who it is for and what it says.

Both are taken exactly as they were said. Whom a name means is looked up among the owner's contacts
and asked about if there is any doubt; what a message says is never made up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from eva.core.ai.intents import plain_request


@dataclass(frozen=True)
class Send:
    how: str  # whatsapp, message, email or call
    who: str
    words: str = ""
    # "message queue: explain it" has the same form: only somebody the owner knows makes it one.
    only_if_known: bool = False


_NOT = re.compile(
    r"\b(?:remind|reminder|reminders|to-?do|tasks?|list|function|script|program|code|class|api|"
    r"variable|method|loop)\b|நினைவூட்டு|ஞாபக",
    re.I,
)
_WHEN = re.compile(
    r"(?:.*\s)?\d{1,2}(?:[:.]\d\d)?\s*(?:mani|மணி|am|pm)|naa?lai|innai|inniki|நாளை|இன்னை|"
    r"(?:ena|nama)k*|என|நம|"
    r"\d+\s*(?:minutes?|mins?|hours?|nimi\w+|நிமி\S+)\s.*",
    re.I,
)
_ASKS = re.compile(
    r"^(?:how|what|why|when|who|which|where|is|are|does|do|did|should|eppadi|epdi|enna|yen|"
    r"எப்படி|என்ன|ஏன்)(?=\W|$)",
    re.I,
)
_WA = r"(?:whats\s?app|வாட்ஸ்\s?அப்|வாட்ஸப்)"
_MSG = r"(?:message|msg|text|sms|செய்தி|மெசேஜ்)"
_MAIL = r"(?:e-?mail|mail|மின்னஞ்சல்|மெயில்|ஈமெயில்)"
_CALLS = r"(?:(?:video |voice |phone |whatsapp )?call|phone|ring|dial|கால்|போன்|ஃபோன்)"
_PANNU = r"(?:pannu\w*|panni\s?\w*|anupp?u\w*|podu\w*|sollu\w*|பண்ணு\S*|அனுப்பு\S*|போடு\S*|சொல்லு\S*|செய்\S*)"
_KU = r"(?:\s*-?\s*(?:ku|kku|ukku)\b|வுக்கு|க்கு|\s+க்கு)"
_NU = r"(?:\s+(?:nu|nnu|endru|enru|என்று)|ன்னு|னு|(?<!எ)ன்று)"
_SAYING = (
    r"(?:\s*[:,]\s*|\s+(?:that|saying|to say(?: that)?|telling (?:him|her|them)(?: that)?)\s+)"
)
_WHO = r"(?P<who>[^:,]{1,60}?)"
_WORDS = r"(?P<words>.+)"

_ADDRESS = r"[^\s,:@]{1,64}@[^\s,:@]{1,190}"
_MANY = rf"{_ADDRESS}(?:\s*(?:,|\band\b|&)\s*{_ADDRESS})+"
_SHORT = "short"
_ENGLISH = (
    (rf"(?:send|write|compose|draft)\s+(?:an?\s+|the\s+)?(?:\w+\s+)?{_MAIL}\s+to\s+(?P<who>{_MANY})(?:(?:\s+(?:about|regarding|on)\s+|{_SAYING}){_WORDS})?", "email"),
    (rf"{_MAIL}\s+(?P<who>{_MANY})(?:\s*[:,]\s*|\s+(?:about|regarding|on|saying|that)\s+){_WORDS}", "email"),
    (rf"(?P<how>{_WA}|{_MSG})\s+{_WHO}\s*[:,]\s*{_WORDS}", _SHORT),
    (rf"{_MAIL}\s+{_WHO}\s*[:,]\s*{_WORDS}", "email " + _SHORT),
    (rf"(?:send|write|drop|shoot)\s+(?:an?\s+|the\s+)?(?P<how>{_WA}(?:\s+{_MSG})?|{_MSG})\s+to\s+{_WHO}(?:\s+(?:on|in|via)\s+(?P<via>{_WA}))?(?:{_SAYING}{_WORDS})?", ""),
    (rf"send\s+{_WHO}\s+an?\s+(?P<how>{_WA}(?:\s+{_MSG})?|{_MSG})(?:\s+(?:on|in|via)\s+(?P<via>{_WA}))?(?:{_SAYING}{_WORDS})?", ""),
    (rf"(?P<how>{_WA}|{_MSG})\s+{_WHO}(?:\s+(?:on|in|via)\s+(?P<via>{_WA}))?{_SAYING}{_WORDS}", ""),
    (rf"tell\s+{_WHO}\s+(?:on|in|via)\s+(?P<how>{_WA}){_SAYING}?\s*{_WORDS}", ""),
    (rf"(?:send|write|compose|draft)\s+(?:an?\s+|the\s+)?(?:\w+\s+)?{_MAIL}\s+to\s+{_WHO}(?:(?:\s+(?:about|regarding|on)\s+|{_SAYING}){_WORDS})?", "email"),
    (rf"send\s+{_WHO}\s+an?\s+{_MAIL}(?:(?:\s+(?:about|regarding|on)\s+|{_SAYING}){_WORDS})?", "email"),
    (rf"{_MAIL}\s+{_WHO}(?:\s+(?:about|regarding|on)\s+|{_SAYING}){_WORDS}", "email"),
    (rf"{_CALLS}\s+(?!(?:the|a|an|it|this|that|me)\b){_WHO}(?:\s+(?:on|in|via|now|using)\b.*)?", "call"),
)  # fmt: skip
_TAMIL = (
    (rf"{_WHO}{_KU}\s+(?:(?P<how>{_WA})\s+(?:la|ல|இல்)\s+)?{_WORDS}{_NU}\s+(?P<via>{_WA}(?:\s+{_MSG})?|{_MSG})?\s*{_PANNU}", ""),
    (rf"{_WHO}{_KU}\s+(?P<how>{_WA}(?:\s+(?:la|ல|இல்))?(?:\s+{_MSG})?|{_MSG})\s+{_PANNU}(?:\s*[:,]\s*{_WORDS})?", ""),
    (rf"{_WHO}{_KU}\s+(?:{_WORDS}\s+(?:pathi|pa(?:t|th|tt)ri|பற்றி|பத்தி)\s+)?(?:oru\s+|ஒரு\s+)?{_MAIL}\s+{_PANNU}", "email"),
    (rf"{_WHO}{_KU}\s+{_CALLS}\s+{_PANNU}", "call"),
)  # fmt: skip
_FORMS = tuple((re.compile(p, re.I | re.S), how) for p, how in (*_TAMIL, *_ENGLISH))


def sending(text: str) -> Send | None:
    """None: it asks for no message, email or call to somebody."""
    asked = plain_request(text).strip().rstrip("?!")
    if _ASKS.match(asked):
        return None
    for form, how in _FORMS:
        match = form.fullmatch(asked)
        if match is None:
            continue
        found = match.groupdict()
        words = " ".join((found.get("words") or "").split()).rstrip(",")
        about = asked if not words else asked.replace(words, "")
        if _NOT.search(about):  # what the message says may well be about a task
            return None
        if _WHEN.fullmatch(found["who"].strip()):
            return None  # "5 manikku ..." says when, and "enakku" is the owner
        said = f"{found.get('how') or ''} {found.get('via') or ''}"
        short = how.endswith(_SHORT) or how == "call"
        how = how.removesuffix(_SHORT).strip()
        if not how:
            how = "whatsapp" if re.search(_WA, said, re.I) else "message"
        return Send(how, found["who"].strip(), words, short)
    return None
