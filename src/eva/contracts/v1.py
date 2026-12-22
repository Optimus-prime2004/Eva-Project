"""Boundary contracts, version 1 (pydantic). Strict, closed shapes for data crossing a boundary.

In E0 everything runs in one process, so nothing crosses a process boundary yet. These models
fix the wire shapes for the E1 model worker and the E3 phone companion, and the tests check
that real core data fits them. The core never imports this module.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, StrictStr

_CODE = r"^[a-z][a-z0-9_.]{0,63}$"
_ID = r"^[A-Z2-7]{26}$"
_UTC = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$"

Code = Annotated[str, Field(pattern=_CODE)]
Identifier = Annotated[str, Field(pattern=_ID)]
UtcTimestamp = Annotated[str, Field(pattern=_UTC)]
ParamKey = Annotated[str, Field(min_length=1, max_length=64)]
ParamValue = StrictStr | StrictInt | StrictBool | None


class _Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ProposalV1(_Contract):
    """What an interpreter or a model may suggest. It carries no authority."""

    action_type: Code
    action_version: int = Field(ge=1, le=1000)
    params: dict[ParamKey, ParamValue] = Field(max_length=32)
    markers: list[Code] = Field(default_factory=list, max_length=8)
    data_classes: list[Code] = Field(default_factory=list, max_length=8)
    route: Literal["local", "cloud"] = "local"


class PreviewV1(_Contract):
    title: str = Field(min_length=1, max_length=80)
    rows: list[tuple[str, str]] = Field(max_length=16)
    note: str | None = Field(default=None, max_length=300)


class ApprovalDecisionV1(_Contract):
    request_id: Identifier
    decision: Literal["approve", "deny"]
    method: Literal["local_demo", "windows_hello", "android_keystore", "none"]
    digest_seen: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    decided_at: UtcTimestamp


class ActivityEventV1(_Contract):
    ts: UtcTimestamp
    device_id: Identifier
    category: Literal["action", "policy", "reminder", "security", "system"]
    action_type: Code | None = None
    decision: Literal["requested", "approved", "denied", "expired", "canceled"] | None = None
    outcome: Literal["completed", "failed", "unknown", "delivered", "late", "missed"] | None = None
    receipt_id: Annotated[str, Field(pattern=r"^R-[A-Z2-7]{8}$")] | None = None
    error_code: Code | None = None


class CapabilityV1(_Contract):
    key: Code
    name: str = Field(min_length=1, max_length=60)
    state: Literal["on", "demo", "off", "unavailable"]
    detail: str = Field(max_length=200)


CONTRACTS: dict[str, type[_Contract]] = {
    "proposal": ProposalV1,
    "preview": PreviewV1,
    "approval_decision": ApprovalDecisionV1,
    "activity_event": ActivityEventV1,
    "capability": CapabilityV1,
}


def export_schemas() -> dict[str, dict[str, Any]]:
    return {name: model.model_json_schema() for name, model in CONTRACTS.items()}
