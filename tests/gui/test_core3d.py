"""Eva's core in three dimensions. The drawing needs a graphics driver, so those tests skip without
one; the movement is plain arithmetic and always runs."""

from __future__ import annotations

import pytest
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication
from pytestqt.qtbot import QtBot

from eva.desktop.ui import orb
from eva.desktop.ui.core3d import renderer
from eva.desktop.ui.core3d.core import POSES, CoreModel
from eva.desktop.ui.core3d.renderer import QUALITIES, NoGraphicsError, Renderer
from eva.desktop.ui.orb import OrbState
from eva.desktop.ui.tokens import THEMES
from eva.desktop.ui.worker import Worker

SIDE = 160


def _settled(model: CoreModel, seconds: float = 12) -> bool:
    colours = THEMES["dark"].core
    return not [model.step(1 / 30, colours) for _ in range(int(seconds * 30))][-1]


@pytest.mark.parametrize("name", ["idle", "ready", "success", "error", "paused", "locked"])
def test_the_core_comes_to_rest(name: str) -> None:
    model = CoreModel()
    model.set(name)
    assert _settled(model)


@pytest.mark.parametrize("name", ["success", "error", "approval", "paused", "locked", "lockdown"])
def test_a_change_of_state_is_over_within_three_seconds(name: str) -> None:
    model = CoreModel()
    assert _settled(model)
    model.set(name)
    assert _settled(model, 3)


@pytest.mark.parametrize("name", ["listening", "thinking", "speaking"])
def test_the_core_keeps_moving_while_something_goes_on(name: str) -> None:
    model = CoreModel()
    model.set(name)
    assert not _settled(model)


def test_assembling_ends_by_itself_and_can_be_skipped() -> None:
    model = CoreModel()
    model.wake(0.5)
    assert model.waking
    for _ in range(20):
        model.step(1 / 30, THEMES["dark"].core)
    assert not model.waking
    model.wake(5)
    model.skip()
    assert not model.waking


@pytest.fixture(autouse=True)
def _app(qapp: QApplication) -> None:
    """Without an application Qt crashes when it looks for a graphics driver."""


def _picture(state: str, theme: str = "dark") -> QImage:
    renderer = Renderer.shared()
    if renderer is None:
        pytest.skip("no OpenGL 3.3 here")
    model = CoreModel()
    model.set(state)
    model.sound = [0.8]
    colours = THEMES[theme].core
    for _ in range(45):
        model.step(1 / 30, colours)
    picture = model.draw(renderer, SIDE, QUALITIES["medium"], colours, 1.0)
    assert picture is not None
    return picture


def _light(picture: QImage, at: tuple[float, float]) -> QColor:
    return picture.pixelColor(int(picture.width() * at[0]), int(picture.height() * at[1]))


@pytest.mark.parametrize("theme", THEMES)
def test_every_state_is_drawn_and_looks_different(theme: str) -> None:
    seen = {_picture(state, theme).constBits().tobytes() for state in POSES}
    assert len(seen) == len(POSES) - 1 or len(seen) == len(POSES)  # idle and ready may match


def test_there_is_light_behind_the_emblem() -> None:
    # Intel's driver draws nothing here when a colour is multiplied by a uniform in one step.
    picture = _picture("ready")
    ring = [_light(picture, at) for at in ((0.5, 0.36), (0.5, 0.64), (0.37, 0.5))]
    assert max(c.blue() for c in ring) > 70


def test_a_worker_gives_its_results_back_on_this_thread(qtbot: QtBot) -> None:
    worker = Worker("test")
    seen: list[object] = []
    worker.submit(lambda: 6 * 7, lambda result, problem: seen.append((result, problem)))
    qtbot.waitUntil(lambda: bool(seen), timeout=2000)
    assert seen == [(42, None)]

    def fail() -> None:
        raise ValueError("no")

    worker.submit(fail, lambda result, problem: seen.append(type(problem)))
    qtbot.waitUntil(lambda: len(seen) == 2, timeout=2000)
    assert seen[1] is ValueError
    worker.close()


def test_the_graphics_driver_is_given_back_when_nothing_moves(
    qtbot: QtBot, monkeypatch: pytest.MonkeyPatch
) -> None:
    if Renderer.shared() is None:
        pytest.skip("no OpenGL 3.3 here")
    monkeypatch.setattr(orb, "REST_MS", 300)
    core = orb.Orb(160, reduce_motion=True)  # drawn once, then still
    qtbot.addWidget(core)
    core.show()
    qtbot.waitUntil(lambda: Renderer._shared is not None and core._picture is not None)
    qtbot.waitUntil(lambda: Renderer._shared is None, timeout=5000)
    core.grab()  # painting what is there needs no driver
    assert Renderer._shared is None and core.is_solid()
    core.set_state(OrbState.PROCESSING)
    again = core.grab().toImage()
    assert Renderer._shared is not None
    lit = [
        again.pixelColor(x, y).lightness()
        for x in range(0, again.width(), 5)
        for y in range(0, again.height(), 5)
    ]
    assert max(lit) > 120  # drawn anew, not an empty square


def test_one_failure_to_make_the_core_again_is_not_for_ever(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = [100.0]
    tries: list[float] = []

    class Broken(Renderer):
        def __init__(self) -> None:
            tries.append(now[0])
            raise NoGraphicsError

    for name, value in (("_shared", None), ("_failed", False), ("_let_go", True)):
        monkeypatch.setattr(Broken, name, value, raising=False)
    monkeypatch.setattr(renderer.time, "monotonic", lambda: now[0])
    assert Broken.shared() is None and Broken.shared() is None
    assert len(tries) == 1  # not with every picture
    now[0] += renderer.TRY_AGAIN + 1
    assert Broken.shared() is None and len(tries) == 2
    Broken._let_go, Broken._failed = False, True  # it never worked on this PC
    now[0] += 10_000
    assert Broken.shared() is None and len(tries) == 2
