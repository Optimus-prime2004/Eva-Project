"""Architecture guards: layer boundaries and the no-network rule (SECURITY.md §12)."""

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


# The one file that may open a connection, and only to this PC (tests/unit/test_ollama.py).
LOOPBACK_ONLY = SRC / "infra" / "ai" / "ollama.py"
# The one file that may reach the internet: online look-ups, off until the owner switches them on
# (tests/integration/test_live_answers.py).
ONLINE = SRC / "infra" / "live.py"
# These build or take apart a web address, as text. They can't connect to anything.
READS_ADDRESSES = (
    SRC / "core" / "policy" / "web.py",
    SRC / "core" / "policy" / "message.py",
    SRC / "core" / "live" / "sources.py",
    SRC / "core" / "live" / "service.py",
    SRC / "core" / "mail" / "accounts.py",
)


def test_no_network_modules_anywhere_else_in_eva() -> None:
    offenders = [
        f"{p.relative_to(SRC)}: {name}"
        for p in _py_files(SRC)
        if p not in (LOOPBACK_ONLY, ONLINE)
        for name in _imports(p)
        if _matches(name, NETWORK_MODULES)
        and not (p in READS_ADDRESSES and name.startswith("urllib.parse"))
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


# The files that may start a program: Ollama, the owner's approved programs, and Eva's own speech
# and document processes. Each names a program file; none goes through a shell.
STARTERS = (
    LOOPBACK_ONLY,
    SRC / "infra" / "windows" / "apps.py",
    SRC / "infra" / "speech" / "client.py",
    SRC / "infra" / "document_process.py",
)


def test_only_four_files_start_other_programs() -> None:
    offenders = [
        str(p.relative_to(SRC))
        for p in _py_files(SRC)
        if p not in STARTERS and _imports(p) & {"subprocess", "multiprocessing"}
    ]
    assert offenders == []


def test_no_program_is_started_through_a_shell() -> None:
    for path in _py_files(SRC):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call):
                named = ast.unparse(node.func)
                assert not any(k.arg == "shell" for k in node.keywords), path
                assert named not in {"os.system", "os.popen", "os.startfile"}, path


def test_the_one_connection_goes_to_this_pc() -> None:
    source = LOOPBACK_ONLY.read_text(encoding="utf-8")
    tree = ast.parse(source)
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and "HTTPConnection" in ast.unparse(node.func)
    ]
    assert [ast.unparse(c.args[0]) for c in calls] == ["HOST"]
    assert 'HOST = "127.0.0.1"' in source
    assert source.count("HOST =") == 1
    for other in ("urllib", "ssl", "HTTPSConnection", "create_connection", "set_tunnel"):
        assert other not in source
