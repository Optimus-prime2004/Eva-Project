"""Windows glue: shortcut parsing and registration, system settings, time zone."""

from __future__ import annotations

import ctypes
import re
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from eva.core.application import HOTKEY_CHOICES

if sys.platform != "win32":
    pytest.skip("Windows APIs", allow_module_level=True)

from ctypes import wintypes

from eva.infra.windows.hotkey import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_NOREPEAT,
    MOD_SHIFT,
    MOD_WIN,
    WM_HOTKEY,
    WM_SETTINGCHANGE,
    WM_TIMECHANGE,
    GlobalHotkey,
    HotkeyEventFilter,
    parse_hotkey,
)
from eva.infra.windows.system import (
    animations_enabled,
    high_contrast_enabled,
    normalise_zone,
    system_zone,
)


@pytest.mark.parametrize(
    ("text", "mods", "vk"),
    [
        ("Win+Alt+E", MOD_WIN | MOD_ALT, 0x45),
        ("Ctrl+Alt+Space", MOD_CONTROL | MOD_ALT, 0x20),
        ("Ctrl+Shift+Space", MOD_CONTROL | MOD_SHIFT, 0x20),
        ("Ctrl+Alt+Shift+F12", MOD_CONTROL | MOD_ALT | MOD_SHIFT, 0x7B),
    ],
)
def test_parse_hotkey(text: str, mods: int, vk: int) -> None:
    assert parse_hotkey(text) == (mods | MOD_NOREPEAT, vk)


@pytest.mark.parametrize("text", ["", "E", "Win+", "Hyper+E", "Ctrl+Alt+Delete", "Ctrl+Alt+F13"])
def test_parse_hotkey_rejects(text: str) -> None:
    with pytest.raises(ValueError):
        parse_hotkey(text)


def test_every_offered_choice_parses() -> None:
    for choice in HOTKEY_CHOICES:
        parse_hotkey(choice)


def test_register_and_unregister_round_trip() -> None:
    hotkey = GlobalHotkey(0x7E51)
    # An obscure combination so the test never takes a shortcut someone uses.
    assert hotkey.register(0, "Ctrl+Alt+Shift+F12")
    assert hotkey.registered == "Ctrl+Alt+Shift+F12"
    hotkey.unregister()
    assert hotkey.registered is None


def test_event_filter_fires_only_for_its_id() -> None:
    calls: list[int] = []
    event_filter = HotkeyEventFilter(0x7E51, lambda: calls.append(1))
    msg = wintypes.MSG()
    msg.message = WM_HOTKEY
    msg.wParam = 0x1234
    assert event_filter.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (
        False,
        0,
    )
    msg.wParam = 0x7E51
    assert event_filter.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (
        True,
        0,
    )
    assert event_filter.nativeEventFilter(b"xcb_generic_event_t", ctypes.addressof(msg)) == (
        False,
        0,
    )
    assert calls == [1]


def test_event_filter_passes_on_changes_to_windows_settings_and_time() -> None:
    calls: list[str] = []
    event_filter = HotkeyEventFilter(
        0x7E51,
        lambda: calls.append("hotkey"),
        on_message={
            WM_SETTINGCHANGE: lambda _: calls.append("setting"),
            WM_TIMECHANGE: lambda _: calls.append("time"),
        },
    )
    msg = wintypes.MSG()
    for number in (WM_SETTINGCHANGE, WM_TIMECHANGE, 0x0200):
        msg.message = number
        # Never swallowed: Qt follows the same messages for its own purposes.
        assert event_filter.nativeEventFilter(b"windows_generic_MSG", ctypes.addressof(msg)) == (
            False,
            0,
        )
    assert calls == ["setting", "time"]


def test_system_settings_are_booleans() -> None:
    assert isinstance(animations_enabled(), bool)
    assert isinstance(high_contrast_enabled(), bool)


def test_system_zone_is_a_valid_iana_zone() -> None:
    zone = system_zone()
    ZoneInfo(zone)
    assert "/" in zone or zone == "UTC"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("Asia/Calcutta", "Asia/Kolkata"),
        ("Asia/Kolkata", "Asia/Kolkata"),
        ("Europe/Kiev", "Europe/Kyiv"),
        ("Not/AZone", "UTC"),
        ("../../etc/passwd", "UTC"),
        ("", "UTC"),
    ],
)
def test_normalise_zone(raw: str, expected: str) -> None:
    assert normalise_zone(raw) == expected


def test_monotonic_time_counts_while_the_pc_sleeps() -> None:
    # The clean-up clock guard compares the wall clock with monotonic time. On Windows,
    # time.monotonic reads QueryPerformanceCounter, which Microsoft documents as counting
    # "including the time when the machine was in a sleep state such as standby, hibernate,
    # or connected standby", so a night asleep is not mistaken for a clock jump.
    import time

    assert time.get_clock_info("monotonic").implementation == "QueryPerformanceCounter()"


def test_the_pc_is_described_with_processor_and_graphics(tmp_path: Path) -> None:
    from eva.infra.windows.system import describe_pc

    said = describe_pc(tmp_path)
    assert re.search(r"^Processor: \d{1,3}% busy\.$", said, re.M)
    assert re.search(r"^Memory: [\d.]+ GB free of [\d.]+ GB\.$", said, re.M)
    assert "Graphics: " in said
