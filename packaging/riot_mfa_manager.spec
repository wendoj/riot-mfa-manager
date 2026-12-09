# PyInstaller spec: one self-contained app for the host OS.
#
# Build with:  python packaging/build.py
#
# Windows and Linux get a single executable; macOS gets RiotMFAManager.app. No
# browser is bundled: the app drives Edge on Windows, Chrome on macOS if
# installed, or downloads Chromium once on first sign-in.
# The vault is never bundled; it lives in the per-platform app-data folder.

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

NAME = "RiotMFAManager"
project_root = Path(SPECPATH).parent

hidden = (
    collect_submodules("services")
    + collect_submodules("keyring.backends")
    + ["argon2", "cryptography", "pyotp", "requests"]
)

icons = project_root / "packaging" / "icon"
datas = collect_data_files("patchright") + [(str(icons / "icon.png"), "icon")]
ui_assets = project_root / "ui" / "assets"
datas += [
    (str(ui_assets / "ranks"), "ui/assets/ranks"),
    (str(ui_assets / "fonts"), "ui/assets/fonts"),
]

a = Analysis(
    [str(project_root / "app" / "main.py")],
    pathex=[str(project_root)],
    datas=datas,
    hiddenimports=hidden,
    excludes=[
        "tkinter", "pytest", "cv2", "numpy",
        "PyQt6.QtWebEngineCore", "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.QtNetwork",
        "PyQt6.QtPdf", "PyQt6.QtSvg", "PyQt6.QtMultimedia", "PyQt6.QtOpenGL",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure, a.zipped_data)

if sys.platform == "darwin":
    exe = EXE(
        pyz,
        a.scripts,
        [],
        exclude_binaries=True,
        name=NAME,
        console=False,
        upx=False,
    )
    coll = COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
    app = BUNDLE(
        coll,
        name=f"{NAME}.app",
        icon=str(icons / "icon.icns"),
        bundle_identifier="com.riotmfamanager.app",
        info_plist={
            "CFBundleDisplayName": "Riot MFA Manager",
            "NSHighResolutionCapable": True,
            "NSRequiresAquaSystemAppearance": False,
        },
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name=NAME,
        console=False,
        upx=False,
        runtime_tmpdir=None,
        icon=str(icons / "icon.ico"),
    )
