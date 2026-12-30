"""Asking a model what kind of request a message is, when Eva's rules can't tell.

The answer is a form with fixed kinds. It is only a suggestion: a time is read from the owner's
words by Eva's own rules, words the owner didn't use are dropped, nothing is saved without Save and
nothing is done without an approval. A model is never asked about Stop, Pause or Lock, and never
sees a file or the screen here.
"""

from __future__ import annotations

import re

from eva.core.ai.model import Ask, Message, Role
from eva.core.assistant.desktop import names_a_control
from eva.core.domain.models import JsonValue

LONGEST = 300  # a longer message is a conversation, not a command
KINDS = (
    "conversation", "reminder", "list_reminders", "note", "list_notes", "task", "list_tasks",
    "calendar", "list_calendar", "open_program", "find_file", "translate", "code", "pc_status",
    "date_time", "message", "email", "call", "booking", "volume_up", "volume_down", "mute",
    "unmute", "brightness_up", "brightness_down", "play_pause", "next_track", "previous_track",
    "close_program", "minimise_program", "minimise_all", "windows_settings", "web_search",
    "pending_work", "day_plan", "focus_timer",
)  # fmt: skip
_SCHEMA: JsonValue = {
    "type": "object",
    "properties": {
        "kind": {"type": "string", "enum": list(KINDS)},
        "what": {"type": "string"},
    },
    "required": ["kind", "what"],
}
_TEXT = """Sort the owner's message to their PC assistant. It may be English, Tamil, or Tamil in \
English letters (Tanglish).
kind, one of:
reminder: they want to be reminded later, or say they must not forget something
list_reminders, list_notes, list_tasks, list_calendar: they want to see what is saved
note: write something down. task: add to a to-do or shopping list. calendar: add a meeting or event
open_program: start a program such as calculator, notepad, browser
find_file: look for a file. translate: put words into another language
code: write, explain or fix program code
pc_status: battery, memory or disk of this PC. date_time: the time or date now
message: send a chat message. email: send an email. call: phone somebody. booking: book something
volume_up, volume_down, mute, unmute: the sound of this PC, also when they only say it is too loud \
or too quiet. brightness_up, brightness_down: its screen, also when it is too dark or too bright
play_pause, next_track, previous_track: the music or video that is playing
close_program, minimise_program: a window; what is the program. minimise_all: all windows
windows_settings: open a settings page such as wifi or bluetooth; what is its English name
web_search: look something up or play it on a website such as YouTube or Google; what is only the \
words to search for, without the name of the website
pending_work: what is still to be done. day_plan: what is on today. focus_timer: a timer to focus
conversation: everything else. A question, a statement such as "the meeting is at 5", small talk, \
or something they do NOT want done
what: the thing itself in the owner's own words and spelling, without the time and without words \
like "remind me" or "add". For open_program its usual English name. "" if there is none.
Examples:
"jot down that the plumber's fee is 500" -> note, "the plumber's fee is 500"
"rice um dal um vaanganum, list la podu" -> task, "rice um dal um vaanganum"
"கேமரா ஆப் வேணும்" -> open_program, "camera"
"doctor appointment miss panna koodadhu naalaiku 5 pm" -> reminder, "doctor appointment"
"enna reminders set panniruken" -> list_reminders, ""
"paattu sariya kekkave illa" -> volume_up, ""
"iruttaa theriyudhu display" -> brightness_up, ""
"anirudh songs youtube la potu vidu" -> web_search, "anirudh songs"
"edge ku velai mudinjidhu, close" -> close_program, "edge"
"don't touch the volume" -> conversation, ""
"I love rainy days" -> conversation, ""
Answer only with JSON."""

# Words that make a message worth sorting: a time or a day, not wanting to forget ...
_CUE = re.compile(
    r"\b(?:\d{1,2}(?::\d{2})?\s?(?:am|pm)|tomorrow|tonight|naa?lai\w*|innai\w*|innik\w*|mani\w*|"
    r"in \d+ (?:min|hour)\w*|forget|marakk\w*|maran\w*|miss|make sure|alert|notify|alarm|"
    r"reminders?|notes?|to-?do|tasks?|calendar|calculator|notepad|browser|battery)\b"
    r"|நாளை|இன்று|இன்னைக்கு|மணி|மறக்|அலாரம்|நினைவூட்ட|குறிப்ப|பட்டியல|காலண்ட|பேட்டரி",
    re.I,
)
# ... or an order: how English ones begin, and how Tamil and Tanglish ones end.
_ORDER = re.compile(
    r"^(?:add|put|make|create|save|jot|log|keep|record|show|list|open|launch|start|bring|fire|pull|"
    r"find|look|search|locate|set|schedule|plan|mark|check|get|send|ping|text|message|dial|ring|"
    r"call|phone|book|reserve|order|translate|convert|run|don'?t)\b"
    r"|\b(?:pann[iu]\w*|pod[ui]\w*|v(?:ai|ei|echi)\w*|kaa?ttu\w*|kud[ui]\w*|ed[iu]\w*|thed[iu]\w*|"
    r"thira\w*|anup+[iu]\w*|e(?:zh|l)u(?:dh|th)\w*|ser\w*|maa?th\w*|v[ae]?e?ndum|venum)$"
    r"|(?:செய்|பண்ணு|போடு|வை|காட்டு|எடு|எழுது|தேடு|திற|அனுப்பு|சேர்|மாற்று|தொடங்கு|வேண்டும்|வேணும்|கொடு|குடு)"
    r"(?:ங்க|ங்கள்|யவும்|க்கவும்|வும்)?$",
    re.I,
)


def worth_sorting(asked: str) -> bool:
    asked = asked.rstrip(".!? ")
    return len(asked) <= LONGEST and bool(
        _CUE.search(asked) or _ORDER.search(asked) or names_a_control(asked)
    )


def sort_ask(text: str) -> Ask:
    messages = (Message(Role.SYSTEM, _TEXT), Message(Role.OWNER, text))
    return Ask(messages, max_tokens=120, temperature=0.0, schema=_SCHEMA)
