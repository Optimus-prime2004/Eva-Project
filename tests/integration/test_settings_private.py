"""E0.1 settings: themes, text size, quick ask, custom shortcuts and the encrypted display name."""

from __future__ import annotations

from pathlib import Path

import pytest

from eva.core.application import EvaCore, LockedError, SettingError
from eva.core.clock import ManualClock
from tests.helpers import T0, ZONE, Env, make_env, reopen

NAME = "Zylqoravent"  # synthetic, letters only (names allow no digits)


def core_for(env: Env) -> EvaCore:
    core = EvaCore.create(env.store, ManualClock(T0), env.keyring.audit_mac, ZONE, "Test PC")
    core.startup()
    return core


@pytest.fixture
def env(tmp_path: Path) -> Env:
    return make_env(tmp_path)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("ui.theme", "dark"),
        ("ui.theme", "light"),
        ("ui.theme", "system"),
        ("ui.text_scale", 125),
        ("ui.sidebar_collapsed", True),
        ("ui.quick_ask_on_top", False),
        ("ui.quick_ask_pos", [120, -40]),
        ("ui.quick_ask_pos", None),
        ("ui.onboarded", True),
        ("ui.hotkey", "Ctrl+Alt+K"),
        ("ui.hotkey", "Win+Shift+F8"),
        ("ui.hotkey", "Ctrl+Shift+Space"),
        ("ui.hotkey", "Win+Alt+E"),
    ],
)
def test_valid_values_round_trip(env: Env, key: str, value: object) -> None:
    core = core_for(env)
    core.settings.set(key, value)  # type: ignore[arg-type]
    assert core_for(reopen(env)).settings.get(key) == value


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("ui.theme", "neon"),
        ("ui.text_scale", 300),
        ("ui.text_scale", "100"),
        ("ui.sidebar_collapsed", "yes"),
        ("ui.quick_ask_pos", [1.5, 2]),
        ("ui.quick_ask_pos", [1, 2, 3]),
        ("ui.quick_ask_pos", [10**7, 0]),
        ("ui.hotkey", "Alt+F4"),  # one modifier would steal common shortcuts
        ("ui.hotkey", "Ctrl+Ctrl+K"),
        ("ui.hotkey", "Ctrl+Alt+Delete"),
        ("ui.hotkey", "Win+L"),
        ("ui.hotkey", "Ctrl+Alt+"),
        ("ui.hotkey", "Hyper+Alt+K"),
        ("crypto.key_check", "00"),
        ("control.locked", False),
    ],
)
def test_invalid_values_are_refused(env: Env, key: str, value: object) -> None:
    with pytest.raises(SettingError):
        core_for(env).settings.set(key, value)  # type: ignore[arg-type]


def test_display_name_is_optional_and_encrypted(env: Env) -> None:
    core = core_for(env)
    assert core.display_name() is None
    core.set_display_name(f"  {NAME} ")
    assert core.display_name() == NAME
    again = core_for(reopen(env))
    assert again.display_name() == NAME
    env.store.close()
    for path in env.data_dir.rglob("*"):
        if path.is_file():
            assert NAME.encode() not in path.read_bytes(), path.name
            assert NAME.encode("utf-16-le") not in path.read_bytes(), path.name


def test_display_name_can_be_cleared(env: Env) -> None:
    core = core_for(env)
    core.set_display_name("Kavi")
    core.set_display_name(None)
    assert core.display_name() is None
    core.set_display_name("   ")
    assert core.display_name() is None


@pytest.mark.parametrize("name", ["x" * 41, "Kavi\u202e", "Kavi<script>", "K\x00", "Agent 007"])
def test_unsafe_display_names_are_refused(env: Env, name: str) -> None:
    with pytest.raises(SettingError):
        core_for(env).set_display_name(name)


def test_tamil_display_name_is_accepted(env: Env) -> None:
    core = core_for(env)
    core.set_display_name("கவின்")
    assert core.display_name() == "கவின்"


def test_display_name_is_private_while_locked(env: Env) -> None:
    core = core_for(env)
    core.set_display_name("Kavi")
    core.lock()
    with pytest.raises(LockedError):
        core.display_name()
    with pytest.raises(LockedError):
        core.set_display_name("Other")
