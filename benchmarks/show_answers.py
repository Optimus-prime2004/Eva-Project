"""What a local model really answers through Eva, word for word, on synthetic data.

    .venv\\Scripts\\python.exe benchmarks\\show_answers.py [model] [--out answers.md]

One conversation, so the later questions need the earlier ones. Nobody has edited or picked the
answers: read them to judge the model, above all in Tamil and Tanglish.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(ROOT / "benchmarks")]

from run_commands import Bench  # noqa: E402

from eva.core.ai.job import JobKind  # noqa: E402

ASKED = (
    "Why does the sky look blue? One sentence.",
    "And why is it red in the evening?",
    "மழை எப்படி உருவாகிறது என்று சுருக்கமாக சொல்",
    "Eva, naalaiku interview iruku, konjam tips sollu",
    "Translate to Tamil: The meeting moved to Friday because the client is travelling.",
    "Translate to English: நாளை காலை எனக்கு நேரம் இல்லை, மாலையில் பேசலாம்",
    "What is wrong here?\n```python\ndef total(items):\n    for i in items:\n        s += i\n"
    "    return s\n```",
    "Idha Tanglish la explain pannu",
    "Open the thing",
    "Naalaiku kaalaila 9:15 ku team meeting nu remind pannu",
    "Ravi ku WhatsApp la late aagum nu message anuppu",
)


def main() -> int:
    ask = argparse.ArgumentParser()
    ask.add_argument("model", nargs="?", default="qwen3:4b-q4_K_M")
    ask.add_argument("--out", type=Path)
    args = ask.parse_args()
    lines = [f"# Answers of {args.model} through Eva, unedited", ""]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        bench = Bench(Path(folder), args.model)
        if bench.model is None:
            return 1
        for text in ASKED:
            turn = bench.core.submit_text(text)
            began = time.perf_counter()
            first: list[float] = []
            while turn is not None and turn.job is not None:
                first = []

                def heard(_t: str, seen: list[float] = first, since: float = began) -> None:
                    seen or seen.append(time.perf_counter() - since)

                job = turn.job
                reply = bench.model.chat(job.model, job.ask, heard, lambda: False)
                sorting = job.kind is JobKind.SORT
                turn = bench.core.finish_job(job, reply)
                if not sorting:
                    break
            if turn is None:
                continue
            took = time.perf_counter() - began
            speed = (
                f"first words after {first[0]:.1f} s, done after {took:.1f} s" if first else "rules"
            )
            label = f" *({turn.label})*" if turn.label else ""
            lines += [
                f"**Owner:** {text}",
                "",
                f"**Eva** ({speed}):{label}",
                "",
                turn.reply_text,
                "",
            ]
            if turn.request is not None:
                shown = ", ".join(v for _, v in turn.request.preview.rows[:2])
                lines += [f"> Approval window: {turn.request.preview.title} {shown}", ""]
    out = "\n".join(lines)
    print(out)
    if args.out:
        args.out.write_text(out, encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
