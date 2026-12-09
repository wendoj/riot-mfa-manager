"""Application entry point: wires the vault, manager, service layer, and UI.

On first run it creates the vault; otherwise it opens it and gates the UI behind
the unlock dialog. Browser automation is bridged through BrowserAdapterRunner so
the core stays free of browser imports.
"""

from __future__ import annotations

import sys
from pathlib import Path

from core.account_manager import AccountManager
from core.paths import default_vault_path
from core.settings import Settings
from core.vault import Vault


def _build_runner():
    """Build the browser-backed AdapterRunner, or None if the service layer
    cannot be imported (e.g. optional deps missing)."""
    try:
        from services.registry import build_default_registry
        from services.runner import BrowserAdapterRunner

        return BrowserAdapterRunner(build_default_registry())
    except Exception:
        return None


def run_gui(vault_path: Path | None = None) -> int:
    from PyQt6.QtWidgets import QApplication, QInputDialog, QLineEdit, QMessageBox

    from ui.main_window import MainWindow
    from ui.tray import TrayIcon
    from ui.unlock_dialog import UnlockDialog

    app = QApplication(sys.argv)
    app.setApplicationName("Desktop Authenticator")

    settings = Settings.load()
    path = Path(vault_path) if vault_path else default_vault_path()

    if not path.exists():
        password, ok = QInputDialog.getText(
            None, "Create vault", "Choose a master password:", QLineEdit.EchoMode.Password
        )
        if not ok or not password:
            return 0
        vault = Vault.create(path, password)
    else:
        vault = Vault.open(path)
        dialog = UnlockDialog(vault)
        if not dialog.exec():
            return 0

    runner = _build_runner()
    manager = AccountManager(vault, runner)

    holder: dict[str, MainWindow] = {}

    def do_lock():
        vault.lock()
        window = holder["window"]
        window.hide()
        unlock = UnlockDialog(vault)
        if unlock.exec():
            window.show()

    def do_quit():
        vault.lock()
        app.quit()

    window = MainWindow(
        manager,
        settings,
        on_lock=do_lock,
        close_to_tray=settings.background_mode,
    )
    holder["window"] = window

    tray = None
    if settings.background_mode:
        tray = TrayIcon(app, window, on_lock=do_lock, on_quit=do_quit)
        tray.show()

    window.show()
    return app.exec()


def main() -> int:
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
