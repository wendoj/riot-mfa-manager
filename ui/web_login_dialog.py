"""AddWebLoginDialog — adapter picker, first-use ToS warning, worker-thread capture.

Browser automation runs on a QThread worker so the UI never freezes; the adapter
code never calls Qt directly (it runs inside the runner on the worker).
"""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
)

from core.account_manager import AccountManager
from core.errors import CaptureError
from core.settings import Settings

TOS_WARNING = (
    "Automating a sign-in may violate a service's terms of use and could lead "
    "to account suspension. Use this only for accounts you own and in compliance "
    "with applicable law and the service's agreement.\n\nContinue?"
)


class _CaptureWorker(QThread):
    progress = pyqtSignal(str)
    succeeded = pyqtSignal(str)  # account id
    failed = pyqtSignal(str)  # reason

    def __init__(self, manager: AccountManager, adapter_name: str):
        super().__init__()
        self._manager = manager
        self._adapter_name = adapter_name

    def run(self) -> None:
        try:
            account_id = self._manager.add_via_web_login(
                self._adapter_name, progress=self.progress.emit
            )
            self.succeeded.emit(account_id)
        except CaptureError as exc:
            self.failed.emit(exc.reason)
        except Exception:  # never leak internals
            self.failed.emit("The web login did not complete; nothing was stored.")


class AddWebLoginDialog(QDialog):
    def __init__(self, manager: AccountManager, settings: Settings, parent=None):
        super().__init__(parent)
        self._manager = manager
        self._settings = settings
        self._worker: _CaptureWorker | None = None
        self._new_account_id: str | None = None
        self.setWindowTitle("Add via web login")
        self.setModal(True)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self._adapter = QComboBox()
        self._adapter.addItems(manager.available_adapters())
        form.addRow("Service", self._adapter)

        self._label = QLineEdit()
        self._label.setPlaceholderText("Label for the captured account")
        form.addRow("Label", self._label)
        layout.addLayout(form)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)  # indeterminate
        self._progress.setVisible(False)
        layout.addWidget(self._progress)

        self._status = QLabel("")
        layout.addWidget(self._status)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self._start)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

    @property
    def new_account_id(self) -> str | None:
        return self._new_account_id

    def _acknowledge_tos(self) -> bool:
        if self._settings.web_login_warning_acknowledged:
            return True
        answer = QMessageBox.warning(
            self,
            "Terms-of-use warning",
            TOS_WARNING,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._settings.web_login_warning_acknowledged = True
            self._settings.save()
            return True
        return False

    def _start(self) -> None:
        if not self._adapter.count():
            self._status.setText("No capture-capable adapters are installed.")
            return
        if not self._acknowledge_tos():
            return
        adapter_name = self._adapter.currentText()
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        self._progress.setVisible(True)
        self._status.setText("Starting…")

        self._worker = _CaptureWorker(self._manager, adapter_name)
        self._worker.progress.connect(self._status.setText)
        self._worker.succeeded.connect(self._on_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.start()

    def _on_success(self, account_id: str) -> None:
        label = self._label.text().strip()
        if label:
            self._manager.set_label(account_id, label)
        self._new_account_id = account_id
        self.accept()

    def _on_failure(self, reason: str) -> None:
        self._progress.setVisible(False)
        self._buttons.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True)
        self._status.setText(reason)
