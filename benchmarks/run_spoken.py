"""Whole commands, spoken by computer voices: which way of listening gets how many of them right.

    .venv\\Scripts\\python.exe benchmarks\\run_spoken.py speak handsfree FOLDER
    .venv\\Scripts\\python.exe benchmarks\\run_spoken.py hear  handsfree FOLDER --way auto
    .venv\\Scripts\\python.exe benchmarks\\run_spoken.py score handsfree FOLDER [--model NAME]

``speak`` makes the clips once, ``hear`` writes down what one way of listening makes of them, and
``score`` gives those words to Eva's core. handsfree: the commands used for tuning. fresh: written
before that work began, and heard only after it was finished.

Right at once: the action and every detail. By ear: a reminder's or a search's own words may be
spelt as they sound. With a question: right after one yes to "Did you mean ...?". The error by sound
is about hearing alone, whatever Eva then makes of it.
No microphone is opened and nothing is played.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "benchmarks")]

import run_commands  # noqa: E402
from run_commands import NAMES, Bench, Command, Got, right_details, right_kind  # noqa: E402
from run_speech import ENGINES, PROGRAMS, by_sound, distance, to_rate  # noqa: E402

from eva.core.voice import VoiceError  # noqa: E402
from eva.infra.audio.sapi import WindowsVoices  # noqa: E402
from eva.infra.speech.client import TAMIL_VOICE, EvaRecogniser, EvaVoices  # noqa: E402

CHOSEN = {"tg": "tanglish", "ta": "tamil", "en": "english"}
ACTS = ("app", "pc", "web", "reminder")


def commands(name: str) -> list[Command]:
    if name == "handsfree":
        return run_commands.handsfree()
    found: list[Command] = []
    for row in (run_commands.COMMANDS / f"{name}.txt").read_text(encoding="utf-8").splitlines():
        if row.strip() and not row.startswith("#"):
            tag, text, expected = row.split(" | ")
            kind, _, rest = expected.strip().partition(":")
            word, _, at = rest.partition("@")
            found.append(Command(f"f{len(found)}", tag, text.strip(), kind, word, at))
    return found


def speak(rows: list[Command], folder: Path, home: Path) -> None:
    own, windows = EvaVoices(home), WindowsVoices()
    indian = next(v.id for v in windows.voices() if v.language.casefold() == "en-in")
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    for row in rows:
        voices = {"tg": (TAMIL_VOICE.id, indian), "ta": (TAMIL_VOICE.id,)}
        for voice in voices.get(row.language, ("eva:af_bella", indian)):
            engine = own if voice.startswith("eva:") else windows
            speech = engine.say(row.text, voice, 0)
            name = f"{row.id}-{'india' if voice == indian else 'eva'}"
            (folder / f"{name}.pcm").write_bytes(to_rate(speech.pcm, speech.rate))
            made.append(name)
    own.host.close()
    (folder / "clips.json").write_text(json.dumps(made), encoding="utf-8")


def hear(rows: list[Command], folder: Path, home: Path, way: str) -> None:
    clips = json.loads((folder / "clips.json").read_text(encoding="utf-8"))
    language = {r.id: r.language for r in rows}
    ears = EvaRecogniser(home)
    if way in ("auto", "chosen"):
        ears.expect(PROGRAMS)
    heard: dict[str, list[object]] = {}
    for clip in clips:
        pcm = (folder / f"{clip}.pcm").read_bytes()
        begin = time.perf_counter()
        try:
            if way in ("auto", "chosen"):
                setting = "auto" if way == "auto" else CHOSEN[language[clip.split("-")[0]]]
                text = ears.hear(pcm, lambda: False, setting).text
            else:
                engine, spoken_in = ENGINES[way]
                message = {"do": "hear", "engine": engine, "language": spoken_in}
                text = str(ears.host.ask(message, pcm, lambda: False)[0]["text"]).strip()
        except VoiceError:
            text = ""
        heard[clip] = [text, round(time.perf_counter() - begin, 2)]
    ears.host.close()
    (folder / f"heard-{way}.json").write_text(
        json.dumps(heard, ensure_ascii=False, indent=0), encoding="utf-8"
    )


def by_ear(want: Command, got: Got) -> bool:
    """The same request, with its own words spelt as they sound."""
    if want.kind != got.kind or want.at != got.at:
        return False
    if want.kind == "web":
        site, _, asked = want.word.partition(" ")
        there, _, heard = got.word.partition(" ")
        return site == there and bool(asked) == bool(heard) and _alike(asked, heard) < 0.35
    if want.kind in ("reminder", "task", "note", "find", "event"):
        words = got.word.split()
        parts = [" ".join(words[i:j]) for i in range(len(words)) for j in range(i + 1, i + 4)]
        return any(_alike(want.word, p) < 0.34 for p in parts)
    return False


def _alike(a: str, b: str) -> float:
    x, y = by_sound(a), by_sound(b)
    return distance(x, y) / max(1, len(x)) if x or y else 0.0


def judge(want: Command, got: Got) -> tuple[bool, bool]:
    named = want.kind == "app" and NAMES.get(want.word, want.word) == got.word
    exact = right_kind(want, got) and (right_details(want, got) or named)
    return exact, exact or by_ear(want, got)


def score(rows: list[Command], folder: Path, model: str | None) -> dict[str, object]:
    by_id = {r.id: r for r in rows}
    report: dict[str, object] = {}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as place:
        bench = Bench(Path(place), model)
        bench.names = True
        typed: dict[str, list[bool]] = defaultdict(list)
        for row in rows:
            typed[row.language].append(judge(row, bench.run(row.text))[1])
        report["typed"] = {k: f"{sum(v)}/{len(v)}" for k, v in typed.items()}
        for file in sorted(folder.glob("heard-*.json")):
            heard = json.loads(file.read_text(encoding="utf-8"))
            groups: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
            waits = []
            for clip, (text, seconds) in heard.items():
                want = by_id[clip.split("-")[0]]
                group = groups[f"{want.language} {clip.split('-')[1]}"]
                waits.append(seconds)
                group["clips"] += 1
                a, b = by_sound(want.text), by_sound(text)
                group["off"] += distance(a, b)
                group["sounds"] += len(a)
                exact = right = asked = False
                got = Got("nothing")
                if text:
                    find = bench.core.meant(text)
                    meant = find() if find is not None else ""
                    got = bench.run(meant or text)
                    asked = bool(meant) or got.asked
                    exact, right = judge(want, got)
                group["right_at_once"] += exact and not asked
                group["by_ear"] += right and not asked
                group["with_a_question"] += right
                group["wrong_action"] += not right and not asked and got.kind in ACTS
            report[file.stem.removeprefix("heard-")] = {
                "seconds_median": sorted(waits)[len(waits) // 2],
                "seconds_most": max(waits),
                **{
                    name: {
                        **{k: int(v) for k, v in g.items() if k not in ("off", "sounds")},
                        "error_by_sound_percent": round(100 * g["off"] / g["sounds"], 1),
                    }
                    for name, g in groups.items()
                },
            }
    return report


def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("do", choices=("speak", "hear", "score"))
    ask.add_argument("commands", choices=("handsfree", "fresh", "fresh2", "fresh3"))
    ask.add_argument("folder", type=Path)
    ask.add_argument("--way", choices=("auto", "chosen", *ENGINES), default="auto")
    ask.add_argument("--home", type=Path, default=Path(r"D:\eva-speech"))
    ask.add_argument("--model")
    ask.add_argument("--out", type=Path)
    args = ask.parse_args()
    rows = commands(args.commands)
    if args.do == "speak":
        speak(rows, args.folder, args.home)
    elif args.do == "hear":
        hear(rows, args.folder, args.home, args.way)
    else:
        report = score(rows, args.folder, args.model)
        print(json.dumps(report, indent=1))
        if args.out:
            args.out.write_text(json.dumps(report, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
