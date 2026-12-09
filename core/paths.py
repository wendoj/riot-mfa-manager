"""Per-platform app-data directory resolution (R5.1, R11.2).

Windows:  %APPDATA%\\AppName
macOS:    ~/Library/Application Support/AppName
Linux:    $XDG_DATA_HOME/AppName  or  ~/.local/share/AppName
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "DesktopAuthenticator"
VAULT_FILENAME = "vault.json"


def app_data_dir(app_name: str = APP_NAME) -> Path:
    """Return the per-platform app-data directory for this app.

    Creates the directory if it does not exist.
    """
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA")
        if not base:
            # Fall back to the standard Roaming location under the user profile.
            base = str(Path.home() / "AppData" / "Roaming")
        root = Path(base) / app_name
    elif sys.platform == "darwin":
        root = Path.home() / "Library" / "Application Support" / app_name
    else:  # Linux and other POSIX
        xdg = os.environ.get("XDG_DATA_HOME")
        base = Path(xdg) if xdg else Path.home() / ".local" / "share"
        root = base / app_name

    root.mkdir(parents=True, exist_ok=True)
    return root


def default_vault_path(app_name: str = APP_NAME) -> Path:
    """Return the default vault file path inside the app-data directory."""
    return app_data_dir(app_name) / VAULT_FILENAME
