"""Architecture guards: layer boundaries and the E0 no-network rule (SECURITY.md §12)."""

from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "src" / "eva"

NETWORK_MODULES = {
    "socket",
    "ssl",
    "http",
    "urllib",
    "asyncio",
    "ftplib",
    "smtplib",
    "poplib",
    "imaplib",
    "xmlrpc",
    "socketserver",
    "telnetlib",
    "requests",
    "httpx",
    "aiohttp",
    "websockets",
    "PySide6.QtNetwork",
    "PySide6.QtWebSockets",
    "PySide6.QtWebEngineCore",
}
CORE_FORBIDDEN = {"PySide6", "sqlite3", "ctypes", "pydantic", "eva.infra", "eva.desktop", "eva.app"}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def _matches(name: str, banned: set[str]) -> bool:
    return any(name == b or name.startswith(b + ".") for b in banned)


def _py_files(root: Path) -> list[Path]:
    files = sorted(root.rglob("*.py"))
    assert files, f"no Python files under {root}"
    return files


def test_core_imports_no_infra_qt_or_storage() -> None:
    offenders = [
        f"{p.relative_to(SRC)}: {name}"
        for p in _py_files(SRC / "core")
        for name in _imports(p)
        if _matches(name, CORE_FORBIDDEN)
    ]
    assert offenders == []


def test_no_network_modules_anywhere_in_eva() -> None:
    offenders = [
        f"{p.relative_to(SRC)}: {name}"
        for p in _py_files(SRC)
        for name in _imports(p)
        if _matches(name, NETWORK_MODULES)
    ]
    assert offenders == []


def test_ui_does_not_touch_storage_or_policy_directly() -> None:
    banned = {"sqlite3", "eva.infra.storage", "eva.core.policy", "eva.core.services"}
    offenders = [
        f"{p.relative_to(SRC)}: {name}"
        for p in _py_files(SRC / "desktop")
        for name in _imports(p)
        if _matches(name, banned)
    ]
    assert offenders == []
