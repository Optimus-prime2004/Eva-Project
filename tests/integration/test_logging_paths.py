"""Allow-list logging and data directory resolution."""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.domain.models import ActionProposal, ActionRequest
from eva.core.policy.engine import PolicyEngine
from eva.core.policy.registry import default_registry
from eva.core.ports import Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.approvals import ApprovalService, Submitted
from eva.core.services.execution import ExecutionService, ReminderCreateExecutor, default_executors
from eva.core.timeutil import utc_iso
from eva.infra.logging_setup import LOG_FILE, close_logging, configure_logging, log_event
from eva.infra.paths import DataLayout, data_dir, ensure_layout
from tests.helpers import MARKER, T0, ZONE, is_demo, make_env


@pytest.fixture
def log_dir(tmp_path: Path) -> Iterator[Path]:
    directory = tmp_path / "logs"
    handler = configure_logging(directory)
    yield directory
    close_logging(handler)


def lines(log_dir: Path) -> list[dict[str, object]]:
    for handler in logging.getLogger("eva").handlers:
        handler.flush()
    text = (log_dir / LOG_FILE).read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def raw(log_dir: Path) -> str:
    lines(log_dir)
    return (log_dir / LOG_FILE).read_text(encoding="utf-8")


def test_allow_listed_fields_only(log_dir: Path) -> None:
    log_event("reminder.delivered", count=2, lateness="on_time", secret="hunter2")
    (line,) = lines(log_dir)
    assert line["event"] == "reminder.delivered"
    assert line["count"] == 2 and line["lateness"] == "on_time"
    assert "secret" not in line and "hunter2" not in raw(log_dir)
    assert set(line) <= {"ts", "level", "logger", "event", "count", "lateness"}


def test_free_text_values_are_redacted(log_dir: Path) -> None:
    log_event("app.error", code=f"Call the bank {MARKER}")
    (line,) = lines(log_dir)
    assert line["code"] == "[redacted]" and MARKER not in raw(log_dir)


def test_message_text_is_never_logged(log_dir: Path) -> None:
    logging.getLogger("eva.ui").warning("Reminder text: %s", MARKER)
    logging.getLogger("eva.ui").warning(f"Call the bank {MARKER}")
    entries = lines(log_dir)
    assert [e["event"] for e in entries] == ["redacted", "redacted"]
    assert MARKER not in raw(log_dir)


def test_exception_logged_without_message(log_dir: Path) -> None:
    try:
        raise ValueError(f"bad reminder {MARKER}")
    except ValueError:
        logging.getLogger("eva.core.execution").exception("execution_error")
    (line,) = lines(log_dir)
    assert line["event"] == "execution_error" and line["error_type"] == "ValueError"
    assert line["level"] == "ERROR"
    assert isinstance(line["trace"], list) and line["trace"]
    assert MARKER not in raw(log_dir)


def test_warnings_are_captured_without_text(log_dir: Path) -> None:
    logging.getLogger("py.warnings").warning("something %s", MARKER)
    assert MARKER not in raw(log_dir)


class LeakyCreate(ReminderCreateExecutor):
    """Fails with the reminder text in the exception message, the worst case for a log."""

    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        raise RuntimeError(f"could not store {request.params['text']}")


def core_proposal(clock: ManualClock) -> ActionProposal:
    due = utc_iso(clock.now() + timedelta(minutes=30))
    return ActionProposal("reminder.create", 1, {"text": MARKER, "due_at_utc": due, "zone": ZONE})


def test_marker_absent_from_log_after_full_flow(tmp_path: Path, log_dir: Path) -> None:
    env, clock = make_env(tmp_path / "data"), ManualClock(T0)
    core = EvaCore.create(env.store, clock, env.keyring.audit_mac, ZONE)
    core.startup()
    turn = core.submit_text(f"remind me to {MARKER} in 10 minutes")
    assert turn.request is not None
    view = core.request_view(turn.request.id)
    assert view is not None and core.approve(view.id, view.digest).ok
    clock.advance(600)
    assert len(core.tick().delivered) == 1
    denied = core.submit_text(f"remind me to {MARKER} again in 10 minutes").request
    assert denied is not None and core.deny(denied.id).ok

    executors = {**default_executors(), "reminder.create": LeakyCreate()}
    policy = PolicyEngine(default_registry())
    recorder = ActivityRecorder(env.keyring.audit_mac, core.device_id)
    approvals = ApprovalService(
        env.store, clock, policy, recorder, core.device_id, executors, demo=True
    )
    execution = ExecutionService(env.store, clock, policy, recorder, executors, authentic=is_demo)
    sub = approvals.submit(core_proposal(clock), core.context(), "S" * 26)
    assert isinstance(sub, Submitted)
    assert approvals.approve(sub.request.id, sub.request.content_digest, core.context()).ok
    assert execution.execute(sub.request.id, core.context()).error_code == "execution_error"

    text = raw(log_dir)
    assert "execution_error" in text and "RuntimeError" in text
    assert MARKER not in text


# -- data paths -----------------------------------------------------------------------------


def test_data_dir_override(tmp_path: Path) -> None:
    assert data_dir({"EVA_DATA_DIR": str(tmp_path)}) == tmp_path


def test_relative_override_rejected() -> None:
    with pytest.raises(ValueError, match="absolute"):
        data_dir({"EVA_DATA_DIR": "relative\\eva"})


def test_default_is_local_app_data(tmp_path: Path) -> None:
    assert data_dir({"LOCALAPPDATA": str(tmp_path)}) == tmp_path / "Eva"


def test_missing_local_app_data() -> None:
    with pytest.raises(RuntimeError):
        data_dir({})


def test_layout_created(tmp_path: Path) -> None:
    layout = ensure_layout(tmp_path / "Eva")
    assert isinstance(layout, DataLayout)
    for directory in (layout.keys, layout.logs, layout.backups):
        assert directory.is_dir() and directory.parent == layout.root
    assert layout.database == layout.root / "eva.db"
