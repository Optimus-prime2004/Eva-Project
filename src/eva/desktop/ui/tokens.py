"""Eva's design tokens: one place for every colour, size, space and radius.

Two palettes share one type scale, spacing scale and radius scale. The dark palette is the
owner's brief (E0.1 §2); where a briefed colour was too faint for small text, a text-safe
variant sits beside it (``accent_text`` next to ``accent``) and the brief's value is kept for
graphics. ``tests/gui/test_design_system.py`` checks every text role against WCAG AA.

Colours are ``#RRGGBB``, or ``#AARRGGBB`` for translucent washes (QColor's order).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class TypeScale:
    """Pixel sizes at 100 % text size."""

    caption: int = 12
    small: int = 13
    body: int = 15
    lead: int = 17
    title: int = 22
    display: int = 30


@dataclass(frozen=True)
class Spacing:
    xxs: int = 4
    xs: int = 8
    sm: int = 12
    md: int = 16
    lg: int = 24
    xl: int = 32
    xxl: int = 40


@dataclass(frozen=True)
class Radii:
    small: int = 8  # chips inside controls, menu items
    control: int = 10  # buttons, fields
    medium: int = 12  # bubbles, panels
    large: int = 18  # floating windows, the composer
    pill: int = 999


TARGET = 40  # smallest interactive height in px (Fluent's comfortable size)


@dataclass(frozen=True)
class Tokens:
    name: str
    is_dark: bool
    # Surfaces, back to front.
    bg: str  # window canvas
    bg_alt: str  # sidebar and quiet panels
    surface: str  # raised: fields, menus, the composer
    surface_hi: str  # hover and pressed
    wash: str  # translucent tint for your own messages
    border: str  # soft dividers
    control_border: str  # edges of fields and toggles (3:1)
    # Text.
    text: str
    text_muted: str
    text_faint: str  # disabled only; WCAG exempts disabled controls
    # Brand.
    accent: str  # Eva violet, for graphics
    accent_text: str  # violet that small text can use
    accent_strong: str  # primary button fill
    accent_hover: str  # primary button under the pointer
    on_accent: str
    accent_soft: str  # translucent violet: selection, the current page
    cyan: str  # second accent, for graphics
    cyan_text: str
    # Status.
    success: str
    warning: str
    error: str
    success_soft: str
    warning_soft: str
    error_soft: str
    # Focus, depth, trust.
    focus: str
    shadow: str
    trust: str  # the approval window's band: never used by chat surfaces
    trust_bg: str
    type: TypeScale = field(default_factory=TypeScale)
    space: Spacing = field(default_factory=Spacing)
    radius: Radii = field(default_factory=Radii)


DARK = Tokens(
    name="dark",
    is_dark=True,
    bg="#090D18",
    bg_alt="#101625",
    surface="#171F32",
    surface_hi="#1F2942",
    wash="#2E8B5CF6",
    border="#222B41",
    control_border="#5B6B91",
    text="#F8FAFC",
    text_muted="#A1AEC3",
    text_faint="#5E6A82",
    accent="#8B5CF6",
    accent_text="#A78BFA",
    accent_strong="#7C3AED",
    accent_hover="#6D28D9",
    on_accent="#FFFFFF",
    accent_soft="#338B5CF6",
    cyan="#22D3EE",
    cyan_text="#22D3EE",
    success="#34D399",
    warning="#FBBF24",
    error="#F87171",
    success_soft="#2434D399",
    warning_soft="#24FBBF24",
    error_soft="#26F87171",
    focus="#22D3EE",
    shadow="#99000000",
    trust="#22D3EE",
    trust_bg="#0C1322",
)

LIGHT = Tokens(
    name="light",
    is_dark=False,
    bg="#F4F5F9",
    bg_alt="#ECEEF4",
    surface="#FFFFFF",
    surface_hi="#E8EAF1",
    wash="#1F7C3AED",
    border="#DCDFE8",
    control_border="#7A8399",
    text="#0B1020",
    text_muted="#4B5568",
    text_faint="#A3AABA",
    accent="#7C3AED",
    accent_text="#6D28D9",
    accent_strong="#6D28D9",
    accent_hover="#5B21B6",
    on_accent="#FFFFFF",
    accent_soft="#247C3AED",
    cyan="#0891B2",
    cyan_text="#0E7490",
    success="#047857",
    warning="#92400E",
    error="#B91C1C",
    success_soft="#1A047857",
    warning_soft="#1FD97706",
    error_soft="#1AB91C1C",
    focus="#6D28D9",
    shadow="#330B1020",
    trust="#0E7490",
    trust_bg="#E6F4F8",
)

THEMES = {DARK.name: DARK, LIGHT.name: LIGHT}


def _channels(colour: str) -> tuple[int, int, int, int]:
    """``#RRGGBB`` or ``#AARRGGBB`` to (r, g, b, a)."""
    digits = colour.lstrip("#")
    if len(digits) == 6:
        return int(digits[0:2], 16), int(digits[2:4], 16), int(digits[4:6], 16), 255
    if len(digits) == 8:
        a, r, g, b = (int(digits[i : i + 2], 16) for i in (0, 2, 4, 6))
        return r, g, b, a
    raise ValueError(f"not a colour: {colour!r}")


def qss(colour: str) -> str:
    """A token as Qt style sheet text: translucent tokens become ``rgba()``."""
    r, g, b, a = _channels(colour)
    return colour if a == 255 else f"rgba({r}, {g}, {b}, {a})"


def _luminance(colour: str) -> float:
    def linear(channel: int) -> float:
        c = channel / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b, _ = _channels(colour)
    return 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)


def contrast(foreground: str, background: str) -> float:
    """WCAG 2.x contrast ratio between two opaque colours."""
    lighter, darker = sorted((_luminance(foreground), _luminance(background)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def scaled(px: int, text_scale: int) -> int:
    """A type size at the owner's text size (a percentage)."""
    return round(px * text_scale / 100)
