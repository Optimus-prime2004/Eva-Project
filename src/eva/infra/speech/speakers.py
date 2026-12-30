"""What a voice sounds like, as numbers: WeSpeaker's ResNet34, in the speech process."""

from __future__ import annotations

from array import array
from collections.abc import Callable
from pathlib import Path

from eva.core.voice.owner import PART, Print, unit
from eva.core.voice.ports import RATE, VoiceError, VoiceProblem
from eva.infra.speech.client import Host

_LEAST = RATE // 2  # bytes: a quarter of a second tells nothing


class SpeakerPrints:
    """Implements SpeakerModel. It shares the recogniser's process, so it ends with it."""

    name = "wespeaker-voxceleb-resnet34-LM"

    def __init__(self, host: Host) -> None:
        self._host = host

    def print_of(self, pcm: bytes, canceled: Callable[[], bool]) -> Print:
        if len(pcm) < _LEAST:
            raise VoiceError(VoiceProblem.NOTHING_HEARD)
        _, found = self._host.ask({"do": "print"}, pcm[:PART], canceled)
        if len(found) < 4 or len(found) % 4:
            raise VoiceError(VoiceProblem.FAILED)
        return unit(array("f", found))  # what counts is the direction, not the size


def speaker_prints(home: Path, host: Host) -> SpeakerPrints | None:
    """None while its model isn't on this PC."""
    return SpeakerPrints(host) if (home / "models" / "speaker" / "model.onnx").is_file() else None
