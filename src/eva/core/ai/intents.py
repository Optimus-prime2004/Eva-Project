"""What somebody wants, recognised by rules in English, Tamil and Tanglish.

This only sorts requests. Things Eva can do go to their own handlers; for things it can't do yet
it says so plainly, and says what it can do instead. A question about something ("how do I write a
polite email?") is a conversation, not a request to do it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import StrEnum


# Tamil vowel signs are not word characters to ``re``, so a Tamil word can't end with \\b; these
# patterns end them with (?=\\W|$) or leave the end open.
class Intent(StrEnum):
    CONVERSATION = "conversation"
    REMINDER = "reminder"
    REMEMBER = "remember"
    MEMORIES = "memories"
    FORGET = "forget"
    TRANSLATE = "translate"
    CODE_EXPLAIN = "code_explain"
    CODE_WRITE = "code_write"
    CODE_DEBUG = "code_debug"
    DOCUMENT = "document"
    SYSTEM = "system"
    TIME = "time"
    NOTE = "note"
    CALENDAR = "calendar"
    OPEN_APP = "open_app"
    FILE_SEARCH = "file_search"
    SCREEN = "screen"
    WHATSAPP = "whatsapp"
    CALL = "call"
    EMAIL = "email"
    BOOKING = "booking"
    TASK = "task"


@dataclass(frozen=True)
class NotYet:
    """A capability this build doesn't have: its name, and what to do instead."""

    name: str
    instead: str

    @property
    def reply(self) -> str:
        return f"{self.name} isn't available in this version of Eva, so nothing was done. " + (
            self.instead
        )


_REMIND = "I can set a reminder for it, if you tell me when."
NOT_YET: dict[Intent, NotYet] = {
    Intent.WHATSAPP: NotYet(
        "WhatsApp", "I can help you write the message, and you send it yourself."
    ),
    Intent.CALL: NotYet("Phoning people", _REMIND),
    Intent.EMAIL: NotYet("Sending email", "I can help you write it, and you send it yourself."),
    Intent.BOOKING: NotYet("Booking tickets", _REMIND),
}
# Things Eva can do, asked for in a way that leaves out what it needs.
HOW: dict[Intent, str] = {
    Intent.NOTE: 'What should the note say? For example: "take a note: the shop opens at ten".',
    Intent.TASK: 'What is the task? For example: "add buy milk to my to-do list".',
    Intent.CALENDAR: (
        'I can add an entry to your calendar in Eva: "schedule dentist tomorrow at 5 pm". '
        '"Show my calendar" lists them. The Planner page can move or delete one.'
    ),
    Intent.OPEN_APP: 'Which program? For example: "open calculator".',
    Intent.FILE_SEARCH: (
        "I look only in folders you opened to me on the Workspace page. For example: "
        '"find file invoice", "latest pdf", or "find files that contain total".'
    ),
    Intent.SCREEN: (
        "I only look at what you pick. Press the screen button beside the message box, then "
        "choose a window or draw around a part of the screen."
    ),
}

# Polite openings, taken off before matching: "Eva, can you please open ...".
_LEAD = re.compile(
    r"^(?:(?:hey|hi|ok|okay|eva|ஈவா|please|pls|kindly|can you|could you|would you|will you|"
    r"i want (?:you )?to|i need (?:you )?to|i'd like (?:you )?to|konjam|கொஞ்சம்)(?=\W|$)[ ,.!:]*)+",
    re.I,
)
_QUESTION = re.compile(
    r"^(?:how|what|why|when|who|which|where|is|are|does|do|did|should|can i|could i|tell me about|"
    r"explain (?:how|what|why)|eppadi|epdi|enna|yen|எப்படி|என்ன|ஏன்)(?=\W|$)",
    re.I,
)
_DO = r"(?:pannu|pannunga|pannuda|panni|podu|podunga|kudu|kudunga|panna|பண்ணு|பண்ணுங்க|செய்|போடு)"
_SEND = r"(?:send|write|compose|reply|anuppu|anupu|anuppunga|அனுப்பு|அனுப்புங்க)"


def _all(*patterns: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.I | re.S) for p in patterns)


# First match wins, so the more particular come first.
_RULES: tuple[tuple[Intent, tuple[re.Pattern[str], ...]], ...] = (
    (
        Intent.REMINDER,
        _all(
            r"\bremind(?:er)?\b",
            r"^remember to\b",
            r"\b(?:gn|ny|nj)[aiy]*bagam?\w*\b",
            r"நினைவூட்ட|நினைவு ?படுத்|ஞாபக",
        ),
    ),
    (
        Intent.MEMORIES,
        _all(
            r"^what do you (?:remember|know) about me\b",
            r"^(?:show|list) (?:me )?(?:my |your )?memor(?:y|ies)\b",
            r"^enn?a? ?pathi enna theriyum\b",
        ),
    ),
    (Intent.FORGET, _all(r"^forget (?:this|the|our) (?:conversation|chat)\b", r"^forget this$")),
    (
        Intent.REMEMBER,
        _all(
            r"^remember (?!to\b)(?:that |this[:,]? )?\S+",
            r"^note that (?:i|my)\b",
            r"^(?:call me|my name is)\s+\S+",
        ),
    ),
    (
        Intent.WHATSAPP,
        _all(
            rf"\bwhats ?app\b.*\b(?:{_SEND}|message|msg|call)\b",
            rf"^{_SEND}\b.*\bwhats ?app\b",
            r"வாட்ஸ் ?ஆப்",
            rf"^(?:message|text|msg)\s+(?!me\b|queues?\b|brokers?\b|passing\b)\w+|\b(?:message|msg)\s+{_SEND}",
        ),
    ),
    (
        Intent.EMAIL,
        _all(
            r"^(?:send|reply to|forward|check|read|open)\b.*\be-?mails?\b",
            rf"\be?-?mail\b.*\b(?:anuppu|anuppunga|anupu|{_DO})",
            r"மின்னஞ்சல்.*அனுப்பு",
        ),
    ),
    (
        Intent.CALL,
        _all(
            r"^(?:call|phone|ring|dial)\s+(?!me\b|it\b|this\b|a function\b|stacks?\b|"
            r"by (?:value|reference)\b)\S+",
            rf"\b(?:call|phone)\s+{_DO}",
            r"(?:கால்|போன்|அழை)\s*(?:பண்ணு|செய்|ப்பு)",
        ),
    ),
    (
        Intent.BOOKING,
        _all(
            r"^(?:book|reserve)\b.*\b(?:tickets?|train|bus|flight|cab|taxi|hotel|table|room|seat)s?\b",
            rf"\btickets?\b.*\b(?:book|{_DO})",
            r"டிக்கெட்",
        ),
    ),
    (
        Intent.CALENDAR,
        _all(
            r"^(?:add|put|create|schedule|set up|check|show|open|cancel|move)\b.*"
            r"\b(?:calendar|meeting|appointment|event)\b",
            r"\bcalendar\b.*\b(?:add|podu|paaru)\b",
        ),
    ),
    (
        Intent.SCREEN,
        _all(
            r"\b(?:on|at|read|see|explain|capture) (?:my |the |this )?screen\b",
            r"\b(?:screenshot|screen shot)\b",
            r"\bscreen(?:ah|la|ai)?\b.*\b(?:paaru|sollu|enna)\b",
            r"திரை(?:யை|யில்)",
        ),
    ),
    (
        Intent.OPEN_APP,
        _all(
            r"^(?:open|launch|start|run)\s+(?!a (?:conversation|chat)|the (?:conversation|chat)|"
            r"source\b|with\b|by\b|from\b)[\w .+-]{2,40}$",
            r"\b(?:open|start)\s+(?:pannu|pannunga)\b|\bthira(?:ndhu)?\b|திற(?:க்க|ந்து)?$",
        ),
    ),
    (Intent.CODE_DEBUG, _all(r"\b(?:error|bug|mistake)\b.*\bin (?:this|the) (?:file|code)\b")),
    (
        Intent.FILE_SEARCH,
        _all(
            r"^(?:find|search|look for|locate|where is)\b.*\b(?:files?|folders?|documents?|pdfs?|"
            r"photos?|on my (?:pc|computer|laptop))\b",
            r"\bfile\w*\b.*\b(?:thedu|kandupidi)\b|கோப்பு.*தேடு",
        ),
    ),
    (
        Intent.TRANSLATE,
        _all(
            r"^translate\b",
            r"\bin(?:to)? (?:tamil|english|hindi|malay)\b.{0,12}$",
            r"\b(?:tamil|english|hindi)(?:la|il)\s+(?:sollu|eppadi|epdi|maathu)",
            r"மொழிபெயர்",
        ),
    ),
    (
        Intent.CODE_DEBUG,
        _all(
            r"^(?:debug|fix)\b.*\b(?:code|bug|error|function|script|program)\b",
            r"\b(?:why|what).{0,40}\b(?:error|exception|traceback|bug)\b",
            r"Traceback \(most recent call last\)",
            r"\bcode\b.*\b(?:problem|error|thappu|work aagala)\b",
        ),
    ),
    (
        Intent.CODE_WRITE,
        _all(
            r"^(?:write|create|generate|make|give)\b.*\b(?:code|function|script|program|class|"
            r"query|regex|unit tests?)\b",
            r"\b(?:code|function|program)\s+(?:ezhudhu|eludhu|ezhuthu|ezhudhi)",
        ),
    ),
    (
        Intent.CODE_EXPLAIN,
        _all(
            r"^(?:explain|review|describe)\b.*\b(?:code|function|script|program|class|query)\b",
            r"\bcode\b.*\b(?:explain|check|puriya\w*)\b",
        ),
    ),
    (
        Intent.DOCUMENT,
        _all(
            r"^(?:summari[sz]e|analy[sz]e|review|read)\b.*\b(?:document|text|article|report|"
            r"letter|page|contract|file)\b",
        ),
    ),
    (
        Intent.TASK,
        _all(r"^(?:add|create|show|list|finish|complete)\b.*\b(?:tasks?|to-?do(?: list)?)\b"),
    ),
    (
        Intent.NOTE,
        _all(r"^(?:take|make|add|write|create|save|show|open)\b.*\bnotes?\b", r"^note down\b"),
    ),
    (
        Intent.SYSTEM,
        _all(
            r"\b(?:battery|disk space|free space|free memory|memory usage|ram usage|cpu usage)\b",
            r"^(?:show )?(?:system|pc|laptop|computer) (?:info|information|status)\b",
            r"பேட்டரி",
        ),
    ),
    (
        Intent.TIME,
        _all(
            r"^what(?:'s| is)? (?:the )?(?:time|date|day)(?: is it)?(?: now| today)?\W*$",
            r"^(?:time|date)(?: enna| now)?\W*$",
            r"\b(?:mani|time|date|thethi)\s+enna\b",
            r"மணி என்ன|தேதி என்ன",
        ),
    ),
)
# Asking how, what or why about these is a conversation, not a request to do them.
_ACTIONS = frozenset(NOT_YET) | frozenset(HOW) | {Intent.REMINDER}
# "What's on my screen?" and "where is that file?" are requests; "how do I ...?" is not.
_ASKED_ABOUT = frozenset({Intent.SCREEN, Intent.CALENDAR, Intent.FILE_SEARCH})
_HOW = re.compile(r"^(?:how|why|should|explain)\b", re.I)
_WORKING = re.compile(r"^(?:how (?:do|does|can|to|is a|are)|why|explain|what is an?)\b", re.I)
_TOPIC = re.compile(r"\b(?:explained|meaning|definition)\W*$", re.I)


def plain_request(text: str) -> str:
    """The request without "Eva, could you please"."""
    return _LEAD.sub("", " ".join(text.split())).strip()


def recognise(text: str) -> Intent:
    asked = plain_request(text)
    if _TOPIC.search(asked):
        return Intent.CONVERSATION
    for intent, patterns in _RULES:
        if any(p.search(asked) for p in patterns):
            question = _HOW if intent in _ASKED_ABOUT else _QUESTION
            if intent is Intent.SYSTEM and _WORKING.match(asked):
                return Intent.CONVERSATION
            if intent in _ACTIONS and question.match(asked):
                return Intent.CONVERSATION
            return intent
    return Intent.CONVERSATION


# A model that can't act sometimes writes as if it had. These are first-person claims of a
# finished action, in the languages Eva answers in.
_CLAIM = re.compile(
    r"\b(?:I(?:'ve| have| just)?|I've already)\s+(?:now |just |already |successfully )?"
    r"(?:sent|e-?mailed|messaged|called|phoned|booked|reserved|opened|created|set(?: up)?|"
    r"scheduled|added|saved|deleted|cancell?ed|ordered|paid|purchased|installed|"
    r"reminded|completed your)\b"
    r"|\bI(?:'ll| will| shall)\s+(?:remind|call|message|e-?mail|text|notify|book|send)\b"
    r"|\b(?:anuppitten|anupiten|pottuten|pottachu|panniten|pannitten|vechiten|book panniten)\b"
    r"|(?:அனுப்பிவிட்டேன்|அனுப்பிட்டேன்|பதிவு செய்துவிட்டேன்|அமைத்துவிட்டேன்|நினைவூட்டுகிறேன்)",
    re.I,
)
CLAIM_NOTE = (
    "Eva has not done anything here. Actions only happen after you approve them in the approval "
    "window."
)


def claims_action(reply: str) -> bool:
    return _CLAIM.search(reply) is not None
