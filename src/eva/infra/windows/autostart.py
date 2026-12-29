"""Start with Windows: one value in the owner's own Run key, written only when they ask for it."""

from __future__ import annotations

import sys
import winreg
from pathlib import Path

RUN = r"Software\Microsoft\Windows\CurrentVersion\Run"
LONGEST = 260  # Windows ignores a longer command


class Autostart:
    def __init__(self, name: str, command: str, key: str = RUN) -> None:
        self._name, self._command, self._key = name, command, key

    def is_on(self) -> bool:
        """Whether Windows starts exactly this Eva, with this data folder."""
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._key) as key:
                return bool(winreg.QueryValueEx(key, self._name)[0] == self._command)
        except OSError:
            return False

    def set(self, on: bool) -> bool:
        """Whether it is now as asked."""
        try:
            if on and len(self._command) <= LONGEST:
                with winreg.CreateKey(winreg.HKEY_CURRENT_USER, self._key) as key:
                    winreg.SetValueEx(key, self._name, 0, winreg.REG_SZ, self._command)
            elif not on and self.is_on():
                access = winreg.KEY_SET_VALUE
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self._key, 0, access) as key:
                    winreg.DeleteValue(key, self._name)
        except OSError:
            pass
        return self.is_on() is on


def start_command(folder: Path, *, demo: bool) -> str:
    """How to start this Eva again, in the tray."""
    program = Path(sys.executable).with_name("pythonw.exe")
    script = Path(__file__).parents[4] / "scripts" / "start.pyw"
    more = ["--demo"] if demo else []
    where = str(folder)
    if where.endswith("\\"):  # "D:\\": before a closing quote it would have to be doubled
        where += "."
    return " ".join(
        [f'"{program}"', f'"{script}"', "--minimized", *more, "--data-dir", f'"{where}"']
    )
