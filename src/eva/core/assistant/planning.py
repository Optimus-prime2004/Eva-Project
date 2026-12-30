"""Requests about notes, tasks, the calendar, the focus timer and the day, in English, Tamil and
Tanglish. Rules only: each either matches as a whole or isn't one of these."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from eva.core.ai.intents import plain_request
from eva.core.assistant.interpreter import Propose, RuleInterpreter
from eva.core.assistant.phrases import reminder_in_english
from eva.core.services.planner import Kind
from eva.core.timeutil import parse_utc_iso

USUAL_FOCUS = 25


@dataclass(frozen=True)
class Save:
    """Something to save, if the owner presses Save."""

    kind: Kind
    text: str
    at: datetime | None = None


@dataclass(frozen=True)
class NeedTime:
    text: str


@dataclass(frozen=True)
class Show:
    kind: Kind
    about: str = ""


@dataclass(frozen=True)
class Pending:
    """How much is still to be done, before what it is."""


@dataclass(frozen=True)
class Finish:
    text: str


@dataclass(frozen=True)
class Focus:
    minutes: int


@dataclass(frozen=True)
class FocusEnd:
    pass


@dataclass(frozen=True)
class Agenda:
    tomorrow: bool = False


@dataclass(frozen=True)
class Reminders:
    """The reminders to come. ``cancel``: how to cancel one was asked."""

    cancel: bool = False


type Plan = Save | NeedTime | Show | Pending | Finish | Focus | FocusEnd | Agenda | Reminders


def _re(pattern: str) -> re.Pattern[str]:
    return re.compile(pattern, re.I | re.S)


_NOT = _re(
    r"^(?:don'?t|do not|never|no need|how|why|what is an?|explain|venaa?m?)(?=\W|$)|\bvenaam?\b"
)
_LIST = r"(?:to-?do|task)s?(?:\s*list)?"
_ADDED = (
    r"(?:add|podu|sethu|serthuko|sethuko|serthudu)\w*(?:\s+(?:pannu|pannunga|panniko|pannidu))?"
)
_THAT = r"(?:\s+(?:nu|nnu|endru|enru|என்று|னு))?"
_MY = r"(?:en|enn?oda|ennudaiya|என்|என்னோட|என்னுடைய|எனது|ella|ellaa|எல்லா)"
_SHOWN = (
    r"(?:ellam\s+)?(?:kaa?ttu|kaatu|kaami|sollu|paaru|list pannu|enna|காட்டு|சொல்லு|சொல்|என்ன)\w*\S*"
)
_TASKS = (
    _re(r"^(?:add|put)\s+(?P<t>.+?)\s+(?:to|in|into|on)\s+(?:my\s+|the\s+)?(?:to-?dos?(?:\s*list)?|tasks?\s*list|tasks)$"),
    _re(r"^(?:(?:add|create|make)\s+)?(?:a\s+)?(?:new\s+)?(?:task|to-?do)\s*[:,-]\s*(?:to\s+)?(?P<t>.+)"),
    _re(r"^(?:add\s+(?:a\s+)?(?:new\s+)?task\s+(?:to\s+|for\s+)?|create\s+(?:a\s+)?(?:new\s+)?task\s+(?:to|for|called)\s+|to-?do\s+)(?!(?:app|application|list|manager|queue|runner)\b)(?P<t>.+)"),
    _re(rf"^(?P<t>.+?){_THAT}\s+{_LIST}\s*(?:la|le|ku|kku)?\s+{_ADDED}$"),
    _re(rf"^(?P<t>.+?){_THAT}\s+(?:en\s+|ennoda\s+)?(?:shopping\s+|velai\s+)?list\s*(?:la|le|ku|kku)\s+{_ADDED}$"),
    _re(rf"^(?:en\s+|ennoda\s+)?(?:shopping\s+|velai\s+|to-?do\s+|task\s+)?list\s*(?:la|le|ku|kku)\s+(?!(?:enna|yenna|edhu|ethu|என்ன)\b)(?P<t>.+?){_THAT}\s+{_ADDED}$"),
    _re(rf"^(?P<t>.+?){_THAT}\s+(?:(?:பணி|வேலை)\S*\s*)?(?:பட்டியல|லிஸ்ட)\S*\s+(?:சேர்|போடு|எழுது)\S*$"),
)  # fmt: skip
_NOTES = (
    _re(r"^(?:take|make|add|write|save|create)\s+(?:down\s+)?(?:a\s+|an?other\s+)?(?:new\s+)?note\b(?!\s+(?:taking|app|(?:to|for)\s+(?!self|myself)))\s*[:,-]?\s*(?:that\s+|saying\s+)?(?P<t>.+)"),
    _re(r"^note(?:\s+down)?(?:\s*[:,-]\s*|\s+that\s+)(?:that\s+)?(?P<t>.+)"),
    _re(r"^(?P<t>.+?)\s+(?:nu|nnu|endru|enru)\s+(?:oru\s+)?note\s+(?:podu|ezhudhu|eluthu)\w*$"),
    _re(rf"^(?P<t>.+?){_THAT}\s+note\s+(?:pannu|pannunga|panniko|pannidu|eduthuko|edu)$"),
    _re(rf"^(?P<t>.+?){_THAT}\s+குறிப்பு?\s*(?:எடு|எழுது|சேர்)\S*$"),
    _re(r"^note\s+(?:pannu|pannunga|pannik?ko|pannidu|eduthuko|edu)\s*[:,-]?\s*(?P<t>.+)"),
    _re(r"^குறிப்பு(?:\s+(?:எடு|எழுது)\S*)?\s*[:,-]\s*(?P<t>.+)"),
    _re(r"^(?P<t>.+?)\s+(?:என்று|னு)\s+(?:குறித்து|குறிச்சு)\s*(?:வை|கொள்|வெச்|வச்)\S*$"),
    _re(r"^(?P<t>.+?)\s+(?:nu|nnu|endru|enru)\s+(?:kurichu|kuriththu|kurithu|e(?:zh|l)u(?:dh|th)i)\s*v\w+$"),
)  # fmt: skip
_EVENTS = (
    _re(r"^(?:add|put|create)\s+(?:an?\s+)?(?P<t>.+?)\s+(?:to|in|into|on)\s+(?:my\s+|the\s+)?calendar$"),
    _re(r"^schedule\s+(?!.*\bcron\b)(?:an?\s+)?(?P<t>.+)"),
    _re(r"^(?:add|create)\s+(?:an?\s+)?(?:new\s+)?(?:event|appointment)(?!\s+(?:listener|handler|loop|bus|queue))\s*[:,-]?\s*(?:for\s+)?(?P<t>.+)"),
    _re(r"^(?P<t>.+?)\s+calendar\s*(?:la|le)?\s+(?:add|podu)\w*(?:\s+pannu\w*)?$"),
    _re(r"^(?P<t>.+?)\s+(?:காலண்ட|கேலண்ட|நாட்காட்டி)\S*\s+(?:சேர்|போடு|பதிவு)\S*(?:\s+செய்\S*)?$"),
)  # fmt: skip
_SHOW = r"^(?:show|list|open|read|see|what(?:'s| is| are)(?: on| in)?|check)\s+(?:me\s+)?(?:all\s+)?(?:my\s+|the\s+)?"
_REMINDERS = (
    _re(rf"{_SHOW}(?:upcoming\s+|pending\s+|active\s+)?reminders$"),
    _re(r"^(?:what\s+reminders\s+(?:do i have|are there)|do i have (?:any\s+)?reminders)$"),
    _re(rf"^(?:{_MY}\s+)*reminders?\s*(?:ah|a|ai|ellam)?\s+{_SHOWN}$"),
    _re(rf"^(?:{_MY}\s+)*நினைவூட்டல்\S*\s+{_SHOWN}$"),
)  # fmt: skip
_CANCEL = (
    _re(r"^(?:cancel|delete|remove|clear)\s+(?:all\s+)?(?:the\s+|my\s+|that\s+|a\s+)?(?:\S+\s+){0,4}?reminders?(?:\s+(?:for|to|at|about)\s+.+)?$"),
    _re(r"^(?:.+\s+)?reminders?\s*(?:ah|a|ai)?\s+(?:cancel|delete|remove)\s+(?:pannu|pannunga|pannidu)$"),
    _re(r"^(?:.+\s+)?நினைவூட்டல\S*\s+(?:ரத்து|நீக்கு|அழி|கேன்சல்)\S*(?:\s+\S+)?$"),
)  # fmt: skip
_SHOWS = (
    (Kind.TASK, _re(rf"^(?:{_MY}\s+)*(?:பணி|வேலை|டாஸ்க்)(?:கள்|களை|ப்?)?(?:\s*பட்டியல\S*)?\s+(?:காட்டு|சொல்லு)\S*$")),
    (Kind.TASK, _re(rf"^(?:{_MY}\s+)*{_LIST}\s*(?:ah|a|ai)?\s+{_SHOWN}$")),
    (Kind.NOTE, _re(rf"^(?:{_MY}\s+)*(?:notes?\s*(?:ah|a|ai)?|குறிப்பு\S*)\s+{_SHOWN}$")),
    (Kind.EVENT, _re(rf"^(?:{_MY}\s+)*(?:calendar\s*(?:ah|a|ai)?|(?:காலண்ட|நாட்காட்டி)\S*)\s+{_SHOWN}$")),
    (Kind.TASK, _re(rf"{_SHOW}(?:open\s+)?{_LIST}$")),
    (Kind.TASK, _re(rf"^(?:ennoda\s+|en\s+)?{_LIST}\s+(?:enna|kaattu|kaatu|sollu)\b.*$")),
    (Kind.NOTE, _re(rf"{_SHOW}notes?(?:\s+(?:about|on|for|with)\s+(?P<a>.+))?$")),
    (Kind.NOTE, _re(r"^(?:find|search)\s+(?:in\s+)?(?:my\s+)?notes?\s+(?:about|on|for|with)\s+(?P<a>.+)$")),
    (Kind.NOTE, _re(r"^(?:ennoda\s+|en\s+)?notes?\s+(?:kaattu|kaatu|sollu)\w*$")),
    (Kind.EVENT, _re(rf"{_SHOW}(?:calendar|appointments|meetings|events)$")),
)  # fmt: skip
_FINISH = (
    _re(r"^(?:mark|tick(?:\s+off)?|check(?:\s+off)?)\s+(?:the\s+task\s+)?(?P<t>.+?)\s+(?:as\s+)?(?:done|complete[d]?|finished)$"),
    _re(r"^tick\s+off\s+(?P<t>.+)$"),
    _re(r"^(?:i(?:'ve| have)?\s+)?(?:finish|complete)(?:ed|d)?\s+(?:the\s+|my\s+)?task\s+(?!of\b)(?P<t>.+)$"),
)  # fmt: skip
_FOCUS = (
    _re(r"^(?:start|begin|set)\s+(?:an?\s+)?(?:(?P<n>\d{1,3})[\s-]*(?P<u>min(?:ute)?s?|hours?|hrs?)\s+)?(?:focus|pomodoro)(?:\s+(?:timer|session|mode))?(?:\s+(?:for|of)\s+(?P<n2>\d{1,3})\s*(?P<u2>min(?:ute)?s?|hours?|hrs?))?$"),
    _re(r"^(?P<n>\d{1,3})\s*(?P<u>min(?:ute)?s?|hours?|hrs?|nimi\w+|நிமிட\S*|மணி\s?நேர\S*)\s+(?:ku\s+)?(?:focus|ஃபோகஸ்|கவன\S*)(?:\s+(?:timer|session|mode|டைமர்|நேரம்))?(?:\s+(?:start|set|on|vai|podu|ஸ்டார்ட்|தொடங்கு|ஆரம்பி|வை|போடு)\S*)?(?:\s+(?:pannu|பண்ணு|செய்)\S*)?$"),
    _re(r"^(?P<n>\d{1,3})\s*(?P<u>min\w*|hours?|nimi\w+|mani\s?nera\w*)\s+focus\s+pann\w+(?:\s+timer\s+(?:vai|podu|start pannu)\w*)?$"),
    _re(r"^(?:help me\s+)?focus\s+(?:for\s+)?(?P<n>\d{1,3})\s*(?P<u>min(?:ute)?s?|hours?|hrs?)$"),
)  # fmt: skip
_FOCUS_END = _re(
    r"^(?:stop|end|cancel)\s+(?:the\s+|my\s+)?(?:focus|pomodoro)(?:\s+(?:timer|session|mode))?$"
)
_AGENDA = (
    _re(r"^(?:give me\s+)?(?:my\s+|the\s+|a\s+)?(?:daily|morning)\s+(?:briefing|brief|summary)$"),
    _re(r"^(?:what(?:'s| is)|how(?:'s| is)|how does|what does)\s+my\s+day(?:\s+look)?(?:\s+like)?(?:\s+today)?$"),
    _re(r"^what(?:'s| is| do i have)\s+(?:on\s+|planned\s+)?(?:for\s+)?today$|^plan my day$|^brief me$"),
    _re(r"^(?:innai?k+u?i?|inn?iki|today)\s+(?:enna\s+)?(?:velai|plan|schedule)\s*(?:enna\s*)?(?:iru\w*|ena)?$"),
    _re(r"^innai?k+u?i?\s+(?:enn?akku\s+)?enna\s+(?:ellam\s+)?iruk\w*$|^(?:இன்னைக்கு|இன்று)\s+(?:எனக்கு\s+)?என்ன\s+(?:எல்லாம்\s+)?இருக்\S*$"),
    _re(r"^(?:இன்னைக்கு|இன்று|இன்றைக்கு)\s+(?:எனக்கு\s+)?(?:என்ன\s+)?(?:வேலை|வேலைகள்|திட்டம்)\s*(?:என்ன\s*)?(?:இருக்\S*|உள்ள\S*)?$"),
)  # fmt: skip
_TOMORROW = (
    _re(r"^what(?:'s| is| do i have)\s+(?:on\s+|planned\s+)?(?:for\s+)?tomorrow$"),
    _re(r"^(?:what(?:'s| is)|how(?:'s| is)|how does)\s+(?:my\s+)?(?:day\s+)?(?:look(?:ing)?\s+)?(?:like\s+)?tomorrow(?:\s+look(?:\s+like)?)?$"),
    _re(r"^naala?i?k*u\s+(?:enn?akku\s+)?(?:enna\s+)?(?:velai|plan|schedule|program)\s*(?:enna\s*)?(?:iru\w*|ena)?$"),
    _re(r"^(?:நாளைக்கு|நாளை)\s+(?:எனக்கு\s+)?(?:என்ன\s+)?(?:வேலை|வேலைகள்|திட்டம்)\s*(?:என்ன\s*)?(?:இருக்\S*|உள்ள\S*)?$"),
)  # fmt: skip
WHAT_ABOUT_TOMORROW = _re(
    r"^(?:(?:and|what about|how about|then)\s+)?(?:tomorrow|naala?i?k*u|நாளைக்கு|நாளை)$"
)
_WORK = r"(?:work|works|velai|vela|tasks?|to-?dos?|வேலை|வேலைகள்|டாஸ்க்)"
_LEFT = r"(?:pending|baak?ki|bakki|left|remaining|பாக்கி|மிச்சம்|பெண்டிங்)"
_IS = r"(?:ah|a|aa|ஆ|ஆக)?\s*(?:iru\w*|இருக்\S*|உள்ள\S*)?"
_PENDING = (
    _re(rf"^(?:what|which)(?:'s| is| are)?\s+(?:my\s+)?(?:{_WORK}\s+)?(?:is\s+|are\s+)?(?:still\s+)?{_LEFT}(?:\s+{_WORK})?(?:\s+today)?$"),
    _re(rf"^(?:what|how many)\s+(?:{_LEFT}\s+)?{_WORK}\s+(?:do i (?:still )?have|are)(?:\s+{_LEFT})?(?:\s+today)?$"),
    _re(rf"^do i (?:still )?have\s+(?:any\s+)?{_LEFT}\s+{_WORK}(?:\s+today)?$"),
    _re(r"^what do i (?:still )?(?:have|need) to do(?:\s+today)?$"),
    _re(rf"^(?:enn?akku\s+|innai?k+u?i?\s+|innum\s+|எனக்கு\s+|இன்னைக்கு\s+|இன்னும்\s+)*(?:enna|evlo|evvalavu|என்ன|எவ்வளவு)\s+{_WORK}\s+{_LEFT}\s*{_IS}$"),
    _re(rf"^(?:enn?akku\s+|innum\s+)*(?:enna|evlo)\s+(?:ellam\s+)?(?:{_WORK}\s+)?mudi(?:kk?)?ala$|^(?:இன்னும்\s+)?(?:என்ன|எவ்வளவு)\s+(?:{_WORK}\s+)?முடிக்கல\S*$"),
    _re(rf"^(?:(?:en|ennoda)\s+)?{_LEFT}\s+{_WORK}\s+(?:ellam\s+)?(?:sollu|kaa?ttu|kaami|enna)\w*$"),
    _re(rf"^(?:mudikk?aadha|mudikk?adha|முடிக்காத)\s+(?:{_WORK}|பணி\S*)\s+(?:(?:enna|என்ன)\s+)+{_IS}$"),
    _re(rf"^(?:{_LEFT}\s+{_WORK}|{_WORK}\s+{_LEFT})\s*{_IS}\s*(?:enna|evlo|sollu|என்ன|சொல்லு)?$"),
)  # fmt: skip
_AS_ASKED = _re(r"^what")  # "what's on my list" is a request; other questions aren't


def neat(text: str) -> str:
    text = text.strip().strip("\"'“”‘’ ,-").rstrip(".!")
    return text[:1].upper() + text[1:]


def _event(text: str, now: datetime, zone: str) -> Save | NeedTime:
    """The reminder rules already know days and times, and never guess one."""
    form = reminder_in_english(f"remind me to {text}")
    found = RuleInterpreter().interpret(form or text, now, zone, None)
    if isinstance(found, Propose):
        params = found.proposal.params
        return Save(Kind.EVENT, neat(str(params["text"])), parse_utc_iso(str(params["due_at_utc"])))
    draft = getattr(found, "draft", None)
    return NeedTime(neat(draft.what if draft is not None else text))


_HALF_HOUR = _re(r"^(?:arai|araai|அரை)\s+(?:mani|மணி)\s?(?:ner|நேர)\S*\s+")


def _minutes(match: re.Match[str]) -> int:
    groups = match.groupdict()
    number, unit = groups.get("n") or groups.get("n2"), groups.get("u") or groups.get("u2") or ""
    if not number:
        return USUAL_FOCUS
    return int(number) * (60 if unit.lower().startswith(("h", "மணி")) else 1)


def planned(text: str, now: datetime, zone: str) -> Plan | None:
    """What was asked for, or None if it is none of these."""
    asked = plain_request(text).rstrip(".!? ")
    lines = plain_request(text.split("\n", 1)[0])
    if any(p.search(asked) for p in _PENDING):  # before "how ...", which asks about a thing
        return Pending()
    if not asked or _NOT.search(asked):
        return None
    if any(p.search(asked) for p in _AGENDA):
        return Agenda()
    if any(p.search(asked) for p in _TOMORROW):
        return Agenda(tomorrow=True)
    if any(p.search(asked) for p in _REMINDERS):
        return Reminders()
    if any(p.search(asked) for p in _CANCEL):
        return Reminders(cancel=True)
    for kind, pattern in _SHOWS:
        if match := pattern.search(asked):
            return Show(kind, (match.groupdict().get("a") or "").strip())
    if _FOCUS_END.search(asked):
        return FocusEnd()
    for pattern in _FOCUS:
        if match := pattern.search(_HALF_HOUR.sub("30 nimisham ", asked)):
            return Focus(_minutes(match))
    for pattern in _FINISH:
        if match := pattern.search(asked):
            return Finish(match.group("t").strip())
    if _AS_ASKED.search(asked) or re.search(r"\bremind", asked, re.I):
        return None
    for pattern in _EVENTS:
        if match := pattern.search(asked):
            return _event(match.group("t"), now, zone)
    for pattern in _TASKS:
        if match := pattern.search(asked):
            return Save(Kind.TASK, neat(match.group("t")))
    for pattern in _NOTES:
        if "\n" in text and (match := pattern.search(lines + "\n" + text.split("\n", 1)[1])):
            return Save(Kind.NOTE, match.group("t").strip())  # a note keeps its lines
        if match := pattern.search(asked):
            return Save(Kind.NOTE, neat(match.group("t")))
    return None
