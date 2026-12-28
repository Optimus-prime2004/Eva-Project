"""Execution: runs an authorized request once, and reconciles interrupted work at startup.

All checks, the approval's consumption, the effect and the COMPLETED state happen in one
transaction. Any failure rolls the effect back and records FAILED in a second transaction.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime

from eva.core.clock import Clock
from eva.core.domain.models import ActionProposal, ActionRequest, Approval, Decision
from eva.core.domain.states import TERMINAL, RequestState, check_transition
from eva.core.ids import receipt_id
from eva.core.policy.decisions import Clarify, Deny, PolicyContext
from eva.core.policy.engine import PolicyEngine
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.approvals import digest_matches, move
from eva.core.services.executors import (
    Executor,
    ReminderCancelExecutor,
    ReminderCreateExecutor,
    default_executors,
    reminder_resource_version,
)

__all__ = [
    "ExecutionResult",
    "ExecutionService",
    "Executor",
    "ReconcileReport",
    "ReminderCancelExecutor",
    "ReminderCreateExecutor",
    "RequestNotFoundError",
    "default_executors",
    "reminder_resource_version",
]

_log = logging.getLogger("eva.core.execution")

S = RequestState


@dataclass(frozen=True)
class ExecutionResult:
    state: RequestState
    receipt_id: str | None = None
    error_code: str | None = None


@dataclass(frozen=True)
class ReconcileReport:
    expired: int = 0
    canceled: int = 0
    failed: int = 0
    unknown: int = 0
    completed: int = 0

    @property
    def total(self) -> int:
        return self.expired + self.canceled + self.failed + self.unknown + self.completed


class RequestNotFoundError(LookupError):
    pass


class _CheckFailedError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class ExecutionService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        policy: PolicyEngine,
        recorder: ActivityRecorder,
        executors: Mapping[str, Executor],
        *,
        authentic: Callable[[Approval, ActionRequest], bool],
    ) -> None:
        """``authentic`` checks an approval's stored evidence again just before it is used."""
        self._authentic = authentic
        self._store = store
        self._clock = clock
        self._policy = policy
        self._recorder = recorder
        self._executors = executors
        self._done_outside = False

    def execute(self, request_id: str, ctx: PolicyContext) -> ExecutionResult:
        now = self._clock.now()
        self._done_outside = False
        try:
            with self._store.transaction() as tx:
                return self._run(tx, request_id, ctx, now)
        except RequestNotFoundError:
            raise
        except _CheckFailedError as failed:
            code = failed.code
        except Exception as exc:  # any fault inside the effect: rolled back, fail closed
            _log.error("execution_error", extra={"error_type": type(exc).__name__})
            # A program that started or a file that was written can't be rolled back.
            code = "outcome_unknown" if self._done_outside else "execution_error"
        return self._fail(request_id, code, now)

    def _run(self, tx: Tx, request_id: str, ctx: PolicyContext, now: datetime) -> ExecutionResult:
        request = tx.get_request(request_id)
        if request is None:
            raise RequestNotFoundError(request_id)
        if request.state is not S.AUTHORIZED:
            return _settled(request)
        approval = tx.get_approval(request.id)
        if (
            approval is None
            or approval.decision is not Decision.APPROVE
            or approval.consumed_at is not None
        ):
            raise _CheckFailedError("not_authorized")
        if not digest_matches(request, approval.digest_seen):
            raise _CheckFailedError("digest_mismatch")
        if not self._authentic(approval, request):
            raise _CheckFailedError("not_verified")
        executor = self._executors.get(request.action_type)
        if executor is None:
            raise _CheckFailedError("unknown_action")
        proposal = ActionProposal(request.action_type, request.action_version, request.params)
        decision = self._policy.evaluate(proposal, ctx)
        if isinstance(decision, Deny):
            raise _CheckFailedError(decision.code)
        if (code := executor.precondition(tx, request, now)) is not None:
            raise _CheckFailedError(code)
        if isinstance(decision, Clarify):
            raise _CheckFailedError("needs_clarification")
        if not tx.consume_approval(request.id, now):
            raise _CheckFailedError("not_authorized")

        check_transition(S.AUTHORIZED, S.EXECUTING)
        version = move(tx, request, S.EXECUTING)
        executor.apply(tx, request, now)
        self._done_outside = executor.external
        receipt = receipt_id()
        check_transition(S.EXECUTING, S.COMPLETED)
        move(tx, request, S.COMPLETED, version=version, closed_at=now, outcome_code="completed",
             receipt_id=receipt)  # fmt: skip
        self._recorder.record(
            tx, now, "action", action_type=request.action_type, outcome="completed",
            receipt_id=receipt,
        )  # fmt: skip
        return ExecutionResult(S.COMPLETED, receipt)

    def _fail(self, request_id: str, code: str, now: datetime) -> ExecutionResult:
        with self._store.transaction() as tx:
            request = tx.get_request(request_id)
            if request is None:
                raise RequestNotFoundError(request_id)
            if request.state is not S.AUTHORIZED:
                return _settled(request)
            tx.consume_approval(request.id, now)
            self._finish_failed(tx, request, code, now)
        return ExecutionResult(S.FAILED, None, code)

    def _finish_failed(self, tx: Tx, request: ActionRequest, code: str, now: datetime) -> None:
        check_transition(request.state, S.FAILED)
        move(tx, request, S.FAILED, closed_at=now, outcome_code="failed", error_code=code)
        self._recorder.record(
            tx, now, "action", action_type=request.action_type, outcome="failed", error_code=code
        )

    # -- startup -----------------------------------------------------------------------------

    def reconcile_on_startup(self) -> ReconcileReport:
        """Settle requests left open by a previous run. Nothing is retried automatically."""
        now = self._clock.now()
        counts = {"expired": 0, "canceled": 0, "failed": 0, "unknown": 0, "completed": 0}
        with self._store.transaction() as tx:
            for request in tx.requests_in_states([S.PENDING_APPROVAL]):
                # The approval window did not survive the restart: nothing pending is trusted.
                if now >= request.expires_at:
                    self._close(tx, request, S.EXPIRED, now, decision="expired")
                    counts["expired"] += 1
                else:
                    self._close(tx, request, S.CANCELED, now, decision="canceled",
                                code="restarted")  # fmt: skip
                    counts["canceled"] += 1
            for request in tx.requests_in_states([S.AUTHORIZED]):
                tx.consume_approval(request.id, now)
                self._finish_failed(tx, request, "interrupted", now)
                counts["failed"] += 1
            for request in tx.requests_in_states([S.EXECUTING, S.UNKNOWN]):
                executor = self._executors.get(request.action_type)
                if executor is not None and executor.effect_exists(tx, request):
                    receipt = receipt_id()
                    check_transition(request.state, S.COMPLETED)
                    move(tx, request, S.COMPLETED, closed_at=now, outcome_code="completed",
                         receipt_id=receipt)  # fmt: skip
                    self._recorder.record(
                        tx, now, "action", action_type=request.action_type,
                        outcome="completed", receipt_id=receipt,
                    )  # fmt: skip
                    counts["completed"] += 1
                elif request.state is S.EXECUTING:
                    check_transition(request.state, S.UNKNOWN)
                    move(tx, request, S.UNKNOWN, outcome_code="unknown",
                         error_code="interrupted")  # fmt: skip
                    self._recorder.record(
                        tx, now, "action", action_type=request.action_type, outcome="unknown",
                        error_code="interrupted",
                    )  # fmt: skip
                    counts["unknown"] += 1
        return ReconcileReport(**counts)

    def _close(
        self,
        tx: Tx,
        request: ActionRequest,
        target: RequestState,
        now: datetime,
        *,
        decision: str,
        code: str | None = None,
    ) -> None:
        check_transition(request.state, target)
        move(tx, request, target, closed_at=now, error_code=code)
        self._recorder.record(
            tx, now, "action", action_type=request.action_type, decision=decision, error_code=code
        )


def _settled(request: ActionRequest) -> ExecutionResult:
    """Result for a request this call will not run: report its state, change nothing."""
    if request.state in TERMINAL:
        return ExecutionResult(request.state, request.receipt_id, request.error_code)
    if request.state in (S.EXECUTING, S.UNKNOWN):
        return ExecutionResult(request.state, None, "outcome_unknown")
    return ExecutionResult(request.state, None, "not_authorized")
