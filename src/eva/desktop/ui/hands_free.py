"""A conversation without touching anything: wait, wake up, listen, answer, listen again, wait.

While it waits only the wake phrase and two claps are listened for, here on this PC, and what was
heard is dropped 50 ms at a time. The microphone is open only while the owner has it switched on
and Eva is neither locked nor paused; anything else closes it at once and ends the conversation.

What is said here is a request like a typed one. It approves nothing: a spoken yes is told so.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from PySide6.QtCore import QObject, QTimer, Signal

from eva.core.voice import (
    PROBLEM_TEXT,
    RATE,
    Heard,
    Spectrum,
    VoiceError,
    VoiceProblem,
    WakePhrases,
    speech_only,
)
from eva.core.voice.claps import Clap, ClapDetector, ClapSettings
from eva.core.voice.session import ACTIVE, Said, Stage, heard
from eva.core.voice.turns import Event, Room, TurnTaker
from eva.desktop.ui.voice_desk import NOT_THE_OWNER, SURE, VoiceDesk
from eva.desktop.ui.worker import Worker

AGAIN_MS = 15_000  # until a microphone that failed is tried once more
AT_ONCE = 0.9  # seconds: "Hey Eva, open Chrome" goes on without a pause
ALRIGHT = "Alright."
NOT_CAUGHT = "I didn't catch that. Please say it again."
SAY_AGAIN = "OK. Please say it again."
MIC_OFF = "OK. The microphone is off now. You can switch it on again in Settings."
STOPPED = "Stopped."
NOT_BY_VOICE = (
    "I can't take a yes by voice. Please approve it in the approval window, or say no to cancel it."
)


@dataclass(frozen=True)
class HandsSettings:
    wake: bool = False
    clap: bool = False
    follow: bool = False  # go on listening after an answer
    speak: bool = True
    headphones: bool = False  # Eva can't hear itself, so talking interrupts it
    silence: float = 0.9
    window: float = 8.0
    claps: ClapSettings = field(default_factory=ClapSettings)
    wake_level: int = 3
    wake_rest: float = 1.0
    wake_sound: str = "minimal"  # a sound set, or "off"


class Assistant(Protocol):
    """What a conversation needs of Eva. The controller has it."""

    def hear(self, words: str) -> None:
        """Take a spoken request."""
        ...

    def meant(self, words: str) -> Callable[[], str] | None:
        """How to find the command these words sound like: on another thread, because it takes a
        while. It gives "" for none. None: Eva knows what was said, or must not guess."""
        ...

    def programs(self) -> tuple[str, ...]:
        """The names of what is installed here, or nothing while Eva is closed."""
        ...

    def stop_all(self) -> None: ...
    def refuse_pending(self) -> bool:
        """Deny what waits for approval. False when nothing did."""
        ...

    def microphone_off(self) -> None: ...
    @property
    def busy(self) -> bool: ...
    @property
    def awaiting_approval(self) -> bool: ...
    @property
    def awaiting_answer(self) -> bool:
        """Eva asked something in the chat: a yes or no answers that."""
        ...

    @property
    def private(self) -> bool: ...
    def interrupted(self) -> None:
        """The owner breaks in on what Eva says: more steps of a request don't follow."""
        ...

    @property
    def name_aloud(self) -> str:
        """The owner's name, or "" in Private mode or when there is none."""
        ...

    @property
    def silent(self) -> bool:
        """Eva was muted: it answers in writing."""
        ...


class _Ear:
    """What to do with the sound now. Only the microphone's thread touches the detectors; the
    window's thread swaps the whole object."""

    def __init__(self, taker: TurnTaker | None = None, quick: bool = False) -> None:
        self.taker = taker
        self.quick = quick
        self.started = False  # somebody is talking
        self.ended = False  # it has told how it went
        self.dropped = False  # what it heard no longer counts


class HandsFree(QObject):
    stage_changed = Signal(object)  # Stage
    said = Signal(str, str)  # "you" or "eva", and the words
    problem = Signal(str)
    microphone_changed = Signal(bool)
    clap_heard = Signal(object)  # Clap, while the owner tries it in Settings

    def __init__(self, voice: VoiceDesk, eva: Assistant, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._voice, self._eva = voice, eva
        self._line = Worker("eva-standby", self)
        self._mind = Worker("eva-hearing", self)
        self.settings = HandsSettings()
        self.stage = Stage.OFF
        self.microphone_open = False
        self._run = 0  # each opening of the microphone is its own
        self._streaming = False
        self._device = ""
        self._with_wake: tuple[int, float] | None = None
        self._turn = 0  # goes up when what was heard no longer counts
        self._ear = _Ear()
        self._unsure = ""  # words Eva asked about
        self._missed = 0
        self._recognised = False  # the owner's voice, in this conversation
        self._finding: object | None = None  # the request whose meaning is being worked out
        self._told = False  # that the microphone doesn't work; the next tries are silent
        self._recognising = False  # the owner's sentence; nothing goes on before it is known
        self._leaving = False
        self._trying = False
        self._closed = False
        self._clap = ClapDetector()
        self._room = Room()  # how loud it is here, from one turn to the next
        self._wake: WakePhrases | None = None
        self._again = QTimer(self)
        self._again.setSingleShot(True)
        self._again.setInterval(AGAIN_MS)
        self._again.timeout.connect(self.sync)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self._follow)
        voice.speaking_changed.connect(self._speaking)

    # -- what is possible -------------------------------------------------------------------------

    @property
    def active(self) -> bool:
        """A conversation is going on."""
        return self.stage in ACTIVE

    @property
    def can_wake(self) -> bool:
        """The small model for the wake phrase is on this PC."""
        return self._voice.kit.wake is not None

    @property
    def speaks(self) -> bool:
        return self.settings.speak and not self._eva.silent

    @property
    def waits(self) -> bool:
        """Whether Eva is to listen for a wake phrase or claps."""
        return self.settings.clap or (self.settings.wake and self.can_wake)

    # -- the microphone ---------------------------------------------------------------------------

    def configure(self, settings: HandsSettings) -> None:
        self.settings = settings
        self._clap.settings = settings.claps
        self.sync()

    def sync(self) -> None:
        """Open or close the microphone, as the settings and Eva's state now say."""
        if self._closed:
            return
        may = self._voice.may_listen
        if self.active and not may:
            self.end()
            return
        wanted = may and (self.active or self.waits or self._trying)
        changed = self._device != self._voice.settings.input or self._with_wake != self._waking
        if self._streaming and (not wanted or changed):
            self._close_line()
        if wanted and not self._streaming:
            self._open_line()
        if not self.active:
            self._set_stage(Stage.STANDBY if wanted else Stage.OFF)

    @property
    def _waking(self) -> tuple[int, float] | None:
        """How readily the wake phrase wakes Eva, and its rest. None: it isn't listened for."""
        if not (self.settings.wake and self.can_wake):
            return None
        return self.settings.wake_level, self.settings.wake_rest

    def _open_line(self) -> None:
        microphone = self._voice.kit.microphone
        if microphone is None:
            return
        self._again.stop()
        self._run += 1
        run, voice, device = self._run, self._voice, self._voice.settings.input
        self._streaming, self._device = True, device
        self._with_wake = waking = self._waking
        spectrum = Spectrum(RATE)

        def allowed() -> bool:
            return self._run == run and voice.is_open and voice.settings.microphone

        def opened() -> None:  # only now: without a microphone there is nothing to detect in
            if waking is not None and voice.kit.wake is not None and allowed():
                self._wake = voice.kit.wake(lambda: not allowed(), *waking)
            self._line.post(lambda: self._opened(run))

        def ended(_nothing: None, problem: Exception | None) -> None:
            self._ended(run, problem)

        def listen() -> None:
            try:
                microphone.listen(
                    allowed, lambda pcm: self._piece(run, pcm, spectrum), device=device,
                    opened=opened,
                )  # fmt: skip
            finally:
                wake, self._wake = self._wake, None
                if wake is not None:
                    wake.close()
                self._clap.reset()

        self._line.submit(listen, ended)

    def _close_line(self) -> None:
        self._run += 1
        self._told = False
        self._streaming = False
        self._show_open(False)

    def _opened(self, run: int) -> None:
        if self._run == run:
            self._told = False
            self._show_open(True)

    def _show_open(self, is_open: bool) -> None:
        if is_open != self.microphone_open:
            self.microphone_open = is_open
            self.microphone_changed.emit(is_open)

    def _ended(self, run: int, problem: Exception | None) -> None:
        if self._run != run or self._closed:
            return  # closed on purpose
        self._streaming = False
        self._show_open(False)
        active = self.active
        self._drop()
        self._set_stage(Stage.OFF)
        kind = problem.problem if isinstance(problem, VoiceError) else VoiceProblem.FAILED
        if active or not self._told:
            self.problem.emit(PROBLEM_TEXT[kind])
        self._told = True
        self._again.start()
        if problem is not None and not isinstance(problem, VoiceError):
            raise problem  # for the log

    # -- on the microphone's thread ---------------------------------------------------------------

    def _piece(self, run: int, pcm: bytes, spectrum: Spectrum) -> None:
        ear, voice = self._ear, self._voice
        if voice.sampling:
            return
        itself = voice.hears_itself()
        if voice.talking or (itself and not (self.settings.headphones and self.active)):
            # Eva's own sound: it must neither wake Eva nor count as the owner's words. Only the
            # wake phrase, which Eva never says, still gets through.
            self._clap.reset()
            if self._wake is not None and self._wake.feed(pcm):
                self._line.post(lambda: self._woken("wake"))
            return
        if ear.taker is None:
            self._room.feed(pcm)
            if (self.settings.clap or self._trying) and self._clap.feed(pcm) and not self._trying:
                self._line.post(lambda: self._woken("clap"))
            elif self._wake is not None and self._wake.feed(pcm):
                # The request may follow in the same breath, so it is listened to from here on.
                quick = _Ear(self._taker(AT_ONCE), quick=True)
                self._ear = quick
                self._line.post(lambda: self._woken("wake", quick))
            return
        bands = spectrum.at(pcm)
        self._line.post(lambda: self._sounds(run, bands))
        event = ear.taker.feed(pcm)
        if event is None:
            return
        ear.started, ear.ended = True, event is not Event.STARTED
        if event is Event.ENDED:
            said = ear.taker.take()
            self._ear = _Ear()  # what comes next belongs to the next turn
            self._line.post(lambda: self._sentence(ear, said))
        else:
            self._line.post(lambda: self._heard_event(ear, event))

    # -- the conversation -------------------------------------------------------------------------

    def activate(self, how: str = "key", ear: _Ear | None = None) -> bool:
        """Start a conversation, or, while Eva speaks, let the owner speak. ``how``: "wake",
        "clap" or "key". It only ever starts listening. False when Eva may not listen."""
        if self._closed:
            return False
        if not self._voice.may_listen:
            self.problem.emit(
                PROBLEM_TEXT[
                    VoiceProblem.NOT_ALLOWED if self._voice.can_listen else VoiceProblem.NO_ENGINE
                ]
            )
            return False
        if self.active:
            if self.stage in (Stage.SPEAKING, Stage.GREETING):
                self._listen()
                self._eva.interrupted()
                self._voice.hush()
            return True
        self._eva.interrupted()
        going = ear is not None and (self._ear is ear or ear.ended)
        self._drop(keep=going)
        self._missed = 0
        if going:
            self._set_stage(Stage.LISTENING)
        else:
            self._set_stage(Stage.GREETING)
        self.sync()
        recogniser, language = self._voice.kit.recogniser, self._voice.settings.language
        if recogniser is not None:
            voice = self._voice
            recogniser.expect(self._eva.programs())
            self._mind.submit(lambda: recogniser.prepare(language, lambda: not voice.may_listen))
        if self.stage is Stage.GREETING:
            self._welcome()
        return True

    def _woken(self, how: str, ear: _Ear | None = None) -> None:
        if self.active or self.waits:  # it may have been switched off a moment ago
            self.activate(how, ear)

    def _welcome(self) -> None:
        self._voice.chime("activate", self.settings.wake_sound)
        self._greet()

    def end(self) -> None:
        """Lock, pause or the owner's Esc: nothing said until now counts any more."""
        was = self.active
        self._drop()
        if was:
            self._eva.interrupted()
            self._voice.hush()
        if not self._voice.may_listen:
            self._close_line()
        self._set_stage(Stage.OFF)
        self.sync()

    def moved_on(self) -> None:
        """A message was sent: a yes no longer answers what Eva asked before it."""
        self._unsure = ""

    def forget(self) -> None:
        """Nothing that was heard may stay."""
        self.end()
        self.said.emit("", "")

    def try_claps(self, on: bool) -> bool:
        """The owner tries it in Settings: every single clap is told, and nothing is started."""
        on = on and self._voice.may_listen and not self.active
        self._trying = on
        self._clap.on_clap = (
            (lambda clap: self._line.post(lambda: self._tried(clap))) if on else lambda _c: None
        )
        self.sync()
        return on

    def _tried(self, clap: Clap) -> None:
        if self._trying:
            self.clap_heard.emit(clap)

    def close(self) -> None:
        self._closed = True
        self._drop()
        self.stage = Stage.OFF
        self._again.stop()
        self._close_line()
        self._mind.close()
        self._line.close()

    def _drop(self, *, keep: bool = False) -> None:
        self._turn += 1
        self._recognising = False
        self._finding = None
        if not keep:
            self._hear(_Ear())
        self._unsure = ""
        self._leaving = False
        self._recognised = False
        self._soon.stop()

    def _hear(self, ear: _Ear) -> None:
        self._ear.dropped = True
        self._ear = ear

    def _set_stage(self, stage: Stage) -> None:
        if stage is not self.stage:
            self.stage = stage
            self.stage_changed.emit(stage)

    def _tell(self, text: str) -> None:
        """Say it, or at least show it, and then go on."""
        self.said.emit("eva", text)
        if self.speaks:
            self._voice.speak(text, trial=True)
        if not self._voice.speaking:
            self._soon.start()

    def _greet(self) -> None:
        self._hear(_Ear())
        self._set_stage(Stage.GREETING)
        self._tell(self.greeting())

    def greeting(self) -> str:
        # Before anything was said it could be anybody, so no name then.
        name = self._eva.name_aloud if self._voice.only is None else ""
        return f"Yes, {name}?" if name else "Yes?"

    def _speaking(self, on: bool) -> None:
        if not self.active or self.stage is Stage.LISTENING:
            return
        if on:
            if self.stage is not Stage.GREETING:
                self._set_stage(Stage.SPEAKING)
            if self.settings.headphones:
                self._hear(_Ear(self._taker(math.inf)))
        else:
            self._soon.start()

    def follow(self) -> None:
        """Something changed: an answer came, or a request was decided."""
        if self.active and self.stage is not Stage.LISTENING:
            self._soon.start()

    def _follow(self) -> None:
        if not self.active or self.stage is Stage.LISTENING:
            return
        if self._voice.speaking or self._recognising or self._finding is not None:
            return
        if self._leaving:
            self._leave()
        elif self.stage is Stage.GREETING:
            self._listen()
        elif self._eva.busy:
            self._wait(Stage.THINKING)
        elif self._eva.awaiting_approval:
            self._wait(Stage.APPROVAL)
        elif self.settings.follow or self._unsure or self._missed:
            self._listen()
        else:
            self._leave()

    def _leave(self) -> None:
        self._drop()
        self._set_stage(Stage.STANDBY)
        self.sync()

    def _taker(self, wait: float) -> TurnTaker:
        return TurnTaker(self.settings.silence, wait, room=self._room)

    def _listen(self) -> None:
        now = self._ear
        if not (now.started and not now.ended):  # else somebody is talking already
            self._turn += 1
            self._hear(_Ear(self._taker(self.settings.window)))
        self._set_stage(Stage.LISTENING)

    def _wait(self, stage: Stage) -> None:
        """Meanwhile only "stop", or a no, is listened for."""
        now = self._ear
        talking = now.taker is not None and now.started and not now.ended
        if not talking and (self.stage is not stage or now.taker is None):
            self._hear(_Ear(self._taker(math.inf)))
        self._set_stage(stage)

    # -- what was heard ---------------------------------------------------------------------------

    def _sounds(self, run: int, bands: list[float]) -> None:
        if self._run == run and self.stage is Stage.LISTENING:
            self._voice.sound.emit(bands)

    def _heard_event(self, ear: _Ear, event: Event) -> None:
        if ear.dropped or not self.active:
            return
        if event is Event.STARTED:
            if self.stage in (Stage.SPEAKING, Stage.GREETING):  # only with headphones on
                self._set_stage(Stage.LISTENING)
                self._eva.interrupted()
                self._voice.hush()
            return
        if self.stage is not Stage.LISTENING:
            return
        if ear.quick:
            self._welcome()  # it was only the wake phrase
        else:
            self._leave()  # nobody said anything

    def _sentence(self, ear: _Ear, said: bytes) -> None:
        recogniser = self._voice.kit.recogniser
        if ear.dropped or not self.active or recogniser is None:
            return
        turn, stage, language = self._turn, self.stage, self._voice.settings.language
        known = self._recognised
        if stage is Stage.LISTENING:
            # Making out the words takes a while. A "stop" said meanwhile must not be lost.
            self._hear(_Ear(self._taker(math.inf)))
            self._recognising = True
            self._set_stage(Stage.THINKING)

        def canceled() -> bool:
            return self._turn != turn or not self._voice.is_open

        def work() -> tuple[Heard, bool] | None:
            speech = speech_only(said)
            if not speech:
                return None
            # A stranger's words are made out too: anybody may say stop.
            owner = self._voice.is_owner(speech, canceled, known=known)
            return recogniser.hear(speech, canceled, language), owner

        def done(found: tuple[Heard, bool] | None, problem: Exception | None) -> None:
            result, owner = found or (None, True)
            if self._turn != turn or not self.active:
                return
            self._recognising = False
            nothing = result is None or not result.text.strip()
            if ear.quick and nothing and problem is None:
                self._welcome()  # the end of the wake phrase, not a request
                return
            if problem is not None and not isinstance(problem, VoiceError):
                self._not_caught(stage)
                raise problem  # for the log
            if result is None or problem is not None or not result.text.strip():
                self._not_caught(stage)
            else:
                self._understood(result, stage, owner=owner)

        self._mind.submit(work, done)

    def _still_there(self) -> None:
        """Go on listening for a "stop", unless it is the owner's turn again by now."""
        if self.stage is not Stage.LISTENING:
            self._hear(_Ear(self._taker(math.inf)))

    def _not_caught(self, stage: Stage) -> None:
        if stage is not Stage.LISTENING:  # a noise while Eva was busy
            self._still_there()
            return
        self._missed += 1
        if self._missed > 1:
            self._leave()
        else:
            self._tell(NOT_CAUGHT)

    def _stranger(self, stage: Stage) -> None:
        """Another voice gets no answer, is told so once, and nothing it said is shown."""
        if stage is not Stage.LISTENING:
            self._still_there()
            return
        self._missed += 1
        if self._missed > 1:
            self._leave()
        else:
            self._tell(NOT_THE_OWNER)

    def _understood(self, result: Heard, stage: Stage, *, owner: bool = True) -> None:
        kind, words = heard(result.text)
        waiting = stage is not Stage.LISTENING
        if not owner and kind not in (Said.STOP, Said.NO, Said.DONE, Said.OFF):
            self._stranger(stage)
            return
        self._recognised = self._recognised or (owner and self._voice.only is not None)
        if kind is Said.OFF:
            self.said.emit("you", result.text.strip())
            self._eva.stop_all()
            self._eva.microphone_off()  # closes the line and ends the conversation
            self.said.emit("eva", MIC_OFF)
            if self.speaks:
                self._voice.speak(MIC_OFF, trial=True)
            return
        if waiting and kind not in (Said.STOP, Said.DONE, Said.NO, Said.YES):
            self._still_there()  # somebody talks; it isn't about this
            return
        # A request may have waited already when the conversation began.
        about = stage is Stage.APPROVAL or (
            self._eva.awaiting_approval and not self._unsure and not self._eva.awaiting_answer
        )
        if about and kind is Said.YES:
            self._tell(NOT_BY_VOICE)
            return
        if waiting and kind is Said.YES:
            self._still_there()
            return
        hidden = kind is Said.REQUEST and result.confidence < SURE and self._eva.private
        if not hidden:
            self._missed = 0
        if waiting:
            self._hear(_Ear(self._taker(math.inf)))
        self.said.emit("you", result.text.strip())
        self._set_stage(Stage.THINKING)
        unsure, self._unsure = self._unsure, ""
        if hidden:
            self._not_caught(stage)  # what was heard isn't shown in Private mode
        elif (
            stage is Stage.APPROVAL or (about and kind is Said.NO)
        ) and self._eva.refuse_pending():
            self._leaving = kind is Said.DONE
            self._soon.start()
        elif kind is Said.STOP or (waiting and kind is Said.NO):
            # A request that isn't asked yet is unknown to Eva, so it is stopped and told here.
            early = self._finding is not None and not self._eva.busy
            self._finding = None
            self._eva.stop_all()
            if early:
                self._tell(STOPPED)
            else:
                self._soon.start()
        elif kind is Said.DONE:
            self._finding = None
            self._eva.stop_all()
            self._leaving = True
            self._tell(ALRIGHT)
        elif kind is Said.NAME:
            self._greet()
        elif unsure and kind is Said.YES:
            self._ask(unsure)
        elif unsure and kind is Said.NO:
            self._missed = 1  # listen once more
            self._tell(SAY_AGAIN)
        elif kind is Said.REQUEST and result.confidence < SURE:
            self._unsure = words
            self._tell(f"I heard: {words.rstrip('.')}. Is that right?")
        elif kind is Said.REQUEST and not unsure and (find := self._eva.meant(words)) is not None:
            this = self._finding = object()

            def found(meant: str | None, problem: Exception | None) -> None:
                if self._finding is not this or not self.active:
                    return  # stopped, locked or ended meanwhile
                self._finding = None
                if meant:
                    self._unsure = meant
                    self._tell(f"Did you mean: {meant}?")
                else:
                    self._ask(words)
                if problem is not None:
                    raise problem  # for the log

            self._mind.submit(find, found)
        else:
            self._ask(words)

    def _ask(self, words: str) -> None:
        self._eva.hear(words)
        self._soon.start()
