"""PushApprovalDialog — approve or deny a push login (R8).

Shown only for accounts whose adapter declares the PUSH capability. The decision
is sent back to the service through the adapter.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)


class PushApprovalDialog(QDialog):
    def __init__(self, detail: dict, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Approve login")
        self.setModal(True)
        self._approved: bool | None = None

        layout = QVBoxLayout(self)
        lines = [f"{k}: {v}" for k, v in detail.items()]
        layout.addWidget(QLabel("A login approval was requested:"))
        layout.addWidget(QLabel("\n".join(lines) or "(no details)"))

        row = QHBoxLayout()
        approve = QPushButton("Approve")
        deny = QPushButton("Deny")
        approve.clicked.connect(self._approve)
        deny.clicked.connect(self._deny)
        row.addWidget(approve)
        row.addWidget(deny)
        layout.addLayout(row)

    @property
    def approved(self) -> bool | None:
        return self._approved

    def _approve(self):
        self._approved = True
        self.accept()

    def _deny(self):
        self._approved = False
        self.accept()
