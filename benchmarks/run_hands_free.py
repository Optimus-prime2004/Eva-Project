"""What waiting for two claps costs, how often it is fooled, and how often it misses a clap.

    .venv\\Scripts\\python.exe benchmarks\\run_hands_free.py cpu --seconds 60 [--off]
    .venv\\Scripts\\python.exe benchmarks\\run_hands_free.py claps [--home D:\\eva-speech]
    .venv\\Scripts\\python.exe benchmarks\\run_hands_free.py flow

No microphone is opened. ``cpu`` gives Eva's own hands-free code a made-up quiet room, piece by
piece at the speed of a real microphone. ``claps`` plays recordings of people reading aloud (FLEURS)
to the detector, and made-up claps of many kinds.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
import tempfile
import time
from array import array
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "benchmarks")]

from tests.unit.test_activation import burst, mixed  # noqa: E402

from eva.core.voice.claps import ClapDetector, ClapSettings  # noqa: E402

PIECE = 1600  # bytes in 50 ms
HOUR = 32_000 * 3600


def cpu(seconds: float, *, off: bool) -> dict[str, object]:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication
    from tests.gui.fakes import FakeMicrophone, FakeModel, Room
    from tests.helpers import T0, ZONE, make_env

    from eva.core.application import EvaCore
    from eva.core.clock import ManualClock
    from eva.desktop.ui.controller import DesktopController
    from eva.desktop.ui.fonts import load_fonts
    from eva.desktop.ui.main_window import MainWindow
    from eva.desktop.ui.theme import install_theme

    shake = random.Random(1)  # noqa: S311 - made-up sound
    room = [
        array("h", [int(shake.gauss(0, 60)) for _ in range(PIECE // 2)]).tobytes()
        for _ in range(200)
    ]

    class RealTime(FakeMicrophone):
        def listen(self, allowed, heard, *, device="", opened=lambda: None):  # type: ignore[no-untyped-def]
            opened()
            start, sent = time.perf_counter(), 0
            while allowed():
                heard(room[sent % len(room)])
                sent += 1
                time.sleep(max(0.0, start + sent * 0.05 - time.perf_counter()))

    app = QApplication([])
    install_theme(app, load_fonts(), mode="dark")
    found: dict[str, object] = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = make_env(Path(folder))
        core = EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)
        stand_in = Room()
        stand_in.microphone = RealTime()
        controller = DesktopController(
            core, reduce_motion=False, model=FakeModel(), kit=stand_in.kit
        )
        window = MainWindow(controller)
        controller.startup()  # the window stays hidden: Eva is in the tray
        if not off:
            for key in ("voice.microphone", "hands.clap"):
                controller.set_setting(key, True)
        marks: list[tuple[float, float]] = []

        def mark() -> None:
            marks.append((time.perf_counter(), time.process_time()))

        QTimer.singleShot(5000, mark)  # after everything settled
        QTimer.singleShot(int(5000 + seconds * 1000), lambda: (mark(), app.quit()))
        app.exec()
        (t0, c0), (t1, c1) = marks
        found = {
            "listening": controller.hands.microphone_open,
            "seconds": round(t1 - t0, 1),
            "percent_of_one_core": round(100 * (c1 - c0) / (t1 - t0), 2),
        }
        controller.shutdown()
        window.close()
    return found


def flow(home: Path) -> dict[str, object]:
    """The owner's whole example with Eva's real recogniser and voices. A computer voice speaks the
    commands into a made-up microphone at real speed, nothing is played, the programs are
    stand-ins, and this script gives the approvals in the owner's place."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from queue import Empty, SimpleQueue

    from PySide6.QtWidgets import QApplication
    from run_speech import to_rate
    from tests.gui.fakes import CLAPS, FakeMicrophone, FakeModel, FakeSpeakers
    from tests.helpers import T0, ZONE, make_env
    from tests.integration.test_pc_and_web import CHROME, FakePc
    from tests.integration.test_programs_files import FakeLauncher

    from eva.core.application import EvaCore
    from eva.core.clock import ManualClock
    from eva.core.services.apps import App
    from eva.core.voice.session import Stage
    from eva.desktop.ui.controller import DesktopController
    from eva.desktop.ui.fonts import load_fonts
    from eva.desktop.ui.main_window import MainWindow
    from eva.desktop.ui.theme import install_theme
    from eva.desktop.ui.voice_desk import VoiceKit
    from eva.infra.audio.sapi import WindowsVoices
    from eva.infra.speech.client import AllVoices, EvaRecogniser, EvaVoices

    begun = time.perf_counter()
    log: list[tuple[float, str, str]] = []

    sounds: list[float] = []

    def note(kind: str, text: str = "") -> None:
        log.append((time.perf_counter() - begun, kind, text))

    class Line(FakeMicrophone):
        said: SimpleQueue[bytes] = SimpleQueue()
        spoken_at = 0.0

        def listen(self, allowed, heard, *, device="", opened=lambda: None):  # type: ignore[no-untyped-def]
            opened()
            start, sent, now = time.perf_counter(), 0, b""
            while allowed():
                if not now:
                    try:
                        now = self.said.get_nowait()
                    except Empty:
                        now = b""
                piece, now = now[:PIECE], now[PIECE:]
                heard(piece.ljust(PIECE, b"\0"))
                if piece and not now:
                    note("command ends")
                sent += 1
                time.sleep(max(0.0, start + sent * 0.05 - time.perf_counter()))

    class Loud(FakeSpeakers):
        def play(self, pcm, rate, *, stopped=lambda: False, at=lambda _s: None, **_k):  # type: ignore[no-untyped-def]
            note("sound", f"{len(pcm) / 2 / rate:.1f} s")
            sounds.append(time.perf_counter())
            at(0.0)
            end = time.perf_counter() + min(1.0, len(pcm) / 2 / rate)  # long ones cut short here
            while time.perf_counter() < end and not stopped():
                time.sleep(0.01)
            return True

    maker = EvaVoices(home)
    english, tamil = "eva:af_bella", next(v.id for v in maker.voices() if "ta" in v.language)

    def spoken(text: str, voice: str = english) -> bytes:
        speech = maker.say(text, voice, 0)
        return to_rate(speech.pcm, speech.rate)

    lines = {
        text: spoken(text, voice)
        for text, voice in (
            ("Open Chrome.", english), ("Search for Python tutorials.", english),
            ("Chrome open pannu", tamil), ("That's all.", english),
        )
    }  # fmt: skip
    maker.host.close()
    app = QApplication([])
    install_theme(app, load_fonts(), mode="dark")
    launcher, microphone = FakeLauncher(), Line()
    launcher.found = [App("sys-0000000000000001", "Google Chrome", CHROME)]
    ears = EvaRecogniser(home)
    voices = AllVoices(EvaVoices(home), WindowsVoices())
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = make_env(Path(folder))
        core = EvaCore.create(
            env.store, ManualClock(T0), env.keyring.audit_mac, ZONE, launcher=launcher,
            controls=FakePc(),
        )  # fmt: skip
        kit = VoiceKit(Loud(), microphone, voices, ears)
        controller = DesktopController(core, reduce_motion=False, model=FakeModel(), kit=kit)
        window = MainWindow(controller)
        controller.startup()
        controller.set_display_name("Asha")
        for key, value in (
            ("sound.on", False),
            ("voice.microphone", True),
            ("hands.clap", True),
            ("hands.follow", True),
        ):
            controller.set_setting(key, value)
        hands = controller.hands
        controller.voice.problem.connect(lambda text: note("problem:", text))
        hands.problem.connect(lambda text: note("problem:", text))
        hands.said.connect(lambda who, text: note(f"{who}:", text))
        done: list[str] = []

        def rest(seconds: float) -> None:  # QTest.qWait would hold up every other thread
            end = time.perf_counter() + seconds
            while time.perf_counter() < end:
                app.processEvents()
                time.sleep(0.005)

        def wait(what: str, check: Callable[[], bool], most: float = 15) -> bool:
            end = time.perf_counter() + most
            while time.perf_counter() < end:
                if check():
                    note(what)
                    done.append(what)
                    return True
                rest(0.01)
            note(f"NOT REACHED: {what}")
            return False

        def listening() -> bool:
            return hands.stage is Stage.LISTENING and not controller.voice.hears_itself()

        def approve() -> None:
            view = controller.pending()[0]
            note("approved", view.title)
            controller.approve(view.id, view.digest)

        rest(8)  # standby: the greeting is made ready meanwhile
        microphone.said.put(CLAPS)
        wait("Reactor on the desktop", window.hands.isVisible)
        wait("listening", listening)
        for text in ("Open Chrome.", "Search for Python tutorials.", "Chrome open pannu"):
            microphone.said.put(lines[text])
            if not wait("approval window", lambda: bool(controller.pending())):
                break
            asked = len(sounds)
            wait("question heard", lambda was=asked: len(sounds) > was)
            wait("question over", lambda: not controller.voice.hears_itself())
            approve()
            wait("listening", listening)
        microphone.said.put(lines["That's all."])
        wait("back to standby", lambda: hands.stage is Stage.STANDBY)
        result = {
            "started": launcher.started, "pages": getattr(launcher, "pages", []),
            "main_window_shown": window.isVisible(),
            "log": [f"{at:6.2f}  {kind} {text}" for at, kind, text in log],
        }  # fmt: skip
        controller.shutdown()
        window.close()
    return result


def fooled(home: Path) -> dict[str, object]:
    from run_speech import people

    result: dict[str, object] = {}
    for language in ("en", "ta"):
        clips = [c.pcm for c in people(home / "fleurs", language, 10_000)]
        size = sum(map(len, clips))
        result[f"speech_{language}_hours"] = round(size / HOUR, 2)
        for level in (3, 5):
            detector = ClapDetector(ClapSettings(sensitivity=level))
            hits = 0
            for clip in clips:
                hits += sum(detector.feed(clip[i : i + PIECE]) for i in range(0, len(clip), PIECE))
            result[f"speech_{language}_wakes_at_sensitivity_{level}"] = hits
    return result


def missed(count: int = 400) -> dict[str, object]:
    shake = random.Random(7)  # noqa: S311 - made-up sound
    result: dict[str, object] = {}
    kinds: dict[str, tuple[float, float, float]] = {  # loudest, softest, noise in the room
        "loud, quiet room": (20_000, 9_000, 30), "soft, quiet room": (9_000, 3_000, 30),
        "loud, noisy room": (20_000, 9_000, 400),
    }  # fmt: skip
    for name, (loud, soft, noise) in kinds.items():
        heard, waits = 0, []
        for i in range(count):
            gap = shake.uniform(0.2, 0.62)
            claps = [
                (at, burst(shake.uniform(soft, loud), shake.uniform(0.004, 0.02), 0.35, i * 2 + k))
                for k, at in enumerate((1.0, 1.0 + gap))
            ]
            sound = mixed(3, *claps, noise=noise)
            detector = ClapDetector()
            for at in range(0, len(sound), PIECE):
                if detector.feed(sound[at : at + PIECE]):
                    heard += 1
                    waits.append((at + PIECE) / 32_000 - 1.0 - gap)
                    break
        result[name] = {
            "missed_percent": round(100 * (1 - heard / count), 1),
            "seconds_after_second_clap": round(sorted(waits)[len(waits) // 2], 2)
            if waits
            else None,
        }
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("cpu", "claps", "flow"))
    parser.add_argument("--seconds", type=float, default=60)
    parser.add_argument("--off", action="store_true", help="with the microphone off")
    parser.add_argument("--home", type=Path, default=Path("D:/eva-speech"))
    args = parser.parse_args()
    run: Callable[[], dict[str, object]] = (
        (lambda: cpu(args.seconds, off=args.off))
        if args.what == "cpu"
        else (lambda: flow(args.home))
        if args.what == "flow"
        else (lambda: {**fooled(args.home), **missed()})
    )
    print(json.dumps(run(), indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
