"""The Ollama client, against a made-up Ollama on this PC. No model runs here."""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import pytest

from eva.core.ai.model import Ask, Message, ModelError, ModelProblem, Role
from eva.infra.ai.ollama import HOST, OllamaModel, runs_elsewhere

pytestmark = pytest.mark.allow_hosts(["127.0.0.1"])
ASK = Ask((Message(Role.OWNER, "ZX-QUESTION"),), max_tokens=20)
HERE = {"name": "small:1b", "size": 900, "details": {"family": "qwen2"}}
AWAY = {"name": "big:120b-cloud", "size": 300, "remote_host": "https://ollama.com:443"}


class Fake(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__((HOST, 0), _Handler)
        self.listed: list[dict[str, Any]] = [HERE, AWAY]
        self.parts: list[dict[str, Any]] = []
        self.status = 200
        self.pause = 0.0
        self.capabilities: list[str] = []
        self.asked: list[tuple[str, dict[str, Any]]] = []
        self.dropped = threading.Event()


class _Handler(BaseHTTPRequestHandler):
    server: Fake

    def log_message(self, format: str, *args: object) -> None:
        pass

    def _send(self, body: bytes, status: int = 200) -> None:
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        self._send(json.dumps({"models": self.server.listed, "version": "0"}).encode())

    def do_POST(self) -> None:
        length = int(self.headers["Content-Length"])
        self.server.asked.append((self.path, json.loads(self.rfile.read(length))))
        if self.server.status != 200:
            body = {"error": "model requires more system memory than is available"}
            self._send(json.dumps(body).encode(), self.server.status)
            return
        if self.path == "/api/show":
            self._send(json.dumps({"capabilities": self.server.capabilities}).encode())
            return
        self.send_response(200)
        self.end_headers()
        try:
            for part in self.server.parts:
                self.wfile.write(json.dumps(part).encode() + b"\n")
                self.wfile.flush()
                time.sleep(self.server.pause)
        except OSError:
            self.server.dropped.set()


def says(text: str, *, done: bool = False, reason: str = "stop") -> dict[str, Any]:
    return {"message": {"content": text}, "done": done, "done_reason": reason}


@pytest.fixture
def fake() -> Iterator[Fake]:
    server = Fake()
    thread = threading.Thread(target=server.serve_forever, args=(0.02,))
    thread.start()
    yield server
    server.shutdown()
    thread.join()
    server.server_close()


def client(fake: Fake, seconds: float = 10) -> OllamaModel:
    return OllamaModel(fake.server_port, program=lambda: None, answer_seconds=seconds)


def problem(model: OllamaModel, name: str = "small:1b") -> ModelProblem:
    with pytest.raises(ModelError) as raised:
        model.chat(name, ASK, lambda _t: None, lambda: False)
    return raised.value.problem


def test_an_answer_comes_in_pieces(fake: Fake) -> None:
    fake.parts = [says("வண"), says("க்கம்"), says("", done=True)]
    pieces: list[str] = []
    reply = client(fake).chat("small:1b", ASK, pieces.append, lambda: False)
    assert (reply.text, reply.complete, pieces) == ("வணக்கம்", True, ["வண", "க்கம்"])
    path, body = fake.asked[0]
    assert path == "/api/chat"
    assert body["messages"] == [{"role": "user", "content": "ZX-QUESTION"}]
    assert body["options"]["num_predict"] == 20


def test_a_cut_answer_is_marked(fake: Fake) -> None:
    fake.parts = [says("Once"), says("", done=True, reason="length")]
    assert not client(fake).chat("small:1b", ASK, lambda _t: None, lambda: False).complete


def test_only_models_on_this_pc_are_offered_and_used(fake: Fake) -> None:
    model = client(fake)
    assert [m.name for m in model.models()] == ["small:1b"]
    assert problem(model, "big:120b-cloud") is ModelProblem.NOT_LOCAL
    assert problem(model, "gone:1b") is ModelProblem.NO_MODEL
    assert fake.asked == []  # nothing was sent


@pytest.mark.parametrize(
    ("entry", "away"),
    [
        ({"name": "x:cloud"}, True),
        ({"name": "x:20b-Cloud"}, True),
        ({"name": "mine", "remote_model": "x"}, True),
        ({"name": "cloudy:1b"}, False),
    ],
)
def test_what_counts_as_elsewhere(entry: dict[str, Any], away: bool) -> None:
    assert runs_elsewhere(entry) is away


def test_cancel_stops_it_soon(fake: Fake) -> None:
    fake.parts, fake.pause = [says("a")] * 100, 0.1
    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()
    began = time.monotonic()
    with pytest.raises(ModelError) as raised:
        client(fake).chat("small:1b", ASK, lambda _t: None, stop.is_set)
    assert raised.value.problem is ModelProblem.CANCELED
    assert time.monotonic() - began < 2
    assert fake.dropped.wait(3)  # Ollama sees it and stops too


def test_cancel_works_before_the_first_word(fake: Fake) -> None:
    fake.parts, fake.pause = [{"message": {}}, says("late", done=True)], 2.5
    stop = threading.Event()
    threading.Timer(0.2, stop.set).start()
    began = time.monotonic()
    with pytest.raises(ModelError) as raised:
        client(fake).chat("small:1b", ASK, lambda _t: None, stop.is_set)
    assert raised.value.problem is ModelProblem.CANCELED
    assert time.monotonic() - began < 2


def test_it_does_not_wait_for_ever(fake: Fake) -> None:
    fake.parts, fake.pause = [says("a"), says("b", done=True)], 3
    assert problem(client(fake, 0.4)) is ModelProblem.TIMEOUT


def test_problems_have_names(fake: Fake) -> None:
    fake.parts = [says("half")]
    assert problem(client(fake)) is ModelProblem.FAILED
    fake.status = 500
    assert problem(client(fake)) is ModelProblem.NO_MEMORY


def test_release_gives_the_memory_back(fake: Fake) -> None:
    client(fake).release("small:1b")
    assert fake.asked == [("/api/generate", {"model": "small:1b", "keep_alive": 0})]


def test_nobody_there() -> None:
    server = Fake()
    port = server.server_port
    server.server_close()
    assert problem(OllamaModel(port, program=lambda: None)) is ModelProblem.NOT_INSTALLED
    here = OllamaModel(port, program=lambda: Path("ollama.exe"))
    assert problem(here) is ModelProblem.NOT_RUNNING
    assert not here.running()
    here.release("small:1b")  # nothing to do, and no error
    here.close()


def test_how_long_the_model_stays_loaded_is_the_owners_choice(fake: Fake) -> None:
    fake.parts = [says("ok", done=True)]
    model = OllamaModel(fake.server_port)
    for minutes in (0, 5, 30):
        model.chat("small:1b", replace(ASK, keep_minutes=minutes), lambda _t: None, lambda: False)
    assert [body["keep_alive"] for _, body in fake.asked] == ["0m", "5m", "30m"]


@pytest.mark.parametrize(("can", "thinks"), [(["completion", "thinking"], True), (["x"], False)])
def test_thinking_only_when_asked_and_only_by_a_model_that_can(
    fake: Fake, can: list[str], thinks: bool
) -> None:
    fake.capabilities = can
    fake.parts = [
        {"message": {"content": "", "thinking": "ZX-THOUGHT"}, "done": False},
        says("42", done=True),
    ]
    model, said = OllamaModel(fake.server_port), []
    model.chat("small:1b", ASK, said.append, lambda: False)
    assert [path for path, _ in fake.asked] == ["/api/chat"] and fake.asked[0][1]["think"] is False
    reply = model.chat("small:1b", replace(ASK, think=True), said.append, lambda: False)
    assert fake.asked[-1][0] == "/api/chat" and fake.asked[-1][1]["think"] is thinks
    assert reply.text == "42" and "ZX-THOUGHT" not in "".join(said)


def test_thinking_gets_twice_the_time(fake: Fake) -> None:
    fake.capabilities = ["thinking"]
    fake.parts, fake.pause = [{"message": {}}, says("42", done=True)], 0.9
    assert problem(client(fake, 0.6)) is ModelProblem.TIMEOUT
    reply = client(fake, 0.6).chat(
        "small:1b", replace(ASK, think=True), lambda _t: None, lambda: False
    )
    assert reply.text == "42"
