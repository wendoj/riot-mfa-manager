# PyInstaller spec — builds a standalone executable for the host OS.
#
# Build:  pyinstaller packaging/desktop_authenticator.spec
#
# The vault is NOT bundled; it is resolved at runtime to the per-platform
# app-data directory. The Patchright browser runtime is fetched with
# `patchright install chromium` and bundled via the collected data, or the app
# reports a clear error if it is missing.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules, collect_data_files

block_cipher = None

project_root = Path(SPECPATH).parent

hidden = (
    collect_submodules("services.adapters")
    + collect_submodules("PyQt6")
    + collect_submodules("keyring.backends")
    + ["argon2", "cryptography", "pyotp", "requests"]
)

datas = []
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
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    name="DesktopAuthenticator",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="DesktopAuthenticator.app",
        icon=None,
        bundle_identifier="com.example.desktopauthenticator",
    )
