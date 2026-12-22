"""Privacy: each capability with its real state, plus the controls that reduce Eva's authority."""

from __future__ import annotations

from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QScrollArea, QVBoxLayout, QWidget

from eva.core.application import CapabilityState
from eva.desktop.ui.controller import DesktopController
from eva.desktop.ui.widgets import button, label, rule, wrapped

STATE_TEXT = {
    CapabilityState.ON: "On",
    CapabilityState.DEMO: "Demo",
    CapabilityState.OFF: "Off",
    CapabilityState.UNAVAILABLE: "Not available in this build",
}


class PrivacyPage(QWidget):
    def __init__(self, controller: DesktopController) -> None:
        super().__init__()
        self._controller = controller
        body = QWidget()
        column = QVBoxLayout(body)
        column.setContentsMargins(0, 0, 8, 0)
        column.setSpacing(14)

        column.addWidget(label("What Eva can use", role="section"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(10)
        for index, capability in enumerate(controller.capabilities()):
            grid.addWidget(label(capability.name), index, 0)
            grid.addWidget(
                label(STATE_TEXT[capability.state], state=capability.state.value), index, 1
            )
            grid.addWidget(wrapped(capability.detail, role="small"), index, 2)
        grid.setColumnStretch(2, 1)
        column.addLayout(grid)

        column.addWidget(rule())
        column.addWidget(label("Devices", role="section"))
        column.addWidget(label("This PC (the only device; pairing comes in milestone E3)"))
        column.addWidget(label("Remote access: Off, not available in this build", role="small"))

        column.addWidget(rule())
        column.addWidget(label("Controls", role="section"))
        column.addWidget(
            wrapped(
                "Pause everything cancels every request waiting for approval and blocks new "
                "ones until you resume. Lock hides Eva's content. In this build anyone at this "
                "PC can unlock; Windows Hello unlock comes in milestone E1.",
                role="small",
            )
        )
        controls = QHBoxLayout()
        self.pause_button = button("Pause everything", kind="danger")
        self.lock_button = button("Lock Eva", name="Lock Eva")
        self.pause_button.clicked.connect(controller.toggle_pause)
        self.lock_button.clicked.connect(controller.lock)
        controls.addWidget(self.pause_button)
        controls.addWidget(self.lock_button)
        controls.addStretch(1)
        column.addLayout(controls)

        column.addWidget(rule())
        column.addWidget(label("Stored on this PC", role="section"))
        column.addWidget(
            wrapped(
                "Reminders and approval details are encrypted in Eva's database with a key "
                "protected by your Windows account. The conversation is kept only for this "
                "session and is never saved.",
                role="small",
            )
        )
        column.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 24, 32, 24)
        layout.setSpacing(12)
        layout.addWidget(label("Privacy", role="pageTitle"))
        layout.addWidget(scroll, 1)
        controller.controls_changed.connect(self._sync)
        self._sync()

    def _sync(self) -> None:
        paused = self._controller.paused
        self.pause_button.setText("Resume" if paused else "Pause everything")
        self.pause_button.setAccessibleName("Resume Eva" if paused else "Pause everything")
