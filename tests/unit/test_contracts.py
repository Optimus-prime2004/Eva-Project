"""Boundary contracts (v1): checked-in schemas match the code, and real core data validates."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from eva.contracts.v1 import ActivityEventV1, CapabilityV1, ProposalV1, export_schemas
from eva.core.audit.events import ActivityEvent
from eva.core.capabilities import capabilities
from tests.helpers import T0

SCHEMA_DIR = Path(__file__).resolve().parents[2] / "contracts" / "v1"


def test_checked_in_schemas_match_export() -> None:
    exported = export_schemas()
    files = {p.name.removesuffix(".schema.json"): p for p in SCHEMA_DIR.glob("*.schema.json")}
    assert set(files) == set(exported), "run: python scripts/export_contracts.py"
    for name, schema in exported.items():
        on_disk = json.loads(files[name].read_text(encoding="utf-8"))
        assert on_disk == schema, f"{name} drifted; run scripts/export_contracts.py"


def test_core_activity_events_validate() -> None:
    event = ActivityEvent(T0, "D" * 26, "action", "reminder.create", None, "completed",
                          "R-ABCDEFGH", None)  # fmt: skip
    ActivityEventV1.model_validate(event.to_record())


def test_activity_contract_rejects_free_text() -> None:
    record = ActivityEvent(T0, "D" * 26, "action").to_record()
    with pytest.raises(ValidationError):
        ActivityEventV1.model_validate({**record, "error_code": "Call the bank"})
    with pytest.raises(ValidationError):
        ActivityEventV1.model_validate({**record, "note": "anything"})


def test_capabilities_validate() -> None:
    for capability in capabilities(demo=True, verified=False):
        CapabilityV1.model_validate(
            {
                "key": capability.key,
                "name": capability.name,
                "state": capability.state.value,
                "detail": capability.detail,
            }
        )


@pytest.mark.parametrize(
    "params",
    [{"text": 1.5}, {"text": {"nested": "x"}}, {"": "x"}],
)
def test_proposal_contract_is_strict(params: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ProposalV1.model_validate({"action_type": "reminder.create", "action_version": 1,
                                   "params": params})  # fmt: skip


def test_proposal_contract_accepts_reminder() -> None:
    ProposalV1.model_validate(
        {
            "action_type": "reminder.create",
            "action_version": 1,
            "params": {
                "text": "Call the bank",
                "due_at_utc": "2026-12-21T11:30:00.000000Z",
                "zone": "Asia/Kolkata",
            },
        }
    )
