"""Hearing, speaking and Eva's sounds, on their own threads.

The microphone opens only while Talk is held, only when the owner switched it on, and never while
Eva is locked or paused. ``silence`` ends everything that can be heard or recorded, at once. What
was recorded lives in memory until it is understood, and is then overwritten.
"""

from __future__ import annotations

import threading
import time
from bisect import bisect_right
from collections.abc import Callable, Iterator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol

from PySide6.QtCore import QObject, Signal

from eva.core.voice import (
    PROBLEM_TEXT,
    RATE,
    Heard,
    Spectrum,
    Speech,
    SpeechToText,
    TextToSpeech,
    Voice,
    VoiceError,
    VoiceProblem,
    WakePhrases,
    first_short,
    pick_voice,
    pieces,
    scaled,
    speakable,
    speech_only,
)
from eva.core.voice.owner import OwnerFilter, Print, SpeakerModel, seconds
from eva.desktop.ui.sounds import clip
from eva.desktop.ui.worker import Worker

ECHO = 0.35  # seconds a room goes on sounding after Eva stops
KNOWN = 8  # short sentences kept ready
NOT_THE_OWNER = "I don't recognise this voice. Please say it again."
SURE = 0.6  # below this the owner checks the words before they are sent


class Player(Protocol):
    def devices(self) -> list[str]: ...
    def play(
        self,
        pcm: bytes,
        rate: int,
        *,
        channels: int = 1,
        device: str = "",
        stopped: Callable[[], bool] = ...,
        at: Callable[[float], None] = ...,
    ) -> bool: ...


class Recorder(Protocol):
    def devices(self) -> list[str]: ...
    def record(
        self,
        allowed: Callable[[], bool],
        held: Callable[[], bool],
        heard: Callable[[bytes], None] = ...,
        *,
        device: str = "",
        opened: Callable[[], None] = ...,
    ) -> bytearray: ...
    def listen(
        self,
        allowed: Callable[[], bool],
        heard: Callable[[bytes], None],
        *,
        device: str = "",
        opened: Callable[[], None] = ...,
    ) -> None: ...


@dataclass(frozen=True)
class VoiceKit:
    speakers: Player | None = None
    microphone: Recorder | None = None
    voices: TextToSpeech | None = None
    recogniser: SpeechToText | None = None
    # Makes the detector, when its model is here. It is given what tells it to give up at once, how
    # readily it wakes (1 to 5), and for how many seconds it then rests.
    wake: Callable[[Callable[[], bool], int, float], WakePhrases] | None = None
    speaker: SpeakerModel | None = None  # tells voices apart, when its model is here


@dataclass(frozen=True)
class VoiceSettings:
    microphone: bool = False
    input: str = ""
    output: str = ""
    speak: bool = False
    voice: str = ""
    speed: int = 0
    volume: int = 80
    sounds: bool = True
    sound_volume: int = 60
    sound_set: str = "minimal"
    start_set: str = "cinematic"
    muted: tuple[str, ...] = ()
    language: str = "auto"  # what the owner speaks


@dataclass(frozen=True)
class Caption:
    """What is being said now, and the word that is being said."""

    text: str
    start: int = 0
    length: int = 0


def _told(problem: Exception | None) -> str:
    """What to say about it, or "" when the owner stopped it."""
    if problem is None:
        return PROBLEM_TEXT[VoiceProblem.NOTHING_HEARD]
    if not isinstance(problem, VoiceError):
        return PROBLEM_TEXT[VoiceProblem.FAILED]
    return "" if problem.problem is VoiceProblem.CANCELED else PROBLEM_TEXT[problem.problem]


def _raise_unknown(problem: Exception | None) -> None:
    if problem is not None and not isinstance(problem, VoiceError):
        raise problem  # for the log


class VoiceDesk(QObject):
    listening_changed = Signal(bool)
    interrupted = Signal()  # Talk is held: the owner breaks in
    speaking_changed = Signal(bool)
    sound = Signal(object)  # list[float]: each band of the voice now, 0 to 1
    caption = Signal(object)  # Caption, or None when nothing is being said
    understood = Signal(str, bool)  # the words, and whether they are sure enough to send
    problem = Signal(str)
    voices_found = Signal()

    def __init__(self, kit: VoiceKit, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._kit = kit
        self._ears = Worker("eva-ears", self)
        self._mind = Worker("eva-understanding", self)  # apart, so Talk works again at once
        self._mouth = Worker("eva-voice", self)
        self._bell = Worker("eva-sounds", self)
        self.settings = VoiceSettings()
        self.sampling = False  # the owner is teaching Eva their voice: nothing else listens
        self.only: OwnerFilter | None = None  # set: other voices get no answer
        self._open = False  # unlocked and not paused; set by the controller
        self._held = threading.Event()
        self._hold = 0  # each press of Talk is its own
        self._turn = 0  # goes up whenever whatever is heard or said must end
        self._chime = 0
        self.listening = False
        self.speaking = False
        self.voices: list[Voice] = []
        self._looked = False
        self._sounding = 0  # how many sounds Eva is playing now
        self._sounded = 0.0  # when the last one ended
        self._guard = threading.Lock()
        self._known: dict[tuple[str, str, int], Speech] = {}

    # -- what is possible -------------------------------------------------------------------------

    @property
    def can_listen(self) -> bool:
        return self._kit.microphone is not None and self._kit.recogniser is not None

    @property
    def may_listen(self) -> bool:
        """The owner's switch is on, and Eva is neither locked nor paused."""
        return self.can_listen and self.settings.microphone and self._open

    @property
    def recogniser(self) -> str:
        return self._kit.recogniser.name if self._kit.recogniser else ""

    @property
    def languages(self) -> tuple[str, ...]:
        return self._kit.recogniser.languages if self._kit.recogniser else ()

    @property
    def natural(self) -> bool:
        """Eva has trained voices, not only those of Windows."""
        return any(voice.natural for voice in self.voices)

    def inputs(self) -> list[str]:
        """Their names only; asking doesn't open a microphone."""
        return self._kit.microphone.devices() if self._kit.microphone else []

    def outputs(self) -> list[str]:
        return self._kit.speakers.devices() if self._kit.speakers else []

    def find_voices(self) -> None:
        voices = self._kit.voices
        if voices is None or self._looked:
            return
        self._looked = True

        def found(names: list[Voice] | None, _problem: Exception | None) -> None:
            self.voices = names or []
            self.voices_found.emit()

        self._mouth.submit(voices.voices, found)

    # -- what is allowed --------------------------------------------------------------------------

    def set_open(self, is_open: bool) -> None:
        was, self._open = self._open, is_open
        if not is_open:
            self.silence()
            if was:
                self._release()  # what was said or heard leaves the memory of the engines too

    def configure(self, settings: VoiceSettings) -> None:
        was, self.settings = self.settings, settings
        if was.microphone and not settings.microphone:
            self._end_listening()
        if was.speak and not settings.speak:
            self.hush()
        if was.sounds and not settings.sounds:
            self._chime += 1

    @property
    def kit(self) -> VoiceKit:
        return self._kit

    @property
    def is_open(self) -> bool:
        return self._open

    @property
    def talking(self) -> bool:
        """Talk is held."""
        return self._held.is_set()

    def hears_itself(self) -> bool:
        """Whether the microphone could pick up Eva's own sound now. Asked from any thread."""
        return self._sounding > 0 or time.monotonic() - self._sounded < ECHO

    @contextmanager
    def _heard_by_all(self) -> Iterator[None]:
        with self._guard:
            self._sounding += 1
        try:
            yield
        finally:
            with self._guard:
                self._sounding -= 1
                self._sounded = time.monotonic()

    def _release(self) -> None:
        self._known.clear()  # they may hold the owner's name
        for engine in (self._kit.recogniser, self._kit.voices):
            if engine is not None:
                engine.release()

    def silence(self) -> None:
        """Lock, Pause and Stop: nothing is recorded or heard from now on."""
        self._end_listening()
        self.hush()
        self._chime += 1

    # -- hearing ----------------------------------------------------------------------------------

    def is_owner(self, pcm: bytes, canceled: Callable[[], bool], *, known: bool = False) -> bool:
        """Always, unless only the owner's voice counts. Asked on a worker thread."""
        only = self.only
        return only is None or only.is_owner(pcm, canceled, known=known)

    def listen(self) -> bool:
        """Talk is held. False when the microphone may not be used."""
        recogniser, language = self._kit.recogniser, self.settings.language

        def make_out(speech: bytes, canceled: Callable[[], bool]) -> Heard | None:
            if recogniser is None or not self.is_owner(speech, canceled):
                return None
            return recogniser.hear(speech, canceled, language)

        def done(heard: Heard | None, problem: Exception | None) -> None:
            if problem is None and heard is None:
                self.problem.emit(NOT_THE_OWNER)
            elif heard is not None and heard.text.strip():
                self.understood.emit(heard.text.strip(), heard.confidence >= SURE)
            elif text := _told(problem):
                self.problem.emit(text)
            _raise_unknown(problem)

        return self._record(make_out, done)

    def sample(self, done: Callable[[tuple[Print, float] | None, str], None]) -> bool:
        """The owner reads a sentence for the voice profile, until ``release``. ``done`` gets what
        the voice sounds like and how long they spoke, or what went wrong. No words are made out,
        and the sound is gone afterwards."""
        speaker = self._kit.speaker
        if speaker is None:
            return False

        def finished(found: tuple[Print, float] | None, problem: Exception | None) -> None:
            done(found, "" if found else _told(problem) or PROBLEM_TEXT[VoiceProblem.CANCELED])
            _raise_unknown(problem)

        return self._record(
            lambda speech, canceled: (speaker.print_of(speech, canceled), seconds(speech)),
            finished,
        )

    def stop_sample(self) -> None:
        """The window closed: whatever is still being read counts for nothing."""
        self.sampling = False
        self._end_listening()

    def _record[T](
        self,
        make_out: Callable[[bytes, Callable[[], bool]], T],
        done: Callable[[T | None, Exception | None], None],
    ) -> bool:
        microphone, recogniser = self._kit.microphone, self._kit.recogniser
        if self._held.is_set():
            return True
        if microphone is None or recogniser is None:
            self.problem.emit(PROBLEM_TEXT[VoiceProblem.NO_ENGINE])
            return False
        if not self.may_listen:
            self.problem.emit(PROBLEM_TEXT[VoiceProblem.NOT_ALLOWED])
            return False
        self.interrupted.emit()
        self.hush()  # talking interrupts Eva
        self._hold += 1
        turn, hold = self._turn, self._hold
        held = self._held = threading.Event()
        held.set()
        device = self.settings.input

        def allowed() -> bool:
            return self._turn == turn and self.settings.microphone and self._open

        spectrum = Spectrum(RATE)

        def loud(pcm: bytes) -> None:
            bands = spectrum.at(pcm)
            self._ears.post(lambda: self._heard_now(bands))

        def opened() -> None:
            self._ears.post(lambda: self._opened(turn, hold))

        def record() -> bytes:
            said = microphone.record(allowed, held.is_set, loud, device=device, opened=opened)
            try:
                return speech_only(bytes(said))
            finally:
                said[:] = bytes(len(said))

        def recorded(speech: bytes | None, problem: Exception | None) -> None:
            held.clear()  # also when it ended by itself: at its longest, or unplugged
            self._recorded(hold)
            if speech is None:
                told(None, problem)
            elif not speech:
                told(None, VoiceError(VoiceProblem.NOTHING_HEARD))
            elif self._turn == turn:
                self._mind.submit(lambda: make_out(speech, lambda: not allowed()), told)

        def told(made: T | None, problem: Exception | None) -> None:
            if self._turn == turn:  # else locked, paused or stopped: it counts for nothing
                done(made, problem)

        self._ears.submit(record, recorded)
        return True

    def release(self) -> None:
        """Talk was let go: what was said until now is understood."""
        self._held.clear()

    def _opened(self, turn: int, hold: int) -> None:
        """The microphone is open: only now is Eva shown as listening."""
        if self._turn == turn and self._hold == hold and not self.listening:
            self.listening = True
            self.listening_changed.emit(True)

    def _recorded(self, hold: int) -> None:
        if self.listening and self._hold == hold:
            self.listening = False
            self.listening_changed.emit(False)

    def _end_listening(self) -> None:
        self._turn += 1
        self._held.clear()
        if self.listening:
            self.listening = False
            self.listening_changed.emit(False)

    def _heard_now(self, bands: list[float]) -> None:
        if self.listening or self.speaking:
            self.sound.emit(bands)

    # -- speaking ---------------------------------------------------------------------------------

    def make_ready(self, texts: Sequence[str]) -> None:
        """Make a few short sentences before they are needed, so that they are said at once."""
        engine, settings = self._kit.voices, self.settings
        if engine is None or not self._open:
            return
        turn = self._turn

        def work() -> None:
            known = self.voices or engine.voices()
            for text in texts[:KNOWN]:
                voice = pick_voice(known, settings.voice, text)
                if voice is None or self._turn != turn or not self._open:
                    return
                key = (text, voice.id, settings.speed)
                speech = self._known.pop(key, None)  # back in as the newest
                if speech is None:
                    speech = engine.say(text, voice.id, settings.speed, lambda: not self._open)
                if self._open:
                    self._known[key] = speech
                while len(self._known) > 3 * KNOWN:
                    self._known.pop(next(iter(self._known)), None)

        self._mouth.submit(work)  # if it fails, the sentence is made when it is needed

    def _made(
        self, engine: TextToSpeech, part: str, voice: Voice, speed: int, stopped: Callable[[], bool]
    ) -> Speech:
        return self._known.get((part, voice.id, speed)) or engine.say(
            part, voice.id, speed, stopped
        )

    def speak(self, text: str, *, trial: bool = False) -> None:
        """Say ``text``, without what must not be heard. ``trial``: also while speaking replies is
        off, for the preview in Settings and a conversation by voice. Nothing is said while Talk is
        held: the microphone would hear it, and Eva's own words could pass for the owner's."""
        if self._held.is_set() or self.listening:
            return
        engine, speakers, settings = self._kit.voices, self._kit.speakers, self.settings
        if engine is None or speakers is None or not self._open:
            return
        if not (settings.speak or trial):
            return
        self.hush()
        turn, parts = self._turn, first_short(pieces(speakable(text)))
        if not parts:
            return
        self._set_speaking(True)

        def stopped() -> bool:
            return self._turn != turn

        def work() -> None:
            known = self.voices or engine.voices()
            ready = [(part, v) for part in parts if (v := pick_voice(known, settings.voice, part))]
            missing = len(ready) < len(parts)
            # The next piece is made while this one is heard, so that there is no gap between them.
            ahead = ThreadPoolExecutor(1, "eva-voice-ahead")
            try:
                made: Future[Speech] | None = None
                for i, (part, voice) in enumerate(ready):
                    if stopped():
                        return
                    if made is None:
                        speech = self._made(engine, part, voice, settings.speed, stopped)
                    else:
                        while not wait([made], 0.03).done:  # the next answer mustn't wait for this
                            if stopped():
                                return
                        speech = made.result()
                    if i + 1 < len(ready):
                        after, its_voice = ready[i + 1]
                        made = ahead.submit(
                            engine.say, after, its_voice.id, settings.speed, stopped
                        )
                    if speech.pcm:
                        self._play(speakers, speech, part, turn, stopped)
            finally:
                ahead.shutdown(wait=False, cancel_futures=True)
            if missing and not stopped():
                raise VoiceError(VoiceProblem.NO_VOICE)

        def done(_nothing: None, problem: Exception | None) -> None:
            if self._turn != turn:
                return
            self._set_speaking(False)
            if isinstance(problem, VoiceError):
                self.problem.emit(PROBLEM_TEXT[problem.problem])
            elif problem is not None:
                self.problem.emit(PROBLEM_TEXT[VoiceProblem.FAILED])
                raise problem  # for the log

        self._mouth.submit(work, done)

    def _play(
        self, speakers: Player, speech: Speech, part: str, turn: int, stopped: Callable[[], bool]
    ) -> None:
        """On the voice's thread: play one piece, and tell what is being said."""
        spectrum = Spectrum(speech.rate)
        starts = [word.at for word in speech.words]

        def at(seconds: float) -> None:
            bands = spectrum.at(speech.pcm, int(seconds * speech.rate))
            word = bisect_right(starts, seconds) - 1
            now = Caption(part)
            if word >= 0:
                found = speech.words[word]
                now = Caption(part, found.start, found.length)
            self._mouth.post(lambda: self._said(turn, bands, now))

        sound = scaled(speech.pcm, self.settings.volume)
        device = self.settings.output
        with self._heard_by_all():
            speakers.play(sound, speech.rate, device=device, stopped=stopped, at=at)

    def _said(self, turn: int, bands: list[float], now: Caption) -> None:
        if self._turn == turn and self.speaking:
            self.sound.emit(bands)
            self.caption.emit(now)

    def hush(self) -> None:
        """Stop talking now."""
        if self.speaking:
            self._turn += 1
            self._set_speaking(False)

    def _set_speaking(self, speaking: bool) -> None:
        if speaking != self.speaking:
            self.speaking = speaking
            self.speaking_changed.emit(speaking)
            if not speaking:
                self.caption.emit(None)

    # -- sounds -----------------------------------------------------------------------------------

    def chime(self, event: str, sounds: str = "", *, preview: bool = False) -> None:
        """``sounds``: the set to take it from, or "off", if the event has its own setting."""
        settings, speakers = self.settings, self._kit.speakers
        if speakers is None or settings.sound_volume == 0 or sounds == "off":
            return
        if not preview and (not settings.sounds or event in settings.muted):
            return
        self._chime += 1  # a new sound replaces the one before
        turn = self._chime
        name = sounds or (settings.start_set if event == "startup" else settings.sound_set)

        def work() -> None:
            sound = clip(name, event)
            with self._heard_by_all():
                speakers.play(
                    scaled(sound.pcm, settings.sound_volume),
                    sound.rate,
                    channels=sound.channels,
                    device=settings.output,
                    stopped=lambda: self._chime != turn,
                )

        self._bell.submit(work)

    def close(self, *, goodbye: bool = False) -> None:
        """Eva closes. ``goodbye``: let its last sound end."""
        self._end_listening()
        self.hush()
        if goodbye and self._open:
            self.chime("shutdown")
            self._bell.close(1.5)
        self._chime += 1
        self._release()
        for worker in (self._ears, self._mind, self._mouth, self._bell):
            worker.close()
