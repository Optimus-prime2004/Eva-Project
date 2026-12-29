"""Which programs are installed, from the places Windows itself lists them in: the Start menu, the
"App Paths" keys and the Apps folder (Microsoft Store). Only names and what they start; nothing is
opened or run. Slow, so never on the window's thread."""

from __future__ import annotations

import ctypes
import re
from collections.abc import Callable, Iterable, Iterator
from ctypes import byref, c_int, c_uint, c_void_p, c_wchar_p, create_unicode_buffer
from pathlib import Path

from eva.infra.audio.com import ComError, Guid, Scope, Unknown, com, free

STORE = "store:"
# Family name, 13 characters of the publisher, and which app of the package.
STORE_ID = re.compile(r"[A-Za-z0-9.\-]{3,50}_[a-z0-9]{13}![A-Za-z0-9._\-]{1,64}")
_PATHS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
_SHELL_LINK = "00021401-0000-0000-C000-000000000046"
_ISHELL_LINK = "000214F9-0000-0000-C000-000000000046"
_IPERSIST_FILE = "0000010b-0000-0000-C000-000000000046"
_ISHELL_ITEM = "43826d1e-e718-42ee-bc55-a1e261c37bfe"
_IENUM_ITEMS = "70629033-e363-4a28-a567-0db78006e6d7"
_BHID_ENUM = "94f60519-2850-4924-aa5a-d15e84868039"
_ACTIVATION = "45BA127D-10A8-46EA-8AB7-56EA9078943C"
_IACTIVATION = "2e941141-7f97-4756-ba1d-9decde894a3d"
_NORMAL, _PARSING = 0, 0x80018001
_LONGEST = 1024
_MOST = 2000


def start_menus(env: Callable[[str], str | None]) -> list[Path]:
    under = Path("Microsoft") / "Windows" / "Start Menu" / "Programs"
    return [Path(base) / under for base in (env("PROGRAMDATA"), env("APPDATA")) if base]


def shortcuts(folders: Iterable[Path]) -> Iterator[tuple[str, str]]:
    """Start menu entries that start a program with nothing passed to it."""
    links = [link for folder in folders if folder.is_dir() for link in folder.rglob("*.lnk")]
    with com() as scope:
        shell = scope.create(_SHELL_LINK, _ISHELL_LINK)
        file = _as(scope, shell, _IPERSIST_FILE)
        for link in links[:_MOST]:
            target, more = create_unicode_buffer(_LONGEST), create_unicode_buffer(_LONGEST)
            try:
                file.call(5, [c_wchar_p, c_uint], str(link), 0)
                shell.call(3, [c_void_p, c_int, c_void_p, c_uint], target, _LONGEST, None, 0)
                shell.call(10, [c_void_p, c_int], more, _LONGEST)
            except ComError:
                continue
            if target.value.casefold().endswith(".exe") and not more.value.strip():
                yield link.stem, target.value


def registered() -> Iterator[tuple[str, str]]:
    """Programs that registered their own path with Windows."""
    import winreg

    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(root, _PATHS) as key:
                names = [winreg.EnumKey(key, i) for i in range(winreg.QueryInfoKey(key)[0])]
        except OSError:
            continue
        for name in names[:_MOST]:
            try:
                with winreg.OpenKey(root, rf"{_PATHS}\{name}") as key:
                    path = winreg.QueryValueEx(key, "")[0]
            except OSError:
                continue
            path = path.strip().strip('"') if isinstance(path, str) else ""
            if path.casefold().endswith(".exe"):
                yield Path(path).stem, path


def store_apps() -> Iterator[tuple[str, str]]:
    shell = ctypes.WinDLL("shell32")
    shell.SHCreateItemFromParsingName.argtypes = [c_wchar_p, c_void_p, c_void_p, c_void_p]
    with com() as scope:
        pointer = c_void_p()
        made = shell.SHCreateItemFromParsingName(
            "shell:AppsFolder", None, byref(Guid.of(_ISHELL_ITEM)), byref(pointer)
        )
        if made != 0:
            return
        folder = scope.keep(pointer)
        items = scope.got(
            folder, 3, [c_void_p, c_void_p, c_void_p],
            None, byref(Guid.of(_BHID_ENUM)), byref(Guid.of(_IENUM_ITEMS)),
        )  # fmt: skip
        for _ in range(_MOST):
            one, count = c_void_p(), c_uint()
            if items.call(3, [c_uint, c_void_p, c_void_p], 1, byref(one), byref(count)) != 0:
                return
            item = Unknown(one)
            try:
                name, app = _text(item, _NORMAL), _text(item, _PARSING)
            except ComError:
                continue
            finally:
                item.release()
            if STORE_ID.fullmatch(app):
                yield name, STORE + app


def start_store_app(app: str) -> int:
    """Start a Store app by its id, as the Start menu does. Its process, so it did start."""
    with com() as scope:
        manager = scope.create(_ACTIVATION, _IACTIVATION)
        process = c_uint()
        manager.call(3, [c_wchar_p, c_wchar_p, c_uint, c_void_p], app, None, 0, byref(process))
        return process.value


def store_version(app: str) -> str | None:
    """The installed package behind an app's id, with its version. None: it isn't installed."""
    kernel = ctypes.WinDLL("kernel32")
    family = app.split("!")[0]
    count, length = c_uint(), c_uint()
    kernel.GetPackagesByPackageFamily.argtypes = [c_wchar_p] + [c_void_p] * 4
    kernel.GetPackagesByPackageFamily(family, byref(count), None, byref(length), None)
    if not count.value or not length.value:
        return None
    names, text = (c_wchar_p * count.value)(), create_unicode_buffer(length.value)
    failed = kernel.GetPackagesByPackageFamily(family, byref(count), names, byref(length), text)
    return None if failed or not names[0] else str(names[0])


def _text(item: Unknown, kind: int) -> str:
    pointer = c_void_p()
    item.call(5, [c_uint, c_void_p], kind, byref(pointer))
    try:
        return ctypes.wstring_at(pointer.value) if pointer.value else ""
    finally:
        free(pointer.value)


def _as(scope: Scope, source: Unknown, interface: str) -> Unknown:
    return scope.got(source, 0, [c_void_p], byref(Guid.of(interface)))
