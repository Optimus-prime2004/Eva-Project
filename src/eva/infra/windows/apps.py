"""Finding and starting programs. Only an ``.exe`` file by its full path, with nothing after it:
there is no command line here that a message, a file or a model could reach."""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path

from eva.core.services.apps import App, AppError

# Programs whose purpose is to run other things, or to change Windows itself.
_NEVER = frozenset(
    """
    cmd powershell powershell_ise pwsh wt windowsterminal openconsole conhost wsl wslhost bash sh
    zsh git-bash mintty ssh wscript cscript mshta rundll32 regsvr32 regsvcs regasm installutil
    msbuild csc reg regedit regedt32 msiexec certutil bitsadmin schtasks at sc net net1 netsh wmic
    taskkill format diskpart vssadmin bcdedit shutdown takeown icacls cacls forfiles pcalua
    control mmc runas psexec python pythonw py node java javaw perl ruby php deno bun
    """.split()
)
# Windows' own folder holds many more that can: there, only these.
_WINDOWS_OWN = frozenset("calc notepad explorer mspaint write charmap snippingtool magnify".split())
_DETACHED = 0x00000008 | 0x00000200  # no console, and Ctrl+C here doesn't reach it
_CHROMIUM = {
    "chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Firefox",
    "brave": "Brave", "opera": "Opera", "vivaldi": "Vivaldi",
}  # fmt: skip


def _default_browser() -> Path | None:
    """The browser Windows opens web pages with."""
    try:
        import winreg

        where = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, where) as key:
            kind = str(winreg.QueryValueEx(key, "ProgId")[0])
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, rf"{kind}\shell\open\command") as key:
            command = str(winreg.QueryValueEx(key, "")[0])
    except ImportError, OSError:
        return None
    match = re.match(r'"([^"]+\.exe)"|(\S+\.exe)', command, re.I)
    return Path(match.group(1) or match.group(2)) if match else None


def _first(*paths: Path) -> Path | None:
    return next((p for p in paths if p.is_file()), None)


# What else each program is called.
ALSO: dict[str, tuple[str, ...]] = {
    "calculator": ("calc", "calculater", "கால்குலேட்டர்", "கால்குலேட்டர", "கணிப்பான்"),
    "notepad": ("note pad", "நோட்பேட்", "நோட்பேட"),
    "explorer": ("explorer", "windows explorer", "files", "my files", "folders",
                 "ஃபைல் எக்ஸ்ப்ளோரர்", "பைல் எக்ஸ்ப்ளோரர்"),
    "browser": ("browser", "web browser", "internet", "பிரவுசர்", "பிரௌசர்", "உலாவி"),
    "vscode": ("visual studio code", "vs code", "code editor", "விஎஸ் கோட்", "வி எஸ் கோட்"),
}  # fmt: skip


class WindowsApps:
    def __init__(
        self,
        browser: Callable[[], Path | None] = _default_browser,
        run: Callable[..., object] = subprocess.Popen,
    ) -> None:
        self._browser = browser
        self._run = run
        self._found: list[App] | None = None

    def built_in(self) -> list[App]:
        if self._found is None:
            self._found = self._look()
        return self._found

    def _look(self) -> list[App]:
        windows = Path(os.environ.get("SYSTEMROOT", r"C:\Windows"))
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        programs = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        code = Path("Microsoft VS Code") / "Code.exe"
        browser = self._browser()
        known = _CHROMIUM.get(browser.stem.casefold(), "") if browser else ""
        browser_names = (*ALSO["browser"], known, known.split(" ")[-1])
        wanted: tuple[tuple[str, str, Path | None, tuple[str, ...]], ...] = (
            ("calculator", "Calculator", _first(windows / "System32" / "calc.exe"),
             ALSO["calculator"]),
            ("notepad", "Notepad", _first(windows / "System32" / "notepad.exe",
             windows / "notepad.exe"), ALSO["notepad"]),
            ("explorer", "File Explorer", _first(windows / "explorer.exe"), ALSO["explorer"]),
            ("browser", f"Browser ({known})" if known else "Browser", browser, browser_names),
            ("vscode", "VS Code", _first(local / "Programs" / code, programs / code),
             ALSO["vscode"]),
        )  # fmt: skip
        found: list[App] = []
        for app_id, name, path, also in wanted:
            if path is None:
                continue
            try:
                real, _ = self.check(str(path))
            except AppError:
                continue
            found.append(App(app_id, name, real, tuple(a for a in also if a)))
        return found

    def check(self, path: str) -> tuple[str, str]:
        if path.startswith(("\\\\", "//")):
            raise AppError("Eva only opens programs on this PC, not on a network.")
        try:
            real = Path(path).resolve(strict=True)
        except OSError:
            raise AppError("Eva can't find that program.") from None
        if str(real).startswith("\\\\") or not real.is_file() or real.suffix.casefold() != ".exe":
            raise AppError("Choose a program: a file that ends in .exe on this PC.")
        name = real.stem.casefold()
        windows = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")).resolve()
        if {name, re.sub(r"[\d.]+$", "", name)} & _NEVER or (
            real.is_relative_to(windows) and name not in _WINDOWS_OWN
        ):
            raise AppError("That program can run commands or change Windows, so Eva won't open it.")
        home = Path.home().resolve()
        temporary = Path(os.environ.get("TEMP") or home / "AppData" / "Local" / "Temp")
        for where in (home / "Downloads", temporary):
            if real.is_relative_to(where.resolve()):
                raise AppError("That file was downloaded. Choose an installed program.")
        return str(real), real.stem[:60]

    def fingerprint(self, program: str) -> str | None:
        try:
            real, _ = self.check(program)
            facts = os.stat(real)
        except AppError, OSError:
            return None
        if real != program:
            return None
        said = f"{real}|{facts.st_size}|{facts.st_mtime_ns}|{facts.st_dev}|{facts.st_ino}"
        return hashlib.sha256(said.encode()).hexdigest()

    def start(self, program: str) -> None:
        kept = {
            k: v
            for k, v in os.environ.items()
            if not k.upper().startswith(("EVA_", "PYTHON", "QT_", "VIRTUAL_ENV", "OLLAMA_"))
        }
        self._run(
            [program],
            cwd=str(Path.home()),
            env=kept,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=_DETACHED if os.name == "nt" else 0,
        )
