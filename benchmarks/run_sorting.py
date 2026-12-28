"""How well each local model sorts requests by itself, without Eva's rules.

    .venv\\Scripts\\python.exe benchmarks\\run_sorting.py model ... [--out file]

Eva asks a model only when her rules can't tell. Here a model is asked about every command, to
compare models on the same work. "dev" and "held" are the halves run_commands.py describes.
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from run_commands import Command, load

from eva.core.assistant.sorting import sort_ask
from eva.infra.ai.ollama import OllamaModel

WANTED = {
    "reminder": "reminder", "clarify": "reminder", "reminders": "list_reminders",
    "app": "open_program", "note": "note", "task": "task", "event": "calendar",
    "find": "find_file", "translate": "translate", "code": "code", "talk": "conversation",
    "system": "pc_status", "time": "date_time", "quiet": "conversation",
}  # fmt: skip
SHOWN = {"note": "list_notes", "task": "list_tasks", "event": "list_calendar"}
MISSING = {"whatsapp": "message"}


def wanted(command: Command) -> str | None:
    """None: something a model is never asked, such as Stop, or a memory."""
    if command.kind == "show":
        return SHOWN[command.word]
    if command.kind == "no":
        return MISSING.get(command.word, command.word)
    return WANTED.get(command.kind)


def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("models", nargs="+")
    ask.add_argument("--out")
    ask.add_argument("--wrong", action="store_true", help="list misses of the dev half")
    args = ask.parse_args()
    commands = [(c, w) for c in load() if (w := wanted(c)) is not None]
    report = {}
    for name in args.models:
        model = OllamaModel()
        seconds, rows = [], {"dev": [0, 0], "held": [0, 0]}
        acts = 0
        model.chat(name, sort_ask("hello"), lambda _t: None, lambda: False)  # loads it
        for command, want in commands:
            start = time.perf_counter()
            reply = model.chat(name, sort_ask(command.text), lambda _t: None, lambda: False)
            seconds.append(time.perf_counter() - start)
            try:
                got = json.loads(reply.text).get("kind")
            except ValueError:
                got = "broken"
            row = rows["held" if command.held else "dev"]
            row[0] += got == want
            row[1] += 1
            acts += want == "conversation" and got in ("reminder", "open_program")
            if args.wrong and got != want and not command.held:
                print(f"  {command.id} {command.text}  WANT {want}  GOT {reply.text}")
        report[name] = {
            **{half: f"{good}/{of}" for half, (good, of) in rows.items()},
            "conversation_taken_for_an_action": acts,
            "seconds_median": round(statistics.median(seconds), 2),
            "seconds_p90": round(statistics.quantiles(seconds, n=10)[-1], 2),
        }
        print(name, json.dumps(report[name]), flush=True)
        model.release(name)
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
