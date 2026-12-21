"""What this build can and cannot do, stated plainly for the privacy panel."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class CapabilityState(StrEnum):
    ON = "on"
    DEMO = "demo"  # present but limited, and labelled as such wherever it appears
    OFF = "off"  # exists as a concept but is switched off by design
    UNAVAILABLE = "unavailable"  # not built yet


@dataclass(frozen=True)
class Capability:
    key: str
    name: str
    state: CapabilityState
    detail: str


_ON, _DEMO, _OFF, _NA = (
    CapabilityState.ON,
    CapabilityState.DEMO,
    CapabilityState.OFF,
    CapabilityState.UNAVAILABLE,
)

E0_CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        "typed_chat", "Typed requests", _ON, "Rule-based. There is no AI model in this build."
    ),
    Capability(
        "reminders", "One-time reminders", _ON, "Shown in Eva on this PC while Eva is running."
    ),
    Capability("translation", "Translation", _DEMO, "A few sample phrases only. Not a translator."),
    Capability(
        "approvals",
        "Approval check",
        _DEMO,
        "Demo confirmation. Windows Hello verification comes in milestone E1.",
    ),
    Capability("local_model", "Local AI model", _NA, "Planned for milestone E1."),
    Capability(
        "voice", "Voice and wake word", _NA, "Planned for E1. Eva never uses the microphone in E0."
    ),
    Capability("camera", "Camera", _NA, "Eva never uses the camera in E0."),
    Capability("screen", "Screen reading", _NA, "Eva never reads or captures the screen in E0."),
    Capability("files", "Personal files", _NA, "Eva never opens your documents in E0."),
    Capability("phone", "Phone companion", _NA, "Planned for milestone E3."),
    Capability("calls", "Phone calls", _NA, "Planned for a later milestone."),
    Capability("cloud_ai", "Cloud AI", _OFF, "Off. Eva never sends requests to a hosted model."),
    Capability("company_data", "Company data", _OFF, "Excluded from personal Eva."),
)
