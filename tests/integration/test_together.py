"""A helper program ends with the process that started it, even when that one is killed."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

TASKLIST = str(Path(os.environ["SYSTEMROOT"]) / "System32" / "tasklist.exe")
SCRIPT = """
import subprocess, sys, time
from eva.infra.windows.together import end_with_eva
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
print(child.pid if end_with_eva(child.pid) else 0, flush=True)
time.sleep(30)
"""


def _alive(pid: int) -> bool:
    found = subprocess.run(
        [TASKLIST, "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, check=False
    )
    return str(pid) in found.stdout


def test_a_helper_ends_when_its_owner_is_killed() -> None:
    source = str(Path(__file__).parents[2] / "src")
    owner = subprocess.Popen(
        [sys.executable, "-c", f"import sys; sys.path.insert(0, {source!r})\n{SCRIPT}"],
        stdout=subprocess.PIPE,
        text=True,
    )
    assert owner.stdout is not None
    pid = int(owner.stdout.readline())
    assert pid and _alive(pid)
    owner.kill()
    owner.wait(5)
    owner.stdout.close()
    end = time.monotonic() + 5
    while _alive(pid) and time.monotonic() < end:
        time.sleep(0.1)
    assert not _alive(pid)
