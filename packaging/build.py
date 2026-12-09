"""Build one self-contained app for the host OS: python packaging/build.py

1. Run PyInstaller with the spec.
2. On macOS, download Chromium, copy it into the .app, re-sign it ad hoc, and
   zip it. Windows uses the Edge that ships with the OS, so nothing is bundled.

Output is in dist/: RiotMFAManager.exe on Windows, RiotMFAManager.app and
RiotMFAManager-macOS.zip on macOS, RiotMFAManager on Linux.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = ROOT / "packaging" / "riot_mfa_manager.spec"
BROWSERS = ROOT / "build" / "ms-playwright"
DIST = ROOT / "dist"
NAME = "RiotMFAManager"


def _run(cmd: list[str], **kwargs) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kwargs)


def fetch_chromium() -> None:
    env = dict(os.environ, PLAYWRIGHT_BROWSERS_PATH=str(BROWSERS))
    _run([sys.executable, "-m", "patchright", "install", "chromium", "--no-shell"], env=env)
    for leftover in BROWSERS.glob("chromium_headless_shell-*"):
        shutil.rmtree(leftover)


def finish_macos_app() -> None:
    app = DIST / f"{NAME}.app"
    target = app / "Contents" / "Resources" / "ms-playwright"
    if target.exists():
        shutil.rmtree(target)
    shutil.copytree(BROWSERS, target, symlinks=True)
    _run(["codesign", "--force", "--deep", "--sign", "-", str(app)])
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
        fetch_chromium()
        finish_macos_app()
    print(f"Done: {DIST}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
