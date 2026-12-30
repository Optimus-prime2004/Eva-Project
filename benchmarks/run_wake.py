"""How often the wake phrase is missed, and how often something else wakes Eva.

    .venv\\Scripts\\python.exe benchmarks\\run_wake.py prepare FOLDER [--sounds D:\\eva-test-sound]
    .venv\\Scripts\\python.exe benchmarks\\run_wake.py count FOLDER --level 3

``prepare`` writes the sounds once: Eva's four phrases and names like it in every voice on this PC,
Eva's own answers, people reading English and Tamil (LibriSpeech and FLEURS), music (MUSAN), the
two mixed like a television, and made-up typing, doors and claps. ``count`` plays them to Eva's own
detector, piece by piece as from a microphone. No microphone is opened.

All of these voices are computer-made or read aloud from a book. A person across a room is harder.
"""

from __future__ import annotations

import argparse
import itertools
import json
import random
import shutil
import subprocess
import sys
import time
from array import array
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "benchmarks")]

from run_speech import people, to_rate, with_noise  # noqa: E402
from tests.unit.test_activation import burst, mixed  # noqa: E402

from eva.infra.audio.sapi import WindowsVoices  # noqa: E402
from eva.infra.speech.client import EvaVoices  # noqa: E402
from eva.infra.speech.wake import wake_phrases  # noqa: E402

PIECE = 1600  # bytes in 50 ms
SECOND = 32_000
PHRASES = ("Hey Eva.", "Hello Eva.", "Eva, turn on.", "Eva, wake up.")
NEAR = (  # names and words like it, for the owner to know about
    "Hey Ava.", "Hey Eve.", "Hey Evan.", "Hello Emma.", "Hello Elena.", "Hey Rekha.", "Hey Deva.",
    "Hello Jeeva.", "Hey Neeva.", "Hey Siri.", "Hello everyone.", "Have a seat.", "Heavy rain.",
    "Hey even if it rains.", "Turn on the light.", "Ever turn on the light?", "Wake up.",
    "He ever wakes up late.", "I believe a lot.", "Leave a note.",
)  # fmt: skip
ANSWERS = (  # what Eva says itself, in its own voices
    "Yes, Maya?", "Shall I open Google Chrome?", "Done.", "Alright.", "Your battery is at 64%.",
    "I didn't catch that. Please say it again.", "You have three pending tasks today.",
    "I can't take a yes by voice. Please approve it in the approval window.",
    "Hello! I'm Eva. How can I help?", "I am Eva, your assistant on this PC.",
    "Reminder set for tomorrow at 9 in the morning.", "Everything is quiet this evening.",
)  # fmt: skip


def flac(ffmpeg: str, file: Path) -> bytes:
    done = subprocess.run(  # noqa: S603 - a fixed program on my own test files
        [ffmpeg, "-v", "error", "-i", str(file), "-f", "s16le", "-ar", "16000", "-ac", "1", "-"],
        capture_output=True, check=True,
    )  # fmt: skip
    return done.stdout


def over(talk: bytes, music: bytes, share: float) -> bytes:
    a, b = array("h", talk), array("h", music[: len(talk)])
    return array(
        "h", [max(-32768, min(32767, int(x + share * y))) for x, y in zip(a, b, strict=False)]
    ).tobytes()


def quieter(pcm: bytes, share: float) -> bytes:
    return array("h", [int(v * share) for v in array("h", pcm)]).tobytes()


def made_noises(minutes: int) -> bytes:
    """Typing, clicks, doors and claps, a new mix every ten seconds."""
    luck, out = random.Random(11), []  # noqa: S311 - made-up sound
    for n in range(minutes * 6):
        parts: list[tuple[float, list[float]]] = []
        at = 0.3
        while at < 9:  # typing
            parts.append((at, burst(luck.uniform(400, 2500), 0.004, luck.random() * 0.5, n)))
            at += luck.uniform(0.07, 0.3)
        parts.append((luck.uniform(1, 8), burst(luck.uniform(5000, 15000), 0.12, 0.95, n)))
        parts.append((luck.uniform(1, 8), burst(luck.uniform(5000, 20000), 0.01, 0.35, n)))
        out.append(mixed(10, *parts, noise=60))
    return b"".join(out)


def prepare(folder: Path, home: Path, sounds: Path, ffmpeg: str, hours: float) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    own, windows = EvaVoices(home), WindowsVoices()
    rows: list[dict[str, str]] = []

    def keep(kind: str, text: str, voice: str, pcm: bytes) -> None:
        name = f"{len(rows)}.pcm"
        (folder / name).write_bytes(pcm)
        rows.append({"file": name, "kind": kind, "text": text, "voice": voice})

    voices = [*(v.id for v in own.voices()), *(v.id for v in windows.voices())]
    for voice in voices:
        engine = own if voice.startswith("eva:") else windows
        for text, speed in itertools.product(PHRASES, (-1, 0, 3)):
            spoken = engine.say(text, voice, speed)
            keep("phrase", text, voice, to_rate(spoken.pcm, spoken.rate))
        for text in NEAR:
            spoken = engine.say(text, voice, 0)
            keep("near", text, voice, to_rate(spoken.pcm, spoken.rate))
    for voice in (v.id for v in own.voices()):
        for text in ANSWERS:
            spoken = own.say(text, voice, 0)
            keep("itself", text, voice, to_rate(spoken.pcm, spoken.rate))
    own.host.close()

    most = int(hours * 3600 * SECOND)
    english = [flac(ffmpeg, f) for f in every(sorted(sounds.rglob("dev-clean/**/*.flac")), 9)]
    talk = b"".join(english)[:most]
    music = b"".join(flac(ffmpeg, f)[: 100 * SECOND] for f in sorted(sounds.rglob("music/*/*.wav")))
    keep(
        "talk, English", "", "", talk + b"".join(c.pcm for c in people(home / "fleurs", "en", 9999))
    )
    keep("talk, Tamil", "", "", b"".join(c.pcm for c in people(home / "fleurs", "ta", 9999)))
    keep("music", "", "", music[:most])
    keep("television", "", "", over(b"".join(reversed(english))[: len(music)], music, 0.35))
    keep("typing, doors, claps", "", "", made_noises(20))
    noise = english[:40]
    for row in [r for r in rows if r["kind"] == "phrase"]:
        pcm = (folder / row["file"]).read_bytes()
        keep("phrase, noisy room", row["text"], row["voice"], with_noise(pcm, 10, noise, len(rows)))
        keep("phrase, far away", row["text"], row["voice"], quieter(pcm, 0.12))
    (folder / "list.json").write_text(json.dumps(rows), encoding="utf-8")
    for row in rows:
        if not row["text"]:
            size = (folder / row["file"]).stat().st_size
            print(row["kind"], round(size / SECOND / 3600, 2), "hours")


def every(files: list[Path], step: int) -> list[Path]:
    return files[::step] or files


def count(folder: Path, home: Path, level: int) -> dict[str, object]:
    make = wake_phrases(home)
    if make is None:
        raise SystemExit("The wake model isn't on this PC.")
    now = [0.0]  # the sound's own time, for the rest after waking
    words = make(lambda: False, level, 1.0)
    words._clock = lambda: now[0]
    while not words.ready:
        time.sleep(0.05)
    quiet = array("h", [random.Random(5).randint(-20, 20) for _ in range(PIECE // 2)]).tobytes()  # noqa: S311
    rows = json.loads((folder / "list.json").read_text(encoding="utf-8"))
    tried: dict[str, int] = defaultdict(int)
    woke: dict[str, int] = defaultdict(int)
    who: dict[str, list[str]] = defaultdict(list)
    result: dict[str, object] = {"level": level}
    late: list[float] = []

    def play(pcm: bytes) -> list[float]:
        hits = []
        for at in range(0, len(pcm) - PIECE + 1, PIECE):
            now[0] += 0.05
            if words.feed(pcm[at : at + PIECE]):
                hits.append(at / SECOND)
        return hits

    for row in rows:
        pcm, kind = (folder / row["file"]).read_bytes(), row["kind"]
        began = time.perf_counter()
        if row["text"]:
            hits = play(quiet * 20 + pcm + quiet * 30)
            tried[kind] += 1
            woke[kind] += bool(hits)
            if kind == "phrase" and hits:
                late.append(hits[0] - 1.0 - len(pcm) / SECOND)
            if bool(hits) != kind.startswith("phrase"):
                who[kind].append(f"{row['text']} ({row['voice'].split('_')[-1]})")
        else:
            hits, length = play(pcm), len(pcm) / SECOND
            result[kind] = {
                "hours": round(length / 3600, 2), "wakes": len(hits),
                "wakes_per_hour": round(len(hits) / (length / 3600), 2),
                "processor_percent_of_real_time": round(
                    100 * (time.perf_counter() - began) / length, 1
                ),
            }  # fmt: skip
    for kind, total in tried.items():
        name = "missed" if kind.startswith("phrase") else "woke"
        number = total - woke[kind] if name == "missed" else woke[kind]
        result[kind] = {"of": total, name: number, "which": sorted(set(who[kind]))}
    late.sort()
    result["seconds_after_the_phrase_median"] = round(late[len(late) // 2], 2)
    words.close()
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("prepare", "count"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--home", type=Path, default=Path("D:/eva-speech"))
    parser.add_argument("--sounds", type=Path, default=Path("D:/eva-test-sound"))
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    parser.add_argument("--hours", type=float, default=1.0)
    parser.add_argument("--level", type=int, default=3)
    args = parser.parse_args()
    if args.what == "prepare":
        prepare(args.folder, args.home, args.sounds, args.ffmpeg, args.hours)
    else:
        print(json.dumps(count(args.folder, args.home, args.level), indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
