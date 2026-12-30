"""Action registry: deny by default. Only registered, offerable action types can reach approval."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from eva.core.domain.models import JsonValue, Origin
from eva.core.policy import apps, files, message, pc, reminders, web
from eva.core.policy.decisions import Clarify, Deny, Offer, PolicyContext

type Validator = Callable[[Mapping[str, JsonValue], PolicyContext], Offer | Deny | Clarify]


class Availability(StrEnum):
    OFFERABLE = "offerable"
    DENIED = "denied"


@dataclass(frozen=True)
class ActionSpec:
    action_type: str
    version: int
    availability: Availability
    deny_code: str = ""
    reason: str = ""
    allowed_origins: frozenset[Origin] = frozenset({Origin.LOCAL_UI})
    validate: Validator | None = None


# Speaking to Eva can ask for an action, exactly like typing. Neither can approve one.
ASKED_HERE = frozenset({Origin.LOCAL_UI, Origin.LOCAL_VOICE})


class Registry:
    def __init__(self, specs: Iterable[ActionSpec], denied_prefixes: Iterable[ActionSpec]) -> None:
        self._exact = {s.action_type: s for s in specs}
        # Longest prefix first so "settings.permission." wins over a hypothetical "settings.".
        self._prefixes = sorted(denied_prefixes, key=lambda s: len(s.action_type), reverse=True)

    def lookup(self, action_type: str) -> ActionSpec | None:
        spec = self._exact.get(action_type)
        if spec is not None:
            return spec
        for prefix in self._prefixes:
            if action_type == prefix.action_type.rstrip(".") or action_type.startswith(
                prefix.action_type
            ):
                return prefix
        return None

    def offerable_types(self) -> list[str]:
        return sorted(t for t, s in self._exact.items() if s.availability is Availability.OFFERABLE)


NOT_AVAILABLE = "This is not available in this build of Eva."
LOCAL_ONLY = "Use Eva's privacy controls on this PC. Requests cannot change permissions or data."


def _denied(prefix: str, code: str, reason: str) -> ActionSpec:
    return ActionSpec(prefix, 0, Availability.DENIED, code, reason)


def default_registry() -> Registry:
    """Reminders, programs, small controls of this PC, web pages, and changing a workspace file."""
    offerable = [
        ActionSpec(
            "reminder.create",
            1,
            Availability.OFFERABLE,
            allowed_origins=ASKED_HERE,
            validate=reminders.validate_create,
        ),
        ActionSpec(
            "reminder.cancel",
            1,
            Availability.OFFERABLE,
            allowed_origins=ASKED_HERE,
            validate=reminders.validate_cancel,
        ),
        ActionSpec(
            "app.open",
            1,
            Availability.OFFERABLE,
            allowed_origins=ASKED_HERE,
            validate=apps.validate_open,
        ),
        ActionSpec(
            "pc.control",
            1,
            Availability.OFFERABLE,
            allowed_origins=ASKED_HERE,
            validate=pc.validate_pc,
        ),
        ActionSpec(
            "web.open",
            1,
            Availability.OFFERABLE,
            allowed_origins=ASKED_HERE,
            validate=web.validate_web,
        ),
        ActionSpec(
            "message.open_chat",
            1,
            Availability.OFFERABLE,
            allowed_origins=ASKED_HERE,
            validate=message.validate_chat,
        ),
        ActionSpec(
            "mail.compose",
            1,
            Availability.OFFERABLE,
            allowed_origins=ASKED_HERE,
            validate=message.validate_mail,
        ),
        # Only from the comparison on screen: a spoken or typed sentence can't ask for it.
        ActionSpec("file.change", 1, Availability.OFFERABLE, validate=files.validate_change),
    ]
    denied = [
        _denied(
            "cloud.", "cloud_route", "Cloud AI is off. Eva never falls back to a hosted model."
        ),
        _denied("company.", "company_context", "Company data is excluded from personal Eva."),
        *(
            _denied(p, "not_available", NOT_AVAILABLE)
            for p in (
                "sync.",
                "app.",
                "file.",
                "screen.",
                "audio.",
                "contacts.",
                "message.",
                "mail.",
                "call.",
                "network.",
                "booking.",
            )
        ),
        *(
            _denied(p, "local_controls_only", LOCAL_ONLY)
            for p in ("settings.permission.", "data.delete", "software.install")
        ),
    ]
    return Registry(offerable, denied)
