"""UnlockDialog — gates all account views until the vault is unlocked (R5.8, R7.2).

Supports master-password unlock and, when a PIN is set in the session, PIN unlock.
A wrong password/PIN shows a generic failure that never reveals record contents.
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from core.errors import UnlockError
from core.session_lock import SessionPin
from core.vault import Vault


class UnlockDialog(QDialog):
    def __init__(self, vault: Vault, session_pin: SessionPin | None = None, parent=None):
        super().__init__(parent)
        self._vault = vault
        self._session_pin = session_pin
        self.setWindowTitle("Unlock vault")
        self.setModal(True)

        layout = QVBoxLayout(self)
        self._use_pin = (
            session_pin is not None and session_pin.is_set()
        )

        form = QFormLayout()
        self._field = QLineEdit()
        self._field.setEchoMode(QLineEdit.EchoMode.Password)
        label_text = "PIN" if self._use_pin else "Master password"
        form.addRow(label_text, self._field)
        layout.addLayout(form)

        self._error = QLabel("")
        self._error.setStyleSheet("color: #c0392b;")
        self._error.setVisible(False)
        layout.addWidget(self._error)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._try_unlock)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._field.returnPressed.connect(self._try_unlock)

    def _try_unlock(self) -> None:
        value = self._field.text()
        self._field.clear()
        try:
            if self._use_pin and self._session_pin is not None:
                key = self._session_pin.unwrap(value)
                # Re-inject the unwrapped key into the vault.
                self._vault._key = bytearray(key)  # in-session restore
            else:
                self._vault.unlock(value)
            self.accept()
        except (UnlockError, ValueError):
            self._error.setText("Unlock failed. Check your entry and try again.")
            self._error.setVisible(True)
