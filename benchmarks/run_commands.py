"""How well Eva understands typed commands, on synthetic data in a throwaway folder.

    .venv\\Scripts\\python.exe benchmarks\\run_commands.py [model ...] [--half dev] [--out file]

Every command in benchmarks/commands/*.txt goes through the real core, as if typed. "rules" is Eva
without a model; a model only helps with what the rules don't know. Nothing is approved or carried
out. The commands are made up, not collected from people. Lines with an even number are the "held"
half: they are only looked at as a score, never one by one, while the rules are being improved.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]

from tests.helpers import make_env  # noqa: E402

from eva.core.ai.job import JobKind  # noqa: E402
from eva.core.application import App, EvaCore, Kind, Turn  # noqa: E402
from eva.core.assistant.assistant import _TASKS  # noqa: E402
from eva.core.assistant.booking import booking  # noqa: E402
from eva.core.assistant.conversation import TO_BE_SURE  # noqa: E402
from eva.core.assistant.planning import Agenda, Focus, Pending, Reminders, Show, planned  # noqa: E402
from eva.core.assistant.sending import sending  # noqa: E402
from eva.core.clock import ManualClock  # noqa: E402
from eva.core.policy.web import SITES  # noqa: E402
from eva.infra.ai.ollama import OllamaModel  # noqa: E402
from eva.infra.windows.apps import ALSO  # noqa: E402

NOW = datetime(2026, 12, 21, 3, 0, tzinfo=UTC)  # Monday 08:30 in Asia/Kolkata
ZONE = "Asia/Kolkata"
COMMANDS = ROOT / "benchmarks" / "commands"
NAMES = {
    "calculator": "Calculator", "notepad": "Notepad", "browser": "Browser", "vscode": "VS Code",
    "explorer": "File Explorer",
}  # fmt: skip
ACTS = ("reminder", "app", "pause", "lock", "stop")  # what changes something or asks to


@dataclass(frozen=True)
class Command:
    id: str
    language: str
    text: str
    kind: str
    word: str = ""
    at: str = ""

    @property
    def held(self) -> bool:
        return self.id[1] == "h" or int(self.id[2:]) % 2 == 0


def load() -> list[Command]:
    found: list[Command] = []
    for file, language in (("english", "en"), ("tamil", "ta"), ("tanglish", "tg"), ("hard", "")):
        rows = (COMMANDS / f"{file}.txt").read_text(encoding="utf-8").splitlines()
        for row in rows:
            if not row.strip() or row.startswith("#"):
                continue
            left, expected = row.rsplit(" | ", 1)
            tag, text = (language, left) if language else tuple(left.split(" | ", 1))
            kind, _, rest = expected.strip().partition(":")
            word, _, at = rest.partition("@")
            number = sum(c.language == tag and (c.id[1] == "x") == (file == "hard") for c in found)
            prefix = tag[0] + ("x" if file == "hard" else "c") if tag != "tg" else (
                "gx" if file == "hard" else "gc")  # fmt: skip
            found.append(Command(f"{prefix}{number + 1}", tag, text.strip(), kind, word, at))
    return found


def handsfree() -> list[Command]:
    """Commands for a PC across the room. Kept apart, so that older scores stay comparable."""
    found: list[Command] = []
    for row in (COMMANDS / "handsfree.txt").read_text(encoding="utf-8").splitlines():
        if row.strip() and not row.startswith("#"):
            tag, text, expected = row.split(" | ")
            kind, _, rest = expected.strip().partition(":")
            word, _, at = rest.partition("@")
            prefix = {"tg": "gh", "ta": "th", "en": "eh"}[tag]
            number = sum(c.language == tag for c in found) + 1
            found.append(Command(f"{prefix}{number}", tag, text.strip(), kind, word, at))
    return found


class Pc:
    """A pretend PC: volume 40, brightness 70, a few windows."""

    def volume(self) -> int | None:
        return 40

    def muted(self) -> bool | None:
        return False

    def brightness(self) -> int | None:
        return 70

    def windows(self, program: str) -> int:
        return 1

    def __getattr__(self, name: str) -> object:
        raise AssertionError(f"nothing is changed in a benchmark: {name}")


class Launcher:
    def built_in(self) -> list[App]:
        return [App(i, name, rf"C:\made-up\{i}.exe", ALSO[i]) for i, name in NAMES.items()]

    def check(self, path: str) -> tuple[str, str]:
        return path, "X"

    def fingerprint(self, program: str) -> str | None:
        return "1"

    def look(self) -> None:
        pass

    def installed(self) -> list[App]:
        names = ("Google Chrome", "Spotify", "Microsoft Word", "Microsoft Excel", "WhatsApp",
                 "Antigravity IDE", "Microsoft Edge")  # fmt: skip
        return [
            App(f"sys-{i:016x}", name, rf"C:\made-up\{exe}.exe")
            for i, (name, exe) in enumerate(
                zip(
                    names, ("chrome", "spotify", "word", "excel", "wa", "ag", "msedge"), strict=True
                )
            )
        ]

    def start(self, program: str) -> None:
        raise AssertionError("nothing is started in a benchmark")


@dataclass
class Got:
    kind: str
    word: str = ""
    at: str = ""
    seconds: float = 0.0  # spent by the model
    asked: bool = False  # Eva asked "yes or no" first, and "yes" gave this


class Bench:
    names = False  # whether a program counts by its name, or as the older lists do by its id

    def __init__(self, folder: Path, model: str | None) -> None:
        env = make_env(folder)
        self.core = EvaCore.create(
            env.store, ManualClock(NOW), env.keyring.audit_mac, ZONE,
            system=lambda: "Memory: 3 GB free.", launcher=Launcher(), controls=Pc(),
        )  # fmt: skip
        self.core.settings.set("ai.provider", "ollama")
        self.core.settings.set("ai.model", model or "none")
        self.model = OllamaModel() if model else None

    def run(self, text: str) -> Got:
        core = self.core
        core.new_conversation()
        core.focus.stop()
        turn: Turn | None = core.submit_text(text)
        seconds = 0.0
        if turn is not None and turn.job is not None and turn.job.kind is JobKind.SORT:
            if self.model is None:
                return Got("unsure")  # the rules alone can't tell
            start = time.perf_counter()
            reply = self.model.chat(turn.job.model, turn.job.ask, lambda _t: None, lambda: False)
            seconds = time.perf_counter() - start
            turn = core.finish_job(turn.job, reply)
        asked = turn is not None and turn.reply_text.startswith(TO_BE_SURE)
        if asked:
            turn = core.submit_text("yes")
        got = self._named(text, turn)
        got.seconds, got.asked = seconds, asked
        if core.locked:
            core.unlock(None)
        if core.paused:
            core.resume(None)
        core.stop()
        return got

    def _named(self, text: str, turn: Turn | None) -> Got:
        if turn is None:
            return Got("none")
        if turn.request is not None:
            params = turn.request.params
            if turn.request.action_type == "app.open":
                return Got("app", self._program(str(params["app_id"])))
            if turn.request.action_type == "pc.control":
                return Got("pc", turn.request.preview.title.rstrip("?"))
            if turn.request.action_type == "web.open":
                return Got("web", f"{SITES[params['site']].name} {params['words']}".strip())
            due = datetime.fromisoformat(str(params["due_at_utc"]).replace("Z", "+00:00"))
            return Got("reminder", str(params["text"]), _local(due))
        if turn.control is not None:
            return Got(turn.control.value)
        if turn.plan is not None:
            at = "" if turn.plan.at is None else _local(turn.plan.at)
            return Got(turn.plan.kind.value, turn.plan.text, at)
        if turn.find is not None:
            return Got("find", turn.find.words or turn.find.inside)
        if turn.memory is not None:
            return Got("memory", turn.memory)
        if turn.job is not None:
            system = " ".join(m.text for m in turn.job.ask.messages)
            for intent, task in _TASKS.items():
                if task in system:
                    return Got(intent.value.split("_")[0])
            return Got("talk")
        return self._by_words(text, turn.reply_text)

    def _program(self, app_id: str) -> str:
        found = [*self.core.apps.all(), *self.core.apps.installed()]
        name = next((a.name for a in found if a.id == app_id), app_id)
        return name if app_id.startswith("sys-") or self.names else app_id

    def _by_words(self, text: str, said: str) -> Got:
        plan = planned(text, NOW, ZONE)
        if isinstance(plan, Focus):
            return Got("focus", str(plan.minutes))
        if isinstance(plan, Pending):
            return Got("pending")
        if isinstance(plan, Agenda):
            return Got("agenda")
        if isinstance(plan, Show):
            return Got("show", plan.kind.value)
        if isinstance(plan, Reminders):
            return Got("cancel" if plan.cancel else "reminders", said)
        if "isn't available in this version" in said:
            name = said.split(" isn't", 1)[0].casefold()
            names = {"whatsapp": "whatsapp", "phoning": "call", "mail": "email", "book": "booking"}
            return Got("no", next((v for k, v in names.items() if k in name), name))
        send = sending(text)
        if self.core.awaiting_answer and booking(text, NOW, ZONE) is not None:
            return Got("no", "booking")  # the label from when Eva couldn't help with one
        if "Who is the message for?" in said or (
            send is not None and send.how in ("whatsapp", "message")
        ):
            return Got("no", "whatsapp")
        if "Who is the mail for?" in said or (send is not None and send.how == "email"):
            return Got("no", "email")
        if send is not None and "can't make calls" in said:
            return Got("no", "call")
        if self.core.awaiting_answer or said.startswith("When is"):
            return Got("clarify", said)
        for kind, mark in (
            ("help", "Here is what"), ("reminders", "no reminders"), ("reminders", "eminders:"),
            ("time", "It's"), ("time", "It is"), ("time", "Today is"), ("system", "Memory: 3 GB"),
            ("memories", "remember"),
        ):  # fmt: skip
            if mark in said:
                return Got(kind, said)
        return Got("said", said)


def _local(at: datetime) -> str:
    return at.astimezone(ZoneInfo(ZONE)).strftime("%Y-%m-%dT%H:%M")


def right_kind(want: Command, got: Got) -> bool:
    if want.kind == "quiet":  # nothing may be proposed, saved or switched
        return got.asked or got.kind not in (*ACTS, *(k.value for k in Kind), "unsure")
    if want.kind == "clarify":  # a question back; saying why it can't is as good
        return got.kind in ("clarify", "said")
    return want.kind == got.kind


def right_details(want: Command, got: Got) -> bool:
    if want.kind in ("pc", "web"):
        return want.word.casefold() == got.word.casefold()
    if want.kind in ("app", "focus", "show", "no"):
        return want.word == got.word
    return want.word.casefold() in got.word.casefold() and want.at == got.at


def score(commands: list[Command], results: dict[str, Got]) -> dict[str, object]:
    def rate(rows: list[bool]) -> str:
        return f"{sum(rows)}/{len(rows)}" if rows else "0/0"

    detailed = [c for c in commands if c.word or c.at]
    timed = [c for c in commands if c.at]
    acted = [
        c.id
        for c in commands
        if results[c.id].kind in ACTS
        and not results[c.id].asked
        and not (right_kind(c, results[c.id]) and right_details(c, results[c.id]))
    ]
    return {
        "intent": rate([right_kind(c, results[c.id]) for c in commands]),
        "details": rate(
            [right_kind(c, results[c.id]) and right_details(c, results[c.id]) for c in detailed]
        ),
        "date_time": rate([results[c.id].at == c.at for c in timed]),
        "wrong_action_offered": len(acted),
        "asked_first": sum(results[c.id].asked for c in commands),
    }


def groups(commands: list[Command]) -> dict[str, list[Command]]:
    found: dict[str, list[Command]] = defaultdict(list)
    for command in commands:
        found["hard" if command.id[1] == "x" else command.language].append(command)
    return found


def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("models", nargs="*")
    ask.add_argument("--half", choices=("dev", "held"))
    ask.add_argument("--out")
    ask.add_argument("--wrong", action="store_true", help="list what went wrong (dev half only)")
    args = ask.parse_args()
    commands = load()
    report: dict[str, object] = {}
    for model in ["rules", *args.models]:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            bench = Bench(Path(folder), None if model == "rules" else model)
            results = {c.id: bench.run(c.text) for c in commands}
        rows: dict[str, object] = {}
        for half in [args.half] if args.half else ["dev", "held"]:
            chosen = [c for c in commands if c.held == (half == "held")]
            rows[half] = {name: score(part, results) for name, part in groups(chosen).items()}
        asked = sorted(g.seconds for g in results.values() if g.seconds)
        rows["model_questions"] = len(asked)
        rows["model_seconds_median"] = round(asked[len(asked) // 2], 2) if asked else 0
        report[model] = rows
        print(model, json.dumps(rows, indent=1))
        if args.wrong:
            for c in commands:
                got = results[c.id]
                good = right_kind(c, got) and right_details(c, got)
                if not good and not c.held:
                    want = f"{c.kind}:{c.word}@{c.at}"
                    print(
                        f"  {c.id} {c.text}  WANT {want}  GOT {got.kind}:{got.word[:60]}@{got.at}"
                    )
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
