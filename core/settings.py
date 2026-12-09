"""User settings, persisted as plaintext JSON in the app-data directory.

Settings hold no secrets: only UI preferences and timeouts.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from .paths import app_data_dir

SETTINGS_FILENAME = "settings.json"


@dataclass
class Settings:
    background_mode: bool = True
    idle_lock_seconds: int = 300  # clear the key after 5 minutes idle (R5.5)
    clipboard_clear_seconds: int = 20  # NFR 1 default
    pin_enabled: bool = False
    web_login_warning_acknowledged: bool = False

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or (app_data_dir() / SETTINGS_FILENAME)
        if not Path(path).exists():
            return cls()
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return cls()
        known = {f: data[f] for f in cls.__dataclass_fields__ if f in data}
        return cls(**known)

    def save(self, path: Path | None = None) -> None:
        path = Path(path or (app_data_dir() / SETTINGS_FILENAME))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
