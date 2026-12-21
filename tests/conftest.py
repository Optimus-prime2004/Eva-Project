"""Shared test configuration.

GUI tests run on Qt's offscreen platform unless EVA_GUI_REAL=1, which uses the real Windows
platform (used for the launch verification run).
"""

from __future__ import annotations

import os

if os.environ.get("EVA_GUI_REAL") != "1":
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
