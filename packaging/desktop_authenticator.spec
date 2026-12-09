# PyInstaller spec — builds a standalone executable for the host OS (R11.1).
#
# Build:  pyinstaller packaging/desktop_authenticator.spec
#
# Produces:
#   Windows -> dist/DesktopAuthenticator/DesktopAuthenticator.exe
#   macOS   -> dist/DesktopAuthenticator.app
#   Linux   -> dist/DesktopAuthenticator/DesktopAuthenticator
#
# The vault is NOT bundled; it is resolved at runtime to the per-platform
# app-data directory (R11.2). The Patchright browser runtime is fetched with
# `patchright install chromium` and bundled via the collected data, or the app
# reports a clear error if it is missing (R11.3).

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, collect_data_files

block_cipher = None

project_root = Path(SPECPATH).parent

hidden = (
    collect_submodules("services.adapters")
    + collect_submodules("PyQt6")
    + ["argon2", "cryptography", "pyotp", "requests"]
)

datas = []
# Bundle Patchright's browser data if present in the build environment.
try:
    datas += collect_data_files("patchright")
except Exception:
    pass

a = Analysis(
    [str(project_root / "app" / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    datas=datas,
    hiddenimports=hidden,
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="DesktopAuthenticator",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,  # GUI app: no console window on Windows
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="DesktopAuthenticator",
)

# On macOS, also wrap it as an .app bundle.
if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="DesktopAuthenticator.app",
        icon=None,
        bundle_identifier="com.example.desktopauthenticator",
    )
