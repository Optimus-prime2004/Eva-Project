"""Shared test configuration.

GUI tests run on Qt's offscreen platform unless EVA_GUI_REAL=1, which uses the real Windows
platform (used for the launch verification run).
"""

from __future__ import annotations

import os
from collections.abc import Iterator

import pytest

if os.environ.get("EVA_GUI_REAL") != "1":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _close_stores() -> Iterator[None]:
    yield
    from tests.helpers import close_all_stores

    close_all_stores()


def pytest_report_header() -> str:
    platform = os.environ.get("QT_QPA_PLATFORM", "windows (real desktop)")
    return f"Qt platform for GUI tests: {platform}"
