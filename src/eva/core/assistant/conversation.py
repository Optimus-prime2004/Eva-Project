"""Conversation turns: interpreter results become replies, controls or approval requests.

The conversation can create a request awaiting approval. It has no way to approve one.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

from eva.core.ai.job import Job
from eva.core.assistant.finding import Find
from eva.core.assistant.interpreter import (
    LANGUAGES_REPLY,
    TRANSLATE_HINT,
    UNRECOGNIZED_REPLY,
    Answer,
    Ask,
    Control,
    ControlKind,
    Draft,
    Need,
    Propose,
    RuleInterpreter,
    Unrecognized,
)
from eva.core.assistant.phrases import agreed, declined, refused
from eva.core.assistant.planning import Save
from eva.core.assistant.samples import unknown_phrase_reply
from eva.core.assistant.steps import Step
from eva.core.domain.models import ActionProposal, ActionRequest, Origin
from eva.core.ids import new_id
from eva.core.live.asking import Look
from eva.core.policy.decisions import Clarify, Offer, PolicyContext
from eva.core.services.approvals import ApprovalService, Submitted

# Translations beyond the samples: a model can do them, if there is one.
_SAMPLES_ONLY = frozenset({LANGUAGES_REPLY, TRANSLATE_HINT, unknown_phrase_reply()})
NOTHING_DONE = "OK. I haven't done anything."
TO_BE_SURE = "Just to be sure:"
ASKED_LONG_AGO = "I asked that a while ago, so I've dropped it. Ask me again if you still want it."
HELD_FOR = timedelta(minutes=5)
_PLAIN_NO = re.compile(r"(?:no|nope|none|illa|illai|இல்லை|இல்ல)[.!]*", re.I)
SUBMITTED_REPLY = "Review the details in the approval window. Nothing happens unless you approve."


@dataclass(frozen=True)
class Turn:
    reply_text: str
    label: str | None = None
    request: ActionRequest | None = None  # a request now waiting for approval
    control: ControlKind | None = None
    understood: bool = True  # False: the rules don't know this
    job: Job | None = None  # a model has to answer; reply_text is empty until it has
    memory: str | None = None  # something to remember, if the owner presses Save
    project: str = ""  # the workspace that memory was offered for, or "" for everything
    plan: Save | None = None  # a note, task or calendar entry, if the owner presses Save
    find: Find | None = None  # files to look for, on another thread; reply_text says so meanwhile
    steps: tuple[Step, ...] = ()  # to be done one after the other, instead of an answer
    did: bool = False  # a small control was carried out, as the owner allowed for all of them
    failed: bool = False  # it was tried, and didn't work
    forget: bool = False  # what was said is to leave the screen as well
    look: Look | None = None  # to be asked online, on another thread; reply_text says so
    link: str = ""  # where the owner can check what was looked up
    compose: Compose | None = None  # a message or mail that can still be changed in its window


@dataclass(frozen=True)
class Compose:
    """What a message is so far, for the window it can be changed in."""

    how: str  # whatsapp or email
    contact: str = ""
    to: str = ""  # number or address
    subject: str = ""
    text: str = ""


SAID = ("app.open", "pc.control", "web.open", "message.open_chat", "mail.compose")


def _shall_i(request: ActionRequest) -> str:
    """ "Shall I open Chrome?" for what is done on this PC. A spoken yes still approves nothing."""
    if request.action_type not in SAID:
        return SUBMITTED_REPLY
    title = request.preview.title
    if request.action_type == "message.open_chat":
        title = f'{title} It says: "{request.params["text"]}".'
    return f"Shall I {title[0].lower()}{title[1:]} {SUBMITTED_REPLY}"


class CommandService:
    def __init__(
        self,
        interpreter: RuleInterpreter,
        approvals: ApprovalService,
        context: Callable[[], PolicyContext],
        on_control: Callable[[ControlKind], str],
    ) -> None:
        self._interpreter = interpreter
        self._approvals = approvals
        self._context = context
        self._on_control = on_control
        self._session_id = new_id()
        self._draft: Draft | None = None
        self._doubtful = False  # whether the message that began the draft held a "no"
        self._held: tuple[datetime, Callable[[], Turn]] | None = None
        self._open: (
            tuple[datetime, Callable[[str], Turn | None], Callable[[], Turn | None]] | None
        ) = None

    @property
    def awaiting_answer(self) -> bool:
        return self._draft is not None or self._held is not None or self._open is not None

    @property
    def session_id(self) -> str:
        return self._session_id

    def reset(self) -> None:
        """Forget an unanswered question (stop, pause, lock)."""
        self._draft = self._held = self._open = None
        self._doubtful = False

    def new_session(self) -> None:
        """Start a new conversation: forget any open question and take a new session id, so
        nothing said before can complete or be attributed to what is said next."""
        self.reset()
        self._session_id = new_id()

    def answered(self, text: str) -> Turn | None:
        """The answer to what was asked first. Other words than yes or no drop the question, and
        count as a new message: None."""
        if self._open is not None:
            return self._answered_open(text)
        held, self._held = self._held, None
        if held is None or not (agreed(text) or declined(text)):
            return None
        if declined(text):
            return Turn(NOTHING_DONE)
        asked, offer = held
        in_time = timedelta(0) <= self._context().now - asked <= HELD_FOR
        return offer() if in_time else Turn(ASKED_LONG_AGO)

    def ask_first(self, question: str, offer: Callable[[], Turn]) -> Turn:
        """Ask a yes or no question. A yes goes on with ``offer``, which can only ask to approve."""
        self.reset()
        self._held = self._context().now, offer
        return Turn(question)

    def ask_open(
        self,
        question: str,
        take: Callable[[str], Turn | None],
        no: Callable[[], Turn | None] = lambda: None,
    ) -> Turn:
        """Ask for words: who, or what a message should say. ``take`` gets them as they are; None
        from it: that was no answer, so it counts as a new message. ``no``: what a plain "no" means
        where it is an answer and not a way out."""
        self.reset()
        self._open = self._context().now, take, no
        return Turn(question)

    def _answered_open(self, text: str) -> Turn | None:
        opened, self._open = self._open, None
        ctx = self._context()
        if opened is None or isinstance(
            self._interpreter.interpret(text, ctx.now, ctx.zone, None), Control
        ):
            return None  # Stop, Pause and Lock are never the words of a message
        asked, take, no = opened
        in_time = timedelta(0) <= ctx.now - asked <= HELD_FOR
        if in_time and _PLAIN_NO.fullmatch(text.strip()) and (turn := no()) is not None:
            return turn
        if declined(text) or refused(text):
            return Turn(NOTHING_DONE)
        return take(text) if in_time else None

    def handle(
        self, text: str, origin: Origin = Origin.LOCAL_UI, *, doubtful: bool = False
    ) -> Turn:
        ctx = replace(self._context(), origin=origin)
        result = self._interpreter.interpret(text, ctx.now, ctx.zone, self._draft)
        if self._doubtful and result != self._interpreter.interpret(text, ctx.now, ctx.zone, None):
            doubtful = True  # it answers what was asked about a message with a "no" in it
        match result:
            case Ask(question=question, draft=draft):
                self._draft, self._doubtful = draft, doubtful
                return Turn(question)
            case Unrecognized(reply=reply):
                known = reply != UNRECOGNIZED_REPLY
                return Turn(reply, understood=known)  # an open question stays open
            case Answer(text=reply, label=label):
                return Turn(reply, label, understood=reply not in _SAMPLES_ONLY)
            case Control(kind=kind):
                self.reset()
                return Turn(self._on_control(kind), control=kind)
            case Propose(proposal=proposal):
                return self.propose(proposal, origin, doubtful=doubtful)

    def propose(
        self,
        proposal: ActionProposal,
        origin: Origin = Origin.LOCAL_UI,
        *,
        doubtful: bool = False,
    ) -> Turn:
        """Ask the owner to approve one exact action. ``doubtful``: the message holds a "no" that
        may be about this, so ask in the conversation first. A yes only opens the approval."""
        self.reset()
        ctx = replace(self._context(), origin=origin)
        if doubtful and isinstance(offer := self._approvals.look(proposal, ctx), Offer):
            rows = offer.preview.rows[: 2 if offer.action_type.startswith("reminder.") else 1]
            shown = ", ".join(value for _, value in rows)
            self._held = ctx.now, lambda: self.propose(proposal, origin)
            return Turn(f"{TO_BE_SURE} {offer.preview.title} {shown}. Say yes or no.")
        outcome = self._approvals.submit(proposal, ctx, self._session_id)
        if isinstance(outcome, Submitted):
            return Turn(_shall_i(outcome.request), request=outcome.request)
        if isinstance(outcome, Clarify):
            self._draft = Draft(str(proposal.params.get("text", "")), Need.TIME)
            self._doubtful = doubtful
            return Turn(outcome.question)
        return Turn(outcome.message)
