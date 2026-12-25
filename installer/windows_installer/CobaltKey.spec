# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Windows CobaltKey production and development builds."""

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parents[1]
SRC_ROOT = Path(os.environ.get("COBALTKEY_PROD_SRC", str(ROOT))).resolve()
ICON_PATH = ROOT / "assets" / "icons" / "cobaltkey.ico"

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
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(ICON_PATH) if ICON_PATH.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="CobaltKey",
)
