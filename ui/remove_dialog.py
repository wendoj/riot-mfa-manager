"""Removing an account: turn off its Riot Mobile 2FA at Riot first, then remove it.

Turning 2FA off first means removing an account can't lock anyone out of it.
The turn-off runs in a Riot browser window on a worker thread while a small
dialog shows progress; if Riot refuses, the user can still remove or keep it.
"""

from __future__ import annotations

from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QDialog,
    QLabel,
    QMessageBox,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from core.account_manager import AccountManager


def remove_account(manager: AccountManager, account_id: str, label: str, parent: QWidget) -> bool:
    """Ask, turn off 2FA at Riot if possible, then remove. True if it was removed."""
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Icon.Warning)
    box.setWindowTitle("Remove account")
    box.setText(f"Remove “{label}”?")
    can_turn_off = manager.can_turn_off_mfa()
    if can_turn_off:
        box.setInformativeText(
            "Riot Mobile 2FA is turned off on your Riot account first, so you can "
            "still sign in with the code Riot emails you. A Riot window opens "
            "for a moment to do it."
        )
        turn_off = box.addButton("Turn off 2FA and remove", QMessageBox.ButtonRole.AcceptRole)
        remove_only = box.addButton("Remove only", QMessageBox.ButtonRole.DestructiveRole)
    else:
        box.setInformativeText(
            "If Riot Mobile 2FA is still on for this account, you won't be able to "
            "get sign-in codes anymore. Turn it off in your Riot account settings "
            "first."
        )
        turn_off = None
        remove_only = box.addButton("Remove", QMessageBox.ButtonRole.DestructiveRole)
    cancel = box.addButton(QMessageBox.StandardButton.Cancel)
    box.setDefaultButton(turn_off or cancel)
    box.exec()

    clicked = box.clickedButton()
    if clicked is remove_only:
        manager.delete(account_id)
        return True
    if turn_off is None or clicked is not turn_off:
        return False

    progress = TurnOffDialog(manager, account_id, parent)
    progress.exec()
    if progress.error is None:
        manager.delete(account_id)
        return True

    failed = QMessageBox(parent)
    failed.setIcon(QMessageBox.Icon.Warning)
    failed.setWindowTitle("Couldn't turn off 2FA")
    failed.setText("Riot Mobile 2FA is still on for this account.")
    failed.setInformativeText(
        f"{progress.error}\n\nIf you remove the account now, turn off Riot Mobile "
        "2FA in your Riot account settings before you sign out."
    )
    anyway = failed.addButton("Remove anyway", QMessageBox.ButtonRole.DestructiveRole)
    keep = failed.addButton("Keep account", QMessageBox.ButtonRole.RejectRole)
    failed.setDefaultButton(keep)
    failed.exec()
    if failed.clickedButton() is anyway:
        manager.delete(account_id)
        return True
    return False


class TurnOffDialog(QDialog):
    """Shows progress while a worker turns off Riot Mobile 2FA; closes itself when done."""

    def __init__(self, manager: AccountManager, account_id: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Turning off 2FA")
        self.setModal(True)
        self.setMinimumWidth(340)
        self.error: str | None = None
        self.was_on = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)
        self._status = QLabel("Starting…")
        self._status.setObjectName("muted")
        self._status.setWordWrap(True)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        layout.addWidget(self._status)
        layout.addWidget(bar)

        self._worker = _TurnOffWorker(manager, account_id)
        self._worker.progress.connect(self._status.setText)
        self._worker.done.connect(self._finish)
        self._worker.start()

    def _finish(self, was_on: bool, error: str) -> None:
        self.was_on = was_on
        self.error = error or None
        self.accept()

    def reject(self) -> None:
        # The browser window is the way to cancel: closing it ends the worker.
        if self._worker.isRunning():
            return
        super().reject()


class _TurnOffWorker(QThread):
    progress = pyqtSignal(str)
    done = pyqtSignal(bool, str)

    def __init__(self, manager: AccountManager, account_id: str):
        super().__init__()
        self._manager = manager
        self._account_id = account_id

    def run(self) -> None:
        try:
            was_on = self._manager.turn_off_mfa(self._account_id, self.progress.emit)
        except Exception as exc:
            self.done.emit(False, str(exc) or "Something went wrong.")
            return
        self.done.emit(bool(was_on), "")
