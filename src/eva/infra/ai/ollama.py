"""Local language models through Ollama on this PC. The only file in Eva that opens a connection.

- It connects to 127.0.0.1 and nothing else. The address is not a setting, and proxies are not
  used.
- Ollama can also list models that run on someone else's computer. Those are refused before any
  text is sent.
- Cancel and the time limit count while waiting too, and closing the connection makes Ollama stop.
"""

from __future__ import annotations

import http.client
import json
import os
import queue
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import suppress
from pathlib import Path

from eva.core.ai.model import Ask, ModelError, ModelInfo, ModelProblem, Reply
from eva.core.domain.models import JsonValue
from eva.infra.windows.together import end_with_eva

HOST = "127.0.0.1"
PORT = 11434
CONTEXT_TOKENS = 4096
CONNECT_SECONDS = 3.0
ANSWER_SECONDS = 180.0
MAX_LINE = 1_000_000
_NO_WINDOW = 0x08000000


def find_program() -> Path | None:
    found = shutil.which("ollama")
    usual = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe"
    if usual.is_file():
        return usual
    return Path(found) if found else None


def runs_elsewhere(entry: dict[str, JsonValue]) -> bool:
    """Whether a listed model is only a name for one on another computer."""
    name = str(entry.get("name") or entry.get("model") or "").casefold()
    tag = name.rsplit(":", 1)[-1]
    return bool(entry.get("remote_host") or entry.get("remote_model")) or tag.endswith("cloud")


class OllamaModel:
    """Implements LanguageModel."""

    def __init__(
        self,
        port: int = PORT,
        *,
        program: Callable[[], Path | None] = find_program,
        answer_seconds: float = ANSWER_SECONDS,
    ) -> None:
        self._port = port
        self._program = program
        self._limit = answer_seconds
        self._server: subprocess.Popen[bytes] | None = None

    @property
    def local(self) -> bool:
        return True

    # -- the program ----------------------------------------------------------------------------

    @property
    def installed(self) -> bool:
        return self._program() is not None

    def running(self) -> bool:
        try:
            self._get("/api/version")
        except ModelError:
            return False
        return True

    def start(self, wait_seconds: float = 20.0) -> None:
        """The owner asked to start Ollama. Eva closes it again when Eva closes."""
        if self.running():
            return
        program = self._program()
        if program is None:
            raise ModelError(ModelProblem.NOT_INSTALLED)
        env = dict(os.environ)
        env["OLLAMA_HOST"] = f"{HOST}:{self._port}"  # not reachable from the network
        env["OLLAMA_NO_CLOUD"] = "1"
        env["OLLAMA_NUM_PARALLEL"] = "1"
        env["OLLAMA_MAX_LOADED_MODELS"] = "1"
        try:
            self._server = subprocess.Popen(  # noqa: S603 - a fixed program, no owner text
                [str(program), "serve"],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_NO_WINDOW if os.name == "nt" else 0,
            )
        except OSError:
            raise ModelError(ModelProblem.NOT_INSTALLED) from None
        end_with_eva(self._server.pid)  # its model process too
        end = time.monotonic() + wait_seconds
        while time.monotonic() < end:
            if self.running():
                return
            if self._server.poll() is not None:
                break
            time.sleep(0.2)
        self.close()
        raise ModelError(ModelProblem.NOT_RUNNING)

    def close(self) -> None:
        """Stop the Ollama that Eva started, and never one that somebody else did."""
        server, self._server = self._server, None
        if server is None or server.poll() is not None:
            return
        server.terminate()
        with suppress(subprocess.TimeoutExpired):
            server.wait(5)

    # -- models ---------------------------------------------------------------------------------

    def models(self) -> list[ModelInfo]:
        """Models that can chat and are on this PC, smallest first."""
        found = [
            ModelInfo(str(e.get("name")), _whole(e.get("size")), _family(e))
            for e in self._listed()
            if e.get("name") and not runs_elsewhere(e) and "bert" not in _family(e)
        ]
        return sorted(found, key=lambda m: m.size_bytes)

    def chat(
        self,
        model: str,
        ask: Ask,
        on_text: Callable[[str], None],
        canceled: Callable[[], bool],
    ) -> Reply:
        self._require_here(model)
        if canceled():
            raise ModelError(ModelProblem.CANCELED)
        think = ask.think and self._can_think(model, canceled)
        body: dict[str, object] = {
            "model": model,
            "messages": [{"role": m.role.value, "content": m.text} for m in ask.messages],
            "stream": True,
            "think": think,
            "keep_alive": f"{ask.keep_minutes}m",  # then Ollama gives the memory back by itself
            "options": {
                "num_ctx": CONTEXT_TOKENS,
                "num_predict": ask.max_tokens,
                "temperature": ask.temperature,
            },
        }
        if ask.schema is not None:
            body["format"] = ask.schema
        said: list[str] = []
        seconds = self._limit * 2 if think else self._limit
        for part in self._stream("/api/chat", body, canceled, seconds):
            message = part.get("message")
            text = message.get("content") if isinstance(message, dict) else None
            if isinstance(text, str) and text:
                said.append(text)
                on_text(text)
            if part.get("done") is True:
                return Reply("".join(said), complete=part.get("done_reason") != "length")
        raise ModelError(ModelProblem.FAILED)  # it stopped in the middle

    def release(self, model: str) -> None:
        body: dict[str, object] = {"model": model, "keep_alive": 0}
        with suppress(ModelError):
            for _ in self._stream("/api/generate", body, lambda: False, seconds=5.0):
                pass

    def _can_think(self, model: str, canceled: Callable[[], bool]) -> bool:
        with suppress(ModelError):
            for about in self._stream("/api/show", {"model": model}, canceled, 5.0):
                able = about.get("capabilities")
                return isinstance(able, list) and "thinking" in able
        return False

    def _require_here(self, model: str) -> None:
        """Checked for every question, before the question is sent."""
        for entry in self._listed():
            if entry.get("name") == model:
                if runs_elsewhere(entry):
                    raise ModelError(ModelProblem.NOT_LOCAL)
                return
        raise ModelError(ModelProblem.NO_MODEL)

    def _listed(self) -> list[dict[str, JsonValue]]:
        listed = self._get("/api/tags").get("models")
        return [e for e in listed if isinstance(e, dict)] if isinstance(listed, list) else []

    # -- the connection -------------------------------------------------------------------------

    def _connect(self, seconds: float) -> http.client.HTTPConnection:
        connection = http.client.HTTPConnection(HOST, self._port, timeout=CONNECT_SECONDS)
        try:
            connection.connect()
        except OSError:
            missing = ModelProblem.NOT_RUNNING if self.installed else ModelProblem.NOT_INSTALLED
            raise ModelError(missing) from None
        connection.sock.settimeout(seconds)
        return connection

    def _get(self, path: str) -> dict[str, JsonValue]:
        connection = self._connect(5.0)
        try:
            connection.request("GET", path)
            answer = json.loads(connection.getresponse().read(MAX_LINE * 4))
        except OSError, http.client.HTTPException, ValueError:
            raise ModelError(ModelProblem.NOT_RUNNING) from None
        finally:
            connection.close()
        return answer if isinstance(answer, dict) else {}

    def _stream(
        self,
        path: str,
        body: dict[str, object],
        canceled: Callable[[], bool],
        seconds: float | None = None,
    ) -> Iterator[dict[str, JsonValue]]:
        limit = self._limit if seconds is None else seconds
        connection = self._connect(limit)
        sock = connection.sock
        came: queue.SimpleQueue[dict[str, JsonValue] | ModelProblem | None] = queue.SimpleQueue()

        def read() -> None:
            # Waiting for a model can't be interrupted on Windows, so a thread of its own waits.
            try:
                data = json.dumps(body, ensure_ascii=False).encode()
                connection.request("POST", path, data, {"Content-Type": "application/json"})
                with connection.getresponse() as response:
                    if response.status != 200:
                        came.put(_problem(response.status, response.read(4000)))
                        return
                    while line := response.readline(MAX_LINE):
                        part = json.loads(line)
                        if isinstance(part, dict):
                            came.put(part)
                came.put(None)
            except TimeoutError:
                came.put(ModelProblem.TIMEOUT)
            except OSError, http.client.HTTPException, ValueError:
                came.put(ModelProblem.FAILED)
            finally:
                connection.close()

        threading.Thread(target=read, name="eva-model-read", daemon=True).start()
        end = time.monotonic() + limit
        try:
            while True:
                if canceled():
                    raise ModelError(ModelProblem.CANCELED)
                if time.monotonic() > end:
                    raise ModelError(ModelProblem.TIMEOUT)
                try:
                    part = came.get(timeout=0.1)
                except queue.Empty:
                    continue
                if part is None:
                    return
                if isinstance(part, ModelProblem):
                    raise ModelError(part)
                if part.get("error"):
                    raise ModelError(_problem(500, str(part["error"]).encode()))
                yield part
        finally:
            with suppress(OSError):
                sock.shutdown(socket.SHUT_RDWR)  # Ollama sees this and stops too


def _whole(value: JsonValue) -> int:
    return value if isinstance(value, int) else 0


def _family(entry: dict[str, JsonValue]) -> str:
    details = entry.get("details")
    family = details.get("family") if isinstance(details, dict) else ""
    return family if isinstance(family, str) else ""


def _problem(status: int, detail: bytes) -> ModelProblem:
    """What went wrong. The detail itself is not kept: it can quote what was asked."""
    text = detail.decode(errors="replace").casefold()
    if status == 404:
        return ModelProblem.NO_MODEL
    if "memory" in text or "vram" in text:
        return ModelProblem.NO_MEMORY
    return ModelProblem.FAILED
