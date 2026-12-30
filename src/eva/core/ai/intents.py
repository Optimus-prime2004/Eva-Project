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
    Intent.CALL: NotYet("Phoning people", _REMIND),
    Intent.BOOKING: NotYet(
        "That kind of booking",
        "I can help you look for flights, trains, buses, hotels and movies. " + _REMIND,
    ),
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

# "... pannu da", "..., please": how somebody is spoken to, not part of the request.
_TAIL = re.compile(
    r"(?<=[a-z\u0b80-\u0bff])(?:(?:,\s*eva|,?\s+(?:please|pls))|(?<=\w)\s+for me|"
    r"(?<=pannu|kaatu|sollu)\s+(?:da|di|pa|bro))\W*$",
    re.I,
)
# "open panni kudu", "open pannidunga": the same as "open pannu".
_GIVE = re.compile(r"\bpanni(?:\s+(?:kudu|kodu|kudunga|tha|tharu\w*|vidu|vidunga)|dunga|du)$", re.I)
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


_AT_A_TIME = re.compile(
    r"\bmani\w*|\bnimi(?:sh|d)\w*|\bminutes?\b|\b\d{1,2} ?(?:am|pm)\b|மணி|நிமிட|நிமிஷ", re.I
)
_NOT_LATER = re.compile(
    r"\b(?:how|what|why|when|where|who|yen|edhuk+u|enna|yenna|"
    r"evlo|evvalavu|eppo|enga|edhu|epp?adi|yaar\w*|iruk\w*|whats ?app|"
    r"sms|message|msg|e-?mail|kadhai?|story|joke)\b|"
    r"என்ன|எவ்வளவு|எப்போ|எங்க|எப்படி|யார்|இருக்|வாட்ஸ|கதை",
    re.I,
)
_TO_DO = re.compile(r"\w{2,}anum|\w{2,}a|\S*(?:ணும்|னும்)(?:னு)?|\S*(?:க்க|ண்ண|ங்க|ச்ச|ட்ட|ட|ர)", re.I)
_NO_TO_DO = re.compile(
    r"\w*(?:umaa?|iyaa?|dhaa?|cha|tta|laa?maa?|vaanaa?|gala)|\S*(?:மா|யா|ாத|ந்தா)", re.I
)
_TIME_TO = re.compile(  # "manikku", "naalaikku": a time, where "ravikku" is a person
    r"(?:mani|naa?lai|innai|inniki|nera\w*|nimi\w+|minutes?|\d*(?:am|pm))k*u|(?:மணி|நாளை|இன்னை|நேரத்து|நிமிஷத்து)\S*",
    re.I,
)
_FOR_ONE = re.compile(r"\w{2,}k*ku|\S+(?:க்கு|யை|னை|வை|ளை|கிட்ட)|\w+kitta", re.I)
_ME = re.compile(r"(?:ena|nama)k*u|(?:என|நம)க்கு", re.I)  # "enakku": the owner
_PLACE = re.compile(
    r"(?:office|school|college|class|bank|hospital|clinic|shop|temple|kovil\w*|station|airport|gym|"
    r"market|kadai\w*|veet?tu|veedu|oor\w*|ஆபீஸ்|ஸ்கூல்|பள்ளி|கடை|வீட்டு|கோவில்|பேங்க்|வங்கி)"
    r"(?:k*ku|க்கு|ுக்கு)?",
    re.I,
)


_UNFORGOTTEN = r"\bmarak+aa?ma?l?u?\s+sollu|மறக்காம(?:ல்)?\s+சொல்"  # "don't forget to tell me"


def told_later(text: str) -> bool:
    """ "45 nimishathula oven off pannanum nu sollu": to be told something then. What is plainly a
    question, on a condition or for somebody else ("Ravi ku 5 manikku vara sollu") isn't. "Driver
    vara sollu" has the same form, so whoever uses this asks the owner first."""
    if len(text) > 300 or not _AT_A_TIME.search(text) or _NOT_LATER.search(text):
        return False
    if re.search(_UNFORGOTTEN, text, re.I):
        return False  # a reminder for the owner without a doubt
    words = [w.strip(".,!?\"'") for w in text.casefold().split()]
    if len(words) < 4 or not re.fullmatch(r"sollu(?:nga|da|di)?|சொல்லு(?:ங்க)?", words.pop()):
        return False
    if words[-1] in ("nu", "nnu", "னு", "என்று"):
        words.pop()
    if not _TO_DO.fullmatch(words[-1]) or _NO_TO_DO.fullmatch(words[-1]):
        return False
    must = re.fullmatch(r"\w+anum|\S*(?:ணும்|னும்)(?:னு)?", words[-1], re.I) is not None
    return not _names_one(words, only_first=must)


def for_another(text: str) -> bool:
    """Whether a reminder in such words may be meant for somebody else: the owner is asked then."""
    if len(text) > 300:
        return False
    words = [w.strip(".,!?\"'") for w in text.casefold().split()]
    return told_later(text) or (
        re.search(_UNFORGOTTEN, text, re.I) is not None and _names_one(words)
    )


def _names_one(words: list[str], *, only_first: bool = False) -> bool:
    """ "Ravi ku 5 manikku ...", "driver ah ...". ``only_first``: only before the time, because
    behind it stands where to go or whom to see ("5 manikku amma ku phone pannanum")."""
    for before, word in zip(["", *words], words, strict=False):
        if word in ("ku", "kku", "ah", "ai", "kitta"):
            word = before + "ku"
        if _TIME_TO.fullmatch(word) or _AT_A_TIME.search(word):
            if only_first:
                return False
        elif _ME.fullmatch(word):
            continue
        elif _FOR_ONE.fullmatch(word) and not _PLACE.fullmatch(word):
            return True
    return False


def _all(*patterns: str) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p, re.I | re.S) for p in patterns)


# First match wins, so the more particular come first.
_RULES: tuple[tuple[Intent, tuple[re.Pattern[str], ...]], ...] = (
    (
        Intent.MEMORIES,
        _all(
            r"^what do you (?:remember|know) about me\b",
            r"^(?:show|list) (?:me )?(?:my |your )?memor(?:y|ies)\b",
            r"^enn?ai? ?pa(?:th|t|tr|ttr)h?i enna "
            r"(?:theriyum|therinj\w*|(?:gn|ny|nj)[aiy]*bagam\w*)",
            r"^என்னை(?:ப்)? ?(?:பற்றி|பத்தி) .*(?:தெரியும்|ஞாபக|நினைவ)",
        ),
    ),
    (
        Intent.REMEMBER,
        _all(
            rf"\s(?:nu|nnu|endru|enru)\s+(?:(?:gn|ny|nj)[aiy]*bagam\w*\s+v(?:e|a|ai|ei)\w*|"
            rf"remember\s+{_DO})",
            r"\sஎன்று\s+(?:நினைவில்|ஞாபகத்தில்)\s+(?:வை|கொள்|வெச்|வச்)",
        ),
    ),
    (
        Intent.REMINDER,
        _all(
            r"\bremind(?:er)?\b",
            r"^remember to\b",
            r"\b(?:gn|ny|nj)[aiy]*bagam?\w*\b",
            r"நினைவூட்ட|நினைவு ?படுத்|ஞாபக",
            r"^(?:set|create|make|put|add)\b.{0,12}\balarm\b|^wake me\b",
            r"\balarm\s+(?:ah\s+)?(?:vai|vei|podu|set)\w*|அலாரம்\s*(?:வை|செட்|போடு)",
            r"\bezhup+[iu]\w*(?:\s+vidu\w*)?$|எழுப்ப?ு?\S*(?:\s+விடு\S*)?$",
            _UNFORGOTTEN,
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
            r"வாட்ஸ் ?(?:ஆப்|அப்)",
            r"\bwhats ?app\b.*\b(?:sollu|solli)\w*$",
            r"^whats ?app\s+(?:my\s+)?\w+(?:\s+\w+)?\s+(?:that|saying|to say)\b",
            rf"^(?:message|text|msg)\s+(?!me\b|queues?\b|brokers?\b|passing\b|align\w*\b|colou?rs?\b|sizes?\b|box(?:es)?\b|loops?\b|types?\b|formats?\b)\w+|\b(?:message|msg)\s+{_SEND}",
        ),
    ),
    (
        Intent.EMAIL,
        _all(
            r"^(?:send|reply to|forward|check|read|open)\b.*\be-?mails?\b",
            rf"\be?-?mail\b.*\b(?:anuppu|anuppunga|anupu|{_DO})",
            r"(?:மின்னஞ்சல்|[இஈ]-?மெயில்|மெயில்).*அனுப்பு",
        ),
    ),
    (
        Intent.CALL,
        _all(
            r"^(?:call|phone|ring|dial)\s+(?!me\b|it\b|this\b|stacks?\b|"
            r"(?:the |an? |my )?\w*\s?(?:function|method|api|endpoint|constructor|procedure|"
            r"script|class)\b|"
            r"by (?:value|reference)\b)\S+",
            rf"\b(?:call|phone)\s+{_DO}",
            r"(?:கால்|ஃ?போன்)\s*(?:பண்ணு|செய்|போடு)|அழைப்பு|\sஅழை(?:க்கவும்|ங்க)?$",
        ),
    ),
    (
        Intent.BOOKING,
        _all(
            r"^(?:book|reserve)\b.*\b(?:tickets?|train|bus|flight|cab|taxi|hotel|table|room|seat)s?\b",
            rf"\btickets?\b.*\b(?:book|{_DO})",
            r"டிக்கெட்|புக்\s+(?:பண்ணு|செய்)|முன்பதிவு",
            r"\bbook\s+(?:pannu\w*|panni\w*)$",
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
            r"^(?:open|launch|start|run)\s+(?!an?\b|the (?:conversation|chat|door)\b|through\b|"
            r"source\b|with\b|by\b|from\b|me\b|(?<!open )my\b)(?=.{2,40}$)"
            r"[\w.+-]+(?:\s+[\w.+-]+){0,3}$",
            r"\bopen\s+pann[ui]\w*|\bstart\s+pann[ui]\w*|ஓபன்\s+(?:பண்ணு|செய்)|\bth[io]ra(?:ndhu)?(?:\s+kaa?ttu)?$|திற(?:க்க|ந்து)?$",
        ),
    ),
    (Intent.CODE_DEBUG, _all(r"\b(?:error|bug|mistake)\b.*\bin (?:this|the) (?:file|code)\b")),
    (
        Intent.FILE_SEARCH,
        _all(
            r"^(?:find|search|look for|locate|where is)\b"
            r"(?!.*\bin (?:an?|this|the|my) (?:file|document)\b)"
            r".*\b(?:files?|folders?|documents?|pdfs?|"
            r"photos?|on my (?:pc|computer|laptop))\b",
            r"\bfile\w*\b.*\b(?:thedu|kandupidi)\b|கோப்பு.*தேடு",
        ),
    ),
    (
        Intent.TRANSLATE,
        _all(
            r"^translate\b",
            r"\bin(?:to)? (?:tamil|english|hindi|malay)\b.{0,12}$",
            r"\b(?:tamil|english|hindi|malay)\s*(?:la|le|il|ku|kku)\s+(?:translate|convert|sollu|"
            r"solli|sollanum|eppadi|epdi|maa?thu)",
            r"^what(?:'s| is) the (?:tamil|english|hindi|malay)\b.*\bfor\b",
            r"(?:ஆங்கில|தமிழ|இந்திய?|ஹிந்திய?)(?:த்தில்|ில்|ில)\s+(?:சொல்|மாற்|எப்படி|என்ன)",
            r"மொழிபெயர்",
        ),
    ),
    (
        Intent.CODE_DEBUG,
        _all(
            r"^(?:debug|fix)\b.*\b(?:code|bug|error|function|script|program)\b",
            r"\b(?:why|what).{0,40}\b(?:error|exception|traceback|bug)\b",
            r"\b\w*(?:type|value|syntax|key|index|name|attribute|import|reference|runtime|pointer|"
            r"cast|state|bounds|assertion)(?:exception|error)s?\b",
            r"Traceback \(most recent call last\)",
            r"\bcode\b.*\b(?:problem|error|thappu|work aagala)\b",
        ),
    ),
    (
        Intent.CODE_WRITE,
        _all(
            r"^(?:write|create|generate|make|give)\b.*\b(?:code|function|script|program|class|"
            r"query|regex|component|unit tests?)\b",
            r"\b(?:code|function|program|query|script|component|class|regex)\s+"
            r"(?:e(?:zh|l)u(?:dh|th)[iu])",
            r"(?:code|function|program|query|script|component|class|கோட்|நிரல்)\s+(?:எழுது|எழுதி|உருவாக்)",
        ),
    ),
    (
        Intent.CODE_EXPLAIN,
        _all(
            r"^(?:explain|review|describe)\b.*\b(?:code|function|script|program|class|query)\b",
            r"\bcode\b.*\b(?:explain|check|puriya\w*|vilakk?u\w*)\b",
            r"(?:கோட்|கோடை|நிரலை|code)\s+விளக்",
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
        _all(
            r"^(?:add|create|show|list|finish|complete)\b(?!.*\bto (?:the|this|a) task$)"
            r".*\b(?:tasks?|to-?do(?: list)?)\b"
        ),
    ),
    (
        Intent.NOTE,
        _all(
            r"^(?:take|make|add|write|create|save|show|open)\b"
            r"(?!.*\bnote (?:to|for) (?!self\b|my ?self\b|me\b)).*\bnotes?\b",
            r"^note down\b",
        ),
    ),
    (
        Intent.SYSTEM,
        _all(
            r"^(?:is|are) (?:it|the (?:laptop|pc|computer|battery)|my (?:laptop|pc|computer)|you) "
            r"(?:still )?(?:charging|plugged in)\W*$",
            r"^how much charge\b|\bcharge\b.*\b(?:evlo|evvalo|evvalavu|irukk?u)\b",
            r"சார்ஜ்\s.*(?:எவ்வளவு|இருக்கு)",
            r"\b(?:battery|disk space|free space|free memory|memory usage|ram usage|cpu usage)\b",
            r"^(?:show )?(?:system|pc|laptop|computer) (?:info|information|status)\b",
            r"^(?:show )?(?:my )?(?:cpu|gpu|ram|processor|graphics card) "
            r"(?:info|information|status|load)\W*$",
            r"^how (?:much|busy|full) .*\b(?:ram|memory|disk|storage|cpu|gpu|processor)\b"
            r".*\b(?:free|left|used|busy|have)\b",
            r"^how (?:busy|full) is (?:the |my )?(?:cpu|gpu|processor|memory|ram|disk)\W*$",
            r"^(?:which|what) (?:gpu|cpu|processor|graphics card) do i have\W*$",
            r"\b(?:battery|ram|memory|disk|storage|space)\b.*\b(?:evlo|evvalo|evvalavu)\b",
            r"பேட்டரி|(?:மெமரி|நினைவகம்|டிஸ்க்|சேமிப்பிடம்)\s.*எவ்வளவு",
        ),
    ),
    (
        Intent.TIME,
        _all(
            r"^what(?:'s| is)? (?:the )?(?:time|date|day)(?: is it)?(?: now| today)?\W*$",
            r"^(?:time|date)(?: enna| now)?\W*$",
            r"\b(?:mani|time|date|thethi)\s+enna\b",
            r"^(?:innai?k+u?i?\s+)?enna\s+ki(?:zh|l|z)amai\W*$|^(?:இன்னைக்கு|இன்று)\s+என்ன\s+கிழமை\W*$",
            r"மணி என்ன|தேதி என்ன",
        ),
    ),
)
# Asking how, what or why about these is a conversation, not a request to do them.
_ACTIONS = frozenset(NOT_YET) | frozenset(HOW) | {
    Intent.REMINDER, Intent.WHATSAPP, Intent.EMAIL,
}  # fmt: skip
# "What's on my screen?" and "where is that file?" are requests; "how do I ...?" is not.
_ASKED_ABOUT = frozenset({Intent.SCREEN, Intent.CALENDAR, Intent.FILE_SEARCH})
_HOW = re.compile(r"^(?:how|why|should|explain)\b", re.I)
_WORKING = re.compile(
    r"^(?:who|when|where|which|how (?:do|does|can|to|is a|are)|why|explain|what is an?)\b", re.I
)
# "Create a task manager app in React", "add an event listener": work on a program, not in Eva.
_CRAFT = re.compile(
    r"\b(?:app|application|website|function|class|database|sql|api|script|css|html|python|java|"
    r"javascript|typescript|react|kotlin|node|django|listener|handler|button|column|cron|queue|"
    r"logging|component|repo|(?:in|from) (?:the|a) (?:\w+ )?table)\b",
    re.I,
)
_HELPS = frozenset({Intent.NOTE, Intent.TASK, Intent.CALENDAR})
_REMINDER_TABLE = re.compile(
    r"\breminders? (?:table|column|class|component|model|service|app)\b", re.I
)
_MAKES = re.compile(r"^(?:create|make|build|write|add|implement|set up)\b", re.I)
_TOPIC = re.compile(r"\b(?:explained|meaning|definition)\W*$", re.I)


def plain_request(text: str) -> str:
    """The request without "Eva, could you please"."""
    asked = _TAIL.sub("", _LEAD.sub("", " ".join(text.split()))).strip()
    return _GIVE.sub("pannu", asked)


def recognise(text: str) -> Intent:
    asked = plain_request(text)
    if _TOPIC.search(asked):
        return Intent.CONVERSATION
    if told_later(asked):
        return Intent.REMINDER
    for intent, patterns in _RULES:
        if any(p.search(asked) for p in patterns):
            question = _HOW if intent in _ASKED_ABOUT else _QUESTION
            if intent is Intent.SYSTEM and _WORKING.match(asked) and "do i have" not in asked:
                return Intent.CONVERSATION
            if intent in _ACTIONS and question.match(asked):
                return Intent.CONVERSATION
            craft = _CRAFT if intent in _HELPS else _REMINDER_TABLE
            about = intent in _HELPS or intent is Intent.REMINDER
            if about and not asked.casefold().startswith("remind") and craft.search(asked):
                return Intent.CODE_WRITE if _MAKES.match(asked) else Intent.CONVERSATION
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
