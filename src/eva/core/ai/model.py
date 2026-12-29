"""The port to a language model, and the plain values that cross it.

A model only ever gets text and gives text. It has no way to act: what it suggests becomes a
proposal, which the policy engine, the approval window and Windows Hello decide about.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from eva.core.domain.models import JsonValue


class Role(StrEnum):
    SYSTEM = "system"
    OWNER = "user"
    EVA = "assistant"


@dataclass(frozen=True)
class Message:
    role: Role
    text: str


@dataclass(frozen=True)
class Ask:
    """One question to a model. ``schema``: answer only with JSON of this shape. ``think``: let
    it reason first, if it can. ``keep_minutes``: how long it may stay in memory afterwards."""

    messages: tuple[Message, ...]
    max_tokens: int = 512
    temperature: float = 0.5
    schema: JsonValue = None
    think: bool = False
    keep_minutes: int = 5


CONTEXT_TOKENS = 4096  # what is asked and answered together may take

# The one that understood most (benchmarks/results/sorting.json, commands-models.json). Its Tamil is
# still poor. Shown as recommended, never chosen for the owner.
BEST_MEASURED = "qwen3:4b-q4_K_M"


@dataclass(frozen=True)
class ModelInfo:
    name: str
    size_bytes: int
    family: str = ""


class ModelProblem(StrEnum):
    OFF = "off"  # the owner has not chosen a model
    NOT_RUNNING = "not_running"
    NOT_INSTALLED = "not_installed"
    NO_MODEL = "no_model"
    NOT_LOCAL = "not_local"  # it would run on somebody else's computer
    NO_MEMORY = "no_memory"
    TIMEOUT = "timeout"
    CANCELED = "canceled"
    FAILED = "failed"


class ModelError(Exception):
    def __init__(self, problem: ModelProblem) -> None:
        super().__init__(problem.value)
        self.problem = problem


@dataclass(frozen=True)
class Reply:
    text: str
    complete: bool = True  # False: cut off at the length limit


class LanguageModel(Protocol):
    """Called on a worker thread. Raises ModelError and nothing else that is expected."""

    @property
    def local(self) -> bool:
        """Whether everything stays on this PC. Shown to the owner, and required by a
        company-safe workspace."""
        ...

    def models(self) -> list[ModelInfo]: ...
    def chat(
        self,
        model: str,
        ask: Ask,
        on_text: Callable[[str], None],
        canceled: Callable[[], bool],
    ) -> Reply:
        """Answer, handing over each piece as it comes. Stops soon after ``canceled`` is true."""
        ...

    def release(self, model: str) -> None:
        """Give the model's memory back."""
        ...


PROBLEM_TEXT: dict[ModelProblem, str] = {
    ModelProblem.OFF: (
        "I can chat, translate and explain once you turn on local AI in Settings. Until then I "
        'understand reminders and a few commands. Type "help" to see them.'
    ),
    ModelProblem.NOT_RUNNING: (
        "Ollama isn't running, so I can't answer that. Start it in Settings, under Local AI."
    ),
    ModelProblem.NOT_INSTALLED: (
        "Ollama isn't installed on this PC, so I can't answer that. Reminders still work."
    ),
    ModelProblem.NO_MODEL: (
        "The AI model you chose isn't on this PC any more. Choose another in Settings, under "
        "Local AI."
    ),
    ModelProblem.NOT_LOCAL: (
        "That model would run on someone else's computer, so I didn't use it. Nothing was sent. "
        "Choose a model that is on this PC in Settings, under Local AI."
    ),
    ModelProblem.NO_MEMORY: (
        "There isn't enough free memory for that AI model just now. Close some programs, or choose "
        "a smaller model in Settings, under Local AI."
    ),
    ModelProblem.TIMEOUT: "The AI model took too long, so I stopped waiting. Try again.",
    ModelProblem.CANCELED: "Stopped.",
    ModelProblem.FAILED: "The AI model reported a problem, so I have no answer. Try again.",
}
