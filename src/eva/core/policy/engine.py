"""Deterministic policy service (ARCHITECTURE.md §6.3). Runs outside any AI component."""

from __future__ import annotations

from eva.core.domain.models import ActionProposal, Origin
from eva.core.policy.decisions import Clarify, Deny, Offer, PolicyContext, PolicyDecision
from eva.core.policy.registry import Availability, Registry

# Origins accepted at all in this build. Each later milestone adds its origin explicitly.
ENABLED_ORIGINS = frozenset({Origin.LOCAL_UI, Origin.LOCAL_VOICE})
KNOWN_MARKERS = frozenset({"company_context"})
KNOWN_DATA_CLASSES = frozenset({"personal", "work"})


class PolicyEngine:
    def __init__(self, registry: Registry) -> None:
        self._registry = registry

    def evaluate(self, proposal: ActionProposal, ctx: PolicyContext) -> PolicyDecision:
        # 1. Origin and session.
        if ctx.origin not in ENABLED_ORIGINS:
            return Deny("origin_not_allowed", "Requests from this source are not accepted yet.")
        # 2. Global state.
        if ctx.paused:
            return Deny("paused", "Eva is paused. Resume from the pause control to continue.")
        if ctx.locked:
            return Deny("locked", "Eva is locked.")
        if ctx.needs_setup:
            return Deny(
                "setup_needed",
                "Set up Windows Hello first, so Eva can check that it is you. Choose Set up "
                "Windows Hello at the top of the window.",
            )
        # 3. Deployment profile: company data and cloud routes are excluded from personal Eva.
        profile = self._profile_rule(proposal)
        if profile is not None:
            return profile
        # 4. Registry.
        spec = self._registry.lookup(proposal.action_type)
        if spec is None:
            return Deny("unknown_action", "Eva doesn't know how to do that.")
        if spec.availability is not Availability.OFFERABLE or spec.validate is None:
            return Deny(spec.deny_code, spec.reason)
        if ctx.origin not in spec.allowed_origins:
            return Deny("origin_not_allowed", "This action can't be requested from here.")
        if proposal.action_version != spec.version:
            return Deny("unsupported_version", "This version of the action is not supported.")
        # 5–6. Parameters and ambiguity.
        decision = spec.validate(proposal.params, ctx)
        if not isinstance(decision, Offer):
            return decision
        # 7. Disclosure and cost: nothing may leave the PC and spending is disabled in E0.
        if decision.disclosure:
            return Deny("disclosure_not_allowed", "Sharing data outside this PC is not available.")
        if decision.cost is not None:
            return Deny("spending_disabled", "Spending is disabled.")
        # 8. Offer, never allow.
        return decision

    def activity_label(self, action_type: str) -> str:
        """A safe name for the activity log: the registered name or family, never raw input."""
        spec = self._registry.lookup(action_type)
        return "unrecognised" if spec is None else spec.action_type.rstrip(".")

    @staticmethod
    def _profile_rule(proposal: ActionProposal) -> Deny | None:
        if not proposal.markers <= KNOWN_MARKERS or not proposal.data_classes <= KNOWN_DATA_CLASSES:
            return Deny("invalid_params", "Unrecognised request context.")
        if "company_context" in proposal.markers:
            return Deny("company_context", "Company data is excluded from personal Eva.")
        if "work" in proposal.data_classes:
            if proposal.action_type.startswith("sync."):
                return Deny("work_data_sync", "Work data is never synced to personal devices.")
            return Deny("company_context", "Company data is excluded from personal Eva.")
        if proposal.route != "local" or proposal.action_type.startswith("cloud."):
            return Deny("cloud_route", "Cloud AI is off. Eva never falls back to a hosted model.")
        return None


__all__ = ["Clarify", "Deny", "Offer", "PolicyContext", "PolicyEngine"]
