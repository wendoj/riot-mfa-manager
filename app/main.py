"""Application entry point: wires the vault, manager, service layer, and UI.

The vault key lives in the OS credential store, so the app opens straight to
the accounts. Browser automation is bridged through BrowserAdapterRunner so
the core stays free of browser imports.
"""

from __future__ import annotations

import sys
from pathlib import Path

from core.account_manager import AccountManager
from core.paths import default_vault_path
from core.settings import Settings


def _build_runner():
    """Build the browser-backed AdapterRunner, or None if the service layer
    cannot be imported (e.g. optional deps missing)."""
    try:
        from services.registry import build_default_registry
        from services.runner import BrowserAdapterRunner

        return BrowserAdapterRunner(build_default_registry())
    except Exception:
        return None


def _icon_path() -> Path:
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", "")) / "icon" / "icon.png"
    return Path(__file__).resolve().parent.parent / "packaging" / "icon" / "icon.png"


def run_gui(vault_path: Path | None = None) -> int:
    from PyQt6.QtGui import QIcon
    from PyQt6.QtWidgets import QApplication, QMessageBox

    from core.errors import UnlockError
    from core.keystore import Keystore, KeystoreUnavailable
    from core.vault_access import open_vault
    from ui import theme
    from ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName(theme.APP_NAME)
    app.setWindowIcon(QIcon(str(_icon_path())))
    theme.apply(app)

    settings = Settings.load()
    path = Path(vault_path) if vault_path else default_vault_path()

    try:
        vault = open_vault(path, Keystore())
    except (KeystoreUnavailable, UnlockError) as exc:
        QMessageBox.critical(None, theme.APP_NAME, str(exc))
        return 1

    manager = AccountManager(vault, _build_runner())
    window = MainWindow(manager, settings)
    app.aboutToQuit.connect(vault.lock)
    window.show()
    return app.exec()


def main() -> int:
    return run_gui()


if __name__ == "__main__":
    raise SystemExit(main())
