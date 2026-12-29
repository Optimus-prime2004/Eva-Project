"""What the Tamil recogniser writes, as somebody would type it.

It writes everything in Tamil letters: "கால் பண்ண ரிமைண்ட் பண்ணு" for "call panna remind pannu",
and times in words. Here the common English words go back to English letters and times to numbers,
so that the same rules read what was said and what was typed. It translates nothing: a word that
isn't in these lists stays as it was heard.
"""

from __future__ import annotations

import re
import unicodedata

_ENGLISH = """
remind: ரிமைண்ட் ரெமைண்ட் ரொமைண்ட் ரொமண்ட் ரெமைங் ரெமைன்ட் ரிமைன்
reminder: ரிமைண்டர் ரெமைண்டர்
reminders: ரிமைண்டர்ஸ் ரெமைண்டர்ஸ் ரிமைண்டஸ் ரமைண்டஸ்
call: கால் கோல்
open: ஓபன் ஓப்பன்
start: ஸ்டார்ட்
stop: ஸ்டாப்
pause: பாஸ் போஸ்
lock: லாக்
cancel: கேன்சல்
approve: அப்ரூவ்
save: சேவ்
send: செண்ட்
delete: டிலீட்
check: செக்
submit: சப்மிட்
book: புக்
join: ஜாயின் ஜோயின் ஜோய்ன்
renew: ரெநியூ ரினியூ
explain: எக்ஸ்ப்ளைன் எக்ஸ்ப்ளன்
translate: ட்ரான்ஸ்லேட் டிரான்ஸ்லேட்
calculator: கால்குலேட்டர் கேல்குலேட்டர் கேல்கிலேரர் கால்கலிட்டர்
notepad: நோட்பேட் நோட்பேட்
browser: பிரவுசர் பிரௌசர் ப்ரௌசர் பரவுசர்
file explorer: ஃபைல்எக்ஸ்ப்ளோரர் பைல்எக்ஸ்புளோரர்
VS Code: விஎஸ்கோட்
file: ஃபைல் ஃபாயில்
files: ஃபைல்ஸ்
folder: ஃபோல்டர்
note: நோட்
notes: நோட்ஸ்
list: லிஸ்ட் லெஸ்ட்
to-do list: டூடூலிஸ்ட் டுடூலிஸ்ட் டூலிஸ்ட்
task: டாஸ்க்
tasks: டாஸ்க்ஸ்
calendar: காலண்டர் கேலண்டர்
meeting: மீட்டிங்
appointment: அப்பாயிண்ட்மெண்ட் அப்பாயின்ட்மென்ட்
alarm: அலாரம் அலாம்
timer: டைமர் டைமை
focus: ஃபோகஸ் போகஸ்
time: டைம்
date: டேட்
minutes: மினிட்ஸ் மினட்ஸ்
minute: மினிட்
message: மெசேஜ்
mail: மெயில் மேல்
email: இமெயில் ஈமெயில்
WhatsApp: வாட்ஸ்அப் வாட்ஸப் வாட்ஸ்ஆப்
ticket: டிக்கெட்
train: ட்ரெயின் ட்ரெய்ன்
cab: கேப்
code: கோட்
query: குவெரி குயிரி
SQL: சீக்வல் எஸ்கியூஎல்
React: ரியாக்ட்
component: கம்போனென்ட் கம்பொனெண்ட்
button: பட்டன்
error: எரர்
english: இங்கிலீஷ் இங்கிலிஷ்
dentist: டெண்டிஸ்ட் டென்டிஸ்ட் ஜெண்டிஸ்ட் டேண்டிஸ்ட்
doctor: டாக்டர்
hospital: ஹாஸ்பிட்டல்
medicine: மெடிசின் மெடிசன்
office: ஆபீஸ் ஆஃபீஸ் ஆஃபிஸ்
invoice: இன்வாய்ஸ்
passport: பாஸ்போர்ட் பேஸ்போர்ட்
lunch: லஞ்ச் லன்ச்
standup: ஸ்டாண்டப் ஸ்டேண்டப்
timesheet: டைம்ஷீட்
parcel: பார்சல்
budget: பட்ஜெட்
report: ரிப்போர்ட்
invoice: இன்வொய்ஸ்
walking: வாக்கிங்
laptop: லேப்டாப்
charge: சார்ஜ்
door: டோர்
team: டீம்
computer: கம்ப்யூட்டர்
memory: மெமரி மெமோரி
battery: பேட்டரி
percent: பர்சன்ட் பெர்சன்ட்
night: நைட்
"""
# Said without the English word being meant, unless a word like "பண்ணு" follows.
_ONLY_BEFORE_DO = frozenset({"call", "pause", "mail", "lock", "book", "cab", "stop"})
_CONTROLS = frozenset({"stop", "pause", "lock"})  # these also count when said alone
# Everyday Tamil words now, that the Tamil rules know: they stay as they are.
_KEPT = frozenset({"alarm", "calculator", "browser", "ticket", "parcel", "calendar"})
_ENDINGS = (
    ("க்கு", "க்கு"), ("கு", "க்கு"), ("ல", "ல"), ("லா", "ல"), ("ில்", "ல"), ("ில", "ல"), ("ஐ", "ஐ"),
    ("ை", "ஐ"), ("ா", "ஆ"), ("ஆ", "ஆ"), ("வா", "ஆ"),
)  # fmt: skip

_UNITS = {
    "ஒன்று": 1, "ஒரு": 1, "ஒண்ணு": 1, "இரண்டு": 2, "ரெண்டு": 2, "மூன்று": 3, "மூணு": 3,
    "நான்கு": 4, "நாலு": 4, "ஐந்து": 5, "அஞ்சு": 5, "ஆறு": 6, "ஏழு": 7, "எட்டு": 8, "ஒன்பது": 9,
    "ஒம்பது": 9, "பத்து": 10, "பதினொன்று": 11, "பதினொண்ணு": 11, "பதினொந்து": 11, "பன்னிரண்டு": 12,
    "பனிரண்டு": 12, "பனிரெண்டு": 12, "பன்னெண்டு": 12, "பதிமூன்று": 13, "பதினான்கு": 14,
    "பதினைந்து": 15, "பதினஞ்சு": 15, "பதினாறு": 16, "பதினேழு": 17, "பதினெட்டு": 18,
    "பத்தொன்பது": 19, "இருபது": 20, "முப்பது": 30, "நாற்பது": 40, "ஐம்பது": 50, "அறுபது": 60,
    "ஒன்": 1, "டூ": 2, "த்ரீ": 3, "ஃபோர்": 4, "போர்": 4, "ஃபைவ்": 5, "பைவ்": 5, "சிக்ஸ்": 6,
    "செவன்": 7, "எயிட்": 8, "எயட்": 8, "நைன்": 9, "டென்": 10, "லெவன்": 11, "இலெவன்": 11,
    "டுவெல்வ்": 12, "டவெல்வ்": 12, "தர்டி": 30, "தேர்ட்டி": 30, "ஃபிப்டீன்": 15, "பிப்டீன்": 15,
}  # fmt: skip
_TENS = {
    "இருபத்தி": 20, "இருபத்து": 20, "முப்பத்தி": 30, "முப்பத்து": 30, "நாற்பத்தி": 40,
    "நாற்பத்து": 40, "ஐம்பத்தி": 50, "ஐம்பத்து": 50,
}  # fmt: skip
_SAME = str.maketrans({
    "ா": "", "ே": "ெ", "ோ": "ொ", "ீ": "ி", "ூ": "ு", "ஃ": "", "ண": "ன", "ந": "ன", "ள": "ல", "ழ": "ல",
    "ற": "ர", "ஆ": "அ", "ஈ": "இ", "ஊ": "உ", "ஏ": "எ", "ஓ": "ஒ", "்": "",
})  # fmt: skip
_DO = re.compile(r"(?:பண்ண|பன்யூ|பேன்யூ|பண்ணி|பண்ணு)\S*|செய்\S*|போடு|வை")
_LAST_DO = re.compile(r"(?:பண்ண[ாே]?|பன்[யி]?ூ|பேன்யூ|பண்ணோ|பேனு)")
_MIND = re.compile(r"\S{0,3}(?:மைண்ட்|மண்ட்|மிண்ட்|மைங்)")
_PART_OF_DAY = re.compile(r"காலை\S*|காலில\S*|காலைல|மாலை\S*|மதிய\S*|இரவு|நைட்|சாயங்\S*|ராத்திரி\S*")
_COUNTED = re.compile(r"பேர|நாள|நாட்கள|ரூபா|தடவை|முறை|கிலோ|மாத்திரை|நிமி|மினி|மணிநேர|மணி நேர")
_UNIT = re.compile(r"மணி\S*|நிமி\S*|மினி\S*|மினட்\S*")
_SPOKEN_WRONG = {
    "சாயங்கலம்": "சாயங்காலம்", "இனைக்கு": "இன்னைக்கு", "எவ்ளோ": "எவ்வளோ", "மரியம்": "மதியம்",
    "மனக்கு": "மணிக்கு", "மணக்கு": "மணிக்கு", "மானக்கு": "மணிக்கு", "மானக்கூ": "மணிக்கு",
    "நினைவுட்டு": "நினைவூட்டு", "மொழிபயர்": "மொழிபெயர்", "டைம": "டைமர்", "மறக்கம": "மறக்காம",
    "காலில": "காலைல", "காலில்": "காலையில்", "மணிக்கோ": "மணிக்கு",
    "மனிக்கு": "மணிக்கு", "மானிக்கு": "மணிக்கு", "மானிக்கூ": "மணிக்கு",
}  # fmt: skip


def _key(word: str) -> str:
    """Words that sound nearly the same get the same key: "ரிமைண்ட்", "ரிமைன்ட்"."""
    return re.sub(r"(.)\1+", r"\1", word.translate(_SAME))


_WORDS: dict[str, str] = {}
_ALONE: dict[str, str] = {}  # letter for letter: "பஸ்" is a bus, not a pause
for _line in _ENGLISH.split("\n"):
    _word, _, _said = _line.partition(": ")
    for _way in _said.split():
        _WORDS.setdefault(_key(_way), _word)
        if _word in _CONTROLS:
            _ALONE[_way] = _word


def _clean(text: str) -> str:
    text = unicodedata.normalize("NFC", text)
    text = re.sub("\u0bcd{2,}", "\u0bcd", text)
    # A vowel sign after a sign, or at the start of a word, is no letter anybody could type.
    text = re.sub("([\u0bbe-\u0bcd])[\u0bbe-\u0bcc]+", r"\1", text)
    return " ".join(re.sub("(?:^|(?<=\\s))[\u0bbe-\u0bcd]+", "", text).split())


def _english(word: str, following: str) -> str | None:
    """The English word this is, with its Tamil ending."""
    for ending, typed in (("", ""), *_ENDINGS):
        if ending and not word.endswith(ending):
            continue
        stem = word[: len(word) - len(ending)] if ending else word
        found = _WORDS.get(_key(stem)) if len(stem) >= 3 else None
        if found is None or found in _KEPT:
            continue
        if found in _ONLY_BEFORE_DO and not _DO.fullmatch(following):
            continue
        if found in _CONTROLS and stem not in _ALONE:
            continue
        return f"{found} {typed}".strip()
    return None


def _number(words: list[str], i: int) -> tuple[int, int, str] | None:
    """A number said at ``i``: its value, how many words it took, and an ending on it."""
    word = words[i]
    if word in _TENS and i + 1 < len(words):
        for ending in ("", "க்கு"):
            one = _UNITS.get(words[i + 1].removesuffix(ending))
            if one is not None and one < 10 and words[i + 1].endswith(ending):
                return _TENS[word] + one, 2, ending
    for ending in ("", "ம்", "க்கும்", "க்கு", "க்கோ"):
        if word.endswith(ending) and (value := _UNITS.get(word.removesuffix(ending))) is not None:
            return value, 1, ending
    return None


def _is_time(words: list[str], after: int, ending: str) -> bool:
    """Whether two numbers are a time: "ten fifteen o'clock", not "ten to fifteen minutes"."""
    if after < len(words) and words[after].startswith("மணி"):
        return not words[after + 1 : after + 2] or not words[after + 1].startswith("நேர")
    return bool(ending) or after >= len(words)


def _after_part(before: list[str]) -> bool:
    return bool(before) and _PART_OF_DAY.fullmatch(before[-1]) is not None


def _times(words: list[str]) -> list[str]:
    """ "ஒன்பது நாற்பத்தி ஐந்து மணிக்கு" as "9:45 மணிக்கு". Other numbers stay words."""
    out: list[str] = []
    i = 0
    while i < len(words):
        first = _number(words, i)
        if first is None:
            out.append(words[i])
            i += 1
            continue
        hour, used, ending = first
        minutes = None
        if not ending and hour <= 12 and i + used < len(words):
            second = _number(words, i + used)
            told = second is not None and _is_time(words, i + used + second[1], second[2])
            if second is not None and _after_part(out) and second[0] in (15, 30, 45):
                # "in the evening five thirty Priya ...", but not "for ten to thirty people"
                told = told or not _COUNTED.match(" ".join(words[i + used + second[1] :]))
            if second and 10 <= second[0] < 60 and told:
                minutes, ending = second[0], second[2]
                used += second[1]
        after = words[i + used] if i + used < len(words) else ""
        timed = _UNIT.fullmatch(after) or ending or minutes is not None
        beside = _after_part(out)
        if not (_UNIT.fullmatch(after) or (beside and timed)):
            out += words[i : i + used]
            i += used
            continue
        out.append(f"{hour}:{minutes:02d}" if minutes is not None else str(hour))
        if not _UNIT.fullmatch(after):
            out.append("மணிக்கு")
        i += used
    return out


# What English put into Tamil letters hardly ever has: these endings and everyday words.
_TAMIL_END = re.compile(
    r"(?:க்கு|த்தில்|கிறது|கிறார்\S*|ப்பட்ட\S*|ுடன்|வில்லை|த்து|ிருந்து|களை|கள்|களின்|களில்|ட்டு|ந்து|டும்|"
    r"லாம்|வும்|ன்னு|ண்ணு|ண்டு|ணும்|மான|னார்|ள்ள|க்க|த்த|க்கும்|த்தை|ட்ட|றது|ல்ல|ங்க)$"
)
_TAMIL_WORD = frozenset(
    """
    இது அது இந்த அந்த என்ன எப்படி எப்போ எங்க எங்கே யார் நான் நீ நீங்கள் எனக்கு உனக்கு என் உன் என்ற ஒரு
    மற்றும் ஆனால் இல்லை இல்ல வேணும் வேண்டும் வேண்டாம் வேணாம் போடு சொல்லு பாரு காட்டு எடு திற தேடு மணி
    மணிக்கு நாளை நாளைக்கு இன்று இன்னைக்கு காலை காலையில் காலில மாலை இரவு மதியம் சாயங்காலம் பண்ணு பண்ண
    பண்ணி பத்தி பற்றி ஈவா செய் செய்ய போக போகணும் ஆக என பல சில அவர் அவர்கள் மேலும் பின்னர் முதல் வரை
    """.split()
)


def sounds_tamil(text: str) -> bool:
    """Whether what the Tamil recogniser wrote was Tamil or Tanglish, and not English put into
    Tamil letters. False also when there is too little to tell.

    The limits were chosen on 75 English and 75 Tamil clips; see benchmarks/results/speech.md."""
    words = text.split()
    if len(words) < 3:
        return False
    tamil = sum(w in _TAMIL_WORD or _TAMIL_END.search(w) is not None for w in words)
    return tamil >= len(words) * (0.4 if len(words) < 8 else 0.15)


def as_typed(text: str) -> str:
    said = _clean(text).split()
    alone = {_ALONE.get(w, "") for w in said if w != "ஈவா"}
    if len(alone) == 1 and alone <= _CONTROLS:
        return alone.pop()
    words = _times([_SPOKEN_WRONG.get(w, w) for w in said])
    out: list[str] = []
    i = 0
    while i < len(words):
        following = words[i + 1] if i + 1 < len(words) else ""
        pair = _WORDS.get(_key(words[i] + following)) if following else None
        if pair is not None and pair not in _KEPT and " " not in words[i]:
            out.append(pair)
            i += 2
            continue
        if _MIND.fullmatch(words[i]) and _DO.fullmatch(following):
            out.append("remind")
        else:
            out.append(_english(words[i], following) or words[i])
        i += 1
    if len(out) > 2 and out[0] == "note" and out[1] == "பண்ண":
        out[1] = "பண்ணு"
    if len(out) > 1:  # the short vowel that ends a request is easily misheard
        if _LAST_DO.fullmatch(out[-1]):
            out[-1] = "பண்ணு"
        out[-1] = re.sub("(?<=[டபண])\u0bcb$", "\u0bc1", out[-1])
        out[-1] = {"நினைவூட்ட": "நினைவூட்டு"}.get(out[-1], out[-1])
    return " ".join(out)
