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

DEMO_CHECK = Capability(
    "approvals",
    "Approval check",
    _DEMO,
    "Demo: synthetic data only, no real authentication. Anyone can approve and unlock.",
)
HELLO_CHECK = Capability(
    "approvals", "Approval check", _ON, "Windows Hello, once for every approval, unlock and resume."
)
HELLO_MISSING = Capability(
    "approvals",
    "Approval check",
    _OFF,
    "Windows Hello is not fully set up, so parts of Eva stay closed.",
)


def capabilities(*, demo: bool, verified: bool) -> tuple[Capability, ...]:
    check = DEMO_CHECK if demo else HELLO_CHECK if verified else HELLO_MISSING
    return tuple(check if c.key == "approvals" else c for c in _CAPABILITIES)


_CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        "typed_chat", "Typed requests", _ON, "Rule-based. There is no AI model in this build."
    ),
    Capability(
        "reminders", "One-time reminders", _ON, "Shown in Eva on this PC while Eva is running."
    ),
    Capability("translation", "Translation", _DEMO, "A few sample phrases only. Not a translator."),
    DEMO_CHECK,
    Capability("local_model", "Local AI model", _NA, "Planned for milestone E2."),
    Capability(
        "voice",
        "Voice and wake word",
        _NA,
        "Planned for E1b. This version never uses the microphone.",
    ),
    Capability("camera", "Camera", _NA, "This version never uses the camera."),
    Capability("screen", "Screen reading", _NA, "This version never reads the screen."),
    Capability("files", "Personal files", _NA, "This version never opens your documents."),
    Capability("phone", "Phone companion", _NA, "Planned for milestone E3."),
    Capability("calls", "Phone calls", _NA, "Planned for a later milestone."),
    Capability("cloud_ai", "Cloud AI", _OFF, "Off. Eva never sends requests to a hosted model."),
    Capability("company_data", "Company data", _OFF, "Excluded from personal Eva."),
)
