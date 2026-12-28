"""Fetch the approved speech engine and models into one folder of their own.

    .venv\\Scripts\\python.exe scripts\\get_speech.py [--dir D:\\eva-speech]

Nothing goes into Windows, Eva's own environment or Git. Every file is pinned by revision, size and
SHA-256 (requirements/speech-models.json, requirements/speech.lock). A file that is already there
and right is not fetched again; one that is wrong is refused, never used. No downloaded code is run:
the models are data, and the engine is the published wheel. To undo all of it, delete the folder.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOST = "https://huggingface.co"
BUDGET = 1_000_000_000
PIPER = "ta_IN-rasa_female-medium"


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def good(path: Path, entry: dict[str, object]) -> bool:
    return (
        path.is_file() and path.stat().st_size == entry["size"] and digest(path) == entry["sha256"]
    )


def fetch(repo: str, revision: str, entry: dict[str, object], target: Path) -> str:
    if good(target, entry):
        return f"kept     {target}"
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    request = urllib.request.Request(
        f"{HOST}/{repo}/resolve/{revision}/{entry['path']}", headers={"User-Agent": "python"}
    )
    with urllib.request.urlopen(request, timeout=60) as response, part.open("wb") as file:
        while block := response.read(1 << 20):
            file.write(block)
            if file.tell() > int(str(entry["size"])):
                break
    if not good(part, entry):
        part.unlink()
        raise SystemExit(f"Refused: {target.name} from {repo} isn't the file that was approved.")
    os.replace(part, target)
    return f"fetched  {target}"


def engine(home: Path) -> None:
    python = home / "venv" / "Scripts" / "python.exe"
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(home / "venv")], check=True)
    lock = ROOT / "requirements" / "speech.lock"
    subprocess.run(
        [
            str(python), "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
            "--require-hashes", "--only-binary=:all:", "--no-deps", "-r", str(lock),
        ],
        check=True,
    )  # fmt: skip


def _number(value: int) -> bytes:
    out = b""
    while value > 127:
        out, value = out + bytes([value & 127 | 128]), value >> 7
    return out + bytes([value])


def _field(number: int, body: bytes) -> bytes:
    return _number(number << 3 | 2) + _number(len(body)) + body


def prepare(models: Path) -> None:
    """Two small steps the engine needs, done on this PC. Nothing in a model is changed."""
    # The Tamil voice comes without the notes about itself that the engine reads: add them.
    piper = models / "piper-ta"
    config = json.loads((piper / f"{PIPER}.onnx.json").read_text(encoding="utf-8"))
    notes = {
        "model_type": "vits", "comment": "piper", "language": "Tamil", "voice": "ta",
        "has_espeak": "1", "n_speakers": "1", "sample_rate": str(config["audio"]["sample_rate"]),
    }  # fmt: skip
    added = b"".join(
        _field(14, _field(1, k.encode()) + _field(2, v.encode())) for k, v in notes.items()
    )
    (piper / "eva-ta.onnx").write_bytes((piper / f"{PIPER}.onnx").read_bytes() + added)
    symbols = "".join(f"{s} {ids[0]}\n" for s, ids in config["phoneme_id_map"].items())
    (piper / "tokens.txt").write_text(symbols, encoding="utf-8", newline="\n")
    # The word list in order, so that Eva can look a word up without loading all of it.
    kokoro = models / "kokoro"
    words: dict[bytes, bytes] = {}
    for line in (kokoro / "lexicon-us-en.txt").read_bytes().splitlines():
        word, _, said = line.partition(b" ")
        words.setdefault(word, said.replace(b" ", b""))
    lines = [word + b" " + said for word, said in sorted(words.items())]
    (kokoro / "words.txt").write_bytes(b"\n".join(lines) + b"\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dir", type=Path, default=ROOT.parent / "eva-speech")
    home = parser.parse_args().dir.resolve()
    if home.is_relative_to(ROOT):
        raise SystemExit("Choose a folder outside the project, so no model can end up in Git.")
    sets = json.loads((ROOT / "requirements" / "speech-models.json").read_text(encoding="utf-8"))
    total = sum(entry["size"] for one in sets for entry in one["files"])
    if total > BUDGET:
        raise SystemExit(f"{total / 1e6:.0f} MB is over the approved 1 GB.")
    print(f"{total / 1e6:.0f} MB of models and 21 MB of engine, into {home}")
    jobs = [
        (one["repo"], one["revision"], entry, home / "models" / one["name"] / entry["path"])
        for one in sets
        for entry in one["files"]
    ]
    with ThreadPoolExecutor(4) as pool:
        for line in pool.map(lambda job: fetch(*job), jobs):
            print(line)
    engine(home)
    prepare(home / "models")
    print("Ready.")


if __name__ == "__main__":
    main()
