"""Short sentences that only mean something after another one: "make it louder", "a little more",
"what did you say?". And the one part of the PC's state that somebody asked about."""

from __future__ import annotations

import re

from eva.core.ai.intents import plain_request

_UP = r"(?:up|louder|higher|more|brighter)"
_DOWN = r"(?:down|quieter|softer|lower|less|dimmer)"
_LITTLE = (
    r"(?:a\s+(?:little|bit)(?:\s+bit)?|konjam|innum\s+konjam|konjam\s+innum|கொஞ்சம்|இன்னும்\s+கொஞ்சம்)"
)
_DO = r"(?:\s+(?:pann?u\w*|vai|podu|பண்ணு\S*|வை))?"
_IT = r"(?:it|that|this|adha|atha|adhai|அதை)"
_MORE = re.compile(
    rf"(?:turn|make|put)\s+{_IT}\s+(?:{_LITTLE}\s+)?(?P<a>{_UP}|{_DOWN})(?:\s+{_LITTLE})?|"
    rf"(?:{_LITTLE}\s+)?(?P<b>{_UP}|{_DOWN})(?:\s+{_LITTLE})?|"
    rf"(?:{_IT}\s+)?(?:{_LITTLE}\s+)?(?P<c>jaasthi|jasthi|adhigam|koottu|yethu|ஜாஸ்தி|அதிகமா|கூட்டு|ஏத்து){_DO}|"
    rf"(?:{_IT}\s+)?(?:{_LITTLE}\s+)?(?P<d>kammi|korai|kurai|கம்மி|கம்மியா|குறை){_DO}",
    re.I,
)
_ONLY_SOUND = frozenset({"louder", "quieter", "softer"})
_ONLY_LIGHT = frozenset({"brighter", "dimmer"})
_AGAIN = re.compile(
    r"(?:(?:sorry|pardon|what)[\s,?]*)?(?:(?:what|enna)\s+did\s+you\s+(?:just\s+)?say|"
    r"(?:say|repeat)\s+(?:that|it)(?:\s+(?:again|once\s+more))?|repeat|come\s+again|"
    r"(?:can|could)\s+you\s+(?:please\s+)?(?:repeat|say)\s+(?:that|it)(?:\s+again)?|"
    r"i\s+(?:didn'?t|did\s+not)\s+(?:hear|catch|get)\s+(?:that|you)|"
    r"(?:enna|ena)\s+(?:sonna|sonn?e|sonneenga)|(?:thirumba|marubadiyum|innoru\s+(?:thadava|vaati))\s+sollu|"
    r"என்ன\s+(?:சொன்ன|சொன்னே|சொன்னீங்க)|(?:திரும்ப|மறுபடியும்|இன்னொரு\s+(?:தடவை|வாட்டி))\s+சொல்லு)",
    re.I,
)  # fmt: skip


def more_or_less(text: str, last: str) -> str | None:
    """The whole request, in words the rules know. ``last``: what was changed last in this
    conversation, "volume" or "brightness", or "". Without it only "louder" and its like are
    clear."""
    found = _MORE.fullmatch(plain_request(text).strip(" .!?"))
    if found is None:
        return None
    word = " ".join((found["a"] or found["b"] or "").casefold().split())
    down = bool(found["d"]) or bool(re.fullmatch(_DOWN, word))
    what = "volume" if word in _ONLY_SOUND else "brightness" if word in _ONLY_LIGHT else last
    if not what and word in ("up", "down"):
        what = "volume"  # "turn it up"
    return f"{'decrease' if down else 'increase'} the {what}" if what else None


def once_more(text: str) -> bool:
    return bool(_AGAIN.fullmatch(plain_request(text).replace("\u2019", "'").strip(" .!?")))


_TOPICS = (
    ("Battery", re.compile(
        r"\bbattery\b|\bcharg(?:e|ing|er)\b|plugged\s+in|பேட்டரி|பாட்டரி|சார்ஜ்", re.I)),
    ("Memory", re.compile(r"\b(?:memory|ram)\b|மெமரி|நினைவகம்", re.I)),
    ("Disk", re.compile(r"\b(?:disk|storage|(?:free|disk)?\s*space)\b|டிஸ்க்|சேமிப்பிடம்", re.I)),
    ("Processor", re.compile(r"\b(?:cpu|processor)\b", re.I)),
    ("Graphics", re.compile(r"\b(?:gpu|graphics)\b", re.I)),
)  # fmt: skip


def only_asked(question: str, report: str) -> str:
    """The lines of the report that the question is about; the whole of it if it names none."""
    lines = report.splitlines()
    wanted = [name for name, pattern in _TOPICS if pattern.search(question)]
    found = [line for name in wanted for line in lines if line.startswith(f"{name}: ")]
    if wanted and not found:
        return f"I can't read the {wanted[0].casefold()} on this PC."
    if len(found) == 1 and found[0].startswith("Battery: "):
        return f"Your battery is at {found[0].removeprefix('Battery: ')}"
    return "\n".join(found) or report
