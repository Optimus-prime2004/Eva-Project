"""Reminders asked for in Tamil, in Tanglish, or in looser English, put into the plain form that
the rule interpreter reads: "remind me to <what> tomorrow at 8:00 am".

Only words for days, times and "remind" are recognised; everything else is kept as typed, and is
shown in the approval window. Anything unclear stays unclear, so the interpreter asks.
"""

from __future__ import annotations

import re

from eva.core.ai.intents import TOLD_LATER
from eva.core.assistant.timeparse import MONTHS

_REMIND_WORD = re.compile(
    r"(?:gn|ny|nj)[aiy]*bagam?\w*|remind(?:er|um)?|ஞாபக\S*|நினைவூட்ட\S*|நினைவு\S*", re.I
)
_FILLERS = frozenset(
    """
    paduthu paduthunga padutha paduthuda paduthanum pannu pannunga panni pannuda podu podunga vai
    vainga veinga set sollu sollunga kudu enakku enaku ennai enna's naa nu nnu endru enru endu eva
    konjam please pls oru me a an the ஈவா எனக்கு என்னை என்று னு ஒரு கொஞ்சம் படுத்து படுத்துங்க
    பண்ணு பண்ணுங்க வை வைக்கவும் செய் சொல்லு
    """.split()
)
_YESTERDAY = re.compile(
    r"ne(?:t|th|tr|tt)h?u(?:k+[ui]?)?|nethi?k+u|yesterday|நேற்று|நேத்து|நேற்றைக்கு", re.I
)
_ARTICLES = frozenset({"a", "an", "the", "me"})
_TODAY = re.compile(r"inn?[aiy]+k+u?i?|today|இன்று|இன்னைக்கு|இன்றைக்கு", re.I)
_TOMORROW = re.compile(r"naa?lai?k+[ui]?|naa?la[iy]|naalaki|tomorrow|tmrw?|நாளைக்கு|நாளை", re.I)
_MORNING = re.compile(r"kaa?lai(?:y?i?la|yil)?|morning|காலை(?:யில்|ல)?", re.I)
_LATER = re.compile(
    r"maa?lai(?:y?i?la|yil)?|saa?ya[nr]\w*|madhi?ya[mn]\w*|mathi?ya[mn]\w*|evening|afternoon|"
    r"மாலை(?:யில்|ல)?|சாயங்கால\S*|மதிய\S*|மத்தியான\S*",
    re.I,
)
_NIGHT = re.compile(r"raa?th?iri(?:y?i?la)?|night|nite|இரவு|ராத்திரி\S*|நைட்", re.I)
_OCLOCK = re.compile(r"mani(?:k+[ui]?|ki)?|மணி(?:க்கு)?|o'?clock", re.I)
_MINUTES = re.compile(r"nimi(?:sh|d)a\w*|minutes?|mins?|நிமிட\S*|நிமிஷ\S*", re.I)
_HOURS = re.compile(r"mani ?nera\w*|hours?|hrs?|மணி ?நேர\S*", re.I)
NUMBERS = {
    word: number
    for number, words in {
        1: "oru onnu ஒரு", 2: "rendu irandu இரண்டு ரெண்டு", 3: "moonu moondru மூணு மூன்று",
        4: "naalu naangu நாலு நான்கு", 5: "anju ainthu aindhu அஞ்சு ஐந்து", 6: "aaru ஆறு",
        7: "ezhu elu ஏழு", 8: "ettu எட்டு", 9: "onbadhu ombadhu ஒன்பது ஒம்பது", 10: "pathu பத்து",
        15: "padhinanju pathinanju பதினைந்து பதினஞ்சு", 20: "irubadhu iruvadhu இருபது",
        30: "muppadhu முப்பது", 40: "naapadhu நாற்பது", 45: "naapathanju நாற்பத்தைந்து",
    }.items()
    for word in words.split()
}  # fmt: skip
_AFTER = re.compile(r"kazhi(?:ch|th)\S*|kali(?:ch|th)\S*|apparam|aprom|la|later|கழித்து|பிறகு", re.I)
_HALF = re.compile(r"araa?i?|half|அரை|அர", re.I)
_NEXT = re.compile(r"next|adutha|அடுத்த", re.I)
# Said after a day: "friday ku", "வெள்ளிக்கிழமை அன்று".
_ON_DAY = re.compile(r"ku|kku|annaikku|annikku|andru|anru|அன்று|அன்னைக்கு", re.I)
_KIZHAMAI = r"\s*(?:ki(?:zh|l|z)amai)(?:k+[ui]?)?"
_KIZHAMAI_TA = r"(?:க்)?\s*கிழமை\S*"
_WEEKDAYS = (
    ("monday", re.compile(rf"monday|thingal(?:{_KIZHAMAI})?|திங்கட்?(?:ள்)?(?:{_KIZHAMAI_TA})?", re.I)),
    ("tuesday", re.compile(rf"tuesday|sevvaa?i(?:{_KIZHAMAI})?|செவ்வாய்(?:{_KIZHAMAI_TA})?", re.I)),
    ("wednesday", re.compile(rf"wednesday|[bp]u(?:dh|th)an(?:{_KIZHAMAI})?|புதன்(?:{_KIZHAMAI_TA})?", re.I)),
    ("thursday", re.compile(rf"thursday|v(?:i|y)y?aa?(?:zh|l)a[nk]?(?:{_KIZHAMAI})?|வியாழ(?:ன்)?(?:{_KIZHAMAI_TA})?", re.I)),
    ("friday", re.compile(rf"friday|velli(?:{_KIZHAMAI})?|வெள்ளி(?:{_KIZHAMAI_TA})?", re.I)),
    ("saturday", re.compile(rf"saturday|sani(?:{_KIZHAMAI})?|சனி(?:{_KIZHAMAI_TA})?", re.I)),
    ("sunday", re.compile(rf"sunday|(?:ny|gn|nj)aa?yi?(?:r|tr|ttr)[ui]k?(?:{_KIZHAMAI})?|ஞாயிறு|ஞாயிற்று{_KIZHAMAI_TA}", re.I)),
)  # fmt: skip
_MONTHS_TA = ("ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்",
              "அக்டோபர்", "நவம்பர்", "டிசம்பர்")  # fmt: skip
_DAY_NUMBER = re.compile(r"(\d{1,2})(?:st|nd|rd|th|ஆம்)?", re.I)
_CLOCK = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?(am|pm|a\.m\.?|p\.m\.?)?", re.I)
_MERIDIEM = re.compile(r"(a|p)\.?m\.?", re.I)
_SKIP = frozenset({"at", "on", "in", "by"})


def _month(word: str) -> str | None:
    """The English month, with any ending taken off: "டிசம்பர்", "december"."""
    low = word.casefold()
    for index, name in enumerate(MONTHS):
        tamil = _MONTHS_TA[index]
        if low in (name, name[:3]) or word == tamil or (len(tamil) > 2 and word.startswith(tamil)):
            return name
    return None


# "calculator open பண்ணு", "bread list ல போடு": Tanglish in both scripts at once. The small Tamil
# words right after an English one are read as if typed in English letters; nothing else changes.
_SMALL = {
    "பண்ணு": "pannu", "பண்ணுங்க": "pannunga", "பண்ண": "panna", "பண்ணிடு": "pannidu",
    "காட்டு": "kaattu", "சொல்லு": "sollu", "போடு": "podu", "தேடு": "thedu", "வை": "vai",
    "அனுப்பு": "anuppu", "எழுது": "ezhudhu", "எழுதி": "ezhudhi", "குடு": "kudu", "எடு": "edu",
    "எடுத்துக்கோ": "eduthuko", "ஆ": "ah", "ஐ": "ah", "ல": "la", "க்கு": "ku", "னு": "nu", "என்ன": "enna",
    "வேண்டாம்": "vendam", "வேணாம்": "venam", "எப்படி": "eppadi", "சேர்": "add", "திற": "open pannu",
}  # fmt: skip
_AFTER_ENGLISH = re.compile(
    r"(?<=[A-Za-z0-9])(\s+|(?=[\u0b80-\u0bff]))([\u0b80-\u0bff]+)(?=[\s.,!?:]|$)"
)


def in_one_script(text: str) -> str:
    def small(match: re.Match[str]) -> str:
        said = _SMALL.get(match[2])
        return match[0] if said is None else f" {said}"

    for _ in range(4):  # "list ல போடு": the second word follows the first
        again = _AFTER_ENGLISH.sub(small, text)
        if again == text:
            break
        text = again
    return text


# Not wanting something done: "don't remind me", "alarm vaika vendam", "திறக்க வேண்டாம்".
_ASKED = (
    r"(?:remind|open|launch|start|lock|pause|set|schedule|send|e-?mail|text|message|book|"
    r"save|note|wake|run|alarm)"
)
_ACT = (
    r"(?:remind(?:ing|ers?)?|open(?:ing)?|launch(?:ing)?|start(?:ing)?|lock(?:ing)?|paus(?:e|ing)|"
    r"set(?:ting)?|schedul(?:e|ing)|send(?:ing)?|e-?mail|text|message|book|sav(?:e|ing)|add(?:ing)?|"
    r"put|note|wake|waking|run(?:ning)?|alarms?)"
)
_ACTING = (
    r"(?:remind|open|launch|start|lock|paus|sett|schedul|send|text|messag|book|sav|add|putt|wak|runn)"
    r"ing"
)
_PLEASE = r"^(?:(?:please|kindly|hey|eva|ok|okay|no|actually|sorry|and|but)\b[\s,.!]*)*"
# "பண்ணாதே", "திறக்காதீர்கள்", "panna vendam", "reminder thevai illa": whatever stands around it.
_STEM = (
    r"(?:பண்ண|செய்ய|திறக்க|தொறக்க|பூட்ட|வைக்க|வெக்க|அனுப்ப|நினைவூட்ட|நினைவுபடுத்த|ஞாபகப்படுத்த|ஞாபகபடுத்த|"
    r"சேர்க்க|போட|அழைக்க|எழுப்ப|தொடங்க|ஆரம்பிக்க|நிறுத்த)"
)
_TAMIL_NO = (
    # "பண்ணாத" alone ends the sentence: before a noun it is "not done yet"
    rf"(?:{_STEM}ாத(?:(?:ே|ீங்க|ீங்கள்|ீர்கள்|ிங்க|ிங்கள்)(?![\u0b80-\u0bff])|(?=\s*(?:[.!,]|$)))|"
    r"\b(?:pann?|sei?yy?|vai?k+|vek+|th[ior]+ak+|thurak+|anupp|padu?th+|pod|serkk?|ezhupp|niruth+|"
    r"thodang|arambik+)a+(?:(?:dh|th)h?(?:a(?=\s*(?:[.!,]|$))|e|ae|ay|ey|(?:ee|i)ng\w*|eer\w*)|d(?:e|ey|ay|ae))\b|"
    rf"(?:{_STEM}|அலாரம்|நினைவூட்டல்|ரிமைண்டர்|\b(?:panna|seiya|seyya|vaik+a|vek+a|poda|anuppa|"
    rf"th[ior]+ak+a|thurak+a|serkk?a|padu?th+a|ezhuppa|niruth+a|{_ASKED}\w*))\s+"
    r"(?:(?:வேண்டாம்|வேணாம்|வேணா|வேண்டா|கூடாது|தேவை\s?இல்லை|தேவையில்லை|தேவையில்ல|வேண்டியதில்லை|"
    r"அவசியமில்லை|அவசியம் இல்லை)(?![\u0b80-\u0bff])|"
    r"(?:v[ae]e?ndaa?m?|v[ae]e?naa?m?|k(?:oo|u)da+(?:dh|th|d)h?u|the?vai(?:yi)?\s?ill\w*)\b))"
)
_REFUSED = (
    re.compile(
        r"^(?:please |eva,? )*(?:don'?t|do not|never|no need to|(?:you )?(?:don'?t|do not) (?:have|need) to)"
        rf" {_ASKED}\b(?!.*\b{_ASKED} me\b)[^?.!,;]*$",
        re.I,
    ),
    re.compile(
        r"^(?:please |eva,? )*i (?:don'?t|do not) (?:want|need) (?:(?:a|an|any|the) (?:reminder|alarm)|"
        rf"(?:you )?to (?:be reminded|{_ASKED}))\b[^?.!,;]*$",
        re.I,
    ),
    re.compile(rf"{_TAMIL_NO}(?: (?:da|di|pa|eva))?$", re.I),
)


def refused(text: str) -> bool:
    """Whether the owner asks for something not to be done."""
    said = _squeeze(text).replace("\u2019", "'").rstrip(".! ")
    said = re.sub(r",\s*eva$", "", said, flags=re.I)
    if re.match(r"never \w+ (?!me\b|it\b|this\b|that\b|the\b|my\b)", said, re.I):
        return False  # "never save passwords in plain text": a rule somebody talks about
    return len(said) <= 160 and any(p.search(said) for p in _REFUSED)


# "Don't ..." and more after it: "don't remind me at 5 pm, remind me at 6 pm". What belongs to the
# refusal can't be told apart safely, so none of it may become something to approve.
_DONT = r"(?:do\s?n'?t|do not|never)"
# These say no to nothing Eva does. Speech has no commas, so each is taken for a pause.
_HARMLESS = re.compile(
    rf"\b(?:{_DONT}|no need to) (?:you )?(?:ever )?(?:let (?:me|us) )?"
    r"(?:worry|forget|miss|mind|disturb|sleep|know|care|you think|want to (?:be late|miss|forget)|"
    r"(?:like|remember) \w+|have (?!to\b|(?:a|an|any|the) (?:reminder|alarm))\w+)\b|"
    r"\bno (?:problem|hurry|worries|rush)\b|\bnot (?:today|now|tomorrow|yet)\b",
    re.I,
)
# What follows is something to keep or to say later, even if it holds a "don't".
_KEEPS = re.compile(
    rf"{_PLEASE}(?:remember|remind me|wake me|note|(?:take|make|save|write|add|put|create|schedule|set)\b|"
    r"if|when|unless|why|how|what|who|where|which|is|are|does|do (?:you|i|we|they))\b",
    re.I,
)
_NOT = (
    r"(?:(?:do|wo|need|would)\s?n'?t|(?:do|will|need|would) not|"
    r"did(?:\s?n'?t| not) (?:ask|want|tell|say|need)|no longer|never)"
)
_ON = r"(?:\s+(?!(?:but|and|so|then|because)\b)[\w']+)"  # words of the same clause
_REFUSING = (
    re.compile(rf"{_PLEASE}(?:{_DONT}\s+\w|not\s+{_ACT}\b)", re.I),
    re.compile(
        rf"\b(?:i|you|we)(?:\s+(?:would|rather|really|just|also|you))*\s+{_NOT}{_ON}{{0,6}}?\s+{_ACT}\b",
        re.I,
    ),
    re.compile(rf"\b{_DONT}\s+(?:you\s+)?(?:ever\s+)?{_ACT}\b", re.I),
    re.compile(rf"\bno need\b{_ON}{{0,5}}?\s+{_ACT}\b", re.I),
    re.compile(
        rf"{_PLEASE}(?:no (?:more )?(?:reminders?|alarms?)|(?:stop|avoid|quit) {_ACTING}\b)", re.I
    ),
    re.compile(r"\b(?:can|could|would|will) you (?:please |kindly )?not\b", re.I),
)
# Taken back at the end: "remind me at 5 pm, no wait, don't", "open calculator, no don't open it".
_TAKEN_BACK = re.compile(
    rf"(?:[,.;:?!-]|\b(?:no|wait|actually|sorry)\b|\b[ap]m)\s*(?:(?:no|wait|actually|sorry|please)\b[\s,]*)*"
    rf"{_DONT}(?:\s+(?:do|{_ACT})(?:\s+(?:it|that|this|me|one))*)?\s*[.!]*$|"
    rf"{_PLEASE}remind me not (?:at|on|in|today|tomorrow)\b",
    re.I,
)
# "sugar vendam nu solla remind pannu": somebody's words, to be told later.
_TOLD = re.compile(rf"{_TAMIL_NO}(?!\s*(?:என்று|என|ன்னு|னு|nu|nnu|enru|endru|enra)(?:\s|$))", re.I)


# ... and after a pause, a request of its own.
_THEN_ASKS = re.compile(
    r"\s*[,.;][^\n]*(?:\b(?:pannu\w*|podu\w*|vai|sollu\w*)|பண்ணு\S*|நினைவூட்டு\S*|நினைவுபடுத்து\S*|வை|போடு\S*|"
    r"சொல்லு\S*|திற)\s*[.!]*$",
    re.I,
)
_END = 600


def refusing(text: str) -> bool:
    """Whether the owner refuses something, whatever else they say with it."""
    said = _squeeze(text).replace("\u2019", "'")
    if len(said) > 2 * _END:  # a pasted text: what the owner asks for stands before or after it
        said = f"{said[:_END]} \n {said[-_END:]}"
    told = _TOLD.search(said)
    if told and _THEN_ASKS.match(said, told.end()):
        return False  # the no may be about something else: ``doubtful`` has Eva ask
    if refused(text) or told or _TAKEN_BACK.search(said):
        return True
    said = _HARMLESS.sub(",", said)
    return not _KEEPS.match(said) and any(p.search(said) for p in _REFUSING)


# Any word that may take back or refuse what the rest of a message asks for. No list of refusals is
# ever complete, so a message with one of these gets a question before anything is offered.
_NO_AT_ALL = (
    re.compile(
        r"\b(?:\w+n['\u2019]t|(?:do|did|does|wo|ca|is|are|was|should|would|could|must|need|have|has)nt|"
        r"dnt|not|never|nobody|cannot|nope|nah|nahi|unnecessary|refuse|omit|hate|mistake|useless|pointless|"
        r"zero need|too late|just kidding|disregard|changed? my mind|object to|is wrong|"
        r"cancel(?=\W*$)|"
        r"no(?!\.?\s*\d|\s+(?:problem|hurry|worries|rush)\b)|"
        r"never\s?mind|(?:cancel|scrap|scratch|undo|ignore|drop|forget(?: about)?|skip|leave) (?:that|it|this)|"
        r"(?:forget|skip|cancel|drop|scrap|ignore|avoid|stop|quit|refrain|hold off|instead of|rather than|"
        r"remove|delete|disable|turn off|switch off)"
        rf"\b[^.!?;]{{0,40}}?\b(?:{_ACT}))\b",
        re.I,
    ),
    re.compile(
        r"வேண்டா|வேணா(?!லும்)|வேண்டியதில்|கூடாது|"
        r"இல்ல(?!ம்(?![\u0b80-\u0bff])|த்த(?!ா))|(?:நிறுத்த|நீக்க)(?:ு|ி|வும்)|"
        r"தவிர்(?!க்க(?![\u0b80-\u0bff]))|ரத்து|"
        r"தேவையில்|அவசியமில்|"
        r"ாத(?:ே|ீங்க|ீங்கள்|ீர்கள்|ிங்க|ிங்கள்)?(?![\u0b80-\u0bff])|ாம(?:ல்|லே)?(?![\u0b80-\u0bff])"
    ),
    re.compile(
        # "vendakkai" and "vendayam" are for cooking, and Veena is a name
        r"\bv(?:e|ae|ee)nda++(?!i?k|y)\w*|\bv(?:e|ae)na+(?:[mn]\w*)?\b|\bveena+m\w*|\bvaa?nd?aam\b|"
        r"\w[ae]v(?:e|ae|ee)n(?:da+|a+m)\w*|\btheva\w*ill\w*|"
        r"\b(?:cancel|stop) pann(?!a\b|an)\w*|\bniru[th]+[ui]\w*|\bthooki[dr]u|\bvitt?u[dr]u|"
        r"k(?:oo|u)da+(?:dh|th|d)h?u|(?:\b|y)ill(?:a|ai|e|ay)(?:ng[ae]|m?ma|p?pa|d[ai])?\b|\bed?u(?:th|dh)u[dr]u|"
        r"(?:pann|\bpan|\b(?:seiy?|seyy?|vai?k*|vek*|th[ior]+a?k*|thurak*|anupp?|padu?th*|pod|serkk?|ezhupp?|"
        r"niruth*|thodang|arambik*|sollu?|kud|kodu?))(?:i?d+)?a+(?:(?:dh|th|d)h?(?:a|e|ae|ay|ey|(?:ee|i|aa)ng?\w*|"
        r"(?:ee|aadhi|i)\w*)|ma+l?)\b",
        re.I,
    ),
)
# "don't forget", "don't let me miss", "marakkama", "மறக்காமல்": these ask for more care, not for less.
# "remind me to cancel the order" is about the order. The rest are words that only end like a no.
_NOT_A_NO = re.compile(
    r"\b(?:do\s?n['\u2019]?t|(?:do|must|should|can) ?not|(?:mustn|shouldn|can)['\u2019]?t|never) "
    r"(?:let me )?(?:forget|miss)\b|\bmara\w+|மற\S+|\b(?:panama|anupama)\b|\b(?:cancel|stop) panna\b(?! so[nl])|"
    r"\bremind me to (?:stop|cancel|skip|drop|avoid|quit|ignore|leave|remove|delete|turn off|switch off)\b|"
    r"(?<![\u0b80-\u0bff])(?:மாத|நாம|பாத|நாத|ராம)(?![\u0b80-\u0bff])",
    re.I,
)


def doubtful(text: str) -> bool:
    """Whether a word in it may mean that the owner does not want what the rest asks for."""
    said = _squeeze(text)
    if len(said) > 2 * _END:
        said = f"{said[:_END]} \n {said[-_END:]}"
    said = _NOT_A_NO.sub(",", said)
    return any(p.search(said) for p in _NO_AT_ALL)


_AGREED = frozenset(
    "yes|y|yeah|yep|yup|ok|okay|sure|aama|ama|aamaa|aamam|amam|sari|seri|ஆமா|ஆமாம்|ஆம்|சரி|"
    "எஸ்|யெஸ்|ஓகே".split("|")
)


_DECLINED = frozenset(
    "no|n|nope|nah|vendam|vendaam|venam|venaam|venda|illa|illai|வேண்டாம்|வேணாம்|வேண்டா|இல்லை|இல்ல|நோ".split(
        "|"
    )
)


_POLITE = frozenset("please thing thanks thank you eva da di pa ma".split())


def _only(text: str, words: frozenset[str]) -> bool:
    said = re.findall(r"[^\s.,!]+", text.casefold())
    return any(w in words for w in said) and all(w in words or w in _POLITE for w in said)


def agreed(text: str) -> bool:
    """Whether it is a plain yes and nothing else."""
    return _only(text, _AGREED)


def declined(text: str) -> bool:
    return _only(text, _DECLINED)


# "set a reminder for 5 pm to call mum", "reminder: call mum at 5 pm"
_SET = re.compile(
    r"(?:set|create|make|add|put|give me|i need|i want)\s+(?:me\s+)?(?:a|an|one|the)?\s*reminder\b[\s:,-]*"
    r"(?:to|for|about|that says)?\s*(?P<rest>.*)",
    re.I | re.S,
)
_LABEL = re.compile(r"reminder\s*[:,-]\s*(?P<rest>.+)", re.I | re.S)
_ALARM = re.compile(
    r"(?:set|create|make|put|add)\s+(?:me\s+)?(?:an?|the|my)?\s*alarm\b\s*(?:for|to)?\s*(?P<rest>.*)",
    re.I | re.S,
)
_WAKE = re.compile(r"wake me(?: up)?\b\s*(?P<rest>.*)", re.I | re.S)
_ALARM_WORD = re.compile(r"alarm|அலாரம்", re.I)
_WAKE_WORD = re.compile(r"ezhup+i?|elup+i?|எழுப்பு|எழுப்பி", re.I)
_ALARM_FILLERS = frozenset("ah vidu vidunga vei vechidu on விடு விடுங்க செட் போடு".split())
_TELL = re.compile(
    r"(?P<rest>.+?)\s+(?:marak+aa?ma?l?u?|மறக்காம(?:ல்)?)\s+(?:sollu\w*|சொல்லு\S*|சொல்)", re.I | re.S
)
# "oven off pannanum nu sollu", with a time: to be told then
_THEN = re.compile(r"(?P<rest>.+?)\s+(?:sollu\w*|சொல்லு\S*)", re.I | re.S)
_FORGET = re.compile(
    r"(?:remember to|(?:don'?t|do not) (?:let me )?forget (?:to|about)) (?P<rest>.+)", re.I | re.S
)


class _Times:
    """What the words say about when, and the words that are left."""

    def __init__(self, words: list[str]) -> None:
        self.day = self.meridiem = self.clock = self.relative = ""
        self.night = False
        self.rest: list[str] = []
        index = 0
        while index < len(words):
            index += self._take(words, index)

    @property
    def found(self) -> bool:
        return bool(self.day or self.meridiem or self.clock or self.relative or self.night)

    def _take(self, words: list[str], i: int) -> int:
        """Use the word at ``i``, and those that go with it. Returns how many were used."""
        word = words[i].strip(".,!?\"'“”")
        after = [w.strip(".,!?\"'“”") for w in words[i + 1 : i + 4]] + ["", "", ""]
        if (used := self._date(words, i, word, after)) or (used := self._half(word, after)):
            return used
        number = NUMBERS.get(word.casefold())
        if number is not None and (  # "oru mani nerathula"; "aaru" alone may be a river
            any(p.fullmatch(after[0]) for p in (_MINUTES, _HOURS, _OCLOCK))
        ):
            word = str(number)
        if match := _CLOCK.fullmatch(word):
            hour, minute, mer = match.groups()
            pair = f"{after[0]} {after[1]}"
            if minute is None and mer is None and not self.relative:
                if _HOURS.fullmatch(pair) or _HOURS.fullmatch(after[0]):
                    used = 2 if _HOURS.fullmatch(after[0]) else 3
                    self.relative = f"in {hour} hours"
                    return used + bool(_AFTER.fullmatch(after[used - 1]))
                if _MINUTES.fullmatch(after[0]):
                    self.relative = f"in {hour} minutes"
                    return 2 + bool(_AFTER.fullmatch(after[1]))
            said = _MERIDIEM.fullmatch(after[0])
            plain = i > 0 and words[i - 1].casefold() == "at" and int(hour) <= 12
            if plain and after[0] and not _Times([after[0]]).found:
                plain = False  # "look at 8 houses"
            if (minute or mer or said or plain or _OCLOCK.fullmatch(after[0])) and not self.clock:
                self.clock = f"{hour}:{minute or '00'}"
                if mer or said:
                    self.meridiem = (mer or after[0])[0].lower() + "m"
                used = 1 + bool(said or _OCLOCK.fullmatch(after[0]))
                return used + bool(_ON_DAY.fullmatch(after[used - 1]))  # "5 pm ku"
        part_of_day = any(p.fullmatch(word) for p in (_MORNING, _LATER, _NIGHT))
        if part_of_day and not _beside_a_time(words, i):  # "the morning meeting"
            self.rest.append(words[i])
            return 1
        for pattern, name, value in (
            (_YESTERDAY, "day", "yesterday"),
            (_TODAY, "day", "today"),
            (_TOMORROW, "day", "tomorrow"),
            (_MORNING, "meridiem", "am"),
            (_LATER, "meridiem", "pm"),
        ):
            if pattern.fullmatch(word):
                if not getattr(self, name):
                    setattr(self, name, value)
                return 1
        if _NIGHT.fullmatch(word):
            self.night = True
            return 1
        self.rest.append(words[i])
        return 1

    def _date(self, words: list[str], i: int, word: str, after: list[str]) -> int:
        """A weekday or a date. A weekday counts only beside a time: "the Friday report"."""
        if self.day:
            return 0
        used, day = 0, ""
        number = _DAY_NUMBER.fullmatch(word)
        if number and (month := _month(after[0])):
            used, day = 2, f"on {number.group(1)} {month}"
        elif (month := _month(word)) and (number := _DAY_NUMBER.fullmatch(after[0])):
            if not _OCLOCK.fullmatch(after[1]):
                used, day = 2, f"on {number.group(1)} {month}"
        else:
            for name, pattern in _WEEKDAYS:
                for length in (2, 1):  # "velli kizhamai" is two words
                    said = " ".join([word, *after][:length]).strip()
                    if pattern.fullmatch(said) and _beside_a_time(words, i, length):
                        follows = i > 0 and _NEXT.fullmatch(words[i - 1])
                        if follows and self.rest:
                            self.rest.pop()
                        used, day = (
                            min(length, len(said.split())),
                            ("next " if follows else "") + name,
                        )
                        break
                if used:
                    break
        if used:
            self.day = day
            used += bool(_ON_DAY.fullmatch([word, *after, ""][used]))
        return used

    def _half(self, word: str, after: list[str]) -> int:
        """ "half an hour", "arai mani nerathil"."""
        if self.relative or not _HALF.fullmatch(word):
            return 0
        used = 0
        if after[0].casefold() == "an" and _HOURS.fullmatch(after[1]):
            used = 3
        elif _HOURS.fullmatch(after[0]):
            used = 2
        elif re.fullmatch(r"(?:mani|மணி) ?(?:ner|நேர)\S*", f"{after[0]} {after[1]}", re.I):
            used = 3
        if not used:
            return 0
        self.relative = "in half an hour"
        return used + bool(used < 4 and _AFTER.fullmatch(after[used - 1]))

    def phrase(self) -> str:
        """As the interpreter reads it: "tomorrow at 8:00 am"."""
        if self.relative:
            return self.relative
        meridiem = self.meridiem
        if not meridiem and self.night and self.clock:
            hour = int(self.clock.split(":")[0])
            meridiem = "pm" if 6 <= hour <= 11 else ""  # 12 or 2 "at night" could be either day
        clock = f"at {self.clock} {meridiem}".strip() if self.clock else ""
        return f"{self.day} {clock}".strip()


def _beside_a_time(words: list[str], i: int, length: int = 1) -> bool:
    """Whether "morning" at ``i`` says when: it ends the words, or stands next to a day or time."""
    near = [w.strip(".,!?\"'“”") for w in words]
    rest = near[i + length : i + length + 3]
    after = [w for w in rest if w.casefold() not in _SKIP and not _ON_DAY.fullmatch(w)][:1]
    before = [w for w in near[max(0, i - 3) : i] if w.casefold() not in (*_SKIP, "the")][-1:]
    times = (_CLOCK, _OCLOCK, _TODAY, _TOMORROW, _MERIDIEM, _MORNING, _LATER, _NIGHT)
    return not after or any(p.fullmatch(w) for p in times for w in (*after, *before))


def _squeeze(text: str) -> str:
    return " ".join(text.split())


def reminder_in_english(text: str) -> str | None:
    """A looser reminder in the interpreter's form, or None if this isn't one."""
    text = _squeeze(text).rstrip(".!? ")
    for pattern in (_SET, _LABEL, _FORGET):
        if match := pattern.fullmatch(text):
            return _form(match.group("rest").split(), plain=True)
    for pattern, name in ((_ALARM, "alarm"), (_WAKE, "wake up")):
        if match := pattern.fullmatch(text):
            return _form(match.group("rest").split(), name, plain=True)
    if match := _TELL.fullmatch(text):
        return _form(match.group("rest").split())
    words = text.split()
    for word, name in ((_ALARM_WORD, "alarm"), (_WAKE_WORD, "wake up")):
        if any(word.fullmatch(w) for w in words):
            left = [w for w in words if not word.fullmatch(w)]
            return _form([w for w in left if w.casefold() not in _ALARM_FILLERS], name)
    if TOLD_LATER.search(text) and (match := _THEN.fullmatch(text)):
        return _form(match.group("rest").split())
    kept = [w for w in words if not _REMIND_WORD.fullmatch(w.strip(".,!?"))]
    if len(kept) == len(words):
        return None
    if "remind me" in text.casefold():  # looser words around a plain request
        head, _, tail = text.partition(text[text.casefold().index("remind me") :][:9])
        rest = tail.split()
        if rest[:1] and rest[0].casefold() in ("to", "about", "that"):
            rest = rest[1:]
        return _form([*rest, *_Times(head.split()).phrase().split()])
    return _form(kept)


def without_time(text: str) -> tuple[str, str]:
    """What the words say apart from a day or time, and that day or time as the rules read it."""
    times = _Times(_squeeze(text).rstrip(".!? ").split())
    rest = times.rest
    while times.found and rest and rest[-1].casefold() in _SKIP:
        rest.pop()
    return " ".join(rest), times.phrase()


def _form(words: list[str], unnamed: str = "", *, plain: bool = False) -> str:
    """``plain``: English words, whose articles stay."""
    times = _Times(words)
    fillers = _FILLERS - _ARTICLES if plain else _FILLERS
    rest = [w for w in times.rest if w.strip(".,!?").casefold() not in fillers]
    when = times.phrase()
    if times.found:  # words that only led to the time: "at", "on"
        while rest and rest[-1].casefold() in _SKIP:
            rest.pop()
        while rest and rest[0].casefold() in (*_SKIP, "to", "for"):
            rest.pop(0)
    what = " ".join(rest).strip(" ,.-") or unnamed
    return _squeeze(f"remind me to {what} {when}") if what else _squeeze(f"remind me {when}")


def answer_in_english(text: str) -> str | None:
    """An answer to "what time?" in Tamil or Tanglish: "naalaiku kaalai 8 mani" as "tomorrow at
    8:00 am". None if it isn't one."""
    times = _Times(_squeeze(text).split())
    if times.rest or not times.found:
        return None
    if times.meridiem and not (times.clock or times.day or times.relative):
        return times.meridiem
    return times.phrase() or None
