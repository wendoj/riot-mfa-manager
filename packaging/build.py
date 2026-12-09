"""Cross-platform packaging helper.

Runs PyInstaller with the shared spec on the host OS. On any platform:
    python packaging/build.py

Steps:
  1. Ensure the browser runtime is fetched (Patchright) so it can be bundled.
  2. Run PyInstaller against the spec.
The vault is never bundled; it resolves to the per-platform app-data dir.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

SPEC = Path(__file__).parent / "desktop_authenticator.spec"


def _run(cmd: list[str]) -> int:
    print("+", " ".join(cmd))
    return subprocess.call(cmd)


def main() -> int:
    patchright_rc = _run([sys.executable, "-m", "patchright", "install", "chromium"])
    if patchright_rc != 0:
        print(
            "warning: could not fetch the browser runtime; the packaged app will "
            "report that web-login capture is unavailable until it is installed."
        )

    return _run([sys.executable, "-m", "PyInstaller", "--noconfirm", str(SPEC)])


if __name__ == "__main__":
    raise SystemExit(main())
