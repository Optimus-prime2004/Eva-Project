"""Findings of the independent review of E1b and E2: workspaces, memory and invented times."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eva.core.ai.model import Reply
from eva.core.application import EvaCore
from eva.core.assistant.conversation import Turn
from eva.core.clock import ManualClock
from eva.core.services.memory import MemoryRefusedError
from eva.infra.workspace import LocalFolders
from tests.helpers import T0, ZONE, make_env

type Work = tuple[EvaCore, str, str]


@pytest.fixture
def work(tmp_path: Path) -> Work:
    (tmp_path / "e").mkdir()
    env = make_env(tmp_path / "e")
    core = EvaCore.create(
        env.store, ManualClock(T0), env.keyring.audit_mac, ZONE, folders=LocalFolders()
    )
    core.settings.set("ai.model", "m:1b")
    core.settings.set("ai.provider", "ollama")
    ids: list[str] = []
    for name in "AB":
        folder = tmp_path / f"project{name}"
        folder.mkdir()
        (folder / "notes.md").write_text(f"text of {name}")
        ids.append(core.workspaces.add(core.workspaces.check(str(folder))).id)
    return core, ids[0], ids[1]


def _prompt(turn: Turn) -> str:
    assert turn.job is not None
    return "\n".join(m.text for m in turn.job.ask.messages)


def _talk_about(core: EvaCore, workspace: str) -> None:
    core.attach_file(workspace, "notes.md")
    for _ in range(6):
        job = core.submit_text("explain the plan " + "very " * 100).job
        assert job is not None
        core.finish_job(job, Reply("FALCON " + "word " * 500))
    summary = core.next_job()
    assert summary is not None
    core.finish_job(summary, Reply("The project is FALCON."))


def test_what_was_said_about_a_workspace_stays_there(work: Work) -> None:
    core, a, b = work
    _talk_about(core, a)
    assert "FALCON" in _prompt(core.submit_text("explain this file"))
    core.detach_file()
    assert "FALCON" not in _prompt(core.submit_text("why is the sky blue?"))
    _talk_about(core, a)
    core.attach_file(b, "notes.md")
    assert "FALCON" not in _prompt(core.submit_text("explain this file"))


def test_general_talk_does_not_enter_a_workspace(work: Work) -> None:
    core, a, _ = work
    job = core.submit_text("why is the sky blue?").job
    assert job is not None
    core.finish_job(job, Reply("My PRIVATE answer."))
    core.attach_file(a, "notes.md")
    assert "PRIVATE" not in _prompt(core.submit_text("explain this file"))


def test_a_memory_is_saved_where_it_was_offered(work: Work) -> None:
    core, a, b = work
    core.attach_file(a, "notes.md")
    turn = core.submit_text("remember that the client is Zenith")
    assert turn.memory is not None and turn.project == a
    core.detach_file()
    assert core.save_memory(turn.memory, turn.project).project == a
    core.attach_file(b, "notes.md")
    assert core.save_memory(turn.memory, turn.project).project == a
    assert core.save_memory("I like tea").project == ""
    core.remove_workspace(a)
    with pytest.raises(MemoryRefusedError):
        core.save_memory(turn.memory, turn.project)


@pytest.mark.parametrize(
    ("said", "form", "never"),
    [
        (
            "don't let me miss the 8:00 train",
            {"what": "catch the train", "when": "tomorrow at 8:00 pm"},
            ("Tomorrow", "8:00 PM", "8:00 AM"),
        ),
        (
            "I must not miss the dentist",
            {"what": "see the dentist tomorrow at 9 am", "when": ""},
            ("Tomorrow", "9:00"),
        ),
    ],
)
def test_a_model_cannot_add_a_time(
    work: Work, said: str, form: dict[str, str], never: tuple[str, ...]
) -> None:
    core, _, _ = work
    job = core.submit_text(said).job
    assert job is not None
    turn = core.finish_job(job, Reply(json.dumps({"kind": "reminder", **form})))
    assert turn is not None and turn.request is None
    assert not any(word in turn.reply_text for word in never)


def test_the_owners_own_time_is_used(work: Work) -> None:
    core, _, _ = work
    job = core.submit_text("don't let me miss the train at 8 pm").job
    assert job is not None
    form = {"kind": "reminder", "what": "the train", "when": "in 8 hours"}
    turn = core.finish_job(job, Reply(json.dumps(form)))
    assert turn is not None and turn.request is not None
    shown = " ".join(value for _, value in turn.request.preview.rows)
    assert "8:00 PM" in shown and "Train" in shown


def test_switching_the_microphone_or_the_ai_is_in_the_history(work: Work) -> None:
    core, _, _ = work
    for key, value in (
        ("voice.microphone", True), ("voice.microphone", False),
        ("ai.provider", "off"), ("ai.provider", "ollama"), ("ai.provider", "ollama"),
    ):  # fmt: skip
        core.settings.set(key, value)
    kinds = [e.action_type for e in core.activity()]
    assert kinds.count("voice.microphone_on") == 1 and kinds.count("voice.microphone_off") == 1
    assert kinds.count("ai.off") == 1 and kinds.count("ai.local_on") == 2  # one in the fixture
