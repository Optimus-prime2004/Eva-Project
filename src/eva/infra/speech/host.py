"""The speech process: models in, sound and text out, and nothing else.

Eva starts it with the interpreter of its own environment (scripts/get_speech.py) and talks to it
through its input and output. It runs apart from Eva because the models come from other people: it
gets no key, no database and no folder but the models', opens no connection and no device, writes no
file, and ends when Eva's end of the pipe closes. This file must stay runnable on its own.

A message is a 4-byte length, a JSON object, and as many bytes of sound as its "bytes" says.
"""

from __future__ import annotations

import array
import json
import math
import os
import struct
import sys
from typing import Any, BinaryIO

MOST = 40_000_000  # bytes of sound in one message
THREADS = max(2, min(4, (os.cpu_count() or 4) // 2))
ACTIVE = 3000  # how many ways through the graph are followed at once
VOICES = {"af_heart": 3, "af_bella": 2, "bf_emma": 21}


def read(pipe: BinaryIO) -> tuple[dict[str, Any], bytes] | None:
    head = pipe.read(4)
    if len(head) < 4:
        return None
    size = struct.unpack("<I", head)[0]
    if size > 1_000_000:
        return None
    message = json.loads(pipe.read(size))
    length = int(message.get("bytes", 0))
    return None if not 0 <= length <= MOST else (message, pipe.read(length))


def write(pipe: BinaryIO, message: dict[str, Any], sound: bytes = b"") -> None:
    body = json.dumps({**message, "bytes": len(sound)}).encode()
    pipe.write(struct.pack("<I", len(body)) + body + sound)
    pipe.flush()


def to_floats(pcm: bytes) -> list[float]:
    return [value / 32768 for value in array.array("h", pcm)]


def to_pcm(samples: Any) -> bytes:
    return array.array(
        "h", [max(-32768, min(32767, int(value * 32767))) for value in samples]
    ).tobytes()


class Engines:
    """Loads what is asked for, and keeps two recognisers and one voice: telling languages apart
    takes both, and loading them again for every sentence would take seconds."""

    def __init__(self, models: str) -> None:
        import sherpa_onnx  # type: ignore[import-not-found,unused-ignore]

        self._sherpa = sherpa_onnx
        self._models = models
        self._ears: dict[str, Any] = {}
        self._mouth: tuple[str, Any] = ("", None)
        self._spotter: Any = None
        self._listened: Any = None
        self._how = (0.0, 0.0)  # how readily it wakes
        self._speaker: Any = None

    def _path(self, *parts: str) -> str:
        return os.path.join(self._models, *parts)

    def _recogniser(self, engine: str, language: str) -> Any:
        name = f"{engine}/{language}"
        if name not in self._ears:
            if engine == "whisper" or len(self._ears) > 1:  # give the memory back first
                self._ears = {n: ears for n, ears in self._ears.items() if n[:7] != "whisper"}
            make = self._sherpa.OfflineRecognizer
            if engine == "whisper":
                found = make.from_whisper(
                    encoder=self._path("whisper-small", "small-encoder.int8.onnx"),
                    decoder=self._path("whisper-small", "small-decoder.int8.onnx"),
                    tokens=self._path("whisper-small", "small-tokens.txt"),
                    language=language,
                    task="transcribe",  # what was said, never a translation
                    num_threads=THREADS,
                )
            elif engine == "tamil":
                found = make.from_nemo_ctc(
                    model=self._path("indicconformer-ta", "model.int8.onnx"),
                    tokens=self._path("indicconformer-ta", "tokens.txt"),
                    num_threads=THREADS,
                )
            else:
                raise ValueError("engine")
            self._ears[name] = found
        return self._ears[name]

    def expect(self, message: dict[str, Any]) -> None:
        """Load the Tamil recogniser with a graph of what may be said. Eva wrote the file and
        deletes it afterwards."""
        from sherpa_onnx.lib import _sherpa_onnx  # type: ignore[import-not-found,unused-ignore]

        self._ears.pop("tamil/", None)  # give the memory back first
        model = _sherpa_onnx.OfflineModelConfig()
        model.nemo_ctc = _sherpa_onnx.OfflineNemoEncDecCtcModelConfig(
            model=self._path("indicconformer-ta", "model.int8.onnx")
        )
        model.tokens = self._path("indicconformer-ta", "tokens.txt")
        model.num_threads = THREADS
        decoder = _sherpa_onnx.OfflineCtcFstDecoderConfig(
            graph=str(message["graph"]), max_active=ACTIVE
        )
        self._ears["tamil/"] = _sherpa_onnx.OfflineRecognizer(
            _sherpa_onnx.OfflineRecognizerConfig(model_config=model, ctc_fst_decoder_config=decoder)
        )

    def load(self, message: dict[str, Any]) -> None:
        self._recogniser(str(message["engine"]), str(message.get("language", "")))

    def hear(self, message: dict[str, Any], pcm: bytes) -> dict[str, Any]:
        recogniser = self._recogniser(str(message["engine"]), str(message.get("language", "")))
        stream = recogniser.create_stream()
        stream.accept_waveform(16_000, to_floats(pcm))
        recogniser.decode_stream(stream)
        result = stream.result
        chances = [float(value) for value in result.ys_log_probs]
        sure = math.exp(sum(chances) / len(chances)) if chances else -1.0
        return {
            "text": result.text, "language": result.lang.strip("<|>"), "sure": sure,
            "labels": list(getattr(result, "words", [])),
        }  # fmt: skip

    def wake(self, message: dict[str, Any], pcm: bytes) -> str:
        """Which of the wake phrases was said in this piece or just before it, or ""."""
        how = float(message.get("worth", 1.5)), float(message.get("sure", 0.2))
        if self._spotter is None or how != self._how:
            self._how, self._listened = how, None
            self._spotter = self._sherpa.KeywordSpotter(
                tokens=self._path("wake", "tokens.txt"),
                encoder=self._path("wake", "encoder.int8.onnx"),
                decoder=self._path("wake", "decoder.onnx"),
                joiner=self._path("wake", "joiner.int8.onnx"),
                keywords_file=self._path("wake", "keywords.txt"),
                keywords_score=how[0],
                keywords_threshold=how[1],
                num_trailing_blanks=3,  # so "hello, ever since" isn't taken for "Hello Eva"
                num_threads=1,
            )
        if message.get("new") or self._listened is None:
            self._listened = self._spotter.create_stream()
        if not pcm:
            return ""
        self._listened.accept_waveform(16_000, to_floats(pcm))
        while self._spotter.is_ready(self._listened):
            self._spotter.decode_stream(self._listened)
            if found := self._spotter.get_result(self._listened):
                self._spotter.reset_stream(self._listened)
                return str(found)
        return ""

    def print_of(self, pcm: bytes) -> bytes:
        """What the voice sounds like, as 32-bit numbers."""
        if self._speaker is None:
            self._speaker = self._sherpa.SpeakerEmbeddingExtractor(
                self._sherpa.SpeakerEmbeddingExtractorConfig(
                    model=self._path("speaker", "model.onnx"), num_threads=THREADS
                )
            )
        stream = self._speaker.create_stream()
        stream.accept_waveform(16_000, to_floats(pcm))
        stream.input_finished()
        return array.array("f", self._speaker.compute(stream)).tobytes()

    def _voice(self, engine: str) -> Any:
        if self._mouth[0] != engine:
            self._mouth = ("", None)
            sherpa = self._sherpa
            if engine == "kokoro":
                model = sherpa.OfflineTtsModelConfig(
                    kokoro=sherpa.OfflineTtsKokoroModelConfig(
                        model=self._path("kokoro", "model.int8.onnx"),
                        voices=self._path("kokoro", "voices.bin"),
                        tokens=self._path("kokoro", "tokens.txt"),
                        lexicon=self._path("kokoro", "lexicon-us-en.txt"),
                    ),
                    num_threads=THREADS,
                )
            elif engine == "piper-ta":
                model = sherpa.OfflineTtsModelConfig(
                    vits=sherpa.OfflineTtsVitsModelConfig(
                        model=self._path("piper-ta", "eva-ta.onnx"),
                        tokens=self._path("piper-ta", "tokens.txt"),
                    ),
                    num_threads=THREADS,
                )
            else:
                raise ValueError("engine")
            self._mouth = (engine, sherpa.OfflineTts(sherpa.OfflineTtsConfig(model=model)))
        return self._mouth[1]

    def say(self, message: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
        engine = str(message["engine"])
        voice = self._voice(engine)
        how = self._sherpa.GenerationConfig()
        how.speed = max(0.5, min(2.0, float(message.get("speed", 1.0))))
        how.sid = VOICES.get(str(message.get("voice", "")), 0) if engine == "kokoro" else 0
        if sounds := str(message.get("sounds", "")):
            how.phoneme_codepoints = [[ord(char) for char in part] for part in sounds.split("\n")]
        made = voice.generate(str(message.get("text", "")), how)
        return {"rate": int(made.sample_rate)}, to_pcm(made.samples)


def main() -> None:
    commands, answers = sys.stdin.buffer, os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # whatever a library prints must not land between the answers
    engines: Engines | None = None
    while (found := read(commands)) is not None:
        message, sound = found
        try:
            if engines is None:
                engines = Engines(sys.argv[1])
            if message["do"] == "hear":
                write(answers, {"ok": True, **engines.hear(message, sound)})
            elif message["do"] == "expect":
                engines.expect(message)
                write(answers, {"ok": True})
            elif message["do"] == "load":
                engines.load(message)
                write(answers, {"ok": True})
            elif message["do"] == "wake":
                write(answers, {"ok": True, "name": engines.wake(message, sound)})
            elif message["do"] == "print":
                write(answers, {"ok": True}, engines.print_of(sound))
            elif message["do"] == "say":
                facts, pcm = engines.say(message)
                write(answers, {"ok": True, **facts}, pcm)
            else:
                write(answers, {"ok": False, "problem": "unknown"})
        except Exception as problem:  # its text could quote what was said, so only its kind
            write(answers, {"ok": False, "problem": type(problem).__name__})


if __name__ == "__main__":
    main()
