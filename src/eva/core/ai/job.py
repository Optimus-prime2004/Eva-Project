"""One piece of work for a model, and what it is for."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from eva.core.ai.model import Ask
from eva.core.domain.models import Origin


class JobKind(Enum):
    SORT = auto()  # what kind of request is this?
    CHAT = auto()
    SUMMARY = auto()  # shorten what was said; nothing is shown
    WRITE = auto()  # help with a message; the answer goes into its window


@dataclass(frozen=True)
class Job:
    epoch: int
    kind: JobKind
    model: str
    ask: Ask
    text: str = ""  # what the owner said
    origin: Origin = Origin.LOCAL_UI
    material: bool = False  # a file was given with it
    label: str = ""  # for the answer: where that text is from
    link: str = ""
