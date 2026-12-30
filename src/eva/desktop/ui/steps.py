"""Doing several requested steps one after the other.

Every step goes the ordinary way, with its own approval where one is needed. The next one starts
only when the one before it really ended well; Stop, a no, a failure or a new message ends the rest.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer

from eva.core.application import Workspace
from eva.core.assistant.steps import ERROR, PROJECT, Step
from eva.core.domain.models import Origin
from eva.core.domain.states import RequestState

if TYPE_CHECKING:
    from eva.desktop.ui.controller import DesktopController

_OPEN = {RequestState.PENDING_APPROVAL, RequestState.AUTHORIZED, RequestState.EXECUTING}
EXPLAIN = (
    "Explain the latest error in this file: what it means, what most likely causes it, and how to "
    "correct it."
)


def _stopped_at(at: int, count: int) -> str:
    if at == 0:
        return "I stopped before the first step, and did nothing."
    return f"I stopped at step {at} of {count}, and did nothing after it."


class StepRunner(QObject):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__(controller)
        self._controller = controller
        self._steps: tuple[Step, ...] = ()
        self._at = 0
        self._round = 0
        self._origin = Origin.LOCAL_UI
        self._request = ""  # the approval this step waits for
        self._answers = False  # a model is writing this step's answer, or files are looked for
        self._looks = False  # a project, or the newest error, is looked for
        self._next: Callable[[], None] | None = None  # what follows once Eva has finished talking
        self._last = ""  # how it ended, until that is said
        self._place: Workspace | None = None  # the project found on the way
        controller.approvals_changed.connect(self._look)
        controller.tools.found.connect(self.answered)
        controller.voice.speaking_changed.connect(lambda _on: self._soon())

    @property
    def running(self) -> bool:
        return bool(self._steps) or self._next is not None

    def start(self, steps: tuple[Step, ...], origin: Origin) -> None:
        self.cancel()
        self._steps, self._origin, self._place = steps, origin, None
        if len(steps) > 1:
            listed = "; ".join(f"{i}. {s.text}" for i, s in enumerate(steps, 1))
            self._controller.say(f"I'll do this in {len(steps)} steps: {listed}.")
        self._go(0)

    def cancel(self) -> None:
        """Whatever was still to come isn't done."""
        self._round += 1
        self._steps, self._request, self._next, self._last = (), "", None, ""
        self._answers = self._looks = False

    def interrupt(self) -> str:
        """The owner breaks in: what was still to come isn't done, as after a new message. Where
        that was, or ""."""
        count, last = len(self._steps), self._last
        waits = " That step still waits for your approval." if self._request else ""
        begun = self._at + (self._next is None)  # else this one waits for Eva to finish talking
        self.cancel()
        return _stopped_at(begun, count) + waits if begun < count else last

    def dropped(self) -> None:
        """What this step waited for was ended: by a file opened meanwhile, or with the AI."""
        if self._answers or self._looks:
            self._stop("")

    def _later(self, what: Callable[[], None]) -> None:
        """After what Eva is saying now: the next words would cut it off."""
        self._next = what
        self._soon()

    def _end(self, said: str) -> None:
        def say() -> None:
            self._last = ""
            self._controller.say(said)

        self._last = said
        self._later(say)

    def _soon(self) -> None:
        if self._next is not None:
            QTimer.singleShot(0, self, self._now)

    def _now(self) -> None:
        if self._next is not None and not self._controller.voice.speaking:
            what, self._next = self._next, None
            what()

    def _go(self, at: int) -> None:
        self._at = at
        self._request, self._answers, self._looks = "", False, False
        self._later(lambda: self._begin(self._steps[at]))

    def _begin(self, step: Step) -> None:
        controller, now = self._controller, self._round
        if step.kind == PROJECT:

            def found(places: list[Workspace], problem: str) -> None:
                if self._round != now:
                    return
                self._looks = False
                if len(places) == 1:
                    self._place = places[0]
                    controller.say(self._numbered(f"I found it: {places[0].name}."))
                    self._done()
                elif places:
                    names = ", ".join(p.name for p in places)
                    self._stop(f"Several projects fit: {names}. Say which one you mean.")
                else:
                    self._stop(problem)

            self._looks = True
            controller.tools.find_project(step, found)
        elif step.kind == ERROR:
            self._explain(now)
        else:
            turn = controller.core.submit_text(step.text, self._origin)
            if turn.request is not None:
                self._request = turn.request.id
            self._answers = turn.find is not None  # it may be over before ``take`` is
            controller.take(replace(turn, reply_text=self._numbered(turn.reply_text)))
            if self._round != now or turn.request is not None or turn.find is not None:
                return
            if turn.job is not None:
                self._answers = True
            elif step.acts and not turn.did:
                self._stop("")
            else:
                self._done()

    def _explain(self, now: int) -> None:
        controller = self._controller

        def found(place: Workspace | None, path: str, problem: str) -> None:
            if self._round != now:
                return
            self._looks = False  # the file it opens now is its own
            if place is None:
                self._stop(problem)
                return
            controller.attach(place.id, path, lambda said: opened(path, said))

        def opened(path: str, problem: str) -> None:
            if self._round != now:
                return
            if problem:
                self._stop(problem)
                return
            controller.say(self._numbered(f"The newest error is in {path}."))
            turn = controller.core.submit_text(EXPLAIN, self._origin)
            self._answers = turn.job is not None
            controller.take(turn)
            if turn.job is None:
                self._stop("")

        self._looks = True
        controller.tools.find_error(self._place, found)

    def _numbered(self, text: str) -> str:
        return (
            text if len(self._steps) < 2 else f"Step {self._at + 1} of {len(self._steps)}. {text}"
        )

    def _look(self) -> None:
        """An approval was decided, somewhere: was it this step's, and how did it end?"""
        if not self._request:
            return
        view = self._controller.request_view(self._request)
        if view is not None and view.state in _OPEN:
            return
        if view is not None and view.state is RequestState.COMPLETED:
            self._done()
        else:
            self._stop("")

    def answered(self, well: bool) -> None:
        """The model or the search finished, or came to nothing."""
        if self._answers:
            if well:
                self._done()
            else:
                self._stop("")

    def _done(self) -> None:
        self._request, self._answers = "", False
        if self._at + 1 < len(self._steps):
            self._go(self._at + 1)
            return
        many = len(self._steps) > 1
        self.cancel()
        if many:
            self._end("That was the last step.")
        else:
            self._controller.hands.follow()

    def _stop(self, why: str) -> None:
        at, count = self._at + 1, len(self._steps)
        self.cancel()
        rest = _stopped_at(at, count) if count > 1 else ""
        said = " ".join(filter(None, (why, rest)))
        if said:
            self._end(said)
        else:
            self._controller.hands.follow()
