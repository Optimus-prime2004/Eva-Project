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


def capabilities(
    *,
    demo: bool,
    verified: bool,
    model: str | None = None,
    microphone: bool = False,
    workspaces: bool = False,
    screen: bool = False,
    programs: bool = False,
) -> tuple[Capability, ...]:
    """``model``: the local AI model the owner chose, if any."""
    now = {"approvals": DEMO_CHECK if demo else HELLO_CHECK if verified else HELLO_MISSING}
    if model is not None:
        now["local_model"] = Capability(
            "local_model", "Local AI model", _ON, f"{model}, run by Ollama on this PC."
        )
        now["translation"] = Capability(
            "translation", "Translation", _ON, "By the local AI model. It can be wrong."
        )
    if microphone:
        now["voice"] = Capability(
            "voice", "Push to talk", _ON, "The microphone is open only while you hold Talk."
        )
    if workspaces:
        now["files"] = Capability(
            "files",
            "Workspace files",
            _ON,
            "In folders you opened to Eva. It reads the files you choose, and changes one only "
            "when you approve every changed line.",
        )
    if screen:
        now["screen"] = Capability(
            "screen",
            "Reading the screen",
            _ON,
            "Only the part you pick, each time you pick it. The picture is never kept.",
        )
    if programs:
        now["apps"] = Capability(
            "apps", "Opening programs", _ON, "Only programs on Eva's list, each time you approve."
        )
    return tuple(now.get(c.key, c) for c in _CAPABILITIES)


_CAPABILITIES: tuple[Capability, ...] = (
    Capability(
        "typed_chat", "Typed requests", _ON, "Commands and reminders are read by fixed rules."
    ),
    Capability(
        "reminders", "One-time reminders", _ON, "Shown in Eva on this PC while Eva is running."
    ),
    Capability(
        "planner",
        "Notes, tasks and calendar",
        _ON,
        "Encrypted on this PC. Nothing is added unless you press Save.",
    ),
    Capability("translation", "Translation", _DEMO, "A few sample phrases only. Not a translator."),
    DEMO_CHECK,
    Capability("local_model", "Local AI model", _OFF, "Off until you choose one in Settings."),
    Capability(
        "voice",
        "Push to talk",
        _OFF,
        "Off. Eva doesn't use the microphone until you switch this on.",
    ),
    Capability("wake_word", "Wake word and clap", _NA, "Not built. Eva never listens by itself."),
    Capability("camera", "Camera", _NA, "This version never uses the camera."),
    Capability(
        "screen",
        "Reading the screen",
        _OFF,
        "Off. When it is on, Eva reads only a part you pick yourself.",
    ),
    Capability(
        "files", "Workspace files", _OFF, "Off until you open a folder to Eva in Workspaces."
    ),
    Capability("phone", "Phone companion", _NA, "Planned for milestone E3."),
    Capability("calls", "Phone calls", _NA, "Planned for a later milestone."),
    Capability("cloud_ai", "Cloud AI", _OFF, "Off. Eva never sends requests to a hosted model."),
    Capability(
        "company_data", "Company data", _OFF, "Only in a Workspace folder you opened, on this PC."
    ),
)
