"""Approval service: turns policy Offers into pending requests and records owner decisions.

An approval binds to the request's content digest, is single use and expires after 120 s on
both the wall clock and the monotonic clock, so moving the system clock back cannot extend it.
"""

from __future__ import annotations

import hmac
import math
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta

from eva.core.canonical import content_digest
from eva.core.clock import Clock
from eva.core.domain.models import (
    ActionProposal,
    ActionRequest,
    Approval,
    ApprovalMethod,
    Decision,
    Origin,
    digest_material,
)
from eva.core.domain.states import TRANSITIONS, RequestState, check_transition
from eva.core.ids import new_id
from eva.core.policy.decisions import Clarify, Deny, Offer, PolicyContext, PolicyDecision
from eva.core.policy.engine import PolicyEngine
from eva.core.policy.registry import ASKED_HERE
from eva.core.ports import Store, Tx
from eva.core.services.activity import ActivityRecorder
from eva.core.services.executors import Executor

LOCAL_TTL = timedelta(seconds=120)
# A wall clock that lands this far behind where the monotonic clock says it should be has
# been moved back; pending approvals are canceled rather than trusted.
CLOCK_TOLERANCE = timedelta(seconds=2)

P = RequestState.PENDING_APPROVAL


@dataclass(frozen=True)
class Submitted:
    request: ActionRequest


@dataclass(frozen=True)
class ApprovalResult:
    ok: bool
    code: str


class StateConflictError(RuntimeError):
    """Another change to the same request won; the transaction is rolled back."""


def request_digest(request: ActionRequest) -> bytes:
    """Recompute the digest from the stored fields of a request."""
    return content_digest(
        digest_material(
            request_id=request.id,
            session_id=request.session_id,
            origin=request.origin,
            device_id=request.device_id,
            action_type=request.action_type,
            action_version=request.action_version,
            params=request.params,
            resource_version=request.resource_version,
            destination=request.destination,
            disclosure=request.disclosure,
            cost=request.cost,
            created_at=request.created_at,
            expires_at=request.expires_at,
        )
    )


def digest_matches(request: ActionRequest, seen: bytes) -> bool:
    """True only if the stored fields still hash to the stored digest and the owner saw it."""
    intact = hmac.compare_digest(request_digest(request), request.content_digest)
    return intact and hmac.compare_digest(seen, request.content_digest)


def move(
    tx: Tx,
    request: ActionRequest,
    target: RequestState,
    *,
    version: int | None = None,
    closed_at: datetime | None = None,
    outcome_code: str | None = None,
    error_code: str | None = None,
    receipt_id: str | None = None,
) -> int:
    """Checked, compare-and-set state change. Returns the new state version."""
    expected = request.state_version if version is None else version
    if not tx.update_request(
        request.id,
        expected,
        target,
        closed_at=closed_at,
        outcome_code=outcome_code,
        error_code=error_code,
        receipt_id=receipt_id,
    ):
        raise StateConflictError(request.id)
    return expected + 1


class ApprovalService:
    def __init__(
        self,
        store: Store,
        clock: Clock,
        policy: PolicyEngine,
        recorder: ActivityRecorder,
        device_id: str,
        executors: Mapping[str, Executor],
        *,
        ttl: timedelta = LOCAL_TTL,
        demo: bool = False,
    ) -> None:
        """``demo``: this folder is a demo folder, where approving needs no proof."""
        self._store = store
        self._clock = clock
        self._policy = policy
        self._recorder = recorder
        self._device_id = device_id
        self._executors = executors
        self._ttl = ttl
        self._demo = demo
        self._deadlines: dict[str, float] = {}  # request id -> monotonic deadline
        self._wall_ref = clock.now()
        self._mono_ref = clock.monotonic()

    # -- creating requests ----------------------------------------------------------------

    def look(self, proposal: ActionProposal, ctx: PolicyContext) -> PolicyDecision:
        """What would be decided, without asking for anything or writing anything down."""
        return self._policy.evaluate(proposal, ctx)

    def submit(
        self, proposal: ActionProposal, ctx: PolicyContext, session_id: str
    ) -> Submitted | Deny | Clarify:
        decision = self._policy.evaluate(proposal, ctx)
        if isinstance(decision, Clarify):
            return decision
        now, mono = self._clock.now(), self._clock.monotonic()
        with self._store.transaction() as tx:
            if isinstance(decision, Deny):
                self._record_refusal(tx, now, proposal.action_type, decision.code)
                return decision
            executor = self._executors.get(decision.action_type)
            if executor is None:
                refusal = Deny("unknown_action", "Eva doesn't know how to do that.")
                self._record_refusal(tx, now, proposal.action_type, refusal.code)
                return refusal
            prepared = executor.prepare(tx, decision.params)
            if isinstance(prepared, Deny):
                self._record_refusal(tx, now, proposal.action_type, prepared.code)
                return prepared
            request = self._new_request(decision, ctx, session_id, prepared, now)
            tx.insert_request(request)
            self._recorder.record(
                tx, now, "action", action_type=request.action_type, decision="requested"
            )
        self._deadlines[request.id] = mono + self._ttl.total_seconds()
        return Submitted(request)

    def _new_request(
        self,
        offer: Offer,
        ctx: PolicyContext,
        session_id: str,
        resource_version: str | None,
        now: datetime,
    ) -> ActionRequest:
        request_id = new_id()
        expires = now + self._ttl
        material = digest_material(
            request_id=request_id,
            session_id=session_id,
            origin=ctx.origin,
            device_id=self._device_id,
            action_type=offer.action_type,
            action_version=offer.action_version,
            params=offer.params,
            resource_version=resource_version,
            destination=offer.destination,
            disclosure=offer.disclosure,
            cost=offer.cost,
            created_at=now,
            expires_at=expires,
        )
        return ActionRequest(
            id=request_id,
            session_id=session_id,
            origin=ctx.origin,
            device_id=self._device_id,
            action_type=offer.action_type,
            action_version=offer.action_version,
            params=dict(offer.params),
            resource_version=resource_version,
            destination=offer.destination,
            disclosure=offer.disclosure,
            cost=offer.cost,
            content_digest=content_digest(material),
            preview=offer.preview,
            state=P,
            state_version=0,
            created_at=now,
            expires_at=expires,
        )

    def _record_refusal(self, tx: Tx, now: datetime, action_type: str, code: str) -> None:
        # The proposed action type is untrusted text: only a registered name is recorded.
        label = self._policy.activity_label(action_type)
        self._recorder.record(
            tx, now, "policy", action_type=label, decision="denied", error_code=code
        )

    # -- owner decisions -------------------------------------------------------------------

    def approve(
        self,
        request_id: str,
        digest_seen: bytes,
        ctx: PolicyContext,
        *,
        evidence: bytes | None = None,
    ) -> ApprovalResult:
        """``evidence`` is what the identity service returned for exactly this request. Without
        it nothing is approved, except in a demo folder."""
        if evidence is None and not self._demo:
            return ApprovalResult(False, "not_verified")
        now, mono = self._clock.now(), self._clock.monotonic()
        with self._store.transaction() as tx:
            request = tx.get_request(request_id)
            if request is None:
                return ApprovalResult(False, "not_found")
            if request.state is not P:
                return ApprovalResult(False, self._closed_code(tx, request_id))
            if self._expired(request, now, mono):
                self._close(tx, request, RequestState.EXPIRED, now, "expired", None)
                return ApprovalResult(False, "expired")
            # Only the approval window approves, and only what was asked for at this PC.
            if ctx.origin is not Origin.LOCAL_UI or request.origin not in ASKED_HERE:
                return ApprovalResult(False, "origin_not_allowed")
            if ctx.paused or ctx.locked or ctx.needs_setup:
                code = "paused" if ctx.paused else "locked" if ctx.locked else "setup_needed"
                return ApprovalResult(False, code)
            if not digest_matches(request, digest_seen):
                self._close(tx, request, RequestState.CANCELED, now, "canceled", "digest_mismatch")
                return ApprovalResult(False, "digest_mismatch")
            approval = Approval(
                request_id,
                Decision.APPROVE,
                ApprovalMethod.LOCAL_DEMO if evidence is None else ApprovalMethod.WINDOWS_HELLO,
                self._device_id,
                digest_seen,
                now,
                evidence,
            )
            if not tx.insert_approval(approval):
                return ApprovalResult(False, "already_decided")
            check_transition(request.state, RequestState.AUTHORIZED)
            move(tx, request, RequestState.AUTHORIZED)
            self._recorder.record(
                tx, now, "action", action_type=request.action_type, decision="approved"
            )
        self._deadlines.pop(request_id, None)
        return ApprovalResult(True, "approved")

    def deny(self, request_id: str) -> ApprovalResult:
        now, mono = self._clock.now(), self._clock.monotonic()
        with self._store.transaction() as tx:
            request = tx.get_request(request_id)
            if request is None:
                return ApprovalResult(False, "not_found")
            if request.state is not P:
                return ApprovalResult(False, self._closed_code(tx, request_id))
            if self._expired(request, now, mono):
                self._close(tx, request, RequestState.EXPIRED, now, "expired", None)
                return ApprovalResult(False, "expired")
            approval = Approval(
                request_id,
                Decision.DENY,
                ApprovalMethod.NONE,
                self._device_id,
                request.content_digest,
                now,
            )
            if not tx.insert_approval(approval):
                return ApprovalResult(False, "already_decided")
            self._close(tx, request, RequestState.DENIED, now, "denied", None)
        self._deadlines.pop(request_id, None)
        return ApprovalResult(True, "denied")

    def cancel(self, request_id: str, code: str) -> bool:
        """Cancel a request that has not started executing. False if it can't be canceled."""
        now = self._clock.now()
        with self._store.transaction() as tx:
            request = tx.get_request(request_id)
            if request is None or RequestState.CANCELED not in TRANSITIONS[request.state]:
                return False
            self._close(tx, request, RequestState.CANCELED, now, "canceled", code)
        self._deadlines.pop(request_id, None)
        return True

    def cancel_all_pending(self, code: str) -> int:
        """Cancel every request waiting for approval or for execution (pause, stop, clock)."""
        now = self._clock.now()
        with self._store.transaction() as tx:
            open_requests = tx.requests_in_states([P, RequestState.AUTHORIZED])
            for request in open_requests:
                self._close(tx, request, RequestState.CANCELED, now, "canceled", code)
        for request in open_requests:
            self._deadlines.pop(request.id, None)
        return len(open_requests)

    def expire_due(self) -> int:
        now, mono = self._clock.now(), self._clock.monotonic()
        with self._store.transaction() as tx:
            due = [r for r in tx.requests_in_states([P]) if self._expired(r, now, mono)]
            for request in due:
                self._close(tx, request, RequestState.EXPIRED, now, "expired", None)
        for request in due:
            self._deadlines.pop(request.id, None)
        return len(due)

    def check_clock(self) -> int:
        """Detect a backwards wall-clock change since the last check; cancel pending if so."""
        now, mono = self._clock.now(), self._clock.monotonic()
        expected = self._wall_ref + timedelta(seconds=mono - self._mono_ref)
        self._wall_ref, self._mono_ref = now, mono
        if now < expected - CLOCK_TOLERANCE:
            return self.cancel_all_pending("clock_changed")
        return 0

    def seconds_left(self, request: ActionRequest) -> int:
        """Whole seconds before the approval window closes, by the stricter of both clocks."""
        deadline = self._deadlines.get(request.id)
        if request.state is not P or deadline is None:
            return 0
        now, mono = self._clock.now(), self._clock.monotonic()
        left = min(deadline - mono, (request.expires_at - now).total_seconds())
        return max(0, math.ceil(left))

    def pending(self) -> list[ActionRequest]:
        with self._store.transaction() as tx:
            return tx.requests_in_states([P])

    def get(self, request_id: str) -> ActionRequest | None:
        with self._store.transaction() as tx:
            return tx.get_request(request_id)

    # -- helpers ---------------------------------------------------------------------------

    def _expired(self, request: ActionRequest, now: datetime, mono: float) -> bool:
        deadline = self._deadlines.get(request.id)
        # No monotonic deadline means the request predates this process: never trust it.
        return deadline is None or mono >= deadline or now >= request.expires_at

    @staticmethod
    def _closed_code(tx: Tx, request_id: str) -> str:
        return "already_decided" if tx.get_approval(request_id) is not None else "not_pending"

    def _close(
        self,
        tx: Tx,
        request: ActionRequest,
        target: RequestState,
        now: datetime,
        decision: str,
        code: str | None,
    ) -> None:
        check_transition(request.state, target)
        move(tx, request, target, closed_at=now, error_code=code)
        self._recorder.record(
            tx, now, "action", action_type=request.action_type, decision=decision, error_code=code
        )
