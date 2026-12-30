"""A conversation without touching anything: its stages, and the few words that steer it.

None of these words does anything outside the conversation. Above all a spoken yes approves
nothing: approving takes the approval window and Windows Hello.
"""

from __future__ import annotations

import re
from enum import StrEnum

from eva.core.assistant.phrases import agreed, declined


class Stage(StrEnum):
    OFF = "off"  # the microphone is closed
    STANDBY = "standby"  # only a wake phrase or two claps are listened for
    GREETING = "greeting"
    LISTENING = "listening"
    THINKING = "thinking"  # understanding, or doing it
    APPROVAL = "approval"  # the approval window waits for the owner
    SPEAKING = "speaking"


ACTIVE = frozenset(
    {Stage.GREETING, Stage.LISTENING, Stage.THINKING, Stage.APPROVAL, Stage.SPEAKING}
)


class Said(StrEnum):
    REQUEST = "request"
    NAME = "name"  # only "Eva"
    DONE = "done"  # back to standby
    OFF = "off"  # the microphone goes off
    STOP = "stop"  # whatever is going on ends
    YES = "yes"
    NO = "no"


_NAME = r"(?:eva|ewa|eeva|iva|ஈவா|ஈவ|இவா)"
_CALLED = re.compile(
    rf"^(?:(?:hey|hi|hello|ok|okay|ஹே|ஹாய்|ஹலோ)[\s,.!]+)?{_NAME}(?:[\s,.!?:]+|$)"
    r"(?:(?:turn on|wake up|start)(?:[\s,.!?]+|$))?",
    re.I,
)
_ONLY_NAME = re.compile(rf"[\s,.]*{_NAME}[\s,.!?]*", re.I)
_POLITE = r"(?:(?:ok|okay|no|alright|thanks|thank you|thank you so much|nandri|sari|please|now|நன்றி|சரி)[\s,.!]*)*"
_DONE = re.compile(
    rf"{_POLITE}(?:that'?s all|that is all|that will be all|that'll be all|that'?s it|nothing else|"
    r"(?:go to |go back to )?sleep|good ?night|bye|goodbye|bye bye|go to standby|standby|"
    r"podh?um|po(?:th|dh)um|avl[ao]v?u?\s?(?:dh?aa?n|th?aa?n)|avlo\s?(?:dh?aa?n|th?aa?n)|"
    r"போதும்|அவ்வளவு\s?தான்|அவ்ளோ\s?தான்|தூங்கு)"
    r"[\s,.!]*(?:for now|now|for today|thanks|thank you|nandri|நன்றி)?",
    re.I,
)
_THANKS = re.compile(
    r"(?:ok(?:ay)?[\s,]+)?(?:thanks|thank you|thank you so much|nandri|நன்றி)", re.I
)
_MIC = r"(?:the |my |your )?(?:mic|microphone|mike|மைக்)"
_OFF = re.compile(
    rf"{_POLITE}(?:stop listening(?: to me)?(?: completely| entirely| fully| now)?|"
    rf"(?:turn|switch) off {_MIC}|(?:turn|switch) {_MIC} off|{_MIC} off(?: pann?u\w*)?|"
    r"(?:close|release) (?:the |my )?(?:mic|microphone)|"
    r"(?:mic|மைக்)\s*(?:ஆஃப்|ஆப்)\s*(?:பண்ணு\S*|செய்)?|ketk?a(?:dhe|the|dha|vendam|\s+vendam)|கேட்காதே)",
    re.I,
)
_STOP = re.compile(
    r"(?:(?:please|no|wait|v[ae]e?ndaa?m?|venaa?m|வேண்டாம்|வேணாம்)[\s,.!]*)*"
    r"(?:(?:ath?a|adha|athai|adhai|idha|ithai|அதை|அத|இதை)\s+)?(?:stop|cancel|quiet|be quiet|shut up|enough|stop talking|"
    r"niru(?:th|dh)+u\w*|niruthunga|நிறுத்து\S*|ஸ்டாப்|கேன்சல்)"
    r"(?:\s+(?:it|that|this|now|please|pannu\w*|பண்ணு\S*))*",
    re.I,
)


def heard(text: str) -> tuple[Said, str]:
    """What was meant, and the words without Eva's name."""
    words = " ".join(text.split()).strip()
    words = _CALLED.sub("", words, count=1)
    bare = " ".join(w for w in words.split() if not _ONLY_NAME.fullmatch(w))
    bare = bare.replace("\u2019", "'").strip(" ,.!?")
    if not bare:
        return Said.NAME, ""
    if _OFF.fullmatch(bare):
        return Said.OFF, ""
    if _DONE.fullmatch(bare) or _THANKS.fullmatch(bare):
        return Said.DONE, ""
    if _STOP.fullmatch(bare):
        return Said.STOP, ""
    if agreed(bare):
        return Said.YES, bare
    if declined(bare):
        return Said.NO, bare
    return Said.REQUEST, words
