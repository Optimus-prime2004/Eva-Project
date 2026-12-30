"""How well "only my voice" tells the owner from others, and what gets past it.

    .venv\\Scripts\\python.exe benchmarks\\run_owner.py [--sounds D:\\eva-test-sound]

40 people read from books (LibriSpeech). Each is the owner once: the profile is made from one
chapter, and the tests come from another when there is one, recorded separately. Everybody else is
a stranger to them. Then come computer voices, Tamil speakers, and the owner's own recording
played back. No microphone is opened and nobody is enrolled in Eva itself.

They speak clearly into good microphones. The owner's own numbers can only come from the owner.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
import time
from array import array
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "benchmarks")]

from run_speech import people, to_rate, with_noise  # noqa: E402
from run_wake import flac  # noqa: E402

from eva.core.voice.owner import LEVELS, SAMPLES, SENTENCES, Print, likeness  # noqa: E402
from eva.infra.audio.sapi import WindowsVoices  # noqa: E402
from eva.infra.speech.client import EvaVoices, Host  # noqa: E402
from eva.infra.speech.speakers import speaker_prints  # noqa: E402

BYTES = 32_000  # in a second
LENGTHS = (0.7, 1.0, 2.0, 3.0)
TESTS = 8  # sentences for each person


def played_back(pcm: bytes) -> bytes:
    """As from a small loudspeaker in a room: no low notes, a few echoes, some hiss."""
    luck = random.Random(3)  # noqa: S311 - made-up sound
    values, out, low = array("h", pcm), array("h"), 0.0
    for i, v in enumerate(values):
        low += 0.12 * (v - low)
        echo = 0.35 * values[i - 480] + 0.2 * values[i - 1300] if i >= 1300 else 0
        out.append(max(-32768, min(32767, int(v - low + echo + luck.gauss(0, 20)))))
    return out.tobytes()


def percent(part: int, whole: int) -> float:
    return round(100 * part / max(1, whole), 2)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--home", type=Path, default=Path("D:/eva-speech"))
    parser.add_argument("--sounds", type=Path, default=Path("D:/eva-test-sound"))
    parser.add_argument("--ffmpeg", default=shutil.which("ffmpeg") or "ffmpeg")
    args = parser.parse_args()
    host = Host(args.home)
    model = speaker_prints(args.home, host)
    if model is None:
        raise SystemExit("The speaker model isn't on this PC.")
    spent: list[float] = []

    def print_of(pcm: bytes) -> Print:
        began = time.perf_counter()
        found = model.print_of(pcm, lambda: False)
        spent.append(time.perf_counter() - began)
        return found

    owners: dict[str, list[Print]] = {}
    tests: dict[float, dict[str, list[Print]]] = {n: defaultdict(list) for n in LENGTHS}
    noisy: dict[str, list[Print]] = defaultdict(list)
    replays: dict[str, Print] = {}
    folders = sorted(p for p in args.sounds.rglob("dev-clean/*") if p.is_dir())
    others: list[bytes] = []
    apart = 0
    for person in folders:
        chapters = sorted(p for p in person.iterdir() if p.is_dir())
        apart += len(chapters) > 1
        first, last = sorted(chapters[0].glob("*.flac")), sorted(chapters[-1].glob("*.flac"))
        if len(chapters) == 1:
            first, last = first[: len(first) // 2], last[len(last) // 2 :]
        long = [x for f in first[:20] if len(x := flac(args.ffmpeg, f)) > 5 * BYTES][:SAMPLES]
        said = [x for f in last[:30] if len(x := flac(args.ffmpeg, f)) > 4 * BYTES][:TESTS]
        name = person.name
        owners[name] = [print_of(x[BYTES // 2 : 5 * BYTES]) for x in long]
        others = (others + said[:1])[-10:]
        for i, x in enumerate(said):
            for n in LENGTHS:
                tests[n][name].append(print_of(x[BYTES : BYTES + int(n * BYTES) // 2 * 2]))
            if i < 3 and len(others) > 3:
                noisy[name].append(print_of(with_noise(x[BYTES : 3 * BYTES], 10, others[:-1], i)))
        replays[name] = print_of(played_back(said[0][BYTES : 4 * BYTES]))

    own, windows = EvaVoices(args.home), WindowsVoices()
    made: dict[str, list[Print]] = {}
    for engine in (own, windows):
        for voice in engine.voices():
            made[voice.id] = [
                print_of(to_rate(s.pcm, s.rate))
                for text in SENTENCES
                for s in (engine.say(text, voice.id, 0),)
            ]
    own.host.close()
    tamil = [
        print_of(c.pcm[: 3 * BYTES]) for c in people(args.home / "fleurs", "ta", 150)
        if len(c.pcm) > 3 * BYTES
    ]  # fmt: skip
    host.close()

    report: dict[str, object] = {
        "people": len(owners), "with_a_separate_recording": apart,
        "milliseconds_for_one_check": round(1000 * sorted(spent)[len(spent) // 2]),
    }  # fmt: skip
    for level, wanted in LEVELS.items():
        row: dict[str, object] = {"measure": wanted}
        for n in LENGTHS:
            mine = [likeness(owners[p], t) for p in owners for t in tests[n][p]]
            theirs = [
                likeness(owners[p], t) for p in owners for q in owners if q != p
                for t in tests[n][q]
            ]  # fmt: skip
            row[f"{n} s"] = {
                "owner_missed_percent": percent(sum(v < wanted for v in mine), len(mine)),
                "stranger_let_in_percent": percent(sum(v >= wanted for v in theirs), len(theirs)),
                "tests": [len(mine), len(theirs)],
            }
        rough = [likeness(owners[p], t) for p in owners for t in noisy[p]]
        row["2 s, noisy room: owner_missed_percent"] = percent(
            sum(v < wanted for v in rough), len(rough)
        )
        fake = [likeness(owners[p], t) for p in owners for v in made.values() for t in v]
        row["computer voices let in for a person, percent"] = percent(
            sum(v >= wanted for v in fake), len(fake)
        )
        row["Tamil speakers let in, percent"] = percent(
            sum(likeness(owners[p], t) >= wanted for p in owners for t in tamil),
            len(owners) * len(tamil),
        )
        row["owner's recording played back let in, percent"] = percent(
            sum(likeness(owners[p], replays[p]) >= wanted for p in owners), len(owners)
        )
        report[f"level {level}"] = row
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
