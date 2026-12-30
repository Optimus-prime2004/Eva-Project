"""How well Eva's recognisers hear, on recordings of people and, apart from that, on made-up speech.

    .venv\\Scripts\\python.exe benchmarks\\run_speech.py people  --language ta --out people-ta.json
    .venv\\Scripts\\python.exe benchmarks\\run_speech.py made-up --language tg --out made-up-tg.json

people: test recordings of FLEURS (Google, CC BY 4.0) from --recordings. They are read sentences,
not commands. There are no Tanglish ones, and no Indian speakers of English.
made-up: the commands of benchmarks/commands, spoken by Eva's own voices and by the Indian English
voice of Windows, clean, faster, slower and with noise. Easier than people: never add the two up.
No microphone is opened and nothing is played.
"""

from __future__ import annotations

import argparse
import array
import ctypes
import json
import random
import re
import statistics
import sys
import tarfile
import tempfile
import time
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "benchmarks")]

from run_commands import NAMES, Bench, load, right_details, right_kind  # noqa: E402

from eva.core.voice import VoiceError  # noqa: E402
from eva.core.voice.reading import read_out  # noqa: E402
from eva.core.voice.sounds import spoken  # noqa: E402
from eva.infra.audio.sapi import WindowsVoices  # noqa: E402
from eva.infra.speech.client import TAMIL_VOICE, EvaRecogniser, EvaVoices  # noqa: E402

PROGRAMS = (  # a usual PC; the recogniser is told what is installed
    *NAMES.values(), "Google Chrome", "Microsoft Edge", "Spotify", "Microsoft Word",
    "Microsoft Excel", "WhatsApp", "Antigravity IDE",
)  # fmt: skip

RATE = 16_000
ENGINES = {  # what Eva could do with a recording: engine, the language it is told
    "whisper-en": ("whisper", "en"),
    "whisper-ta": ("whisper", "ta"),
    "whisper-auto": ("whisper", ""),
    "indicconformer-ta": ("tamil", ""),
}
TRIED = {
    "en": ("whisper-en", "whisper-auto"),
    "ta": ("whisper-ta", "indicconformer-ta"),
    "tg": ("whisper-en", "whisper-auto", "indicconformer-ta"),
}
CONDITIONS = ("clean", "fast", "slow", "noise 10 dB", "noise 5 dB")


@dataclass
class Clip:
    said: str
    pcm: bytes
    condition: str = "clean"
    voice: str = ""
    command: str = ""


# -- sound ----------------------------------------------------------------------------------------


def to_rate(pcm: bytes, rate: int) -> bytes:
    if rate == RATE:
        return pcm
    old, step = array.array("h", pcm), rate / RATE
    out = array.array("h")
    for i in range(int(len(old) / step) - 1):
        at = i * step
        j = int(at)
        out.append(int(old[j] + (old[j + 1] - old[j]) * (at - j)))
    return out.tobytes()


def with_noise(pcm: bytes, decibels: float, others: list[bytes], seed: int) -> bytes:
    """Half other people talking, half hiss."""
    luck = random.Random(seed)  # noqa: S311 - the same noise every time
    clean = array.array("h", pcm)
    noise = [luck.gauss(0, 1) for _ in clean]
    talk = [0.0] * len(clean)
    for other in luck.sample(others, min(3, len(others))):
        samples = array.array("h", other)
        for i in range(len(talk)):
            talk[i] += samples[i % len(samples)]
    power = lambda v: sum(x * x for x in v) / len(v) or 1.0  # noqa: E731
    target = power(clean) / 10 ** (decibels / 10) / 2
    a, b = (target / power(noise)) ** 0.5, (target / power(talk)) ** 0.5
    mixed = (c + a * n + b * t for c, n, t in zip(clean, noise, talk, strict=True))
    return array.array("h", [max(-32768, min(32767, int(x))) for x in mixed]).tobytes()


# -- clips ----------------------------------------------------------------------------------------


def people(folder: Path, language: str, most: int) -> Iterator[Clip]:
    name = {"en": "en_us", "ta": "ta_in"}[language]
    said = {}
    for row in (folder / f"{name}.tsv").read_text(encoding="utf-8").splitlines():
        parts = row.split("\t")
        said[parts[1]] = parts[2]
    file, count = tarfile.open(folder / f"{name}.tar.gz.part", "r|gz"), 0  # noqa: SIM115
    try:
        for entry in file:
            found = file.extractfile(entry) if entry.isfile() else None
            if found is None or count >= most:
                continue
            sound = found.read()  # 32-bit samples, 16,000 a second
            at = sound.index(b"data") + 8
            values = array.array("f", sound[at : at + (len(sound) - at) // 4 * 4])
            pcm = array.array("h", [max(-32768, min(32767, int(v * 32767))) for v in values])
            count += 1
            yield Clip(said[Path(entry.name).name], pcm.tobytes(), voice="person")
    except tarfile.ReadError, EOFError:
        return  # only the first part of the archive was fetched


def made_up(home: Path, language: str, most: int) -> Iterator[Clip]:
    own, windows = EvaVoices(home), WindowsVoices()
    indian = next((v.id for v in windows.voices() if v.language.casefold() == "en-in"), "")
    voices = (
        [TAMIL_VOICE.id] if language != "en" else ["eva:af_heart", "eva:af_bella", "eva:bf_emma"]
    )
    if indian and language != "ta":
        voices.append(indian)
    commands = [
        c
        for c in load()
        if (c.language == language and c.id[1] == "c") or (c.id[:2] == "gc" and language == "tg")
    ]
    commands = commands[:: max(1, len(commands) // most)][:most]

    def say(text: str, voice: str, speed: int) -> bytes:
        engine = own if voice.startswith("eva:") else windows
        speech = engine.say(text, voice, speed)
        return to_rate(speech.pcm, speech.rate)

    clean = []
    for i, command in enumerate(commands):
        voice = voices[i % len(voices)]
        clean.append(Clip(command.text, say(command.text, voice, 0), "clean", voice, command.id))
        yield clean[-1]
    others = [c.pcm for c in clean]
    for i, clip in enumerate(clean[::2]):
        for condition in CONDITIONS[1:]:
            if condition in ("fast", "slow"):
                pcm = say(clip.said, clip.voice, 5 if condition == "fast" else -5)
            else:
                pcm = with_noise(clip.pcm, float(condition.split()[1]), others, i)
            yield Clip(clip.said, pcm, condition, clip.voice, clip.command)
    own.host.close()


# -- measuring ------------------------------------------------------------------------------------


def words(text: str, *, tamil: bool) -> list[str]:
    """As it is said: "5 pm" and "five p.m." are the same."""
    text = re.sub(
        r"\bp\.\s?m\b\.?", "pm", re.sub(r"\ba\.\s?m\b\.?", "am", text, flags=re.I), flags=re.I
    )
    said = " ".join(s.words for s in read_out(text, tamil=tamil))
    return re.sub(r"[^\w\u0b80-\u0bff' ]+", " ", said.casefold()).split()


def distance(a: list[str] | str, b: list[str] | str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def by_sound(text: str) -> str:
    """Tamil in either script, as sounds: "vendam" and "வேண்டாம்" are the same word."""
    made = spoken(text, lambda _word: None, tamil=True).sounds
    return re.sub(r"[^\w]", "", made)


def names_in(text: str) -> list[str]:
    days = {"Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday", "January",
            "Eva", "WhatsApp", "PC", "Whatsapp"}  # fmt: skip
    return [w for w in re.findall(r"(?<=\s)[A-Z][a-z]{2,}", text) if w not in days]


class _Memory(ctypes.Structure):
    _fields_ = [("size", ctypes.c_ulong), ("faults", ctypes.c_ulong)] + [
        (n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "e", "f")
    ]


class _Entry(ctypes.Structure):
    _fields_ = [
        ("size", ctypes.c_ulong), ("usage", ctypes.c_ulong), ("pid", ctypes.c_ulong),
        ("heap", ctypes.c_size_t), ("module", ctypes.c_ulong), ("threads", ctypes.c_ulong),
        ("parent", ctypes.c_ulong), ("priority", ctypes.c_long), ("flags", ctypes.c_ulong),
        ("name", ctypes.c_wchar * 260),
    ]  # fmt: skip


def child_of(pid: int) -> int:
    """The python.exe of an environment only starts the real one: that is the one to measure."""
    kernel = ctypes.WinDLL("kernel32")
    kernel.CreateToolhelp32Snapshot.restype = ctypes.c_void_p
    shot = ctypes.c_void_p(kernel.CreateToolhelp32Snapshot(2, 0))
    entry, found = _Entry(size=ctypes.sizeof(_Entry)), pid
    more = kernel.Process32FirstW(shot, ctypes.byref(entry))
    while more:
        if entry.parent == pid and entry.name.casefold() == "python.exe":
            found = entry.pid
        more = kernel.Process32NextW(shot, ctypes.byref(entry))
    kernel.CloseHandle(shot)
    return found


def used(pid: int) -> tuple[float, float]:
    """The most memory a process had, in MB, and its processor seconds."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = ctypes.c_void_p
    handle = ctypes.c_void_p(kernel.OpenProcess(0x1000, False, pid))
    memory = _Memory(size=ctypes.sizeof(_Memory))
    kernel.K32GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.size)
    times = [ctypes.c_ulonglong() for _ in range(4)]
    kernel.GetProcessTimes(handle, *(ctypes.byref(t) for t in times))
    kernel.CloseHandle(handle)
    return memory.peak / 1e6, (times[2].value + times[3].value) / 1e7


def measure(
    home: Path, clips: list[Clip], language: str, only: list[str] | None = None
) -> dict[str, object]:
    report: dict[str, object] = {}
    commands = {c.id: c for c in load()}
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        bench = Bench(Path(folder), None)
        chosen = {"en": "english", "ta": "tamil", "tg": "tanglish"}[language]  # in Settings
        for name in only or (*TRIED[language], "eva-automatic", "eva-chosen"):
            ears = EvaRecogniser(home)
            if name.startswith("eva-"):
                ears.expect(PROGRAMS)
            rows: dict[str, list[dict[str, object]]] = defaultdict(list)
            gave_up = 0
            for clip in clips:
                start = time.perf_counter()
                try:
                    if name in ("eva-automatic", "eva-chosen"):
                        setting = "auto" if name == "eva-automatic" else chosen
                        heard = ears.hear(clip.pcm, lambda: False, setting).text
                    else:
                        engine, spoken_in = ENGINES[name]
                        message = {"do": "hear", "engine": engine, "language": spoken_in}
                        answer, _ = ears.host.ask(message, clip.pcm, lambda: False)
                        heard = str(answer["text"]).strip()
                except VoiceError:  # Eva gives up after 90 seconds: nothing was heard
                    heard, gave_up = "", gave_up + 1
                seconds = time.perf_counter() - start
                row: dict[str, object] = {
                    "said": clip.said, "heard": heard, "seconds": round(seconds, 2),
                    "length": round(len(clip.pcm) / 2 / RATE, 2), "voice": clip.voice,
                }  # fmt: skip
                if language == "tg":
                    a, b = by_sound(clip.said), by_sound(heard)
                    row["sound"] = [distance(a, b), len(a)]
                else:
                    a_words, b_words = (
                        words(t, tamil=language == "ta") for t in (clip.said, heard)
                    )
                    row["word"] = [distance(a_words, b_words), len(a_words)]
                    a, b = "".join(a_words), "".join(b_words)
                    row["char"] = [distance(a, b), len(a)]
                if clip.command:
                    want = commands[clip.command]
                    got, typed = bench.run(heard), bench.run(clip.said)
                    row["typed_kind"] = right_kind(want, typed)
                    row["kind"] = right_kind(want, got)
                    row["details"] = right_kind(want, got) and right_details(want, got)
                    row["wrong_action"] = (
                        got.kind in ("reminder", "app") and not got.asked and not row["details"]
                    )
                    if names := names_in(clip.said):
                        row["names"] = [
                            by_sound(n) in by_sound(heard) if language != "en"
                            else n.casefold() in heard.casefold() for n in names
                        ]  # fmt: skip
                rows[clip.condition].append(row)
            process = ears.host._process
            peak, busy = used(child_of(process.pid)) if process else (0.0, 0.0)
            ears.host.close()
            report[name] = {
                "peak_memory_mb": round(peak),
                "gave_up": gave_up,
                "processor_seconds_per_clip": round(busy / max(1, len(clips)), 2),
                **{condition: summary(found) for condition, found in rows.items()},
                "rows": rows,
            }
            shown = {k: v for k, v in report[name].items() if k != "rows"}  # type: ignore[attr-defined]
            print(language, name, json.dumps(shown), flush=True)
    return report


def summary(rows: list[dict[str, object]]) -> dict[str, object]:
    found: dict[str, object] = {"clips": len(rows)}
    for key in ("word", "char", "sound"):
        pairs = [r[key] for r in rows if key in r]
        if pairs:
            wrong, total = (sum(p[i] for p in pairs) for i in (0, 1))  # type: ignore[index]
            found[f"{key}_error_percent"] = round(100 * wrong / total, 1)
    for key in ("typed_kind", "kind", "details", "wrong_action"):
        if key in rows[0]:
            found[key] = f"{sum(bool(r[key]) for r in rows)}/{len(rows)}"
    kept = [k for r in rows for k in r.get("names", [])]  # type: ignore[attr-defined]
    if kept:
        found["names_kept"] = f"{sum(kept)}/{len(kept)}"
    found["seconds_median"] = round(statistics.median(float(str(r["seconds"])) for r in rows), 2)
    return found


def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("what", choices=("people", "made-up"))
    ask.add_argument("--language", choices=("en", "ta", "tg"), required=True)
    ask.add_argument("--home", type=Path, default=Path(r"D:\eva-speech"))
    ask.add_argument("--recordings", type=Path, default=Path(r"D:\eva-speech\fleurs"))
    ask.add_argument("--most", type=int, default=24)
    ask.add_argument("--out", type=Path)
    ask.add_argument("--only", nargs="*", help="eva-automatic, eva-chosen or a recogniser")
    args = ask.parse_args()
    if args.what == "people":
        clips = list(people(args.recordings, args.language, args.most))
    else:
        clips = list(made_up(args.home, args.language, args.most))
    report = measure(args.home, clips, args.language, args.only)
    if args.out:
        args.out.write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
