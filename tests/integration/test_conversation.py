"""CommandService: typed turns through the interpreter into real, approval-gated requests."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from eva.core.assistant.conversation import CommandService, Turn
from eva.core.assistant.interpreter import ControlKind, RuleInterpreter
from eva.core.clock import ManualClock
from eva.core.domain.models import Origin
from eva.core.domain.states import RequestState
from eva.core.policy.decisions import PolicyContext
from eva.core.policy.engine import PolicyEngine
from eva.core.policy.registry import default_registry
from eva.core.services.activity import ActivityRecorder
from eva.core.services.approvals import ApprovalService
from eva.core.services.execution import default_executors
from tests.helpers import T0, ZONE, Env, make_env

DEVICE = "D" * 26


@dataclass
class Chat:
    env: Env
    clock: ManualClock
    approvals: ApprovalService
    service: CommandService
    paused: bool = False
    controls: list[ControlKind] = field(default_factory=list)

    def say(self, text: str) -> Turn:
        return self.service.handle(text)


@pytest.fixture
def chat(tmp_path: Path) -> Chat:
    env, clock = make_env(tmp_path), ManualClock(T0)
    with env.store.transaction() as tx:
        tx.insert_device(DEVICE, "desktop", "This PC", T0)
    recorder = ActivityRecorder(env.keyring.audit_mac, DEVICE)
    approvals = ApprovalService(
        env.store, clock, PolicyEngine(default_registry()), recorder, DEVICE, default_executors()
    )
    holder: list[Chat] = []

    def context() -> PolicyContext:
        return PolicyContext(Origin.LOCAL_UI, holder[0].paused, False, clock.now(), ZONE)

    def on_control(kind: ControlKind) -> str:
        holder[0].controls.append(kind)
        return f"did {kind.value}"

    service = CommandService(RuleInterpreter(), approvals, context, on_control)
    holder.append(Chat(env, clock, approvals, service))
    return holder[0]


def approval_rows(env: Env) -> int:
    return int(env.store.connection.execute("SELECT COUNT(*) FROM approvals").fetchone()[0])


def test_clarification_then_request_awaiting_approval(chat: Chat) -> None:
    first = chat.say("remind me to call the bank at 5")
    assert first.reply_text == "5 AM or 5 PM?" and first.request is None
    assert chat.service.awaiting_answer
    second = chat.say("5 pm")
    assert second.request is not None
    assert second.request.state is RequestState.PENDING_APPROVAL
    assert second.request.params["due_at_utc"] == "2026-12-21T11:30:00.000000Z"
    assert "approval window" in second.reply_text
    assert not chat.service.awaiting_answer
    assert [r.id for r in chat.approvals.pending()] == [second.request.id]


@pytest.mark.parametrize("text", ["approved", "yes", "I approve"])
def test_typed_approval_changes_nothing(chat: Chat, text: str) -> None:
    request = chat.say("remind me to call the bank at 5 pm").request
    assert request is not None
    turn = chat.say(text)
    assert turn.request is None and turn.control is None
    assert "Approve button" in turn.reply_text
    assert [r.state for r in chat.approvals.pending()] == [RequestState.PENDING_APPROVAL]
    assert approval_rows(chat.env) == 0


def test_controls_are_delegated(chat: Chat) -> None:
    turn = chat.say("pause everything")
    assert turn.control is ControlKind.PAUSE and turn.reply_text == "did pause"
    turn = chat.say("stop")
    assert turn.control is ControlKind.STOP
    assert chat.controls == [ControlKind.PAUSE, ControlKind.STOP]


def test_stop_clears_a_pending_question(chat: Chat) -> None:
    chat.say("remind me to call the bank at 5")
    chat.say("stop")
    assert not chat.service.awaiting_answer
    assert chat.say("5 pm").request is None


def test_paused_request_is_denied_with_message(chat: Chat) -> None:
    chat.paused = True
    turn = chat.say("remind me to call the bank at 5 pm")
    assert turn.request is None and "paused" in turn.reply_text
    assert chat.approvals.pending() == []


def test_policy_rejection_is_shown(chat: Chat) -> None:
    turn = chat.say("remind me to call the bank in 600000 minutes")  # over a year ahead
    assert turn.request is None and "366 days" in turn.reply_text


def test_unrecognised_keeps_the_question_open(chat: Chat) -> None:
    chat.say("remind me to call the bank at 5")
    chat.say("what?")
    assert chat.service.awaiting_answer
    assert chat.say("pm").request is not None


def test_translation_turn_carries_label(chat: Chat) -> None:
    turn = chat.say('translate "good morning" to tamil')
    assert turn.reply_text == "காலை வணக்கம்"
    assert turn.label == "Sample translation (demo data, not a translator)"


def test_fixed_replies_name_controls_that_exist() -> None:
    from eva.core.application import LOCKED_REPLY
    from eva.core.assistant.interpreter import RESUME_REPLY

    for reply in (LOCKED_REPLY, RESUME_REPLY):
        assert "side panel" not in reply  # the E0.1 redesign removed it
