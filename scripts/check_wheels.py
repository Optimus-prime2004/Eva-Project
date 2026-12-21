"""Report whether PyPI packages ship Windows x64 wheels usable on a given CPython version.

Development tool only (it makes network requests to pypi.org). It is not part of the
Eva application and is never imported by ``src/eva``.

Usage:
    python scripts/check_wheels.py --python 3.14 pkg1 pkg2 ...
    python scripts/check_wheels.py --python 3.14 --lock requirements/runtime.lock
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
from dataclasses import dataclass

PYPI_JSON = "https://pypi.org/pypi/{name}/json"
PYPI_JSON_VERSION = "https://pypi.org/pypi/{name}/{version}/json"


@dataclass
class Verdict:
    name: str
    version: str
    status: str
    detail: str


def _fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "eva-dev-wheel-check/1.0"})
    with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 - fixed https host
        return json.load(resp)


def classify(files: list[dict], minor: int) -> tuple[str, str]:
    """Return (status, detail) for the files of one release."""
    wheels = [f["filename"] for f in files if f["filename"].endswith(".whl")]
    exact = [w for w in wheels if f"cp3{minor}-" in w and "win_amd64" in w and "cp3{minor}t".format(minor=minor) not in w]
    if exact:
        return "OK", f"cp3{minor} win_amd64 wheel"
    for w in wheels:
        m = re.search(r"-cp3(\d+)-abi3-win_amd64\.whl$", w)
        if m and int(m.group(1)) <= minor:
            return "OK", f"abi3 wheel (cp3{m.group(1)}+)"
    if any(w.endswith("-py3-none-any.whl") or w.endswith("-py2.py3-none-any.whl") for w in wheels):
        return "OK", "pure-Python wheel"
    if any(re.search(r"-py3-none-win_amd64\.whl$", w) for w in wheels):
        return "OK", "Python-independent Windows binary wheel"
    if any("win_amd64" in w for w in wheels):
        tags: set[str] = set()
        for w in wheels:
            m = re.search(r"-(cp3\d+t?)-", w)
            if m and "win_amd64" in w:
                tags.add(m.group(1))
        return "NO WHEEL", f"Windows wheels only for: {', '.join(sorted(tags)) or 'other tags'}"
    if wheels:
        return "NO WHEEL", "no Windows x64 wheel"
    return "SOURCE ONLY", "sdist only (would need a local compiler)"


def check(name: str, minor: int, version: str | None) -> Verdict:
    try:
        data = _fetch(PYPI_JSON_VERSION.format(name=name, version=version) if version else PYPI_JSON.format(name=name))
    except Exception as exc:  # noqa: BLE001 - report and continue
        return Verdict(name, version or "?", "ERROR", type(exc).__name__)
    ver = data["info"]["version"]
    status, detail = classify(data.get("urls", []), minor)
    rp = data["info"].get("requires_python") or ""
    if rp:
        detail += f"; requires_python {rp}"
    return Verdict(name, ver, status, detail)


def parse_lock(path: str) -> list[tuple[str, str]]:
    pins = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            m = re.match(r"^([A-Za-z0-9_.\-]+)==([^\s;\\]+)", line)
            if m:
                pins.append((m.group(1), m.group(2)))
    return pins


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--python", default="3.14")
    ap.add_argument("--lock", action="append", default=[])
    ap.add_argument("packages", nargs="*")
    args = ap.parse_args()
    minor = int(args.python.split(".")[1])
    targets: list[tuple[str, str | None]] = [(p, None) for p in args.packages]
    for lock in args.lock:
        targets += [(n, v) for n, v in parse_lock(lock)]
    bad = 0
    print("| Package | Version | Python 3.%d on Windows x64 | Detail |" % minor)
    print("|---|---|---|---|")
    for name, version in targets:
        v = check(name, minor, version)
        if v.status != "OK":
            bad += 1
        print(f"| {v.name} | {v.version} | {v.status} | {v.detail} |")
    return 1 if (bad and args.lock) else 0


if __name__ == "__main__":
    sys.exit(main())
