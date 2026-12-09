"""AddRiotAccountDialog — one-step Riot capture with the terms notice inline.

Browser automation runs on a QThread worker so the UI never freezes; the adapter
code never calls Qt directly (it runs inside the runner on the worker).
"""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QDialog,
    QLabel,
    QLineEdit,
    QProgressBar,
    QVBoxLayout,
)

from core.account_manager import RIOT_ADAPTER, AccountManager
from core.errors import CaptureError
from core.settings import Settings

from .theme import dialog_buttons, primary_button, set_role

TOS_TEXT = (
    "Automating Riot's sign-in may break Riot's Terms of Service and could get "
    "the account suspended. Only use this on an account you own."
)


class _CaptureWorker(QThread):
    progress = pyqtSignal(str)
    succeeded = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, manager: AccountManager, label: str):
        super().__init__()
        self._manager = manager
        self._label = label

    def run(self) -> None:
        try:
            account_id = self._manager.add_via_web_login(
                RIOT_ADAPTER, progress=self.progress.emit, label=self._label
            )
            self.succeeded.emit(account_id)
        except CaptureError as exc:
            self.failed.emit(exc.reason)
        except Exception:
            self.failed.emit("Sign-in didn't finish, so nothing was saved. Try again.")


class AddRiotAccountDialog(QDialog):
    def __init__(self, manager: AccountManager, settings: Settings, parent=None):
        super().__init__(parent)
        self._manager = manager
        self._settings = settings
        self._worker: _CaptureWorker | None = None
        self._new_account_id: str | None = None
        self.setWindowTitle("Add Riot account")
        self.setModal(True)
        self.setMinimumWidth(400)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 16)
        layout.setSpacing(10)

        steps = QLabel(
            "<ol style='margin-left:-20px'>"
            "<li>A browser window opens on Riot's sign-in page.</li>"
            "<li>Sign in as usual, including the code Riot emails you.</li>"
            "<li>The account appears here when you're done.</li>"
            "</ol>"
        )
        steps.setWordWrap(True)
        layout.addWidget(steps)

        before = QLabel(
            "If Riot Mobile 2FA is already on for this account, this app takes "
            "it over and the Riot Mobile app on your phone stops getting codes "
            "for it."
        )
        before.setObjectName("muted")
        before.setWordWrap(True)
        layout.addWidget(before)

        layout.addSpacing(4)
        layout.addWidget(QLabel("Name (optional)"))
        self._label = QLineEdit()
        self._label.setPlaceholderText("e.g. Main, or your Riot ID")
        layout.addWidget(self._label)

        self._tos: QCheckBox | None = None
        if not settings.web_login_warning_acknowledged:
            notice = QLabel(TOS_TEXT)
            notice.setWordWrap(True)
            layout.addSpacing(4)
            layout.addWidget(notice)
            self._tos = QCheckBox("I own this account and accept the risk")
            self._tos.toggled.connect(self._update_start_enabled)
            layout.addWidget(self._tos)

        self._progress = QProgressBar()
        self._progress.setRange(0, 0)
        self._progress.setTextVisible(False)
        self._progress.setMaximumHeight(6)
        self._progress.setVisible(False)
        layout.addWidget(self._progress)

        self._status = QLabel("")
        self._status.setWordWrap(True)
        self._status.setVisible(False)
        layout.addWidget(self._status)
        layout.addStretch(1)

        self._start_btn = primary_button("Open Riot sign-in")
        self._buttons = dialog_buttons(self._start_btn)
        self._buttons.accepted.connect(self._start)
        self._buttons.rejected.connect(self.reject)
        layout.addWidget(self._buttons)

        if not manager.available_adapters():
            self._show_status(
                "Browser sign-in isn't set up on this computer. Install the "
                "'browser' extra and run: python -m patchright install chromium",
                "error",
            )
            self._start_btn.setEnabled(False)
            if self._tos is not None:
                self._tos.setEnabled(False)
        else:
            self._update_start_enabled()

    @property
    def new_account_id(self) -> str | None:
        return self._new_account_id

    def _running(self) -> bool:
        return self._worker is not None and self._worker.isRunning()

    def _update_start_enabled(self) -> None:
        self._start_btn.setEnabled(self._tos is None or self._tos.isChecked())

    def _show_status(self, text: str, role: str = "") -> None:
        self._status.setText(text)
        set_role(self._status, role)
        self._status.setVisible(bool(text))

    def _start(self) -> None:
        if self._tos is not None and not self._tos.isChecked():
            return
        if self._tos is not None and not self._settings.web_login_warning_acknowledged:
            self._settings.web_login_warning_acknowledged = True
            self._settings.save()
        self._start_btn.setEnabled(False)
        self._label.setEnabled(False)
        if self._tos is not None:
            self._tos.setEnabled(False)
        self._progress.setVisible(True)
        self._show_status("Opening the sign-in window…")

        self._worker = _CaptureWorker(self._manager, self._label.text())
        self._worker.progress.connect(lambda text: self._show_status(text))
        self._worker.succeeded.connect(self._on_success)
        self._worker.failed.connect(self._on_failure)
        self._worker.start()

    def reject(self) -> None:
        if self._running():
            self._show_status(
                "Still waiting for you to sign in. To cancel, close the browser window.",
            )
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self._running():
            event.ignore()
            self.reject()
            return
        super().closeEvent(event)

    def _on_success(self, account_id: str) -> None:
        self._new_account_id = account_id
        self.accept()

    def _on_failure(self, reason: str) -> None:
        self._progress.setVisible(False)
        self._label.setEnabled(True)
        self._start_btn.setText("Try again")
        self._start_btn.setEnabled(True)
        self._show_status(reason, "error")
