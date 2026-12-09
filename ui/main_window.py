"""MainWindow — searchable account list driven by one shared QTimer.

A single QTimer ticks ~4x/second and refreshes every visible row's code and
countdown, so 200 accounts stay within 1s of each period boundary
without one timer per row. Copy places the code on the clipboard and clears it
after a configurable timeout.
"""

from __future__ import annotations

from typing import Callable

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.account_manager import AccountManager
from core.settings import Settings

from .add_manual_dialog import AddManualDialog


class MainWindow(QMainWindow):
    def __init__(
        self,
        manager: AccountManager,
        settings: Settings,
        on_lock: Callable[[], None] | None = None,
        close_to_tray: bool = False,
        parent=None,
    ):
        super().__init__(parent)
        self._manager = manager
        self._settings = settings
        self._on_lock = on_lock
        self._close_to_tray = close_to_tray
        self._clipboard_clear_timer: QTimer | None = None
        self._copied_value: str | None = None
        self.setWindowTitle("Desktop Authenticator")
        self.resize(420, 560)

        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)

        self._search = QLineEdit()
        self._search.setPlaceholderText("Search by label or issuer")
        self._search.textChanged.connect(self._refresh_list)
        root.addWidget(self._search)

        self._list = QListWidget()
        root.addWidget(self._list)

        controls = QHBoxLayout()
        self._add_btn = QPushButton("Add")
        self._add_btn.clicked.connect(self._add_manual)
        self._web_btn = QPushButton("Add via web login")
        self._web_btn.clicked.connect(self._add_web_login)
        self._edit_btn = QPushButton("Edit")
        self._edit_btn.clicked.connect(self._edit_selected)
        self._delete_btn = QPushButton("Delete")
        self._delete_btn.clicked.connect(self._delete_selected)
        self._copy_btn = QPushButton("Copy code")
        self._copy_btn.clicked.connect(self._copy_selected)
        for btn in (self._add_btn, self._web_btn, self._edit_btn, self._delete_btn, self._copy_btn):
            controls.addWidget(btn)
        root.addLayout(controls)

        self._clip_status = QLabel("")
        root.addWidget(self._clip_status)

        self._tick_timer = QTimer(self)
        self._tick_timer.setInterval(250)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start()

        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._on_idle_lock)
        self._reset_idle()

        self._rebuild_rows()

    def _rebuild_rows(self) -> None:
        """Rebuild the list structure (called on add/edit/delete/search)."""
        self._list.clear()
        views = self._manager.search(self._search.text())
        for view in views:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, view.meta.id)
            self._list.addItem(item)
            self._list.setItemWidget(item, _AccountRow(view))
        self._tick()

    def _refresh_list(self) -> None:
        self._reset_idle()
        self._rebuild_rows()

    def _tick(self) -> None:
        """Refresh every visible row's code and countdown from one timer."""
        for i in range(self._list.count()):
            item = self._list.item(i)
            account_id = item.data(Qt.ItemDataRole.UserRole)
            widget = self._list.itemWidget(item)
            if widget is None:
                continue
            try:
                code_view = self._manager.current_code(account_id)
            except Exception:
                continue
            widget.update_code(code_view.code, code_view.seconds_remaining)

    def _selected_id(self) -> str | None:
        item = self._list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _add_manual(self) -> None:
        self._reset_idle()
        dialog = AddManualDialog(self._manager, self)
        if dialog.exec():
            self._rebuild_rows()

    def _add_web_login(self) -> None:
        self._reset_idle()
        from .web_login_dialog import AddWebLoginDialog

        dialog = AddWebLoginDialog(self._manager, self._settings, self)
        if dialog.exec():
            self._rebuild_rows()

    def _edit_selected(self) -> None:
        self._reset_idle()
        account_id = self._selected_id()
        if not account_id:
            return
        current = {v.meta.id: v.meta for v in self._manager.accounts()}[account_id]
        label, ok = QInputDialog.getText(self, "Edit label", "Label:", text=current.label)
        if not ok:
            return
        issuer, ok = QInputDialog.getText(
            self, "Edit issuer", "Issuer:", text=current.issuer
        )
        if not ok:
            return
        try:
            self._manager.edit_meta(account_id, label, issuer)
        except ValueError as exc:
            QMessageBox.warning(self, "Cannot save", str(exc))
            return
        self._rebuild_rows()

    def _delete_selected(self) -> None:
        self._reset_idle()
        account_id = self._selected_id()
        if not account_id:
            return
        answer = QMessageBox.question(
            self,
            "Delete account",
            "Delete this account? Its secret will be removed from the vault.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._manager.delete(account_id)
            self._rebuild_rows()

    def _copy_selected(self) -> None:
        self._reset_idle()
        account_id = self._selected_id()
        if not account_id:
            return
        code = self._manager.current_code(account_id).code
        clipboard = QApplication.clipboard()
        clipboard.setText(code)
        self._copied_value = code
        timeout = self._settings.clipboard_clear_seconds
        self._clip_status.setText(f"Code copied; clears in {timeout}s.")
        if self._clipboard_clear_timer is not None:
            self._clipboard_clear_timer.stop()
        self._clipboard_clear_timer = QTimer(self)
        self._clipboard_clear_timer.setSingleShot(True)
        self._clipboard_clear_timer.timeout.connect(self._clear_clipboard)
        self._clipboard_clear_timer.start(timeout * 1000)

    def _clear_clipboard(self) -> None:
        clipboard = QApplication.clipboard()
        if self._copied_value is not None and clipboard.text() == self._copied_value:
            clipboard.clear()
        self._copied_value = None
        self._clip_status.setText("")

    def _reset_idle(self) -> None:
        seconds = self._settings.idle_lock_seconds
        if seconds > 0:
            self._idle_timer.start(seconds * 1000)

    def _on_idle_lock(self) -> None:
        self._manager._vault.lock()
        self._clear_clipboard()
        if self._on_lock is not None:
            self._on_lock()
        else:
            self.hide()

    def closeEvent(self, event) -> None:
        if self._close_to_tray:
            event.ignore()
            self.hide()
        else:
            super().closeEvent(event)


class _AccountRow(QWidget):
    def __init__(self, view):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 4, 6, 4)
        top = QLabel(f"<b>{_escape(view.meta.label)}</b>  {_escape(view.meta.issuer)}")
        self._code = QLabel()
        self._code.setStyleSheet("font-size: 20px; font-family: monospace;")
        self._count = QLabel()
        layout.addWidget(top)
        layout.addWidget(self._code)
        layout.addWidget(self._count)
        self.update_code(view.code, view.seconds_remaining)

    def update_code(self, code: str, seconds_remaining: float) -> None:
        self._code.setText(_group(code))
        self._count.setText(f"{int(seconds_remaining)}s")


def _group(code: str) -> str:
    mid = len(code) // 2
    return f"{code[:mid]} {code[mid:]}"


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
