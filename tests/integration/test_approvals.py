"""Approval and execution services against a real encrypted SQLite store and a manual clock."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from eva.core.clock import ManualClock
from eva.core.domain.models import (
    ActionProposal,
    ActionRequest,
    Origin,
    Reminder,
    ReminderState,
)
from eva.core.domain.states import RequestState
from eva.core.policy.decisions import Clarify, Deny, PolicyContext
from eva.core.policy.engine import PolicyEngine
from eva.core.policy.registry import default_registry
from eva.core.ports import Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.approvals import ApprovalService, Submitted
from eva.core.services.execution import (
    ExecutionResult,
    ExecutionService,
    Executor,
    ReminderCreateExecutor,
    default_executors,
)
from eva.core.timeutil import utc_iso
from tests.helpers import MARKER, T0, ZONE, Env, is_demo, make_env, reopen, tamper_params

S = RequestState
SESSION = "S" * 26
DEVICE = "D" * 26


@dataclass
class Svc:
    env: Env
    clock: ManualClock
    approvals: ApprovalService
    execution: ExecutionService

    def ctx(self, *, paused: bool = False) -> PolicyContext:
        return PolicyContext(Origin.LOCAL_UI, paused, False, self.clock.now(), ZONE)

    def submit(self, text: str = "Call the bank", minutes: int = 330) -> Submitted:
        due = utc_iso(self.clock.now() + timedelta(minutes=minutes))
        proposal = ActionProposal("reminder.create", 1, {"text": text, "due_at_utc": due,
                                                         "zone": ZONE})  # fmt: skip
        result = self.approvals.submit(proposal, self.ctx(), SESSION)
        assert isinstance(result, Submitted), result
        return result

    def approve(self, sub: Submitted) -> None:
        res = self.approvals.approve(sub.request.id, sub.request.content_digest, self.ctx())
        assert res.ok, res

    def run(self, sub: Submitted) -> ExecutionResult:
        self.approve(sub)
        return self.execution.execute(sub.request.id, self.ctx())

    def reminders(self, *states: ReminderState) -> list[Reminder]:
        with self.env.store.transaction() as tx:
            return tx.reminders_in_states(states or list(ReminderState))

    def state(self, request_id: str) -> RequestState:
        return self.request(request_id).state

    def request(self, request_id: str) -> ActionRequest:
        with self.env.store.transaction() as tx:
            req = tx.get_request(request_id)
        assert req is not None
        return req


def build(env: Env, clock: ManualClock, executors: Mapping[str, Executor] | None = None) -> Svc:
    with env.store.transaction() as tx:
        if not tx.device_exists(DEVICE):
            tx.insert_device(DEVICE, "desktop", "This PC", clock.now())
    executors = executors or default_executors()
    policy = PolicyEngine(default_registry())
    recorder = ActivityRecorder(env.keyring.audit_mac, DEVICE)
    approvals = ApprovalService(env.store, clock, policy, recorder, DEVICE, executors, demo=True)
    execution = ExecutionService(env.store, clock, policy, recorder, executors, authentic=is_demo)
    return Svc(env, clock, approvals, execution)


@pytest.fixture
def svc(tmp_path: Path) -> Svc:
    return build(make_env(tmp_path), ManualClock(T0))


# -- submit -------------------------------------------------------------------------------


def test_submit_persists_pending_request_with_expiry(svc: Svc) -> None:
    sub = svc.submit()
    assert sub.request.state is S.PENDING_APPROVAL
    assert sub.request.expires_at == T0 + timedelta(seconds=120)
    assert svc.state(sub.request.id) is S.PENDING_APPROVAL
    assert [r.id for r in svc.approvals.pending()] == [sub.request.id]
    assert svc.reminders() == []


def test_policy_denial_is_returned_and_logged(svc: Svc) -> None:
    result = svc.approvals.submit(ActionProposal("cloud.fallback", 1, {}), svc.ctx(), SESSION)
    assert isinstance(result, Deny) and result.code == "cloud_route"
    with svc.env.store.transaction() as tx:
        last = tx.activity_rows()[-1].event
    assert last.decision == "denied" and last.error_code == "cloud_route"


def test_untrusted_action_type_text_never_reaches_activity(svc: Svc) -> None:
    for action_type in ("Send Call the bank!", "remind.me.to.call.the.bank"):
        result = svc.approvals.submit(ActionProposal(action_type, 1, {}), svc.ctx(), SESSION)
        assert isinstance(result, Deny)
    with svc.env.store.transaction() as tx:
        rows = tx.activity_rows()
    assert [r.event.action_type for r in rows] == ["unrecognised", "unrecognised"]


def test_clarify_creates_nothing(svc: Svc) -> None:
    past = utc_iso(T0 - timedelta(minutes=5))
    proposal = ActionProposal("reminder.create", 1, {"text": "x", "due_at_utc": past,
                                                     "zone": ZONE})  # fmt: skip
    assert isinstance(svc.approvals.submit(proposal, svc.ctx(), SESSION), Clarify)
    assert svc.approvals.pending() == []


# -- decisions ------------------------------------------------------------------------------


def test_deny_leaves_reminders_unchanged(svc: Svc) -> None:
    sub = svc.submit()
    assert svc.approvals.deny(sub.request.id).ok
    assert svc.state(sub.request.id) is S.DENIED
    res = svc.execution.execute(sub.request.id, svc.ctx())
    assert res.state is S.DENIED
    assert svc.reminders() == []


def test_approve_and_execute_creates_exactly_one_reminder(svc: Svc) -> None:
    sub = svc.submit()
    res = svc.run(sub)
    assert res.state is S.COMPLETED and res.receipt_id is not None and res.error_code is None
    (rem,) = svc.reminders()
    assert rem.title == "Call the bank" and rem.source_request_id == sub.request.id


def test_duplicate_approval_rejected(svc: Svc) -> None:
    sub = svc.submit()
    svc.approve(sub)
    second = svc.approvals.approve(sub.request.id, sub.request.content_digest, svc.ctx())
    assert not second.ok and second.code == "already_decided"


def test_deny_after_approve_rejected(svc: Svc) -> None:
    sub = svc.submit()
    svc.approve(sub)
    res = svc.approvals.deny(sub.request.id)
    assert not res.ok and res.code == "already_decided"
    assert svc.state(sub.request.id) is S.AUTHORIZED


def test_execute_twice_is_idempotent(svc: Svc) -> None:
    sub = svc.submit()
    first = svc.run(sub)
    second = svc.execution.execute(sub.request.id, svc.ctx())
    assert first.state is S.COMPLETED and second.state is S.COMPLETED
    assert second.receipt_id == first.receipt_id
    assert len(svc.reminders()) == 1


def test_execute_without_approval_does_nothing(svc: Svc) -> None:
    sub = svc.submit()
    res = svc.execution.execute(sub.request.id, svc.ctx())
    assert res.state is S.PENDING_APPROVAL and res.error_code == "not_authorized"
    assert svc.reminders() == []


def test_unknown_request(svc: Svc) -> None:
    res = svc.approvals.approve("A" * 26, b"\x00" * 32, svc.ctx())
    assert not res.ok and res.code == "not_found"


# -- expiry and clocks ----------------------------------------------------------------------


def test_expired_request_cannot_be_approved(svc: Svc) -> None:
    sub = svc.submit()
    svc.clock.advance(121)
    res = svc.approvals.approve(sub.request.id, sub.request.content_digest, svc.ctx())
    assert not res.ok and res.code == "expired"
    assert svc.state(sub.request.id) is S.EXPIRED
    assert svc.reminders() == []


def test_approve_just_before_expiry_succeeds(svc: Svc) -> None:
    sub = svc.submit()
    svc.clock.advance(119)
    svc.approve(sub)


def test_monotonic_deadline_enforced_when_wall_clock_moved_back(svc: Svc) -> None:
    sub = svc.submit()
    svc.clock.advance(121)  # 121 s really elapsed
    svc.clock.set_wall(T0 + timedelta(seconds=30))  # clock set back to make it look fresh
    res = svc.approvals.approve(sub.request.id, sub.request.content_digest, svc.ctx())
    assert not res.ok and res.code == "expired"


def test_backwards_clock_cancels_pending(svc: Svc) -> None:
    sub = svc.submit()
    assert svc.approvals.check_clock() == 0
    svc.clock.set_wall(T0 - timedelta(minutes=10))
    assert svc.approvals.check_clock() == 1
    assert svc.state(sub.request.id) is S.CANCELED


def test_forward_clock_is_not_a_cancellation(svc: Svc) -> None:
    sub = svc.submit()
    svc.clock.set_wall(T0 + timedelta(seconds=30))
    assert svc.approvals.check_clock() == 0
    assert svc.state(sub.request.id) is S.PENDING_APPROVAL


def test_expire_due_marks_expired(svc: Svc) -> None:
    sub = svc.submit()
    svc.clock.advance(60)
    assert svc.approvals.expire_due() == 0
    svc.clock.advance(61)
    assert svc.approvals.expire_due() == 1
    assert svc.state(sub.request.id) is S.EXPIRED
    assert svc.approvals.expire_due() == 0


# -- binding --------------------------------------------------------------------------------


def test_digest_seen_mismatch_rejected(svc: Svc) -> None:
    sub = svc.submit()
    res = svc.approvals.approve(sub.request.id, b"\x00" * 32, svc.ctx())
    assert not res.ok and res.code == "digest_mismatch"
    assert svc.state(sub.request.id) is S.CANCELED


def test_changed_parameters_invalidate_approval(svc: Svc) -> None:
    sub = svc.submit()
    tamper_params(svc.env, sub.request.id, {**sub.request.params, "text": "Transfer money"})
    res = svc.approvals.approve(sub.request.id, sub.request.content_digest, svc.ctx())
    assert not res.ok and res.code == "digest_mismatch"
    assert svc.reminders() == []


def test_params_changed_after_approval_fail_execution(svc: Svc) -> None:
    sub = svc.submit()
    svc.approve(sub)
    tamper_params(svc.env, sub.request.id, {**sub.request.params, "text": "Transfer money"})
    res = svc.execution.execute(sub.request.id, svc.ctx())
    assert res.state is S.FAILED and res.error_code == "digest_mismatch"
    assert svc.reminders() == []


def test_due_time_passed_before_approval_is_rejected(svc: Svc) -> None:
    sub = svc.submit(minutes=1)
    svc.clock.advance(61)  # due time passes while the approval window is open
    svc.approve(sub)
    res = svc.execution.execute(sub.request.id, svc.ctx())
    assert res.state is S.FAILED and res.error_code == "due_time_passed"
    assert svc.reminders() == []


def test_paused_at_execution_fails(svc: Svc) -> None:
    sub = svc.submit()
    svc.approve(sub)
    res = svc.execution.execute(sub.request.id, svc.ctx(paused=True))
    assert res.state is S.FAILED and res.error_code == "paused"
    assert svc.reminders() == []


def test_approve_while_paused_refused(svc: Svc) -> None:
    sub = svc.submit()
    res = svc.approvals.approve(sub.request.id, sub.request.content_digest, svc.ctx(paused=True))
    assert not res.ok and res.code == "paused"
    assert svc.state(sub.request.id) is S.PENDING_APPROVAL


# -- cancellation ---------------------------------------------------------------------------


def test_cancel_all_pending(svc: Svc) -> None:
    a, b = svc.submit(), svc.submit("Water plants")
    assert svc.approvals.cancel_all_pending("emergency_pause") == 2
    assert svc.state(a.request.id) is S.CANCELED and svc.state(b.request.id) is S.CANCELED
    res = svc.approvals.approve(a.request.id, a.request.content_digest, svc.ctx())
    assert not res.ok and res.code == "not_pending"


def test_cancel_authorized_before_execution(svc: Svc) -> None:
    sub = svc.submit()
    svc.approve(sub)
    assert svc.approvals.cancel(sub.request.id, "owner_stop")
    res = svc.execution.execute(sub.request.id, svc.ctx())
    assert res.state is S.CANCELED
    assert svc.reminders() == []


def test_cancel_completed_is_refused(svc: Svc) -> None:
    sub = svc.submit()
    svc.run(sub)
    assert not svc.approvals.cancel(sub.request.id, "owner_stop")
    assert svc.state(sub.request.id) is S.COMPLETED


def _cancel_proposal(rem: Reminder, **override: str) -> ActionProposal:
    params = {"reminder_id": rem.id, "title": rem.title, "due_at_utc": utc_iso(rem.due_at_utc),
              "zone": rem.zone}  # fmt: skip
    return ActionProposal("reminder.cancel", 1, {**params, **override})


def test_reminder_cancel_flow(svc: Svc) -> None:
    svc.run(svc.submit())
    (rem,) = svc.reminders(ReminderState.SCHEDULED)
    sub = svc.approvals.submit(_cancel_proposal(rem), svc.ctx(), SESSION)
    assert isinstance(sub, Submitted) and sub.request.resource_version
    assert svc.run(sub).state is S.COMPLETED
    assert [r.id for r in svc.reminders(ReminderState.CANCELED)] == [rem.id]


def test_reminder_cancel_with_mismatched_title_denied(svc: Svc) -> None:
    svc.run(svc.submit())
    (rem,) = svc.reminders(ReminderState.SCHEDULED)
    proposal = _cancel_proposal(rem, title="Something else")
    result = svc.approvals.submit(proposal, svc.ctx(), SESSION)
    assert isinstance(result, Deny) and result.code == "invalid_params"


def test_reminder_cancel_of_missing_reminder_denied(svc: Svc) -> None:
    svc.run(svc.submit())
    (rem,) = svc.reminders(ReminderState.SCHEDULED)
    result = svc.approvals.submit(_cancel_proposal(rem, reminder_id="B" * 26), svc.ctx(), SESSION)
    assert isinstance(result, Deny) and result.code == "not_found"


def test_reminder_cancel_fails_if_reminder_changed(svc: Svc) -> None:
    svc.run(svc.submit())
    (rem,) = svc.reminders(ReminderState.SCHEDULED)
    sub = svc.approvals.submit(_cancel_proposal(rem), svc.ctx(), SESSION)
    assert isinstance(sub, Submitted)
    svc.approve(sub)
    with svc.env.store.transaction() as tx:  # the reminder fires in the meantime
        now = svc.clock.now()
        assert tx.set_reminder_state(rem.id, ReminderState.SCHEDULED, ReminderState.DELIVERED, now)
    res = svc.execution.execute(sub.request.id, svc.ctx())
    assert res.state is S.FAILED and res.error_code == "resource_changed"
    assert svc.reminders(ReminderState.CANCELED) == []


# -- faults and restart -----------------------------------------------------------------------


class BoomError(Exception):
    pass


class FaultyCreate(ReminderCreateExecutor):
    def apply(self, tx: Tx, request: ActionRequest, now: datetime) -> None:
        super().apply(tx, request, now)
        raise BoomError()


def test_fault_inside_effect_rolls_back(tmp_path: Path) -> None:
    executors = {**default_executors(), "reminder.create": FaultyCreate()}
    s = build(make_env(tmp_path), ManualClock(T0), executors)
    sub = s.submit()
    s.approve(sub)
    res = s.execution.execute(sub.request.id, s.ctx())
    assert res.state is S.FAILED and res.error_code == "execution_error"
    assert s.reminders() == []
    with s.env.store.transaction() as tx:
        assert tx.activity_rows()[-1].event.outcome == "failed"


def test_startup_reconciliation(tmp_path: Path) -> None:
    env = make_env(tmp_path)
    clock = ManualClock(T0)
    s = build(env, clock)
    old_pending = s.submit()
    clock.advance(200)
    new_pending = s.submit("Pay rent")
    authorized = s.submit("Water plants")
    s.approve(authorized)
    lost, done = s.submit("Feed cat"), s.submit("Lock door")
    s.approve(lost)
    s.approve(done)
    done_request = s.request(done.request.id)
    with env.store.transaction() as tx:  # done: effect committed, final state update lost
        ReminderCreateExecutor().apply(tx, done_request, clock.now())
    env.store.connection.execute(
        "UPDATE action_requests SET state='executing' WHERE id IN (?, ?)",
        (lost.request.id, done.request.id),
    )

    s2 = build(reopen(env), clock)
    report = s2.execution.reconcile_on_startup()

    assert s2.state(old_pending.request.id) is S.EXPIRED
    assert s2.state(new_pending.request.id) is S.CANCELED
    assert s2.state(authorized.request.id) is S.FAILED
    assert s2.request(authorized.request.id).error_code == "interrupted"
    assert s2.state(lost.request.id) is S.UNKNOWN
    assert s2.state(done.request.id) is S.COMPLETED
    counts = (report.expired, report.canceled, report.failed, report.unknown, report.completed)
    assert counts == (1, 1, 1, 1, 1)
    assert s2.execution.reconcile_on_startup().total == 0


def test_activity_never_contains_reminder_text(svc: Svc) -> None:
    svc.run(svc.submit(f"Secret {MARKER}"))
    with svc.env.store.transaction() as tx:
        rows = tx.activity_rows()
    assert MARKER not in repr(rows)
    assert [r.event.decision for r in rows[:2]] == ["requested", "approved"]
    assert rows[-1].event.outcome == "completed" and rows[-1].event.receipt_id


# -- spoken requests ----------------------------------------------------------------------


def spoken(svc: Svc) -> Submitted:
    ctx = PolicyContext(Origin.LOCAL_VOICE, False, False, svc.clock.now(), ZONE)
    due = utc_iso(svc.clock.now() + timedelta(minutes=30))
    params = {"text": "Call the bank", "due_at_utc": due, "zone": ZONE}
    result = svc.approvals.submit(ActionProposal("reminder.create", 1, params), ctx, SESSION)
    assert isinstance(result, Submitted), result
    return result


def test_a_spoken_request_is_approved_in_the_window_and_runs(svc: Svc) -> None:
    sub = spoken(svc)
    assert svc.request(sub.request.id).origin is Origin.LOCAL_VOICE
    result = svc.run(sub)
    assert result.state is S.COMPLETED, result
    assert [r.title for r in svc.reminders()] == ["Call the bank"]


@pytest.mark.parametrize("ask", [spoken, lambda svc: svc.submit()])
@pytest.mark.parametrize("origin", [o for o in Origin if o is not Origin.LOCAL_UI])
def test_only_the_approval_window_approves(
    svc: Svc, ask: Callable[[Svc], Submitted], origin: Origin
) -> None:
    sub = ask(svc)
    ctx = PolicyContext(origin, False, False, svc.clock.now(), ZONE)
    result = svc.approvals.approve(sub.request.id, sub.request.content_digest, ctx)
    assert (result.ok, result.code) == (False, "origin_not_allowed")
    assert svc.state(sub.request.id) is S.PENDING_APPROVAL
    assert svc.reminders() == []
