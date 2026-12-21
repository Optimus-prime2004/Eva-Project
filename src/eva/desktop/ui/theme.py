"""Design tokens (ARCHITECTURE.md §9.2) and the application style sheet.

Ink surfaces carry Eva's words and lists; paper surfaces are trusted system surfaces
(approvals, privacy controls) that the chat can never imitate.
"""

from __future__ import annotations

from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from eva.desktop.ui.fonts import FontFamilies

INK = "#10162A"
SLATE = "#1A2238"
SLATE_RAISED = "#232C46"
HAIRLINE = "#2E3858"
MIST = "#E4E8F1"
PEWTER = "#98A2B8"
BRASS = "#D9A441"
BRASS_DIM = "#7E6234"
PAPER = "#F4F5F7"
PAPER_LINE = "#D3D8E2"
PAPER_MUTED = "#4A5370"
SIGNAL_RED = "#E5484D"
CHECK_GREEN = "#4CC38A"

SMALL, BODY, TITLE, DISPLAY = 13, 15, 18, 24
TARGET = 40  # minimum interactive height in px


def stylesheet(fonts: FontFamilies) -> str:
    ui, mono = fonts.ui, fonts.mono
    return f"""
* {{ font-family: "{ui}"; font-size: {BODY}px; }}
QMainWindow, QWidget#Root {{ background: {INK}; color: {MIST}; }}
QWidget {{ color: {MIST}; }}
QToolTip {{ background: {SLATE_RAISED}; color: {MIST}; border: 1px solid {HAIRLINE}; }}

/* Header */
QWidget#Header {{ background: {INK}; border-bottom: 1px solid {HAIRLINE}; }}
QLabel#Wordmark {{ font-size: {TITLE}px; font-weight: 600; letter-spacing: 0.5px; }}
QLabel#PresenceLabel {{ color: {PEWTER}; font-size: {SMALL}px; }}
QWidget#PauseBar {{ background: {SIGNAL_RED}; }}

/* Rail */
QWidget#Rail {{ background: {SLATE}; border-right: 1px solid {HAIRLINE}; }}
QPushButton[rail="true"] {{
    text-align: left; padding: 0 16px; min-height: {TARGET}px; border: none;
    border-left: 2px solid transparent; background: transparent; color: {PEWTER};
}}
QPushButton[rail="true"]:hover {{ color: {MIST}; background: {SLATE_RAISED}; }}
QPushButton[rail="true"]:checked {{ color: {MIST}; border-left: 2px solid {BRASS}; }}
QPushButton[rail="true"]:focus {{ border: 2px solid {BRASS}; }}

/* Right panel */
QWidget#RightPanel {{ background: {INK}; border-left: 1px solid {HAIRLINE}; }}
QLabel[section="true"] {{ color: {MIST}; font-size: {SMALL}px; font-weight: 600; }}
QLabel[muted="true"] {{ color: {PEWTER}; font-size: {SMALL}px; }}
QLabel[state="on"] {{ color: {CHECK_GREEN}; font-size: {SMALL}px; }}
QLabel[state="demo"] {{ color: {BRASS}; font-size: {SMALL}px; }}
QLabel[state="off"], QLabel[state="unavailable"] {{ color: {PEWTER}; font-size: {SMALL}px; }}

/* Pages */
QLabel[pageTitle="true"] {{ font-size: {DISPLAY}px; font-weight: 600; }}
QLabel[mono="true"] {{ font-family: "{mono}"; font-size: {SMALL}px; color: {PEWTER}; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QFrame[card="true"] {{
    background: {SLATE}; border: 1px solid {HAIRLINE}; border-radius: 6px;
}}

/* Conversation */
QLabel[author="you"] {{ color: {PEWTER}; font-size: {SMALL}px; }}
QLabel[author="eva"] {{ color: {BRASS}; font-size: {SMALL}px; }}
QLabel[demo="true"] {{ color: {PEWTER}; font-size: {SMALL}px; font-style: italic; }}

/* Inputs and buttons */
QLineEdit, QComboBox {{
    background: {SLATE}; border: 1px solid {HAIRLINE}; border-radius: 6px;
    padding: 0 12px; min-height: {TARGET}px; selection-background-color: {BRASS_DIM};
}}
QLineEdit:focus, QComboBox:focus {{ border: 2px solid {BRASS}; }}
QComboBox QAbstractItemView {{ background: {SLATE}; color: {MIST}; }}
QPushButton {{
    background: {SLATE_RAISED}; border: 1px solid {HAIRLINE}; border-radius: 6px;
    padding: 0 16px; min-height: {TARGET}px; color: {MIST};
}}
QPushButton:hover {{ border-color: {PEWTER}; }}
QPushButton:focus {{ border: 2px solid {BRASS}; }}
QPushButton:disabled {{ color: {PEWTER}; border-color: {SLATE_RAISED}; }}
QPushButton[kind="primary"] {{
    background: {BRASS};
    color: {INK};
    border-color: {BRASS};
    font-weight: 600;
}}
QPushButton[kind="primary"]:focus {{ border: 2px solid {MIST}; }}
QPushButton[kind="danger"] {{
    background: transparent;
    color: {SIGNAL_RED};
    border: 1px solid {SIGNAL_RED};
}}
QPushButton[kind="danger"]:focus {{ border: 2px solid {BRASS}; }}
QPushButton[kind="ghost"] {{ background: transparent; border-color: transparent; color: {PEWTER}; }}
QPushButton[kind="ghost"]:hover {{ color: {MIST}; }}
QPushButton[kind="ghost"]:focus {{ border: 2px solid {BRASS}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle {{ background: {SLATE_RAISED}; border-radius: 4px; margin: 2px; }}
QScrollBar::handle:vertical {{ min-height: 32px; }}
QScrollBar::handle:horizontal {{ min-width: 32px; }}
QScrollBar::handle:hover {{ background: {PEWTER}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; border: none; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}

QTableWidget {{
    background: {INK}; gridline-color: {HAIRLINE}; border: 1px solid {HAIRLINE};
    selection-background-color: {SLATE_RAISED}; selection-color: {MIST};
}}
QHeaderView::section {{
    background: {SLATE}; color: {PEWTER}; border: none; border-bottom: 1px solid {HAIRLINE};
    padding: 6px 8px; font-size: {SMALL}px;
}}

/* Paper surfaces: approval window, reminder card, lock screen */
QWidget[paper="true"] {{ background: {PAPER}; color: {INK}; }}
QWidget[paper="true"] QLabel {{ color: {INK}; }}
QWidget[paper="true"] QLabel[muted="true"] {{ color: {PAPER_MUTED}; }}
QWidget[paper="true"] QLabel[fieldName="true"] {{ color: {PAPER_MUTED}; }}
QWidget[paper="true"] QLabel[mono="true"] {{ color: {INK}; }}
QWidget[paper="true"] QLabel[headline="true"] {{ font-size: {TITLE}px; font-weight: 600; }}
QWidget[rule="true"] {{ background: {HAIRLINE}; }}
QWidget[paper="true"] QWidget[rule="true"] {{ background: {PAPER_LINE}; }}
QWidget[paper="true"] QPushButton {{
    background: #FFFFFF;
    color: {INK};
    border: 1px solid {PAPER_LINE};
}}
QWidget[paper="true"] QPushButton:focus {{ border: 2px solid {INK}; }}
QWidget[paper="true"] QPushButton[kind="primary"] {{
    background: {INK};
    color: {PAPER};
    border-color: {INK};
}}
QWidget[paper="true"] QPushButton[kind="primary"]:focus {{ border: 2px solid {BRASS}; }}
QWidget[paper="true"] QPushButton:disabled {{
    background: {PAPER};
    color: #9AA1B2;
    border-color: {PAPER_LINE};
}}
QWidget[paper="true"][closed="true"] QLabel {{ color: #8A91A3; }}
QWidget[paper="true"] QLabel[status="true"] {{ color: {INK}; font-weight: 600; }}
"""


FIGURES = QFont.Tag("tnum")


def apply_theme(app: QApplication, fonts: FontFamilies, *, high_contrast: bool) -> None:
    """Apply Eva's look. With Windows high contrast on, keep the system colours instead."""
    font = QFont(fonts.ui)
    # Mukta Malar's default figures sit below cap height, so "E0" reads as "Eo" and times look
    # small. Its tabular figures are full height and keep countdowns from jittering.
    font.setFeature(FIGURES, 1)
    app.setFont(font)
    if high_contrast:
        app.setStyleSheet("")
        app.setPalette(QPalette())  # an unresolved palette restores the system colours
        return
    palette = app.palette()
    for role, colour in (
        (QPalette.ColorRole.Window, INK),
        (QPalette.ColorRole.WindowText, MIST),
        (QPalette.ColorRole.Base, SLATE),
        (QPalette.ColorRole.Text, MIST),
        (QPalette.ColorRole.Button, SLATE_RAISED),
        (QPalette.ColorRole.ButtonText, MIST),
        (QPalette.ColorRole.Highlight, BRASS_DIM),
        (QPalette.ColorRole.HighlightedText, MIST),
    ):
        palette.setColor(role, QColor(colour))
    app.setPalette(palette)
    app.setStyleSheet(stylesheet(fonts))
