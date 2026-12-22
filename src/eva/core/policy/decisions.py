"""Policy inputs and outcomes. There is deliberately no "Allow" outcome for actions."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime

from eva.core.domain.models import Cost, JsonValue, Origin, Preview, Profile


@dataclass(frozen=True)
class PolicyContext:
    origin: Origin
    paused: bool
    locked: bool
    now: datetime
    zone: str
    profile: Profile = Profile.PERSONAL
    needs_setup: bool = False  # nobody can be verified yet


@dataclass(frozen=True)
class Offer:
    """The action may be offered to the owner for approval. It is not authorized."""

    action_type: str
    action_version: int
    params: Mapping[str, JsonValue]
    preview: Preview
    destination: str
    disclosure: tuple[str, ...] = ()
    cost: Cost | None = None


@dataclass(frozen=True)
class Deny:
    code: str
    message: str


@dataclass(frozen=True)
class Clarify:
    question: str


type PolicyDecision = Offer | Deny | Clarify
