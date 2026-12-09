"""TrayIcon — show/hide the window, lock the vault, quit (R7).

Honours the background-mode setting: when background mode is off, closing the
window quits the app; when on, the app keeps running in the tray.
"""

from __future__ import annotations

from PyQt6.QtGui import QAction, QIcon, QPixmap
from PyQt6.QtWidgets import QMenu, QStyle, QSystemTrayIcon


class TrayIcon(QSystemTrayIcon):
    def __init__(self, app, main_window, on_lock, on_quit, parent=None):
        super().__init__(parent)
        self._main_window = main_window
        icon = app.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon)
        if icon.isNull():
            pixmap = QPixmap(16, 16)
            pixmap.fill()
            icon = QIcon(pixmap)
        self.setIcon(icon)
        self.setToolTip("Desktop Authenticator")

        menu = QMenu()
        show_action = QAction("Show", menu)
        show_action.triggered.connect(self._show_window)
        lock_action = QAction("Lock", menu)
        lock_action.triggered.connect(on_lock)
        quit_action = QAction("Quit", menu)
        quit_action.triggered.connect(on_quit)
        menu.addAction(show_action)
        menu.addAction(lock_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.setContextMenu(menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self._show_window()

    def _show_window(self):
        self._main_window.show()
        self._main_window.raise_()
        self._main_window.activateWindow()
