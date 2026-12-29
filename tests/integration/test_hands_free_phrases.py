"""Ways people really say these things to a PC. Each must lead to the same request."""

from __future__ import annotations

from pathlib import Path

import pytest

from eva.core.application import EvaCore
from eva.core.clock import ManualClock
from eva.core.services.apps import App
from tests.helpers import T0, ZONE, make_env
from tests.integration.test_pc_and_web import CHROME, FakePc
from tests.integration.test_programs_files import FakeLauncher


@pytest.fixture
def core(tmp_path: Path) -> EvaCore:
    env = make_env(tmp_path)
    launcher = FakeLauncher()
    launcher.found = [App("sys-0000000000000001", "Google Chrome", CHROME)]
    return EvaCore.create(
        env.store,
        ManualClock(T0),
        env.keyring.audit_mac,
        ZONE,
        launcher=launcher,
        controls=FakePc(),
    )


@pytest.mark.parametrize(
    ("said", "title"),
    [
        ("chrome thora", "Open Google Chrome?"),
        ("chrome thorandhu kaattu", "Open Google Chrome?"),
        ("chrome open panni kudu", "Open Google Chrome?"),
        ("chrome open pannidunga", "Open Google Chrome?"),
        ("could you open chrome for me", "Open Google Chrome?"),
        ("volume ah koraichidu", "Set the volume to 30%?"),
        ("volume kuraidu", "Set the volume to 30%?"),
        ("sound ah kootidu", "Set the volume to 50%?"),
        ("paatta niruthu", "Play or pause the media?"),
        ("paattu ah niruthidu", "Play or pause the media?"),
        ("bluetooth settings kaattu", "Open Bluetooth settings?"),
        ("wifi settings ah thora", "Open Wi-Fi settings?"),
        ("எல்லா விண்டோவையும் சிறிதாக்கு", "Minimise all windows?"),
    ],
)
def test_said_in_passing(core: EvaCore, said: str, title: str) -> None:
    turn = core.submit_text(said)
    assert turn.request is not None and turn.request.preview.title == title


@pytest.mark.parametrize(
    "said",
    ["kadhava thora nu sonnen", "make a cake for me", "volume enna", "don't open chrome for me"],
)
def test_not_a_request(core: EvaCore, said: str) -> None:
    assert core.submit_text(said).request is None
