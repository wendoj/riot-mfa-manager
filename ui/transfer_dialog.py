"""Move accounts between computers with a password-protected file.

ExportDialog asks for a password and writes every account to a file the user
copies to the other computer (USB stick, cloud drive, message to themselves).
ImportDialog reads that file back with the same password. The file holds the
2FA secrets and the saved Riot sessions, encrypted under the password, so it is
only as safe as the password.
"""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QDialog,
    QFileDialog,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from core.account_manager import MIN_TRANSFER_PASSWORD, AccountManager
from core.errors import ImportError_

from .theme import dialog_buttons, primary_button, set_role

FILE_FILTER = "Riot MFA Manager accounts (*.rmfa);;All files (*)"
DEFAULT_FILE_NAME = "riot-mfa-accounts.rmfa"


def _password_field(placeholder: str) -> QLineEdit:
    field = QLineEdit()
    field.setEchoMode(QLineEdit.EchoMode.Password)
    field.setPlaceholderText(placeholder)
    return field


class _TransferDialog(QDialog):
    def __init__(self, title: str, intro: str, action: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(400)

        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(20, 18, 20, 16)
        self._layout.setSpacing(10)

        text = QLabel(intro)
        text.setWordWrap(True)
        self._layout.addWidget(text)

        self._fields = QVBoxLayout()
        self._fields.setSpacing(8)
        self._layout.addLayout(self._fields)

        self._status = QLabel("")
        self._status.setWordWrap(True)
        self._status.setVisible(False)
        self._layout.addWidget(self._status)
        self._layout.addStretch(1)

        self._action = primary_button(action)
        buttons = dialog_buttons(self._action)
        buttons.accepted.connect(self._run)
        buttons.rejected.connect(self.reject)
        self._layout.addWidget(buttons)

    def _show_status(self, text: str, role: str = "") -> None:
        self._status.setText(text)
        set_role(self._status, role)
        self._status.setVisible(bool(text))

    def _run(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError


class ExportDialog(_TransferDialog):
    def __init__(self, manager: AccountManager, parent=None):
        super().__init__(
            "Export accounts",
            "Save your accounts to a file, copy it to your other computer, and "
            "choose Import there. Pick a password: you'll need it to open the "
            "file.",
            "Choose where to save…",
            parent,
        )
        self._manager = manager
        self.saved_count = 0

        warning = QLabel(
            "Anyone with this file and its password can get your codes and "
            "approve QR sign-ins. Delete the file once you've imported it."
        )
        warning.setObjectName("muted")
        warning.setWordWrap(True)
        self._layout.insertWidget(1, warning)

        self._password = _password_field(f"Password (at least {MIN_TRANSFER_PASSWORD} characters)")
        self._confirm = _password_field("Type the password again")
        self._fields.addWidget(self._password)
        self._fields.addWidget(self._confirm)

    def _run(self) -> None:
        password = self._password.text()
        if len(password) < MIN_TRANSFER_PASSWORD:
            self._show_status(
                f"Use a password of at least {MIN_TRANSFER_PASSWORD} characters.", "error"
            )
            return
        if password != self._confirm.text():
            self._show_status("The passwords don't match.", "error")
            return
        start = str(Path.home() / DEFAULT_FILE_NAME)
        path, _ = QFileDialog.getSaveFileName(self, "Export accounts", start, FILE_FILTER)
        if not path:
            return
        try:
            self.saved_count = self._manager.export_accounts(Path(path), password)
        except OSError:
            self._show_status("Couldn't write the file there. Pick another place.", "error")
            return
        self.accept()


class ImportDialog(_TransferDialog):
    def __init__(self, manager: AccountManager, path: Path, parent=None):
        super().__init__(
            "Import accounts",
            f"Enter the password you chose when you exported “{path.name}”.",
            "Import",
            parent,
        )
        self._manager = manager
        self._path = path
        self.report = None

        self._password = _password_field("Password")
        self._fields.addWidget(self._password)

    def _run(self) -> None:
        try:
            self.report = self._manager.import_accounts(self._path, self._password.text())
        except ImportError_:
            self._show_status(
                "Wrong password, or the file isn't an account export.", "error"
            )
            self._password.selectAll()
            self._password.setFocus()
            return
        except (OSError, RuntimeError):
            self._show_status("Couldn't read that file.", "error")
            return
        self.accept()


def choose_import_file(parent) -> Path | None:
    path, _ = QFileDialog.getOpenFileName(
        parent, "Import accounts", str(Path.home()), FILE_FILTER
    )
    return Path(path) if path else None
