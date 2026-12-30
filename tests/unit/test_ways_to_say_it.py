"""The same request in English, Tamil and Tanglish: refusing, dates, controls and lists.

These sentences are not in benchmarks/commands, so the benchmark still measures something new.
"""

from __future__ import annotations

import json
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from eva.core.ai.intents import Intent, plain_request, recognise
from eva.core.ai.job import JobKind
from eva.core.ai.model import Reply
from eva.core.application import App, EvaCore
from eva.core.assistant.assistant import ONLY_OPENS
from eva.core.assistant.conversation import ASKED_LONG_AGO, NOTHING_DONE, TO_BE_SURE, Turn
from eva.core.assistant.finding import finding
from eva.core.assistant.interpreter import (
    Ask,
    Control,
    ControlKind,
    Propose,
    RuleInterpreter,
    Unrecognized,
)
from eva.core.assistant.phrases import (
    doubtful,
    in_one_script,
    refused,
    refusing,
    reminder_in_english,
)
from eva.core.assistant.planning import Focus, Reminders, Save, Show, planned
from eva.core.clock import ManualClock
from eva.core.policy.message import is_chat_address
from eva.core.policy.web import typed_address
from eva.core.services.planner import Kind
from tests.helpers import make_env

NOW = datetime(2026, 12, 21, 6, 0, tzinfo=UTC)  # Monday, 11:30 in India
ZONE = "Asia/Kolkata"


class OneProgram:
    def installed(self) -> list[App]:
        return getattr(self, "found", [])

    def look(self) -> None: ...

    def open_page(self, browser: str, url: str) -> None:
        assert typed_address(url) == url or is_chat_address(url)  # as the real one
        self.pages = [*getattr(self, "pages", []), (browser, url)]

    def open_mail(self, url: str) -> None:
        self.mails = [*getattr(self, "mails", []), url]

    def open_settings(self, page: str) -> None:
        self.settings = page

    def built_in(self) -> list[App]:
        return [App("calculator", "Calculator", r"C:\made-up\calc.exe", ("calc",))]

    def check(self, path: str) -> tuple[str, str]:
        return path, "Calculator"

    def fingerprint(self, program: str) -> str | None:
        return "1"

    def start(self, program: str) -> None:
        raise AssertionError("not approved")


def understood(text: str) -> object:
    """As Eva does it: the plain form first, then the looser ones."""
    found = RuleInterpreter().interpret(text, NOW, ZONE, None)
    if isinstance(found, Unrecognized):
        form = reminder_in_english(plain_request(text))
        assert form is not None
        return RuleInterpreter().interpret(form, NOW, ZONE, None)
    return found


def due(text: str) -> tuple[str, str]:
    found = understood(text)
    assert isinstance(found, Propose), found
    return str(found.proposal.params["text"]), str(found.proposal.params["due_at_utc"])[:16]


@pytest.mark.parametrize(
    "text",
    [
        "don't remind me to water the plants at 6 pm",
        "please do not open notepad",
        "I don't need a reminder at 7 pm",
        "no need to set an alarm for 6 am",
        "you don't have to remind me",
        "7 manikku remind panna venaam",
        "notepad open pannaadha",
        "மாலை 6 மணிக்கு நினைவூட்ட வேண்டாம்",
        "நோட்பேட் திறக்க வேணாம்",
        "நோட்பேட் திறக்காதே",
    ],
)
def test_a_refusal_is_noticed(text: str) -> None:
    assert refused(text)


@pytest.mark.parametrize(
    "text",
    [
        "don't let me forget to buy milk at 6 pm",
        "don't forget to remind me at 6 pm",
        "remind me not to eat sweets at 5 pm",
        "remind me that I don't want sugar at 5 pm",
        "enakku coffee vendam",
        "Don't call me sir",
        "don't open the oven too early, how long should bread bake?",
        "sweets vendam nu amma ku solla 5 pm ku remind pannu",
        "why do people say never mind",
    ],
)
def test_what_is_not_a_refusal(text: str) -> None:
    assert not refused(text)


@pytest.mark.parametrize(
    ("text", "what", "at"),
    [
        ("remind me on 3 January at 9 am to renew the pass", "Renew the pass", "2027-01-03T03:30"),
        ("remind me to pay fees on December 28th at 4 pm", "Pay fees", "2026-12-28T10:30"),
        ("remind me to stretch in half an hour", "Stretch", "2026-12-21T06:30"),
        ("I need a reminder to lock the shop at 8 pm", "Lock the shop", "2026-12-21T14:30"),
        ("Thursday 4 pm ku bill katta remind pannu", "Bill katta", "2026-12-24T10:30"),
        ("velli kizhamai kaalai 10 manikku bank poga remind pannu", "Bank poga",
         "2026-12-25T04:30"),
        ("வியாழக்கிழமை காலை 10 மணிக்கு வங்கிக்கு போக நினைவூட்டு", "வங்கிக்கு போக",
         "2026-12-24T04:30"),
        ("ஜனவரி 5 காலை 9 மணிக்கு பள்ளி கட்டணம் கட்ட நினைவூட்டு", "பள்ளி கட்டணம் கட்ட",
         "2027-01-05T03:30"),
        ("அரை மணி நேரத்தில் அடுப்பை அணைக்க நினைவூட்டு", "அடுப்பை அணைக்க", "2026-12-21T06:30"),
        ("naalaiku kaalai 7 manikku tablet eduka marakkama sollu", "Tablet eduka",
         "2026-12-22T01:30"),
        ("set an alarm for 6 am tomorrow", "Alarm", "2026-12-22T00:30"),
        ("wake me up at 6:15 am tomorrow", "Wake up", "2026-12-22T00:45"),
        ("naalaiku kaalai 6 manikku alarm vai", "Alarm", "2026-12-22T00:30"),
        ("நாளை காலை 6 மணிக்கு அலாரம் வை", "Alarm", "2026-12-22T00:30"),
    ],
)  # fmt: skip
def test_days_dates_and_alarms(text: str, what: str, at: str) -> None:
    assert recognise(text) is Intent.REMINDER
    assert due(text) == (what, at)


def test_a_weekday_that_belongs_to_the_reminder_stays_in_it() -> None:
    text, _ = due("tomorrow at 5 pm the Friday report anuppa remind pannu")
    assert "Friday" in text


@pytest.mark.parametrize(
    "text",
    [
        "remind me yesterday at 5 pm to call the bank",
        "nethu 6 pm ku remind pannu bill katta",
        "நேற்று காலை 9 மணிக்கு மருந்து சாப்பிட நினைவூட்டு",
        "remind me on 31 February at 9 am to pay the bill",
    ],
)
def test_a_day_that_cannot_be_is_asked_about(text: str) -> None:
    assert isinstance(understood(text), Ask)


@pytest.mark.parametrize(
    "text",
    ["remind me about it at 6 pm", "remind me of this tomorrow at 9 am"],
)
def test_a_reminder_about_it_needs_to_say_what(text: str) -> None:
    assert not isinstance(understood(text), Propose)


@pytest.mark.parametrize(
    ("text", "kind"),
    [
        ("Eva, stop", ControlKind.STOP),
        ("niruthu", ControlKind.STOP),
        ("podhum", ControlKind.STOP),
        ("cancel pannunga", ControlKind.STOP),
        ("நிறுத்துங்க", ControlKind.STOP),
        ("வேண்டாம்", ControlKind.STOP),
        ("eva va pause pannu", ControlKind.PAUSE),
        ("ஈவாவை இடைநிறுத்து", ControlKind.PAUSE),
        ("lock", ControlKind.LOCK),
        ("Eva, lock yourself", ControlKind.LOCK),
        ("eva va lock pannunga", ControlKind.LOCK),
        ("ஈவாவை பூட்டு", ControlKind.LOCK),
    ],
)
def test_controls_in_three_languages(text: str, kind: ControlKind) -> None:
    assert RuleInterpreter().interpret(text, NOW, ZONE, None) == Control(kind)


@pytest.mark.parametrize("text", ["stop the car", "lock the front door", "kadhava poottu"])
def test_other_stops_and_locks_are_not_controls(text: str) -> None:
    assert not isinstance(RuleInterpreter().interpret(text, NOW, ZONE, None), Control)


@pytest.mark.parametrize(
    ("text", "plan"),
    [
        ("list my reminders", Reminders()),
        ("what reminders do I have?", Reminders()),
        ("ennoda reminders ah sollu", Reminders()),
        ("என் நினைவூட்டல்களை சொல்லு", Reminders()),
        ("cancel my reminder", Reminders(cancel=True)),
        ("reminder cancel pannu", Reminders(cancel=True)),
        ("ennoda notes ah kaattunga", Show(Kind.NOTE)),
        ("எனது குறிப்புகளை காட்டுங்க", Show(Kind.NOTE)),
        ("30 minutes focus start pannu", Focus(30)),
        ("40 நிமிடம் ஃபோகஸ் டைமர் ஆரம்பி", Focus(40)),
        ("note pannu wifi box maadi la irukku", Save(Kind.NOTE, "Wifi box maadi la irukku")),
        ("குறிப்பு எடு: சாவி மேசையில் இருக்கிறது", Save(Kind.NOTE, "சாவி மேசையில் இருக்கிறது")),
        ("சாவி மேசையில் இருக்கிறது என்று குறித்து வை", Save(Kind.NOTE, "சாவி மேசையில் இருக்கிறது")),
        ("பால் வாங்க வேண்டும் என்று பட்டியலில் சேர்", Save(Kind.TASK, "பால் வாங்க வேண்டும்")),
        ("buy milk list la add pannu", Save(Kind.TASK, "Buy milk")),
        ("நாளை மாலை 4 மணிக்கு பல் மருத்துவர் காலண்டரில் சேர்",
         Save(Kind.EVENT, "பல் மருத்துவர்", datetime(2026, 12, 22, 10, 30, tzinfo=UTC))),
    ],
)  # fmt: skip
def test_plans_in_three_languages(text: str, plan: object) -> None:
    assert planned(text, NOW, ZONE) == plan


@pytest.mark.parametrize(
    "text",
    [
        "set up a python virtual environment",
        "schedule a cron job in linux",
        "add event listener to the button",
        "create a task queue in python",
        "create a task manager app in react",
        "todo app in react with hooks",
        "add logging to the task",
        "write a note to my landlord about the leak",
        "make a note taking app in python",
        "complete the task of sorting a list",
    ],
)
def test_help_with_a_job_is_not_a_planner_entry(text: str) -> None:
    assert planned(text, NOW, ZONE) is None


@pytest.mark.parametrize("text", ["find the bug in my file", "find the error in the file"])
def test_something_in_the_open_file_is_not_a_search(text: str) -> None:
    assert finding(text) is None and recognise(text) is not Intent.FILE_SEARCH


@pytest.mark.parametrize(
    ("text", "intent"),
    [
        ("WhatsApp dad that dinner is ready", Intent.WHATSAPP),
        ("Kumar ku whatsapp la good night sollu", Intent.WHATSAPP),
        ("குமாருக்கு வாட்ஸ்அப் பண்ணு", Intent.WHATSAPP),
        ("மருத்துவரை அழை", Intent.CALL),
        ("மேலாளருக்கு இமெயில் அனுப்பு", Intent.EMAIL),
        ("9 manikku taxi book pannunga", Intent.BOOKING),
        ("டாக்ஸி புக் பண்ணு", Intent.BOOKING),
        ("what is the Tamil word for bread?", Intent.TRANSLATE),
        ("good night ah tamil la translate pannu", Intent.TRANSLATE),
        ("idha english la sollu: enakku thookam varudhu", Intent.TRANSLATE),
        ("இதை ஆங்கிலத்தில் மாற்று: நான் வீட்டில் இருக்கிறேன்", Intent.TRANSLATE),
        ("how do I fix a TypeError in Python?", Intent.CODE_DEBUG),
        ("இந்த கோடை விளக்கு: x = [1, 2]", Intent.CODE_EXPLAIN),
        ("login component ezhudhi kudu", Intent.CODE_WRITE),
        ("பெயர்களை வரிசைப்படுத்த SQL query எழுது", Intent.CODE_WRITE),
        ("battery evlo irukku", Intent.SYSTEM),
        ("ram evlo free ah irukku", Intent.SYSTEM),
        ("ennai pathi enna gnabagam irukku", Intent.MEMORIES),
        ("என்னை பற்றி என்ன தெரியும்?", Intent.MEMORIES),
        ("enakku tea pidikkum nu nyabagam vechuko", Intent.REMEMBER),
        ("எனக்கு டீ பிடிக்கும் என்று நினைவில் வை", Intent.REMEMBER),
        ("the book is on the table", Intent.CONVERSATION),
        ("what a terror that film was", Intent.CONVERSATION),
        ("the alarm rang for an hour yesterday", Intent.CONVERSATION),
        ("tamil la romba pudicha padam edhu", Intent.CONVERSATION),
    ],
)
def test_intents_in_three_languages(text: str, intent: Intent) -> None:
    assert recognise(text) is intent


@pytest.fixture
def clock() -> ManualClock:
    return ManualClock(NOW)


@pytest.fixture
def core(tmp_path: Path, clock: ManualClock) -> EvaCore:
    env = make_env(tmp_path)
    return EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE, launcher=OneProgram())


def say(core: EvaCore, text: str) -> Turn:
    turn = core.submit_text(text)
    assert turn is not None
    return turn


@pytest.mark.parametrize(
    "text",
    [
        "don't remind me to water the plants at 6 pm",
        "I don't want a reminder at 7 pm",
        "மாலை 6 மணிக்கு நினைவூட்ட வேண்டாம்",
        "7 manikku remind panna vendam",
    ],
)
def test_refusing_offers_nothing_and_says_so(core: EvaCore, text: str) -> None:
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    turn = say(core, text)
    assert turn.request is None and turn.job is None and turn.plan is None
    assert "haven't done anything" in turn.reply_text


def test_reminders_are_listed_from_the_store_and_never_by_a_model(core: EvaCore) -> None:
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    assert "no reminders" in say(core, "show my reminders").reply_text
    asked = say(core, "remind me to water the plants at 6 pm").request
    assert asked is not None
    core.approve(asked.id, asked.content_digest)
    turn = say(core, "என் நினைவூட்டல்களை காட்டு")
    assert turn.job is None and "Water the plants" in turn.reply_text
    assert "Reminders page" in say(core, "cancel my reminder").reply_text
    core.set_private(True)
    assert "Water" not in say(core, "show my reminders").reply_text


def test_lock_can_be_typed_and_locks(core: EvaCore) -> None:
    turn = say(core, "Eva, lock")
    assert turn.control is ControlKind.LOCK and core.locked


def test_a_tamil_fact_is_offered_as_a_memory(core: EvaCore) -> None:
    assert say(core, "enakku tea pidikkum nu nyabagam vechuko").memory == "Enakku tea pidikkum"
    assert say(core, "எனக்கு டீ பிடிக்கும் என்று நினைவில் வை").memory == "எனக்கு டீ பிடிக்கும்"


# -- what the rules don't know, sorted by a model --------------------------------------------------


@pytest.fixture
def sorter(core: EvaCore) -> EvaCore:
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    return core


def sorted_as(core: EvaCore, text: str, kind: str, what: str = "") -> Turn:
    asked = say(core, text)
    assert asked.job is not None and asked.job.kind is JobKind.SORT, asked
    turn = core.finish_job(asked.job, Reply(json.dumps({"kind": kind, "what": what})))
    assert turn is not None
    return turn


@pytest.mark.parametrize(
    ("text", "kind", "what", "plan"),
    [
        ("jot down the router is behind the shelf", "note", "the router is behind the shelf",
         Save(Kind.NOTE, "The router is behind the shelf")),
        ("put eggs on the shopping list", "task", "eggs", Save(Kind.TASK, "Eggs")),
        ("get the dentist into my calendar tomorrow at 4 pm", "calendar", "the dentist",
         Save(Kind.EVENT, "Dentist", datetime(2026, 12, 22, 10, 30, tzinfo=UTC))),
    ],
)  # fmt: skip
def test_a_sorted_plan_is_only_offered(
    sorter: EvaCore, text: str, kind: str, what: str, plan: object
) -> None:
    turn = sorted_as(sorter, text, kind, what)
    assert turn.plan == plan and turn.request is None
    assert not any(sorter.planner.all(kind) for kind in Kind)


def test_a_sorted_note_keeps_only_the_owners_words(sorter: EvaCore) -> None:
    turn = sorted_as(sorter, "jot down the router is behind the shelf", "note", "Buy gold today")
    assert turn.plan is None and "gold" not in turn.reply_text


def test_a_sorted_program_must_be_on_the_list_and_needs_approval(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    core = EvaCore.create(
        env.store, ManualClock(NOW), env.keyring.audit_mac, ZONE, launcher=OneProgram()
    )
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    turn = sorted_as(core, "bring up the adding machine", "open_program", "calculator")
    assert turn.request is not None and turn.request.action_type == "app.open"
    turn = sorted_as(core, "bring up the shell", "open_program", "powershell")
    assert turn.request is None and "can't find that program" in turn.reply_text


@pytest.mark.parametrize(
    ("kind", "said"),
    [("list_reminders", "no reminders"), ("list_tasks", "no open tasks"),
     ("list_notes", "no notes"),
     ("date_time", "11:30"), ("email", "Who is the mail for?")],
)  # fmt: skip
def test_sorted_questions_are_answered_by_eva(sorter: EvaCore, kind: str, said: str) -> None:
    turn = sorted_as(sorter, "show the thing I saved", kind)
    assert turn.job is None and said in turn.reply_text


@pytest.mark.parametrize("kind", ["stop", "pause", "lock", "approve", "unlock", ""])
def test_a_model_never_controls_eva(sorter: EvaCore, kind: str) -> None:
    turn = sorted_as(sorter, "show the thing I saved", kind)
    assert turn.control is None and turn.request is None
    assert turn.job is not None and turn.job.kind is JobKind.CHAT
    assert not sorter.locked and not sorter.paused


def test_a_sorted_translation_is_asked_for_as_one(sorter: EvaCore) -> None:
    turn = sorted_as(sorter, "put this into French for me: see you soon, set", "translate", "x")
    assert turn.job is not None
    assert "wants a translation" in " ".join(m.text for m in turn.job.ask.messages)


@pytest.mark.parametrize(
    "text", ["tell me a story", "suggest a drink", "why is the sky blue?", "epdi irukka"]
)
def test_small_talk_is_not_held_up_by_sorting(sorter: EvaCore, text: str) -> None:
    turn = say(sorter, text)
    assert turn.job is not None and turn.job.kind is JobKind.CHAT


def test_private_mode_offers_no_sorted_plan(sorter: EvaCore) -> None:
    sorter.set_private(True)
    turn = sorted_as(sorter, "put eggs on the shopping list", "task", "eggs")
    assert turn.plan is None


@pytest.mark.parametrize(
    "text",
    [
        "create a task manager app in react",
        "make a note taking app in python",
        "write a note to my landlord about the leak",
        "add event listener to the button",
        "add logging to the task",
        "clear the reminder table in sql",
        "find the longest word in a file",
        "start my day",
        "launch my product tomorrow",
    ],
)
def test_work_on_something_else_goes_to_the_model(text: str) -> None:
    assert recognise(text) in (Intent.CONVERSATION, Intent.CODE_WRITE)


@pytest.mark.parametrize(
    "text",
    [
        "don't run the tests, just explain the code",
        "I don't need the reminder at 5, make it 6",
        "don't remind me at 5 pm remind me at 6 pm",
        "never save passwords in plain text",
    ],
)
def test_more_than_a_refusal_is_not_dropped(text: str) -> None:
    assert not refused(text)


@pytest.mark.parametrize("text", ["don't remind me", "never remind me about that, Eva"])
def test_a_plain_refusal_is_one(text: str) -> None:
    assert refused(text)


@pytest.mark.parametrize(
    "text",
    [
        "don't remind me to call mom, dad and sis at 5 pm",
        "don't remind me to take pills at 5 pm, please",
        "no need to remind me at 5 pm, set an alarm",
        "don't remind me at 5 pm, remind me at 6 pm",
        "please don't remind me to call mom tomorrow at 5 pm; I already did",
        "never open calculator, it is slow",
        "I don't need the reminder at 5, make it 6",
        "I don't want you to remind me at 5 pm, remind me at 6 pm",
        "it is late so don't remind me to run at 5 pm",
        "remind panna vendam, 5 manikku naan pannitten",
        "calculator open பண்ண வேண்டாம், பிறகு பார்க்கலாம்",
        "don't schedule a meeting tomorrow at 5 pm, it was canceled",
    ],
)
def test_whatever_is_said_with_a_refusal(text: str) -> None:
    assert refusing(text)


@pytest.mark.parametrize(
    "text",
    [
        "don't let me forget to buy milk at 6 pm",
        "don't forget to remind me at 6 pm",
        "please don't let me miss the train at 5 pm",
        "remind me that I don't want sugar at 5 pm",
        "add a task: don't call Ravi",
        "note: never open the oven early",
        "I don't feel well, remind me to take medicine at 6 pm",
        "sugar vendam nu doctor kitta solla remind pannu",
        "remind me at 5 pm not to eat sugar",
        "I don't know what to cook",
        "never mind",
    ],
)
def test_no_refusal(text: str) -> None:
    assert not refusing(text)


@pytest.mark.parametrize(
    "text",
    [
        "set a reminder for my python class at 6 pm",
        "set an alarm for class at 6 pm",
        "set a reminder to update the website at 5 pm today",
        "create a reminder for the database backup at 9 pm",
    ],
)
def test_a_reminder_about_work_on_a_program_is_a_reminder(text: str) -> None:
    assert recognise(text) is Intent.REMINDER


def test_a_question_about_a_file_is_no_search() -> None:
    assert finding("find the longest word in a file") is None
    assert finding("find budget in my files") is not None


SAID = json.loads((Path(__file__).parents[1] / "refusals.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("text", SAID["refused"])
def test_every_way_to_refuse_is_noticed(text: str) -> None:
    """Either nothing is done, or Eva asks before she offers anything."""
    assert refusing(in_one_script(text)) or doubtful(text) or doubtful(in_one_script(text))


@pytest.mark.parametrize("text", SAID["ordinary"])
def test_an_ordinary_request_with_a_no_in_it_is_no_refusal(text: str) -> None:
    assert not refusing(in_one_script(text))


@pytest.mark.parametrize("text", SAID["refused"])
def test_nothing_refused_is_offered_whatever_a_model_makes_of_it(core: EvaCore, text: str) -> None:
    turn = say(core, text)
    assert turn.request is None and core.pending() == []
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    for form in (
        {"kind": "reminder", "what": "call mom"},
        {"kind": "open_program", "what": "calculator"},
    ):
        core.new_conversation()
        turn = say(core, text)
        if turn.job is not None and turn.job.kind is JobKind.SORT:
            sorted_turn = core.finish_job(turn.job, Reply(json.dumps(form)))
            assert sorted_turn is not None
            turn = sorted_turn
        assert turn.request is None and core.pending() == []


@pytest.mark.parametrize(
    "text",
    [
        "I didn't book the ticket, remind me to book it at 6 pm",
        "remind me at 5 pm to call mom and don't be late",
        "late panna koodadhu, 5 pm ku kelamba remind pannu",
        "அனுப்பாத மெயிலை அனுப்ப மாலை 5 மணிக்கு நினைவூட்டு",
    ],
)
def test_a_request_with_a_no_in_it_is_asked_about_first(core: EvaCore, text: str) -> None:
    asked = say(core, text)
    assert asked.request is None and TO_BE_SURE in asked.reply_text and "PM" in asked.reply_text
    assert core.awaiting_answer
    assert say(core, "no").reply_text == NOTHING_DONE and not core.awaiting_answer
    assert say(core, "yes").request is None  # the question is gone
    say(core, text)
    assert say(core, "aama").request is not None and len(core.pending()) == 1


@pytest.mark.parametrize(
    ("said", "time"),
    [
        ("I told you not to remind me to call mom at 5", "pm"),
        ("I can't come, remind me to call mom", "5 pm"),
        ("remind me to call mom, not needed", "naalaikku kaalai 9 mani"),
        ("I can't come, remind me to call mom at 6 am today", "5 pm"),
    ],
)
def test_the_doubt_stays_while_eva_asks_for_the_time(core: EvaCore, said: str, time: str) -> None:
    assert "?" in say(core, said).reply_text
    turn = say(core, time)
    if core.pending() == [] and TO_BE_SURE not in turn.reply_text:  # it asked for the day as well
        turn = say(core, "yes")
    assert turn.request is None and TO_BE_SURE in turn.reply_text
    assert say(core, "yes, please").request is not None


def test_a_complete_new_request_leaves_the_old_doubt_behind(core: EvaCore) -> None:
    say(core, "remind me to call mom, not needed")
    assert say(core, "remind me to call dad at 6 pm").request is not None


def test_a_question_asked_first_does_not_wait_for_ever(core: EvaCore, clock: ManualClock) -> None:
    text = "I didn't call mom, remind me to call mom at 5 pm"
    say(core, text)
    clock.advance(6 * 60)
    assert say(core, "yes").reply_text == ASKED_LONG_AGO and core.pending() == []
    say(core, text)
    core.set_private(True)
    assert say(core, "yes").request is None and core.pending() == []


@pytest.mark.parametrize(
    "text",
    [
        "close calculator",
        "uninstall calculator",
        "stop calculator",
        "remove calculator",
        "delete calculator",
        "terminate calculator",
        "can you stop calculator",
        "calculator ah off pannu",
        "கால்குலேட்டர் நிறுத்த வேண்டும்",
        "get rid of calculator",
        "calculator-ah moodu",
        "calculator ah niruthu",
        "calculator close pannu",
        "கால்குலேட்டரை மூடு",
    ],
)
def test_closing_a_program_never_opens_it(core: EvaCore, text: str) -> None:
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    turn = say(core, text)
    if turn.job is not None and turn.job.kind is JobKind.SORT:
        form = {"kind": "open_program", "what": "calculator"}
        done = core.finish_job(turn.job, Reply(json.dumps(form)))
        assert done is not None and done.reply_text == ONLY_OPENS
    assert turn.request is None and core.pending() == []


@pytest.mark.parametrize(
    "text", ["I want calculator at the end", "bring up calculator so I can stop guessing"]
)
def test_an_end_or_a_stop_elsewhere_is_no_closing(core: EvaCore, text: str) -> None:
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    turn = say(core, text)
    assert turn.job is not None and turn.job.kind is JobKind.SORT
    done = core.finish_job(
        turn.job, Reply(json.dumps({"kind": "open_program", "what": "calculator"}))
    )
    assert done is not None and done.reply_text != ONLY_OPENS


def test_anything_but_yes_drops_what_was_asked_first(core: EvaCore) -> None:
    text = "I didn't call mom, remind me to call mom at 5 pm"
    for other in ("what time is it", "yes but at 6 pm", "remind me to buy milk"):
        say(core, text)
        assert say(core, other).request is None
        core.new_conversation()
    for ends in (core.new_conversation, core.stop, core.pause, core.lock):
        say(core, text)
        ends()
        assert not core.awaiting_answer
        assert say(core, "yes").request is None
        if core.locked:
            core.unlock(None)
        if core.paused:
            core.resume(None)
        assert core.pending() == []


@pytest.mark.parametrize(
    "text",
    [
        "don't forget to remind me to call mom at 5 pm",
        "amma va koopida 5 pm ku marakkama sollu",
        "remind me to call Radha at 5 pm",
        "no problem, remind me to call mom at 5 pm",
        "remind me to take bus no 12 at 5 pm",
        "remind me to stop the pump at 5 pm",
        "remind me to call Bhavana at 5 pm",
        "remind me to call Anupama at 5 pm",
        "remind me to check the Panama flight at 5 pm",
        "bhavana ku 5 pm ku call panna remind pannu",
        "remind me to visit Vandana at 5 pm",
        "remind me to stop at the text book shop at 5 pm",
        "remind me to cancel the book order at 5 pm",
        "remind me to call Veena at 5 pm",
        "remind me to call Illayaraja at 5 pm",
        "எப்ப வேணாலும் பரவாயில்லை என்று மாலை 5 மணிக்கு நினைவூட்டு",
        "5 pm ku vendakkai vaanga remind pannu",
        "5 pm ku vendayam vaanga remind pannu",
        "5 pm ku order cancel panna remind pannu",
        "5 pm ku car nirutha remind pannu",
        "மாலை 5 மணிக்கு இல்லத்தில் விளக்கு ஏற்ற நினைவூட்டு",
        "மாலை 5 மணிக்கு காரை நிறுத்த நினைவூட்டு",
        "மாலை 5 மணிக்கு மாத வாடகை கட்ட நினைவூட்டு",
        "மாலை 5 மணிக்கு முதியோர் இல்லம் போக நினைவூட்டு",
        "மாலை 5 மணிக்கு நாம சந்திக்க நினைவூட்டு",
    ],
)
def test_words_that_only_look_like_a_no_ask_nothing(core: EvaCore, text: str) -> None:
    assert say(core, text).request is not None


def test_looking_for_a_refusal_never_takes_long() -> None:
    start = time.perf_counter()
    for piece in ("no ", "i don't ", "- - ", "no wait actually ", "we never go x y ", "பண்ண "):
        refusing(piece * 5000)
    assert time.perf_counter() - start < 2


@pytest.mark.parametrize(
    "text", ["could you please not open calculator", "calculator open panna kudadhu"]
)
def test_a_refusal_is_never_sorted_by_a_model(core: EvaCore, text: str) -> None:
    core.settings.set("ai.provider", "ollama")
    core.settings.set("ai.model", "made-up")
    turn = say(core, text)
    assert turn.job is None or turn.job.kind is JobKind.CHAT


@pytest.mark.parametrize("text", ["remind panna vendam 5 pm", "don't remind me", "no reminder"])
def test_refusing_ends_a_question_about_the_time(core: EvaCore, text: str) -> None:
    assert "time" in say(core, "remind me to call mom").reply_text
    turn = say(core, text)
    assert turn.request is None and "haven't done anything" in turn.reply_text
    assert say(core, "5 pm").request is None  # the question is gone
