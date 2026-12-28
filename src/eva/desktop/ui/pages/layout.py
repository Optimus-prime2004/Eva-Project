"""A page's scrolling, centred column, so every page shares margins and reading width."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

PAGE_WIDTH = 760  # every page's column, margins included


class PageColumn:
    """Builds ``page`` as a scroll area holding one centred column of at most ``max_width``."""

    def __init__(self, page: QWidget, *, max_width: int = PAGE_WIDTH, spacing: int = 14) -> None:
        self.column = QWidget()
        self.column.setMaximumWidth(max_width)
        self.box = QVBoxLayout(self.column)
        self.box.setContentsMargins(32, 24, 32, 32)
        self.box.setSpacing(spacing)
        holder = QWidget()
        centred = QHBoxLayout(holder)
        centred.setContentsMargins(0, 0, 0, 0)
        centred.addStretch(1)
        centred.addWidget(self.column, 100)
        centred.addStretch(1)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setWidget(holder)
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scroll)

    def add(self, widget: QWidget, stretch: int = 0) -> QWidget:
        self.box.addWidget(widget, stretch)
        return widget

    def section(self, text: str) -> QWidget:
        from eva.desktop.ui.widgets import label

        heading = label(text, role="section")
        heading.setContentsMargins(4, 10, 0, 0)
        self.box.addWidget(heading)
        return heading

    def finish(self) -> None:
        self.box.addStretch(1)
