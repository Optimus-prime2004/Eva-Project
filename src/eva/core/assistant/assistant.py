"""One message in, one answer out: rules first, then what Eva knows itself, then a model.

- The rules decide about controls, reminders and answers to Eva's own questions.
- A model writes text, or sorts an unclear request into a small form. That form is turned into the
  same words an owner would type and goes back through the rules, so a model can suggest a reminder
  but never a date, an approval or anything else.
- The model's work happens elsewhere, on another thread. ``submit`` returns a Job for it, and
  ``finish`` or ``fail`` takes the result. A Job from before a pause, a lock, Stop or a new
  conversation counts for nothing.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from eva.core.ai.dialogue import (
    ATTACHMENT_TOKENS,
    LANGUAGES,
    LENGTHS,
    QUESTION_TOKENS,
    QUESTION_WITH_FILE_TOKENS,
    STYLES,
    Dialogue,
    Preferences,
    cut,
    fitted,
    tokens,
)
from eva.core.ai.intents import (
    CLAIM_NOTE,
    HOW,
    NOT_YET,
    Intent,
    claims_action,
    for_another,
    plain_request,
    recognise,
)
from eva.core.ai.job import Job, JobKind
from eva.core.ai.language import Language, detect
from eva.core.ai.model import PROBLEM_TEXT, Ask, ModelProblem
from eva.core.ai.writing import MAX_HELP, Help, cleaned, help_ask
from eva.core.assistant.booking import booking, compared, options
from eva.core.assistant.briefing import USUAL
from eva.core.assistant.controls import (
    Desktop,
    Level,
    MinimiseAll,
    Mute,
    Page,
    Press,
    SettingsPage,
    Window,
)
from eva.core.assistant.conversation import NOTHING_DONE, CommandService, Turn
from eva.core.assistant.desktop import desktop, search_here, sorted_desktop
from eva.core.assistant.errands import NO_CALLS, Errands, unknown_person
from eva.core.assistant.finding import Find, finding
from eva.core.assistant.followups import more_or_less, once_more, only_asked
from eva.core.assistant.interpreter import MAX_INPUT, message_length, without_long_gaps
from eva.core.assistant.loosely import hinted, loose, plainer, wished_for
from eva.core.assistant.phrases import (
    answer_in_english,
    doubtful,
    in_one_script,
    refused,
    refusing,
    reminder_in_english,
    without_time,
)
from eva.core.assistant.planning import (
    WHAT_ABOUT_TOMORROW,
    Agenda,
    FocusEnd,
    Pending,
    Plan,
    Reminders,
    Save,
    Show,
    neat,
    planned,
)
from eva.core.assistant.plans import SETUP, PlanAnswers
from eva.core.assistant.sending import Send, sending
from eva.core.assistant.small_talk import ANSWERS, small_talk, there
from eva.core.assistant.sorting import sort_ask, worth_sorting
from eva.core.assistant.steps import DO, Step, error, split
from eva.core.assistant.timeparse import parse_when
from eva.core.code.checks import Code, check, language_of, pasted
from eva.core.code.errors import about_an_error, explained
from eva.core.domain.models import ActionProposal, JsonValue, Origin
from eva.core.live.asking import Look, asking
from eva.core.live.service import LiveService
from eva.core.live.sources import Live
from eva.core.policy.decisions import PolicyContext
from eva.core.policy.preview import clock_text
from eva.core.services.apps import App, AppService
from eva.core.services.controls import LockedError
from eva.core.services.memory import MemoryRefusedError, MemoryService, check_memory
from eva.core.services.pc import PcProblem, PcService
from eva.core.services.planner import Kind
from eva.core.services.settings import BRIEFING
from eva.core.services.workspaces import SCREEN_ID, Attachment

MAX_TALK = 6000  # characters a message may have when a model can read it
OFF = "off"
PAUSED_REPLY = "Eva is paused. Resume to ask me things."
TOO_LONG = "That message is too long for me to read at once. Send it in parts."
SETUP_FOR_MEMORY = "Set up Windows Hello first. Then I can remember things for you."
PRIVATE_MEMORY = "Private mode is on, so I neither use nor save memories."
TEMPORARY_MEMORY = "This is a temporary conversation, so I neither use nor save memories."
ASK_TO_SAVE = "Shall I remember this? I only save it if you press Save."
ASK_TO_SAVE_HERE = (
    "Shall I remember this for this workspace only? I only save it if you press Save."
)
NOTHING_REMEMBERED = 'I don\'t remember anything about you yet. Say "remember that ..." to start.'
FORGOTTEN = "Done. I've forgotten this conversation."
ONLY_THE_REST = (
    "OK. I haven't done anything. If you want something else instead, ask for just that."
)
LOOKING = "Looking in your workspace folders..."
WHICH_PLACE = (
    'Which place? Say, for example, "weather in Chennai". You can set your usual place under '
    "Settings, Online."
)
LOOKING_ONLINE = "Looking that up online..."
SETUP_FOR_LIVE = "Set up Windows Hello first. Then you can let me look things up online."
SETUP_FOR_APPS = "Set up Windows Hello first. Then I can open programs you approve."
NO_APP = "I can't find that program on this PC. You can add it under Settings, Programs."
ONLY_OPENS = "I can open and close programs, but not remove them. Say which one to close."
BROWSER_LASTS = timedelta(minutes=10)
LEVEL_LASTS = timedelta(minutes=2)
_CLOSES = re.compile(
    r"\b(?:close|kill|quit|exit|uninstall|shut|remove|delete|terminate|get rid of|mood[ui]\w*|"
    r"niru[th]+[ui]\w*|(?:stop|off) pann\w*)\b|"
    r"^\W*(?:please |can you |could you )*(?:stop|end)\b|மூடு|நிறுத்து|நிறுத்த வேண்டும்|குளோஸ்",
    re.I,
)
NOT_AVAILABLE_LABEL = "Not available yet"
AI_LABEL = "Written by a local AI model. It can be wrong."
CUT_NOTE = "The answer was cut off at the length limit. Ask me to go on."
# Every model tried writes poor Tamil, the recommended one too: benchmarks/results/answers-*.md
WEAK_NOTE = "Its Tamil is often wrong, so check what matters."
_TAMIL = {Language.TAMIL, Language.TANGLISH}
NO_ANSWER = "The AI model gave no answer. Try asking in another way."


type SystemReport = Callable[[], str]

# What a model may sort a message as, and what Eva then does. Anything else is a conversation.
ERROR_LABEL = "The usual meaning of this message. I haven't run anything."
_REPAIR = re.compile(r"^\W*(?:please\s+)?(?:fix|correct|rewrite|repair|debug)\b", re.I)
_THIS_ERROR = re.compile(
    r"^(?:what|why|explain|read)\b.{0,40}\berror\b[^\n]{0,30}$|"
    r"^(?:indha|intha|inda|இந்த)\s+(?:error|எரர்|பிழை)[^\n]{0,30}$",
    re.I,
)
NO_PROJECT = (
    "I can open the program, but not choose a project in it. Many editors show the last one again."
)
_LATEST_PROJECT = re.compile(
    r"open\s+(?:my\s+|the\s+)?(?:latest|last|recent|newest)\s+project\s+(?:in|with|on)\s+(?P<a>.+)|"
    r"(?P<b>.+?)\s+(?:la|le|il|ல|இல்)\s+(?:(?:ennoda|en|my|என்னோட)\s+)?"
    r"(?:latest|last|recent|kadaisi|கடைசி)\s+project\s*(?:ah|ai|a)?\s+(?:open|திற)\S*(?:\s+(?:pann|பண்ண)\S*)?",
    re.I,
)
TYPED_OFFERS = "Only from what you typed. I haven't checked any price."
_MISSING = {
    "message": Intent.WHATSAPP,
    "email": Intent.EMAIL,
    "call": Intent.CALL,
    "booking": Intent.BOOKING,
}
_WRITES: dict[Intent | None, str] = {Intent.WHATSAPP: "whatsapp", Intent.EMAIL: "email"}
_LISTS: dict[str, Plan] = {
    "list_reminders": Reminders(),
    "list_notes": Show(Kind.NOTE),
    "list_tasks": Show(Kind.TASK),
    "list_calendar": Show(Kind.EVENT),
    "pending_work": Pending(),
    "day_plan": Agenda(),
}
_SAVES = {"note": Intent.NOTE, "task": Intent.TASK, "calendar": Intent.CALENDAR}
_TALKS = {"translate": Intent.TRANSLATE, "code": Intent.CODE_WRITE}
_KNOWN = {"pc_status": Intent.SYSTEM, "date_time": Intent.TIME}
_REMEMBER = re.compile(r"^remember (?:that |this[:,]? )?(?P<fact>.+)|^note that (?P<note>.+)", re.I)
_REMEMBER_TAMIL = re.compile(
    r"^(?P<fact>.+?)\s+(?:nu|nnu|endru|enru|என்று)\s+(?:remember\b|(?:gn|ny|nj)[aiy]*bagam|"
    r"நினைவில்|ஞாபகத்தில்)",
    re.I,
)
_CALL_ME = re.compile(r"^(?:call me|my name is)\s+(?P<name>.+)", re.I)
_TASKS = {
    Intent.TRANSLATE: (
        "The owner wants a translation. Give only the translation, in the language they ask for, "
        "in its usual script. If they name no language, translate English to Tamil and anything "
        "else to English."
    ),
    Intent.CODE_EXPLAIN: "Explain the code: what it does overall, then the parts that matter.",
    Intent.CODE_DEBUG: (
        "Find what is wrong in the code. Name the cause first, then show the corrected lines. If "
        "no code or error text was given, ask for it."
    ),
    Intent.CODE_WRITE: "Write the code in one block, then one or two sentences on how to use it.",
    Intent.DOCUMENT: (
        "Work only with the text you were given. If something isn't in it, say so. If no text was "
        "given, ask the owner to paste it or to open a file in Workspace."
    ),
}


THINKING_TOKENS = 1400  # room to reason in; the reasoning itself is never shown
LEAST_THINKING = 500  # with less, the reasoning would use up the answer
_HARD = frozenset({Intent.CODE_DEBUG, Intent.CODE_WRITE})
_THINK = re.compile(
    r"\bthink (?:carefully|hard|harder|it through|step by step|deeply)\b|"
    r"\bnalla yosi\w*|நல்லா?\s+யோசி",
    re.I,
)


class Assistant:
    def __init__(
        self,
        commands: CommandService,
        memory: MemoryService,
        context: Callable[[], PolicyContext],
        setting: Callable[[str], JsonValue],
        name: Callable[[], str | None],
        private: Callable[[], bool],
        plans: PlanAnswers,
        apps: AppService,
        pc: PcService,
        errands: Errands,
        live: LiveService,
        system: SystemReport | None = None,
    ) -> None:
        self._pc = pc
        self._errands = errands
        self._live = live
        self._browser = "", datetime.min  # the one last asked for here, and when
        self._day_asked: datetime | None = None  # when the message before this asked for the day
        self._brief: tuple[bool, Language, list[str]] = (False, Language.ENGLISH, USUAL)
        # Volume or brightness, whichever was changed last here, and when.
        self._level, self._level_at = "", datetime.min.replace(tzinfo=UTC)
        self._said = ""  # Eva's last answer, for "what did you say?"
        self._plans = plans
        self._apps = apps
        self._commands = commands
        self._memory = memory
        self._context = context
        self._setting = setting
        self._name = name
        self._private = private
        self._system = system
        self._dialogue = Dialogue()
        self._epoch = 0
        self._looking = -1  # the message an online look-up is for
        self._attached: Attachment | None = None
        self._about = ""  # the workspace this conversation is about, or "" for none
        self.temporary = False

    # -- the conversation ---------------------------------------------------------------------

    @property
    def model(self) -> str | None:
        """The model the owner chose, or None while AI is off."""
        name = self._setting("ai.model")
        if self._setting("ai.provider") == OFF or not isinstance(name, str) or not name:
            return None
        return name

    @property
    def max_input(self) -> int:
        return MAX_INPUT if self.model is None else MAX_TALK

    @property
    def attached(self) -> Attachment | None:
        return self._attached

    def attach(self, attachment: Attachment | None) -> None:
        """What was said about one workspace never reaches a model together with another's files,
        or with general talk."""
        about = "" if attachment is None else attachment.workspace_id
        if about != self._about:
            self.interrupt()
            self._dialogue.reset()
            self._said = ""
        self._attached, self._about = attachment, about

    def interrupt(self) -> None:
        """Whatever a model is still working on no longer counts."""
        self._epoch += 1

    def new_session(self, *, temporary: bool = False) -> None:
        self.interrupt()
        self._dialogue.reset()
        self._attached, self._about = None, ""
        self._browser = "", datetime.min
        self._day_asked = None
        self._level = self._said = ""
        self.temporary = temporary
        self._commands.new_session()

    # -- a message ----------------------------------------------------------------------------

    def submit(self, text: str, origin: Origin = Origin.LOCAL_UI) -> Turn:
        text = without_long_gaps(text)
        if self._said and once_more(text) and not (
            self._commands.awaiting_answer or self._context().paused
        ):  # fmt: skip
            return Turn(self._said)
        turn = self._submit(text, origin)
        self._said = turn.reply_text or self._said
        return turn

    def _submit(self, text: str, origin: Origin) -> Turn:
        self.interrupt()
        last, self._level = self._level, ""  # only the very next message can mean it
        if self._context().now - self._level_at > LEVEL_LASTS:
            last = ""
        if (whole := more_or_less(text, last)) and not self._commands.awaiting_answer:
            text = whole
        if (turn := self._commands.answered(text)) is not None:
            return turn
        if (small := small_talk(text)) is not None and not self._commands.awaiting_answer:
            return Turn(ANSWERS.get(small) or there(self._called()))
        if (known := self._error(text)) is not None:
            return known
        if refusing(in_one_script(text)):
            if self._commands.awaiting_answer:  # "what time?" - "no, don't remind me"
                self._commands.reset()
                return Turn(NOTHING_DONE)
            return self._refusal(text, origin)
        turn = self._by_rule(text, origin)
        return turn if turn is not None else self._answer(text, origin)

    def _error(self, text: str) -> Turn | None:
        """An error message whose meaning is certain. Everything else about code is the model's."""
        if self._context().paused or _REPAIR.search(text.split("\n", 1)[0]):
            return None
        typed = found = about_an_error(text)
        if found is None and (file := self._attached) is not None and _THIS_ERROR.search(text):
            found = explained(file.text)
        if found is None:
            return None
        # So that "explain more" has something to go on. A file's own words don't get in this way.
        if self.model is not None and typed is not None:
            self._dialogue.record(cut(text, 600), found.text)
        return Turn(found.text, ERROR_LABEL)

    def _refusal(self, text: str, origin: Origin) -> Turn:
        """Talk at most: no rule and no sorting gets to see it, so nothing is offered."""
        if refused(in_one_script(text)):
            return Turn(NOTHING_DONE)
        if self._context().paused:
            return Turn(PAUSED_REPLY)
        if (model := self.model) is None:
            return Turn(ONLY_THE_REST)
        if self._too_long(text):
            return Turn(TOO_LONG)
        intent = recognise(text)
        if intent not in _TASKS:
            intent = Intent.CONVERSATION
        return Turn("", job=self._chat(text, origin, model, intent))

    def _by_rule(self, text: str, origin: Origin) -> Turn | None:
        """Controls, reminders and answers to Eva's questions. None: these rules don't know it."""
        if self.model is not None and message_length(text) > MAX_INPUT:
            return None
        if self._commands.awaiting_answer and (answer := answer_in_english(text)) is not None:
            return self._commands.handle(answer, origin)
        unsure = _unsure(text)
        turn = self._commands.handle(text, origin, doubtful=unsure)
        if turn.understood:
            return turn
        text = in_one_script(text)
        if refusing(text):
            return Turn(NOTHING_DONE)
        ctx = self._context()
        if isinstance(planned(text, ctx.now, ctx.zone), Reminders):
            return None  # asked about the reminders there are, not for a new one
        if recognise(text) is Intent.REMINDER:
            form = reminder_in_english(plain_request(text))
            if form is not None and for_another(plain_request(text)) and not ctx.paused:
                return self._commands.ask_first(
                    f"Is this a reminder for you: {form.removeprefix('remind me to ')}? "
                    "Say yes or no.",
                    lambda: self._commands.handle(form, origin, doubtful=unsure),
                )
            if form is not None:
                again = self._commands.handle(form, origin, doubtful=unsure)
                return again if again.understood else None
        return None

    def _answer(self, text: str, origin: Origin) -> Turn:
        if (turn := self._by_feature(text, origin)) is not None:
            return turn
        intent = recognise(in_one_script(text))
        if intent in (Intent.REMEMBER, Intent.MEMORIES, Intent.FORGET, Intent.SYSTEM, Intent.TIME):
            return self._known(intent, text)
        if (how := _WRITES.get(intent)) is not None:
            return self._whom(how, origin, unsure=_unsure(text))
        if intent is Intent.CALL:
            return Turn(NO_CALLS, NOT_AVAILABLE_LABEL)
        if (missing := NOT_YET.get(intent)) is not None:
            return Turn(missing.reply, NOT_AVAILABLE_LABEL)
        if (hint := HOW.get(intent)) is not None:
            return Turn(hint)
        if self._context().paused:
            return Turn(PAUSED_REPLY)
        model = self.model
        if model is None:
            found = self._syntax(text, intent, owner=True)
            return Turn(" ".join(filter(None, (found, PROBLEM_TEXT[ModelProblem.OFF]))))
        if self._too_long(text):
            return Turn(TOO_LONG)
        if (
            self._attached is None
            and intent is Intent.CONVERSATION
            and worth_sorting(plain_request(text))
        ):
            ask = self._kept(sort_ask(text))
            return Turn("", job=Job(self._epoch, JobKind.SORT, model, ask, text, origin))
        return Turn("", job=self._chat(text, origin, model, intent))

    def _called(self) -> str | None:
        """The owner's name, where it may be shown."""
        if self._private():
            return None
        try:
            return self._name()
        except LockedError:
            return None

    def _by_feature(self, text: str, origin: Origin) -> Turn | None:
        """The planner, programs and files, asked for in words the rules know."""
        ctx = self._context()
        if (send := sending(text)) is not None:
            if ctx.paused:
                return Turn(PAUSED_REPLY)
            turn = self._errands.send(send, origin, doubtful=_unsure(text))
            if turn is not None or send.only_if_known:
                return turn if turn is not None else self._by_other_feature(text, origin)
            return self._write_anyway(send, text, origin)
        return self._by_other_feature(text, origin)

    def _write_anyway(self, wanted: Send, text: str, origin: Origin) -> Turn:
        """A mail to somebody Eva doesn't know can still be written, for the owner to copy."""
        model = self.model
        if wanted.how != "email" or model is None or self._attached is not None:
            return Turn(unknown_person(wanted.who))
        return self._commands.ask_first(
            f"I don't have {wanted.who} in your contacts. Shall I just write the text, for you to "
            "copy? Say yes or no.",
            lambda: Turn("", job=self._chat(text, origin, model, Intent.CONVERSATION)),
        )

    def _by_other_feature(self, text: str, origin: Origin) -> Turn | None:
        ctx = self._context()
        if (look := asking(text)) is not None:
            return self._look(look)
        if (trip := booking(text, ctx.now, ctx.zone)) is not None:
            if ctx.paused:
                return Turn(PAUSED_REPLY)
            return self._errands.book(trip, origin, doubtful=_unsure(text))
        if isinstance(offers := options(text), str):
            return Turn(
                f'I can\'t tell which number is the price in "{offers}". Write the price with ₹ in '
                "front, for example ₹4,500."
            )
        if offers is not None:
            return Turn(compared(offers), TYPED_OFFERS)
        text = in_one_script(text)
        plan = planned(text, ctx.now, ctx.zone)
        asked, self._day_asked = self._day_asked, None
        if (
            plan is None and asked is not None and ctx.now - asked < BROWSER_LASTS
            and WHAT_ABOUT_TOMORROW.match(plain_request(text).strip(" .!?"))
        ):  # fmt: skip
            plan = Agenda(tomorrow=True)
        wanted = desktop(text) if plan is None else None
        if wanted is not None and (turn := self._desktop(wanted, text, origin)) is not None:
            return turn
        if plan is None and (parts := self._parts(text)):
            return Turn(PAUSED_REPLY) if ctx.paused else Turn("", steps=parts)
        if plan is None and not ctx.paused and (turn := self._latest_project(text, origin)):
            return turn
        name = None if plan is not None else self._apps.asked_for(text)
        find = None if plan is not None else finding(text)
        said_more = name is not None and find is None and not self._is_program(name)
        if said_more and (loose := self._loosely(text, origin)) is not None:
            return loose  # "I have to do sums, open the calculator"
        if plan is None and name is None and find is None:
            if (loose := self._loosely(text, origin)) is not None:
                return loose
            here = search_here(text)
            if here is None or self._attached or recognise(text) is not Intent.CONVERSATION:
                return None
            return self._desktop(here, text, origin)
        if ctx.paused and not isinstance(plan, FocusEnd):
            return Turn(PAUSED_REPLY)
        if plan is not None:
            return self._planned(plan, text)
        if find is not None:
            return Turn(LOOKING, find=find)
        if name is None or not (recognise(text) is Intent.OPEN_APP or self._is_program(name)):
            return None
        return self._open(name, origin, unsure=_unsure(text))

    def _loosely(self, text: str, origin: Origin) -> Turn | None:
        """A control, a page or a program in looser words. Always shown for approval first, since
        what was said is not quite what will be done."""
        if self._attached is not None:
            return None
        asked = plain_request(text)
        bare = asked.strip(" .!?")
        if (control := loose(bare) or hinted(bare)) is not None:
            return self._desktop(control, text, origin, certain=False)
        simple = plainer(asked)
        name = wished_for(asked)
        if simple != asked:
            if (wanted := desktop(simple) or loose(simple)) is not None:
                turn = self._desktop(wanted, text, origin, certain=False)
                if turn is not None:
                    return turn
            name = self._apps.asked_for(simple) or name
        if name is None or not self._is_program(name):
            return None
        if self._context().paused:
            return Turn(PAUSED_REPLY)
        return self._open(name, origin, unsure=_unsure(text))

    def _parts(self, text: str) -> tuple[Step, ...]:
        """Several requests in one sentence, or the one for a project's newest error."""
        if _unsure(text) or self._attached is not None:
            return ()
        try:
            if several := split(text, self._known_step):
                return several
        except LockedError:
            return ()
        alone = error(text)
        return tuple(alone) if alone and (len(alone) > 1 or alone[0].name) else ()

    def _known_step(self, part: str) -> Step | None:
        wanted = desktop(part)
        if isinstance(wanted, Window) and self._apps.named(wanted.name) is None:
            wanted = None
        name = self._apps.asked_for(part)
        if wanted is not None or (name and self._apps.named(name)):
            return Step(DO, part, acts=True)
        ctx = self._context()
        if planned(part, ctx.now, ctx.zone) is not None or finding(part) is not None:
            return Step(DO, part)
        if recognise(part) is Intent.REMINDER and parse_when(part):
            return Step(DO, part, acts=True)
        return Step(DO, part, acts=True) if search_here(part) is not None else None

    def _desktop(
        self, wanted: Desktop, text: str, origin: Origin, *, certain: bool = True
    ) -> Turn | None:
        """A control of this PC or a web page. None: it was about something else after all. Not
        ``certain``: a model took it for one, so it is never done at once."""
        named = self._apps.asked_for(text)
        if isinstance(wanted, Page) and not wanted.words and named and self._is_program(named):
            return None  # "open WhatsApp", where that is a program and not only a website
        try:
            app = self._apps.named(wanted.name) if isinstance(wanted, Window) else None
            if isinstance(wanted, Window) and app is None:
                return None  # "close the door"
            if self._context().paused:
                return Turn(PAUSED_REPLY)
            proposal = self._exactly(wanted, app)
        except LockedError:
            return Turn(SETUP_FOR_APPS)
        except PcProblem as problem:
            return Turn(str(problem))
        # "Stop the music" is a request, not a second thought.
        unsure = _unsure(text) and not isinstance(wanted, Press)
        if certain and not unsure:
            ctx = replace(self._context(), origin=origin)
            if (done := self._pc.at_once(proposal, ctx)) is not None:
                self._commands.reset()
                said, well = done
                return Turn(said, did=well, failed=not well)
        return self._commands.propose(proposal, origin, doubtful=unsure)

    def _exactly(self, wanted: Desktop, app: App | None) -> ActionProposal:
        match wanted:
            case Level(what, to, by):
                self._level, self._level_at = what, self._context().now
                return self._pc.level(what, to, by)
            case Mute(on):
                return self._pc.mute(on)
            case Press(key):
                return self._pc.simple("media", key)
            case MinimiseAll():
                return self._pc.simple("minimise_all", "")
            case SettingsPage(page):
                return self._pc.simple("settings", page)
            case Window(what, _) if app is not None:
                return self._pc.window(app, what)
            case Page(site, words, name):
                browser = self._apps.browser(name or self._last_browser())
                if browser is None:
                    raise PcProblem(
                        f"I can't find {name} on this PC." if name
                        else "I can't find a web browser on this PC."
                    )  # fmt: skip
                self._browser = browser.name, self._context().now
                return self._pc.page(site, words, browser)
        raise PcProblem("I can't do that here.")

    def _last_browser(self) -> str:
        """The browser this conversation has just been about, or "" for the usual one."""
        name, since = self._browser
        return name if name and self._context().now - since < BROWSER_LASTS else ""

    def _is_program(self, name: str) -> bool:
        """ "Open WhatsApp" is about the program, not about sending something with it."""
        try:
            return self._apps.available and self._apps.named(name) is not None
        except LockedError:
            return False

    def _open(self, name: str, origin: Origin, *, unsure: bool) -> Turn:
        if not self._apps.available:
            return Turn("I can't open programs here.")
        try:
            app = self._apps.named(name)
            likely = [] if app is not None else self._apps.like(name)
        except LockedError:
            return Turn(SETUP_FOR_APPS)
        if app is not None:
            if self._apps.is_browser(app):
                self._browser = app.name, self._context().now
            return self._commands.propose(self._apps.proposal(app), origin, doubtful=unsure)
        if len(likely) == 1:  # nearly the name: ask, and never guess
            meant = self._apps.proposal(likely[0])
            return self._commands.ask_first(
                f"Did you mean {likely[0].name}? Say yes or no.",
                lambda: self._commands.propose(meant, origin),
            )
        if likely:
            names = ", ".join(a.name for a in likely)
            return Turn(f"Which one do you mean: {names}? Say open and its whole name.")
        return Turn(NO_APP)

    def _latest_project(self, text: str, origin: Origin) -> Turn | None:
        """ "Open my latest project in VS Code": the program can be opened, a project not chosen."""
        match = _LATEST_PROJECT.fullmatch(plain_request(text).strip(" .!?"))
        if match is None:
            return None
        turn = self._open((match["a"] or match["b"]).strip(), origin, unsure=_unsure(text))
        return replace(turn, reply_text=f"{NO_PROJECT} {turn.reply_text}") if turn.request else turn

    def _agenda(self, plan: Agenda, text: str) -> Turn:
        """The day, with the weather once a service has answered, if the owner wants that in it."""
        self._day_asked = self._context().now
        wanted = self._setting(BRIEFING)
        parts = [str(p) for p in wanted] if isinstance(wanted, list) else USUAL
        self._brief = plan.tomorrow, detect(text) or Language.ENGLISH, parts
        if "weather" in parts and not plan.tomorrow and not self._context().paused:
            turn = self._look(Look("weather", briefing=True))
            if turn.look is not None or turn.link:  # asked now, or known from a moment ago
                return turn
        return self._told_day()

    def _told_day(self, weather: str = "", label: str | None = None, link: str = "") -> Turn:
        ctx = self._context()
        tomorrow, language, parts = self._brief
        report = self._system() if self._system and "battery" in parts else ""
        battery = next((li[9:] for li in report.splitlines() if li.startswith("Battery: ")), "")
        try:
            said = self._plans.briefing(
                ctx.now, ctx.zone, language, private=self._private(), tomorrow=tomorrow,
                parts=parts, battery=battery, weather=weather,
            )  # fmt: skip
        except LockedError:
            return Turn(SETUP)
        return Turn(said, label, link=link)

    def _planned(self, plan: Plan, text: str = "") -> Turn:
        if isinstance(plan, Agenda):
            return self._agenda(plan, text)
        ctx = self._context()
        return self._plans.answer(
            plan, ctx.now, ctx.zone, private=self._private(), temporary=self.temporary
        )

    def _too_long(self, text: str) -> bool:
        most = QUESTION_TOKENS if self._attached is None else QUESTION_WITH_FILE_TOKENS
        return len(text) > MAX_TALK or tokens(text) > most

    def _chat(
        self, text: str, origin: Origin, model: str, intent: Intent,
        page: tuple[str, str] | None = None,
    ) -> Job:  # fmt: skip
        ctx = self._context()
        prefs = self.preferences()
        local = ctx.now.astimezone(ZoneInfo(ctx.zone))
        attached = self._attached
        task = _TASKS.get(intent, _TASKS[Intent.DOCUMENT] if attached else "")
        ask = self._dialogue.ask(
            text,
            prefs,
            self._language(text, prefs),
            facts=self._facts(),
            today=f"It is {local:%A}, {local.day} {local:%B %Y}, {clock_text(local)}.",
            material=page if attached is None else (attached.name, attached.text),
            task=" ".join(filter(None, (task, self._syntax(text, intent)))),
        )
        ask = fitted(self._kept(ask))
        if self._worth_thinking(text, intent):
            more = fitted(replace(ask, think=True, max_tokens=ask.max_tokens + THINKING_TOKENS))
            if more.max_tokens >= ask.max_tokens + LEAST_THINKING:
                ask = more
        material = attached is not None or page is not None
        return Job(self._epoch, JobKind.CHAT, model, ask, text, origin, material)

    def _worth_thinking(self, text: str, intent: Intent) -> bool:
        """When the owner asks for it, or, if they switched it on, for code."""
        if _THINK.search(text):
            return True
        return self._setting("ai.think") is True and intent in _HARD

    def _kept(self, ask: Ask) -> Ask:
        minutes = self._setting("ai.keep_minutes")
        return replace(ask, keep_minutes=minutes if isinstance(minutes, int) else 5)

    def _syntax(self, text: str, intent: Intent, *, owner: bool = False) -> str:
        """What a plain syntax check says about the code this message is about, or ""."""
        if intent not in (Intent.CODE_EXPLAIN, Intent.CODE_DEBUG):
            return ""
        code = pasted(text)
        if (
            code is None
            and (file := self._attached) is not None
            and not file.shortened
            and not file.removed
        ):
            code = Code(file.text, language_of(file.name))
        found = None if code is None else check(code)
        if code is None or found is None:
            return ""
        # A message may quote the file, and a file's words don't belong among Eva's own to a model.
        why = f": {found.message}" if owner else ""
        if code.language not in ("Python", "JSON", "TOML"):
            return (
                f"A simple check of the brackets and quotes may have found a problem at line "
                f"{found.line}{why}. It can be wrong."
            )
        return f"A {code.language} syntax check stops at line {found.line}{why}."

    def preferences(self) -> Preferences:
        def choice(key: str, allowed: tuple[str, ...], default: str) -> str:
            value = self._setting(key)
            return value if isinstance(value, str) and value in allowed else default

        name = self._called()
        return Preferences(
            choice("ai.language", LANGUAGES, "auto"),
            choice("ai.length", LENGTHS, "normal"),
            choice("ai.style", STYLES, "friendly"),
            name,
        )

    def _language(self, text: str, prefs: Preferences) -> Language:
        if prefs.language != "auto":
            return Language(prefs.language)
        return detect(text) or detect(self._dialogue.last_reply) or Language.ENGLISH

    def _facts(self) -> tuple[str, ...]:
        if self.temporary or self._private() or self._setting("ai.use_memory") is False:
            return ()
        project = "" if self._attached is None else self._attached.workspace_id
        try:
            wanted = [m.text for m in self._memory.all() if m.project in ("", project)]
        except LockedError:
            return ()
        # Inside a workspace only what belongs to it: personal facts don't mix with work.
        if project:
            wanted = [m.text for m in self._memory.all() if m.project == project]
        return tuple(wanted[-20:])

    # -- what is looked up online ----------------------------------------------------------------

    def _look(self, wanted: Look) -> Turn:
        ctx = self._context()
        if ctx.paused:
            return Turn(PAUSED_REPLY)
        try:
            full = self._live.complete(wanted)
        except LockedError:
            return Turn(SETUP_FOR_LIVE)
        if full is None:
            return Turn(WHICH_PLACE)
        wanted = full
        if why := self._not_online(wanted):
            return Turn(why)
        if (known := self._live.kept(replace(wanted, briefing=False), ctx.now)) is not None:
            if wanted.briefing:
                return self._with_weather(known)
            return self._told(known)
        self._looking = self._epoch
        return Turn(LOOKING_ONLINE, look=wanted)

    def _not_online(self, wanted: Look) -> str:
        try:
            return self._live.refusal(
                wanted, in_workspace=self._attached is not None, temporary=self.temporary
            )
        except LockedError:
            return SETUP_FOR_LIVE

    def looked(self, wanted: Look, found: Live | None, problem: str) -> Turn | None:
        """What the service said. None: nobody waits for it any more."""
        ctx = self._context()
        if self._looking != self._epoch or ctx.paused or ctx.locked:
            return None
        self._looking = -1
        if found is None or (why := self._not_online(wanted)):
            if wanted.briefing:
                return self._told_day()
            return Turn(problem if found is None else why, failed=True)
        self._live.keep(replace(wanted, briefing=False), found)
        turn = self._with_weather(found) if wanted.briefing else self._told(found)
        self._said = turn.reply_text or self._said
        return turn

    def _with_weather(self, found: Live) -> Turn:
        told = self._live.told(found, self._context())
        return self._told_day(told.text, told.label, told.link)

    def _told(self, found: Live) -> Turn:
        told = self._live.told(found, self._context())
        model = self.model
        if told.material and model is not None:
            asked = f"Summarise this page in a few sentences: {found.source}"
            job = self._chat(
                asked, Origin.LOCAL_UI, model, Intent.DOCUMENT, (found.source, told.material)
            )
            return Turn("", job=replace(job, label=told.label, link=told.link))
        return Turn(told.text, told.label, link=told.link)

    # -- what Eva answers itself --------------------------------------------------------------

    def _known(self, intent: Intent, text: str) -> Turn:
        ctx = self._context()
        if intent is Intent.TIME:
            local = ctx.now.astimezone(ZoneInfo(ctx.zone))
            return Turn(f"It's {clock_text(local)} on {_date(local)}.")
        if intent is Intent.SYSTEM:
            if self._system is None:
                return Turn("I can't read that on this PC.")
            return Turn(only_asked(text, self._system()))
        if intent is Intent.FORGET:
            self.new_session(temporary=self.temporary)
            return Turn(FORGOTTEN, forget=True)
        if ctx.paused:
            return Turn(PAUSED_REPLY)
        if self._private():
            return Turn(PRIVATE_MEMORY)
        if self.temporary:
            return Turn(TEMPORARY_MEMORY)
        try:
            saved = self._memory.all()
        except LockedError:
            return Turn(SETUP_FOR_MEMORY)
        if intent is Intent.MEMORIES:
            personal = [m.text for m in saved if not m.project]
            if not personal:
                return Turn(NOTHING_REMEMBERED)
            listed = "\n".join(f"- {fact}" for fact in personal)
            return Turn(f"This is what you asked me to remember:\n{listed}")
        return self._suggest_memory(text)

    def _suggest_memory(self, text: str) -> Turn:
        asked = plain_request(text)
        if match := _REMEMBER.match(asked):
            fact = match.group("fact") or match.group("note")
        elif match := _REMEMBER_TAMIL.match(asked):
            fact = match.group("fact")
        elif match := _CALL_ME.match(asked):
            fact = f"Call me {match.group('name')}"
        else:
            fact = asked
        fact = fact.strip().rstrip(".!")
        try:
            fact = check_memory(fact[:1].upper() + fact[1:])
        except MemoryRefusedError as refused:
            return Turn(str(refused))
        project = "" if self._about == SCREEN_ID else self._about
        question = ASK_TO_SAVE_HERE if project else ASK_TO_SAVE
        return Turn(question, memory=fact, project=project)

    # -- what a model answered ------------------------------------------------------------------

    def current(self, job: Job) -> bool:
        ctx = self._context()
        return job.epoch == self._epoch and not ctx.paused and not ctx.locked

    def finish(self, job: Job, text: str, *, complete: bool = True) -> Turn | None:
        """None: nothing to show, because it no longer counts or was only housekeeping."""
        if not self.current(job):
            return None
        if job.kind is JobKind.SORT:
            return self._sorted(job, text)
        if job.kind is JobKind.SUMMARY:
            if text.strip():
                self._dialogue.summarised(text)
            return None
        answer = text.strip()
        if not answer:
            return Turn(NO_ANSWER)
        said = job.text
        if job.material and not job.link:
            said = "(asked about a workspace file) " + said
        self._dialogue.record(cut(said, 600), cut(answer, 700))
        notes = [AI_LABEL]
        if claims_action(answer):
            notes.insert(0, CLAIM_NOTE)
        if _TAMIL & {detect(answer), detect(job.text)}:
            notes.append(WEAK_NOTE)
        if not complete:
            notes.insert(0, CUT_NOTE)
        if job.label:
            notes.append(job.label)
        self._said = answer
        return Turn(answer, " ".join(notes), link=job.link)

    def fail(self, job: Job, problem: ModelProblem) -> Turn | None:
        if not self.current(job) or job.kind is JobKind.SUMMARY:
            return None
        if job.kind is JobKind.SORT and problem is ModelProblem.FAILED:
            return self._talk_instead(job)
        return Turn(PROBLEM_TEXT[problem])

    def housekeeping(self) -> Job | None:
        """After an answer: shorten a conversation that got long, while nobody waits."""
        model, ask = self.model, self._dialogue.summary_ask()
        if model is None or ask is None or self._context().paused:
            return None
        return Job(self._epoch, JobKind.SUMMARY, model, self._kept(ask))

    # -- help with writing ----------------------------------------------------------------------

    def help_write(self, wanted: Help, text: str, language: Language) -> Job | str:
        """The work for the model, or why there is none. It isn't part of the conversation."""
        ctx = self._context()
        if ctx.paused or ctx.locked:
            return PAUSED_REPLY
        if self.model is None:
            return PROBLEM_TEXT[ModelProblem.OFF]
        if not text.strip():
            return "Write something first."
        if len(text) > MAX_HELP:
            return "That is too long for the model on this PC. Try a part of it."
        ask = self._kept(help_ask(wanted, text, language))
        return Job(self._epoch, JobKind.WRITE, self.model, ask, wanted.value)

    def written(self, job: Job, text: str) -> str | None:
        """The suggestion. None: it no longer counts."""
        return cleaned(Help(job.text), text) if self.current(job) else None

    def _whom(self, how: str, origin: Origin, *, unsure: bool) -> Turn:
        if self._context().paused:
            return Turn(PAUSED_REPLY)
        return self._errands.whom(how, origin, doubtful=unsure)

    def _talk_instead(self, job: Job, intent: Intent = Intent.CONVERSATION) -> Turn:
        return Turn("", job=self._chat(job.text, job.origin, job.model, intent))

    def _sorted(self, job: Job, text: str) -> Turn:
        """The model's form is a suggestion. Only what the owner really wrote is used from it."""
        try:
            form = json.loads(text)
        except ValueError:
            return self._talk_instead(job)
        if not isinstance(form, dict):
            return self._talk_instead(job)
        kind, what = form.get("kind"), form.get("what")
        if not isinstance(kind, str) or not isinstance(what, str):
            return self._talk_instead(job)
        what = " ".join(what.split())[:200]
        if (how := _WRITES.get(_MISSING.get(kind))) is not None:
            return self._whom(how, job.origin, unsure=_unsure(job.text))
        if kind == "call":
            return Turn(NO_CALLS, NOT_AVAILABLE_LABEL)
        if kind in _MISSING:
            return Turn(NOT_YET[_MISSING[kind]].reply, NOT_AVAILABLE_LABEL)
        if kind in _LISTS:
            return self._planned(_LISTS[kind])
        if kind == "focus_timer":
            minutes = re.search(r"(?<!\d)(\d{1,3})(?!\d)", job.text)
            length = int(minutes[1]) if minutes else 0
            asked = planned(
                f"focus for {length} minutes", self._context().now, self._context().zone
            )
            if asked is None:
                return self._talk_instead(job)
            return self._commands.ask_first(
                f"Shall I start a focus timer for {length} minutes? Say yes or no.",
                lambda: self._planned(asked),
            )
        wanted = sorted_desktop(kind, what, job.text)
        if wanted is not None:
            named = isinstance(wanted, (Window, Page))
            if named and not _same_words(what, job.text):
                return self._talk_instead(job)
            turn = self._desktop(wanted, job.text, job.origin, certain=False)
            return turn if turn is not None else self._talk_instead(job)
        if kind in _KNOWN:
            return self._known(_KNOWN[kind], job.text)
        if kind in _TALKS:
            return self._talk_instead(job, _TALKS[kind])
        if kind == "open_program" and _CLOSES.search(job.text):
            return Turn(ONLY_OPENS)
        if kind == "open_program" and what:
            return self._open(what, job.origin, unsure=_unsure(job.text))
        if kind == "find_file" and what and _same_words(what, job.text):
            return Turn(LOOKING, find=Find(words=what))
        if kind in _SAVES:
            return self._sorted_plan(kind, what, job)
        if kind != "reminder" or not what:
            return self._talk_instead(job)
        # The day and time come from the owner's words, read by Eva's own rules, never from the
        # model. If there is none, Eva asks.
        said, when = without_time(plain_request(job.text))
        what, _ = without_time(what)
        if not _same_words(what, said):
            what = said
        words = reminder_in_english(f"remind me to {what} {when}")
        turn = self._commands.handle(words or job.text, job.origin, doubtful=_unsure(job.text))
        return turn if turn.understood else self._talk_instead(job)

    def _sorted_plan(self, kind: str, what: str, job: Job) -> Turn:
        if not _same_words(what, job.text):
            return Turn(HOW[_SAVES[kind]])
        if kind != "calendar":
            return self._planned(Save(Kind.NOTE if kind == "note" else Kind.TASK, neat(what)))
        _, when = without_time(plain_request(job.text))
        ctx = self._context()
        what, _ = without_time(what)
        plan = planned(f"schedule {what} {when}", ctx.now, ctx.zone)
        return Turn(HOW[Intent.CALENDAR]) if plan is None else self._planned(plan)


def _unsure(text: str) -> bool:
    return doubtful(text) or doubtful(in_one_script(text))


def _same_words(what: str, said: str) -> bool:
    """Whether ``what`` is made of words the owner used."""
    given = set(re.findall(r"[^\W_]+", said.casefold()))
    used = re.findall(r"[^\W_]+", what.casefold())
    return bool(used) and all(word in given for word in used)


def _date(local: datetime) -> str:
    return f"{local:%A}, {local.day} {local:%B %Y}"


# What fits a model beside the instructions and an answer.
ATTACHMENT_CHARS = ATTACHMENT_TOKENS * 4
