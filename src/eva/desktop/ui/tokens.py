"""Eva's design tokens: one place for every colour, size, space and radius.

Three palettes share one type scale, spacing scale and radius scale: Arc Blue ("dark"), Royal
Violet ("violet") and Arctic ("light"). Where a colour is too faint for small text, a text-safe
variant sits beside it (``accent_text`` next to ``accent``).
``tests/gui/test_design_system.py`` checks every text role against WCAG AA.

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


@dataclass(frozen=True)
class CoreColours:
    """The light in Eva's core. ``glow`` scales the bloom."""

    a: str
    b: str
    think: str
    think2: str
    success: str
    warning: str
    error: str
    rest: str
    metal: str
    key: str  # the lamp
    safe: str  # the outer ring while nothing is wrong
    glow: float = 1.0
    light: bool = False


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
    core: CoreColours
    type: TypeScale = field(default_factory=TypeScale)
    space: Spacing = field(default_factory=Spacing)
    radius: Radii = field(default_factory=Radii)


DARK = Tokens(
    name="dark",
    is_dark=True,
    bg="#030609",
    bg_alt="#080F18",
    surface="#0D1722",
    surface_hi="#15242F",
    wash="#2600D9FF",
    border="#1E3142",
    control_border="#56738A",
    text="#EAF7FF",
    text_muted="#9DB3C2",
    text_faint="#5C7180",
    accent="#00D9FF",
    accent_text="#4FE3FF",
    accent_strong="#00C2E6",
    accent_hover="#33D6F5",
    on_accent="#00212B",
    accent_soft="#2400D9FF",
    cyan="#2979FF",
    cyan_text="#8DB8FF",
    success="#20E6A1",
    warning="#FFB547",
    error="#FF6B7A",
    success_soft="#2420E6A1",
    warning_soft="#24FFB547",
    error_soft="#26FF6B7A",
    focus="#EAF7FF",
    shadow="#99000000",
    trust="#FFB547",
    trust_bg="#0F1418",
    core=CoreColours(
        "#00D9FF",
        "#2979FF",
        "#4A86FF",
        "#8866FF",
        "#20E6A1",
        "#FFB547",
        "#FF6B7A",
        "#9DB3C2",
        "#C9D8E2",
        "#EAF4FF",
        "#00D9FF",
    ),
)

VIOLET = Tokens(
    name="violet",
    is_dark=True,
    bg="#070713",
    bg_alt="#0E0E20",
    surface="#17172E",
    surface_hi="#21213F",
    wash="#2E9A7BFF",
    border="#2E2D52",
    control_border="#6D6A9A",
    text="#F1EFFF",
    text_muted="#AEABCB",
    text_faint="#69668A",
    accent="#9A7BFF",
    accent_text="#B7A0FF",
    accent_strong="#9A7BFF",
    accent_hover="#B29AFF",
    on_accent="#120A33",
    accent_soft="#339A7BFF",
    cyan="#5E8BFF",
    cyan_text="#A3BEFF",
    success="#2FE0A6",
    warning="#FFB547",
    error="#FF7085",
    success_soft="#242FE0A6",
    warning_soft="#24FFB547",
    error_soft="#26FF7085",
    focus="#F1EFFF",
    shadow="#99000000",
    trust="#FFB547",
    trust_bg="#14131C",
    core=CoreColours(
        "#9A7BFF",
        "#5B4BFF",
        "#5E8BFF",
        "#C06BFF",
        "#2FE0A6",
        "#FFB547",
        "#FF7085",
        "#AEABCB",
        "#D2D0E4",
        "#F0EDFF",
        "#9A7BFF",
        1.05,
    ),
)

LIGHT = Tokens(
    name="light",
    is_dark=False,
    bg="#E9F0F4",
    bg_alt="#F6FAFC",
    surface="#FFFFFF",
    surface_hi="#DFE9EF",
    wash="#1F006F92",
    border="#C3D2DB",
    control_border="#6F8592",
    text="#16212A",
    text_muted="#4A5C69",
    text_faint="#93A4AF",
    accent="#006F92",
    accent_text="#00607F",
    accent_strong="#006F92",
    accent_hover="#00576F",
    on_accent="#FFFFFF",
    accent_soft="#24006F92",
    cyan="#2F6FD0",
    cyan_text="#235BB0",
    success="#0B6B49",
    warning="#855000",
    error="#B3263A",
    success_soft="#1A0B7A53",
    warning_soft="#24C27A00",
    error_soft="#1AC22F43",
    focus="#16212A",
    shadow="#33081820",
    trust="#855000",
    trust_bg="#FFF6E6",
    core=CoreColours(
        "#006F92",
        "#2F6FD0",
        "#2F62C9",
        "#6A4FD0",
        "#0B7A53",
        "#9A5B00",
        "#C22F43",
        "#4D606D",
        "#8FA3B0",
        "#FFFFFF",
        "#006F92",
        0.9,
        light=True,
    ),
)

THEMES = {t.name: t for t in (DARK, VIOLET, LIGHT)}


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
