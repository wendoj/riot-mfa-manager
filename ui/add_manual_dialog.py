"""AddManualDialog — add an account from a Base32 secret or otpauth:// URI.

Inline validation; on success the caller shows the live code immediately (R3.5).
"""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
)

from core.account_manager import AccountManager
from core.errors import InvalidSecretError
from core.totp import TotpParams


class AddManualDialog(QDialog):
    def __init__(self, manager: AccountManager, parent=None):
        super().__init__(parent)
        self._manager = manager
        self._new_account_id: str | None = None
        self.setWindowTitle("Add account")
        self.setModal(True)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._uri = QLineEdit()
        self._uri.setPlaceholderText("otpauth://totp/... (optional; fills the fields)")
        self._uri.editingFinished.connect(self._try_fill_from_uri)
        form.addRow("otpauth URI", self._uri)

        self._label = QLineEdit()
        form.addRow("Label", self._label)
        self._issuer = QLineEdit()
        form.addRow("Issuer", self._issuer)
        self._secret = QLineEdit()
        self._secret.setPlaceholderText("Base32 secret")
        form.addRow("Secret", self._secret)

        self._algorithm = QComboBox()
        self._algorithm.addItems(["SHA1", "SHA256"])
        form.addRow("Algorithm", self._algorithm)

        self._digits = QSpinBox()
        self._digits.setRange(6, 8)
        self._digits.setValue(6)
        form.addRow("Digits", self._digits)

        self._period = QSpinBox()
        self._period.setRange(1, 300)
        self._period.setValue(30)
        form.addRow("Period (s)", self._period)

        layout.addLayout(form)

        self._error = QLabel("")
        self._error.setStyleSheet("color: #c0392b;")
        self._error.setVisible(False)
        layout.addWidget(self._error)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._submit)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @property
    def new_account_id(self) -> str | None:
        return self._new_account_id

    def _show_error(self, message: str) -> None:
        self._error.setText(message)
        self._error.setVisible(True)

    def _try_fill_from_uri(self) -> None:
        uri = self._uri.text().strip()
        if not uri:
            return
        try:
            from core.totp import parse_otpauth_uri

            parsed = parse_otpauth_uri(uri)
        except InvalidSecretError as exc:
            self._show_error(str(exc))
            return
        self._error.setVisible(False)
        self._label.setText(parsed.label)
        self._issuer.setText(parsed.issuer)
        self._secret.setText(parsed.secret)
        self._algorithm.setCurrentText(parsed.params.algorithm)
        self._digits.setValue(parsed.params.digits)
        self._period.setValue(parsed.params.period)

    def _submit(self) -> None:
        label = self._label.text().strip()
        if not label:
            self._show_error("Label must not be empty.")
            return
        params = TotpParams(
            algorithm=self._algorithm.currentText(),
            digits=self._digits.value(),
            period=self._period.value(),
        )
        try:
            self._new_account_id = self._manager.add_manual(
                label, self._issuer.text(), self._secret.text(), params
            )
        except InvalidSecretError as exc:
            self._show_error(str(exc))
            return
        except ValueError as exc:
            self._show_error(str(exc))
            return
        self.accept()
