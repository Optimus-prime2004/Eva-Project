"""What people say to an assistant all day long. Answered by rule, so at once, the same every time,
and also while no model is running. Only a whole sentence counts, never a part of one."""

from __future__ import annotations

import re
from enum import StrEnum

_EVA = r"(?:eva|ewa|eeva|ஈவா|ஈவ)"


class Small(StrEnum):
    THERE = "there"
    THANKS = "thanks"
    WHO = "who"
    POWER = "power"


def _all(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{p})" for p in patterns), re.I)


_PC = r"(?:the\s+|my\s+|this\s+)?(?:pc|computer|laptop|system|windows)"
_RULES = (
    (Small.THERE, _all(
        r"(?:are\s+)?(?:you|u)\s+(?:still\s+)?(?:there|awake|listening|online)",
        r"(?:can|do)\s+you\s+hear\s+me",
        r"(?:nee?\s+|nee?nga\s+)?(?:iruk+[aiy]+y?a*|irukk?ingala|irukk?iya|iruka)",
        r"(?:நீ\s+|நீங்க\s+)?(?:இருக்கியா|இருக்கீங்களா|இருக்கிறாயா|கேக்குதா|கேட்குதா)",
    )),
    (Small.THANKS, _all(
        r"(?:ok(?:ay)?\s+)?(?:thanks|thank\s+you|thx)(?:\s+(?:a\s+lot|so\s+much|very\s+much))?",
        r"(?:romba\s+)?nandri|(?:ரொம்ப\s+|மிக்க\s+)?நன்றி",
        r"super|good\s+job|well\s+done|great\s+work|சூப்பர்",
    )),
    (Small.WHO, _all(
        r"who\s+are\s+you|what(?:'s|\s+is)\s+your\s+name|what\s+are\s+you",
        r"(?:nee?|neenga)\s+(?:yaa?ru?|yaa?r)|(?:unn?oda|un)\s+(?:peru?|name)\s+enna",
        r"(?:நீ|நீங்க|நீங்கள்)\s+யாரு?|(?:உன்னோட|உன்)\s+பெயர்\s+என்ன|உன்\s+பேரு?\s+என்ன",
    )),
    (Small.POWER, _all(
        rf"(?:shut\s*down|restart|reboot|turn\s+off|switch\s+off|power\s+off|hibernate|sign\s+out\s+of|log\s+off)\s+{_PC}",
        rf"(?:turn|switch)\s+{_PC}\s+off",
        r"(?:shut\s*down|restart|reboot|log\s*(?:off|out)|sign\s*out|hibernate)(?:\s+(?:now|pann?u\w*))?",
        rf"{_PC}\s*(?:ah|a|ai)?\s+(?:shut\s*down|restart|off)(?:\s+pann?u\w*)?",
        r"(?:கம்ப்யூட்டர்|லேப்டாப்|சிஸ்டம்)\S*\s+(?:ஷட்\s?டவுன்|ரீஸ்டார்ட்|ஆஃப்|ஆப்)(?:\s+(?:பண்ணு|செய்)\S*)?",
    )),
)  # fmt: skip
_AROUND = re.compile(
    rf"^(?:(?:(?:hey|hi|hello|ok|okay)[\s,.!]+)?{_EVA}(?:[\s,.!?]+|$))|[\s,.!?]+{_EVA}[\s,.!?]*$",
    re.I,
)

ANSWERS = {
    Small.THANKS: "You're welcome.",
    Small.WHO: "I'm Eva, your assistant on this PC. What I do stays here, and I ask before I act.",
    Small.POWER: "I can't turn this PC off, restart it or sign you out, so nothing was done.",
}


def small_talk(text: str) -> Small | None:
    said = " ".join(text.replace("\u2019", "'").split())
    bare = _AROUND.sub("", said).strip(" ,.!?")
    if not bare:
        return Small.THERE if said.strip(" ,.!?") else None
    return next((kind for kind, rule in _RULES if rule.fullmatch(bare)), None)


def there(name: str | None) -> str:
    return f"Yes, {name}. I'm here." if name else "Yes, I'm here."
