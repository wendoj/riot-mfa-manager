"""Build one self-contained app for the host OS: python packaging/build.py

1. Run PyInstaller with the spec.
2. On macOS, zip the .app for sharing.

No browser is bundled; see services/browser.py for how one is found.

Output is in dist/: RiotMFAManager.exe on Windows, RiotMFAManager.app and
RiotMFAManager-macOS.zip on macOS, RiotMFAManager on Linux.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packaging" / "riot_mfa_manager.spec"
DIST = ROOT / "dist"
NAME = "RiotMFAManager"


def _run(cmd: list[str], **kwargs) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def zip_macos_app() -> None:
    app = DIST / f"{NAME}.app"
    archive = DIST / f"{NAME}-macOS.zip"
    archive.unlink(missing_ok=True)
    _run(["ditto", "-c", "-k", "--keepParent", str(app), str(archive)])


def main() -> int:
    _run([
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean",
        "--distpath", str(DIST), "--workpath", str(ROOT / "build" / "pyinstaller"),
        str(SPEC),
    ])
    if sys.platform == "darwin":
        shutil.rmtree(DIST / NAME, ignore_errors=True)
        zip_macos_app()
    print(f"Done: {DIST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
