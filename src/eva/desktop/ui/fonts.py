"""Bundled fonts: Mukta Malar (Tamil and Latin) for the interface, JetBrains Mono for exact text.

Both are SIL OFL 1.1; the licences sit next to the font files. If loading fails, Eva falls
back to fonts that ship with Windows (Nirmala UI, Cascadia Mono).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtGui import QFontDatabase

FONT_DIR = Path(__file__).resolve().parent / "assets" / "fonts"
UI_FALLBACK = "Nirmala UI"
MONO_FALLBACK = "Cascadia Mono"


@dataclass(frozen=True)
class FontFamilies:
    ui: str
    mono: str
    bundled: bool


def _load(folder: Path) -> str | None:
    family: str | None = None
    for path in sorted(folder.glob("*.ttf")):
        font_id = QFontDatabase.addApplicationFont(str(path))
        if font_id < 0:
            return None
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families:
            family = family or families[0]
    return family


def load_fonts() -> FontFamilies:
    ui = _load(FONT_DIR / "mukta-malar")
    mono = _load(FONT_DIR / "jetbrains-mono")
    return FontFamilies(ui=ui or UI_FALLBACK, mono=mono or MONO_FALLBACK, bundled=bool(ui and mono))
