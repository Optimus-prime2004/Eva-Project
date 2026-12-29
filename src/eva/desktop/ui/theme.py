"""Theme manager and style sheet (E0.1 §1-2).

One ``ThemeManager`` per application turns the tokens into a Qt style sheet and palette. It
follows Windows when the owner picks "system", scales type for the owner's text size, and
steps aside entirely when Windows high contrast is on: then Eva keeps the system colours.

Chat surfaces and the trusted approval window use different style vocabularies (``bubble``
against ``trusted``), and chat text is always plain, so nothing typed can look like an
approval.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import ClassVar

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from eva.desktop.ui.fonts import FontFamilies
from eva.desktop.ui.tokens import DARK, LIGHT, TARGET, THEMES, Tokens, qss, scaled

__all__ = [
    "FIGURES",
    "MODES",
    "TARGET",
    "ThemeManager",
    "active_tokens",
    "high_contrast_active",
    "install_theme",
    "stylesheet",
]

FIGURES = QFont.Tag("tnum")
MODES = ("dark", "violet", "light", "system")
SchemeSource = Callable[[], Qt.ColorScheme]


def stylesheet(t: Tokens, fonts: FontFamilies, text_scale: int = 100) -> str:
    def px(size: int) -> str:
        return f"{scaled(size, text_scale)}px"

    ty, rad = t.type, t.radius
    ui, mono = fonts.ui, fonts.mono
    c = {k: qss(v) for k, v in vars(t).items() if isinstance(v, str) and v.startswith("#")}
    return f"""
* {{ font-family: "{ui}"; font-size: {px(ty.body)}; }}
QMainWindow, QDialog, QWidget#Root, QWidget#Canvas {{ background: {c["bg"]}; color: {c["text"]}; }}
QWidget {{ color: {c["text"]}; }}
QToolTip {{
    background: {c["surface"]}; color: {c["text"]}; border: 1px solid {c["border"]};
    padding: 6px 8px; font-size: {px(ty.small)};
}}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}

/* Shell */
QWidget#Sidebar {{ background: {c["bg_alt"]}; border-right: 1px solid {c["border"]}; }}
QLabel#DemoStrip {{
  background: {c["warning_soft"]}; color: {c["warning"]}; font-size: {px(ty.small)};
  font-weight: 600; padding: 3px 12px;
}}
QWidget#TopBar {{ background: {c["bg"]}; border-bottom: 1px solid {c["border"]}; }}
QWidget[rule="true"] {{ background: {c["border"]}; }}

/* Type */
QLabel[role="display"] {{
    font-size: {px(ty.display)}; font-weight: 600; letter-spacing: -0.4px;
}}
QLabel[role="title"] {{ font-size: {px(ty.title)}; font-weight: 600; }}
QLabel[role="pageTitle"] {{ font-size: {px(ty.lead)}; font-weight: 600; }}
QLabel[role="heading"] {{ font-size: {px(ty.lead)}; font-weight: 600; }}
QLabel[role="section"] {{ font-size: {px(ty.small)}; font-weight: 600; color: {c["text_muted"]}; }}
QLabel[role="muted"] {{ color: {c["text_muted"]}; }}
QLabel[role="small"] {{ font-size: {px(ty.small)}; color: {c["text_muted"]}; }}
QLabel[role="caption"] {{ font-size: {px(ty.caption)}; color: {c["text_muted"]}; }}
QLabel[role="wordmark"] {{ font-size: {px(ty.lead + 2)}; font-weight: 600; letter-spacing: 0.6px; }}
QLabel[role="mono"] {{ font-family: "{mono}"; font-size: {px(ty.small)}; }}
QLineEdit[role="path"] {{
    font-family: "{mono}"; font-size: {px(ty.small)}; background: transparent;
    border: 1px solid transparent; padding: 0 4px;
}}
QLineEdit[role="path"]:focus {{ border: 2px solid {c["focus"]}; padding: 0 3px; }}
QLabel[role="field"] {{ font-size: {px(ty.small)}; color: {c["text_muted"]}; }}
QLabel[role="detail"] {{ font-size: {px(ty.small)}; }}
QLabel[role="value"] {{ font-size: {px(ty.lead)}; font-weight: 600; }}
QLabel[tone="accent"] {{ color: {c["accent_text"]}; }}
QLabel[tone="cyan"] {{ color: {c["cyan_text"]}; }}
QLabel[tone="success"] {{ color: {c["success"]}; }}
QLabel[tone="warning"] {{ color: {c["warning"]}; }}
QLabel[tone="error"] {{ color: {c["error"]}; }}

/* Buttons */
QPushButton {{
    background: {c["surface"]}; color: {c["text"]}; border: 1px solid {c["border"]};
    border-radius: {rad.control}px; padding: 0 14px; min-height: {TARGET - 2}px; font-weight: 500;
}}
QPushButton:hover {{ background: {c["surface_hi"]}; }}
QPushButton:pressed {{ background: {c["bg_alt"]}; }}
QPushButton:focus {{ border: 2px solid {c["focus"]}; padding: 0 13px; }}
QPushButton:disabled {{ color: {c["text_faint"]}; background: transparent; }}
QPushButton[kind="primary"] {{
    background: {c["accent_strong"]}; color: {c["on_accent"]};
    border: 1px solid {c["accent_strong"]}; font-weight: 600;
}}
QPushButton[kind="primary"]:hover {{ background: {c["accent_hover"]}; }}
QPushButton[kind="primary"]:focus {{ border: 2px solid {c["on_accent"]}; }}
QPushButton[kind="primary"]:disabled {{
    background: {c["surface"]}; color: {c["text_faint"]}; border: 1px solid {c["border"]};
}}
QPushButton[kind="danger"] {{
    background: transparent; color: {c["error"]}; border: 1px solid {c["error"]};
}}
QPushButton[kind="danger"]:hover {{ background: {c["error_soft"]}; }}
QPushButton[kind="danger"]:focus {{ border: 2px solid {c["focus"]}; }}
QPushButton[kind="warning"] {{
    background: transparent; color: {c["warning"]}; border: 1px solid {c["warning"]};
}}
QPushButton[kind="warning"]:hover {{ background: {c["warning_soft"]}; }}
QPushButton[kind="warning"]:focus {{ border: 2px solid {c["focus"]}; }}
QPushButton[kind="ghost"], QPushButton[kind="icon"] {{
    background: transparent; color: {c["text_muted"]}; border: 1px solid transparent;
}}
QPushButton[kind="icon"] {{ padding: 0; }}
QPushButton[kind="ghost"]:hover, QPushButton[kind="icon"]:hover {{
    background: {c["surface_hi"]}; color: {c["text"]};
}}
QPushButton[kind="ghost"]:focus, QPushButton[kind="icon"]:focus {{
    border: 2px solid {c["focus"]};
}}
QPushButton[kind="icon"]:focus {{ padding: 0; }}
QPushButton[kind="chip"] {{
    background: {c["surface"]}; border: 1px solid {c["border"]}; border-radius: {TARGET // 2}px;
    padding: 0 16px; font-weight: 400;
}}
QPushButton[kind="chip"]:hover {{ border-color: {c["accent"]}; background: {c["surface_hi"]}; }}
QPushButton[kind="command"] {{
    background: transparent; border: 1px solid transparent; border-radius: {rad.small}px;
    text-align: left; padding: 0 12px; font-weight: 500;
}}
QPushButton[kind="command"]:hover {{ background: {c["surface_hi"]}; color: {c["accent_text"]}; }}
QPushButton[kind="command"]:focus {{ border: 2px solid {c["focus"]}; padding: 0 11px; }}
QPushButton[kind="nav"] {{
    background: transparent; color: {c["text_muted"]}; border: 1px solid transparent;
    text-align: left; padding: 0 12px;
}}
QPushButton[kind="nav"]:hover {{ background: {c["surface_hi"]}; color: {c["text"]}; }}
QPushButton[kind="nav"]:checked {{
    background: {c["accent_soft"]}; color: {c["text"]}; font-weight: 600;
}}
QPushButton[kind="nav"]:focus {{ border: 2px solid {c["focus"]}; padding: 0 11px; }}
QPushButton[kind="tile"] {{
    background: {c["surface"]}; border: 1px solid {c["border"]}; border-radius: {rad.medium}px;
    padding: 12px; min-height: 64px;
}}
QPushButton[kind="tile"]:checked {{ border: 2px solid {c["accent"]}; padding: 11px; }}
QPushButton[kind="tile"]:focus {{ border: 2px solid {c["focus"]}; padding: 11px; }}
QFrame[segmented="true"] {{
    background: {c["bg_alt"]}; border: 1px solid {c["border"]}; border-radius: {rad.control}px;
}}
QPushButton[segment="true"] {{
    background: transparent; color: {c["text_muted"]}; border: 1px solid transparent;
    border-radius: {rad.small}px; min-height: {TARGET - 8}px; padding: 0 12px;
}}
QPushButton[segment="true"]:hover {{ color: {c["text"]}; }}
QPushButton[segment="true"]:checked {{
    background: {c["surface"]}; color: {c["text"]}; border: 1px solid {c["border"]};
    font-weight: 600;
}}
QPushButton[segment="true"]:focus {{ border: 2px solid {c["focus"]}; }}

/* Fields */
QLineEdit, QPlainTextEdit, QTextEdit, QComboBox, QSpinBox {{
    background: {c["surface"]}; color: {c["text"]}; border: 1px solid {c["control_border"]};
    border-radius: {rad.control}px; padding: 0 12px; min-height: {TARGET - 2}px;
    selection-background-color: {c["accent_strong"]}; selection-color: {c["on_accent"]};
}}
QPlainTextEdit, QTextEdit {{ padding: 8px 12px; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
    border: 2px solid {c["focus"]}; padding: 0 11px;
}}
QPlainTextEdit:focus, QTextEdit:focus {{ padding: 7px 11px; }}
QLineEdit:disabled, QComboBox:disabled {{ color: {c["text_faint"]}; border-color: {c["border"]}; }}
QComboBox::drop-down {{ border: none; width: 28px; }}
QComboBox QAbstractItemView {{
    background: {c["surface"]}; color: {c["text"]}; border: 1px solid {c["border"]};
    selection-background-color: {c["surface_hi"]}; selection-color: {c["text"]}; outline: none;
    padding: 4px;
}}

/* Menus */
QMenu {{
    background: {c["surface"]}; border: 1px solid {c["border"]}; border-radius: {rad.medium}px;
    padding: 6px;
}}
QMenu::item {{ padding: 8px 16px 8px 10px; border-radius: {rad.small}px; color: {c["text"]}; }}
QMenu::item:selected {{ background: {c["surface_hi"]}; }}
QMenu::icon {{ padding-left: 8px; }}
QMenu::separator {{ height: 1px; background: {c["border"]}; margin: 6px 8px; }}

/* Lists and tables */
QTableWidget, QTableView {{
    background: transparent; border: none; gridline-color: transparent; outline: none;
    selection-background-color: {c["surface_hi"]}; selection-color: {c["text"]};
}}
QTableView::item {{ border-bottom: 1px solid {c["border"]}; padding: 0 8px; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
    background: transparent; color: {c["text_muted"]}; border: none;
    border-bottom: 1px solid {c["border"]}; padding: 8px 12px;
    font-size: {px(ty.small)}; font-weight: 600;
}}
QTableCornerButton::section {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle {{ background: {c["control_border"]}; border-radius: 3px; }}
QScrollBar::handle:vertical {{ min-height: 32px; }}
QScrollBar::handle:horizontal {{ min-width: 32px; }}
QScrollBar::handle:hover {{ background: {c["text_muted"]}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

/* Surfaces */
QFrame[panel="true"] {{
    background: {c["surface"]}; border: 1px solid {c["border"]}; border-radius: {rad.medium}px;
}}
QFrame[panel="true"] QLabel {{ background: transparent; }}
QFrame[chip="true"] {{
    background: transparent; border: 1px solid {c["border"]}; border-radius: 14px;
}}
QFrame[chip="true"] QLabel {{ font-size: {px(ty.caption)}; color: {c["text_muted"]}; }}
QFrame[commands="true"] {{
    background: {c["bg_alt"]}; border: 1px solid {c["border"]}; border-radius: {rad.medium}px;
}}
QPlainTextEdit[role="codeView"] {{
    font-family: "{mono}"; font-size: {px(ty.small)}; background: transparent; border: none;
    padding: 2px 8px 8px 8px; min-height: 0;
}}
QPlainTextEdit[role="codeView"]:focus {{ border: 2px solid {c["focus"]}; padding: 0 6px 6px 6px; }}
QSlider {{ min-height: {TARGET - 8}px; background: transparent; }}
QSlider::groove:horizontal {{ height: 4px; border-radius: 2px; background: {c["control_border"]}; }}
QSlider::sub-page:horizontal {{ border-radius: 2px; background: {c["accent"]}; }}
QSlider::handle:horizontal {{
    width: 18px; height: 18px; margin: -8px 0; border-radius: 9px; background: {c["accent"]};
    border: 1px solid {c["surface"]};
}}
QSlider::handle:horizontal:hover {{ background: {c["accent_text"]}; }}
QSlider::handle:horizontal:focus {{ border: 2px solid {c["focus"]}; }}
QSlider::handle:horizontal:disabled {{ background: {c["text_faint"]}; }}
QFrame#SidePanel {{ background: {c["bg_alt"]}; border-left: 1px solid {c["border"]}; }}
QFrame[halo="true"] {{ background: {c["accent_soft"]}; border: none; border-radius: 36px; }}
QFrame[banner="info"] {{ background: {c["accent_soft"]}; border-radius: {rad.control}px; }}
QFrame[banner="warning"] {{ background: {c["warning_soft"]}; border-radius: {rad.control}px; }}
QFrame[banner="error"] {{ background: {c["error_soft"]}; border-radius: {rad.control}px; }}
QFrame[banner="success"] {{ background: {c["success_soft"]}; border-radius: {rad.control}px; }}
QFrame[banner] QLabel {{ background: transparent; }}
QFrame#Composer {{
    background: {c["surface"]}; border: 1px solid {c["border"]}; border-radius: {rad.large}px;
}}
QFrame#Composer[focused="true"] {{ border: 1px solid {c["accent"]}; }}
QFrame#Composer QPlainTextEdit {{
    background: transparent; border: none; padding: 4px 2px; min-height: 0;
}}
QFrame#Floating {{
    background: {c["surface"]}; border: 1px solid {c["border"]}; border-radius: {rad.large}px;
}}

/* Conversation: chat text is plain and never styled like the trusted window */
QFrame[bubble="you"] {{
    background: {c["wash"]}; border-radius: 16px; border-bottom-right-radius: 6px;
}}
QLabel[author="eva"] {{ font-size: {px(ty.small)}; font-weight: 600; color: {c["accent_text"]}; }}
QLabel[demo="true"] {{ font-size: {px(ty.small)}; color: {c["text_muted"]}; font-style: italic; }}

/* Trusted surfaces: the approval window and the lock screen */
QWidget[trusted="true"] {{ background: {c["surface"]}; color: {c["text"]}; }}
#ApprovalScroll, #ApprovalDetails, #ApprovalScroll > #qt_scrollarea_viewport {{
    background: transparent;
}}
QWidget#TrustBand {{ background: {c["trust_bg"]}; border-bottom: 1px solid {c["border"]}; }}
QLabel[role="trust"] {{ color: {c["trust"]}; font-weight: 600; font-size: {px(ty.small)}; }}
QFrame[exact="true"] {{
    background: {c["bg"]}; border: 1px solid {c["control_border"]}; border-radius: {rad.control}px;
}}
QFrame[exact="true"] QLabel {{ background: transparent; }}
QLabel[role="code"] {{ font-family: "{mono}"; font-size: {px(ty.title)}; font-weight: 600; }}
QLineEdit[role="codeInput"] {{ font-family: "{mono}"; }}
QLabel[role="exact"] {{ font-family: "{mono}"; font-size: {px(ty.lead)}; }}
QWidget[trusted="true"][closed="true"] QLabel {{ color: {c["text_faint"]}; }}
QLabel[status="true"] {{ font-weight: 600; }}
"""


def palette_for(t: Tokens) -> QPalette:
    palette = QPalette()
    roles = QPalette.ColorRole
    for role, colour in (
        (roles.Window, t.bg),
        (roles.WindowText, t.text),
        (roles.Base, t.surface),
        (roles.AlternateBase, t.bg_alt),
        (roles.Text, t.text),
        (roles.Button, t.surface),
        (roles.ButtonText, t.text),
        (roles.Highlight, t.accent_strong),
        (roles.HighlightedText, t.on_accent),
        (roles.ToolTipBase, t.surface),
        (roles.ToolTipText, t.text),
        (roles.PlaceholderText, t.text_muted),
        (roles.Link, t.accent_text),
        (roles.Mid, t.border),
        (roles.Dark, t.bg),
        (roles.Light, t.surface_hi),
    ):
        palette.setColor(role, QColor(colour))
    disabled = QPalette.ColorGroup.Disabled
    for role in (roles.Text, roles.ButtonText, roles.WindowText):
        palette.setColor(disabled, role, QColor(t.text_faint))
    return palette


class ThemeManager(QObject):
    """Owns Eva's look. ``changed`` fires after any change a custom-painted widget must
    follow: theme, text size or high contrast."""

    changed = Signal()
    _instance: ClassVar[ThemeManager | None] = None

    def __init__(
        self,
        app: QApplication,
        fonts: FontFamilies,
        *,
        high_contrast: bool = False,
        scheme_source: SchemeSource | None = None,
    ) -> None:
        super().__init__(app)
        self._app = app
        self._fonts = fonts
        self._high_contrast = high_contrast
        self._scheme_source = scheme_source or app.styleHints().colorScheme
        self._native_style = app.style().name()
        self._mode = "dark"
        self._text_scale = 100
        self._tokens: Tokens = DARK
        self._applying = False
        app.styleHints().colorSchemeChanged.connect(self.system_scheme_changed)
        app.styleHints().accessibility().contrastPreferenceChanged.connect(
            self.system_contrast_changed
        )

    @classmethod
    def instance(cls) -> ThemeManager | None:
        return cls._instance

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def tokens(self) -> Tokens:
        return self._tokens

    @property
    def text_scale(self) -> int:
        return self._text_scale

    @property
    def high_contrast(self) -> bool:
        return self._high_contrast

    def configure(
        self, fonts: FontFamilies, *, high_contrast: bool, scheme_source: SchemeSource | None
    ) -> None:
        self._fonts = fonts
        self._high_contrast = high_contrast
        self._scheme_source = scheme_source or self._app.styleHints().colorScheme

    def apply(self, mode: str | None = None, *, text_scale: int | None = None) -> None:
        if mode is not None and mode not in MODES:
            raise ValueError(f"unknown theme {mode!r}")
        self._mode = mode or self._mode
        self._text_scale = text_scale or self._text_scale
        self._tokens = self._resolve()
        self._restyle()

    def system_scheme_changed(self) -> None:
        if self._mode != "system" or self._applying:
            return
        tokens = self._resolve()
        if tokens is not self._tokens:
            self._tokens = tokens
            self._restyle()

    def system_contrast_changed(self, preference: Qt.ContrastPreference) -> None:
        """Windows high contrast was switched on or off while Eva runs."""
        high = preference == Qt.ContrastPreference.HighContrast
        if high != self._high_contrast:
            self._high_contrast = high
            self._restyle()

    def _resolve(self) -> Tokens:
        if self._mode == "system":
            return LIGHT if self._scheme_source() is Qt.ColorScheme.Light else DARK
        return THEMES[self._mode]

    def _restyle(self) -> None:
        self._applying = True
        try:
            app = self._app
            font = QFont(self._fonts.ui)
            # Mukta Malar's default figures sit below cap height, so "E0" reads as "Eo".
            # Its tabular figures are full height and keep countdowns from jittering.
            font.setFeature(FIGURES, 1)
            font.setPixelSize(scaled(self._tokens.type.body, self._text_scale))
            hints = app.styleHints()
            if self._high_contrast:
                app.setStyleSheet("")
                app.setStyle(self._native_style)
                app.setPalette(QPalette())  # an unresolved palette restores system colours
                hints.unsetColorScheme()
            else:
                if self._mode == "system":
                    hints.unsetColorScheme()
                else:
                    hints.setColorScheme(
                        Qt.ColorScheme.Dark if self._tokens.is_dark else Qt.ColorScheme.Light
                    )
                if app.style().name().lower() != "fusion":
                    app.setStyle("Fusion")
                app.setPalette(palette_for(self._tokens))
                app.setStyleSheet(stylesheet(self._tokens, self._fonts, self._text_scale))
            # Last: each style change reloads Windows' own fonts for menus and item views
            # (Segoe UI 9 pt); setting the application font afterwards clears them.
            app.setFont(font)
        finally:
            self._applying = False
        self.changed.emit()


def install_theme(
    app: QApplication,
    fonts: FontFamilies,
    *,
    high_contrast: bool = False,
    mode: str = "dark",
    text_scale: int = 100,
    scheme_source: SchemeSource | None = None,
) -> ThemeManager:
    """Create the application's theme manager, or reconfigure the existing one, and apply."""
    manager = ThemeManager._instance
    if manager is None or manager.parent() is not app:
        manager = ThemeManager(app, fonts, high_contrast=high_contrast, scheme_source=scheme_source)
        ThemeManager._instance = manager
    else:
        manager.configure(fonts, high_contrast=high_contrast, scheme_source=scheme_source)
    manager.apply(mode, text_scale=text_scale)
    return manager


def active_tokens() -> Tokens:
    manager = ThemeManager.instance()
    return manager.tokens if manager is not None else DARK


def high_contrast_active() -> bool:
    manager = ThemeManager.instance()
    return manager is not None and manager.high_contrast
