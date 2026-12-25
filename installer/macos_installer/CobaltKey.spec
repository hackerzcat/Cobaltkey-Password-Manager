# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for macOS CobaltKey.app bundle."""

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parents[1]
SRC_ROOT = Path(os.environ.get("COBALTKEY_PROD_SRC", str(ROOT))).resolve()

datas = []
binaries = []
hiddenimports = [
    "sqlcipher3.dbapi2",
    "argon2",
    "_argon2_cffi_bindings",
    "_cffi_backend",
    "PySide6.QtSvg",
]

for pkg in ("sqlcipher3", "_argon2_cffi_bindings", "argon2", "cryptography"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

excludes = [
    "PySide6.QtWebEngine",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtPdf",
    "PySide6.QtPdfWidgets",
    "PySide6.Qt3DCore",
    "PySide6.QtQuick",
    "PySide6.QtQml",
    "tkinter",
    "pytest",
    "pytestqt",
    "PyInstaller",
    "unittest",
    "pdb",
    "doctest",
    "pydoc",
]

a = Analysis(
    [str(SRC_ROOT / "src" / "main.py")],
    pathex=[str(SRC_ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
    optimize=2,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="CobaltKey",
    debug=False,
    strip=True,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=True,
    upx=False,
    name="CobaltKey",
)

app = BUNDLE(
    coll,
    name="CobaltKey.app",
    icon=str(ROOT / "assets" / "icons" / "cobaltkey.icns"),
    bundle_identifier="org.cobaltkey.desktop",
    info_plist={
        "CFBundleName": "CobaltKey",
        "CFBundleDisplayName": "CobaltKey",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundleVersion": "1.0.0",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",
    },
)
