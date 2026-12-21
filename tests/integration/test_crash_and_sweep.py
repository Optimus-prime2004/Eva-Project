"""A crash inside the execution transaction leaves no effect; private text never reaches disk
in the clear (DB, WAL, logs, keys, backups)."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.domain.models import ReminderState
from eva.core.domain.states import RequestState
from eva.infra.logging_setup import close_logging, configure_logging, log_event
from tests.helpers import MARKER, T0, ZONE, close_all_stores, make_env

ROOT = Path(__file__).resolve().parents[2]

_CHILD = """
import os, sys
from pathlib import Path
from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.services import executors
from tests.helpers import T0, ZONE, make_env

env = make_env(Path(sys.argv[1]))
core = EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE)
core.submit_text("remind me to stretch in 10 minutes")
view = core.pending()[0]
print(view.id, flush=True)
original = executors.ReminderCreateExecutor.apply

def crashing(self, tx, request, now):
    original(self, tx, request, now)
    os._exit(1)  # power loss after the effect is written but before COMMIT

executors.ReminderCreateExecutor.apply = crashing
core.approve(view.id, view.digest)
os._exit(2)  # not reached
"""


def test_crash_during_execution_subprocess(tmp_path: Path) -> None:
    data = tmp_path / "data"
    env_vars = {**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "src"), str(ROOT)])}
    result = subprocess.run(
        [sys.executable, "-c", _CHILD, str(data)],
        env=env_vars, capture_output=True, text=True, timeout=60, check=False, cwd=tmp_path,
    )  # fmt: skip
    assert result.returncode == 1, result.stderr
    request_id = result.stdout.split()[0]

    env = make_env(data)
    with env.store.transaction() as tx:
        before = tx.get_request(request_id)
        assert tx.reminders_in_states(list(ReminderState)) == []
    assert before is not None and before.state is RequestState.AUTHORIZED

    clock = ManualClock(T0 + timedelta(seconds=5))
    core = EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE)
    report = core.startup()
    assert report.reconciled.failed == 1 and report.reconciled.total == 1
    with env.store.transaction() as tx:
        after = tx.get_request(request_id)
        approval = tx.get_approval(request_id)
    assert after is not None and after.state is RequestState.FAILED
    assert after.outcome_code == "failed" and after.error_code == "interrupted"
    assert approval is not None and approval.consumed_at is not None  # cannot be replayed
    assert core.reminders() == []
    assert core.verify_history().ok


def _scan(root: Path) -> list[str]:
    hits = []
    for path in root.rglob("*"):
        if path.is_file():
            blob = path.read_bytes()
            for encoding in ("utf-8", "utf-16-le"):
                if MARKER.encode(encoding) in blob or MARKER.lower().encode(encoding) in blob:
                    hits.append(f"{path.relative_to(root)} ({encoding})")
    return hits


def test_marker_sweep_full_flow(tmp_path: Path) -> None:
    data = tmp_path / "data"
    handler = configure_logging(data / "logs", level=logging.DEBUG)
    try:
        env = make_env(data)
        clock = ManualClock(T0)
        core = EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE)
        core.startup()
        turn = core.submit_text(f"remind me to pay {MARKER} invoice in 2 minutes")
        assert turn.request is not None
        view = core.pending()[0]
        assert core.approve(view.id, view.digest).ok
        core.submit_text(f"remind me to call {MARKER} at 9")  # clarification
        core.submit_text("pm")
        core.deny(core.pending()[0].id)
        core.submit_text(f"what is {MARKER}?")  # unrecognised
        log_event("probe", detail=MARKER)  # allow-list must redact
        logging.getLogger("eva.test").warning("free text %s", MARKER)
        clock.advance(180)
        delivered = core.tick().delivered
        assert [d.title for d in delivered] == [f"Pay {MARKER} invoice"]
        core.request_cancel_reminder(core.reminders()[0].id)
        assert core.verify_history().ok
        assert (data / "eva.db-wal").stat().st_size > 0  # the sweep covers a live WAL
        assert _scan(data) == []  # WAL and SHM are live here
        core.delete_history()
        env.store.close()
        assert _scan(data) == []  # after checkpoint into the main file
    finally:
        close_logging(handler)
        close_all_stores()
    log_text = (data / "logs" / "eva.log").read_text(encoding="utf-8")
    assert '"event": "probe"' in log_text and '"event": "redacted"' in log_text
