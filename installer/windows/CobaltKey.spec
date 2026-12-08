# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Windows standalone CobaltKey.exe (onedir for installer or onefile).

Set COBALTKEY_BUILD_MODE=onefile for single-file portable EXE; default is onedir.
"""

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parents[1]
BUILD_MODE = os.environ.get("COBALTKEY_BUILD_MODE", "onedir").lower()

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
    "PySide6.QtMultimedia",
    "PySide6.QtCharts",
    "tkinter",
    "pytest",
    "pytestqt",
    "PIL",
    "PyInstaller",
]

a = Analysis(
    [str(ROOT / "src" / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

if BUILD_MODE == "onedir":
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
        icon=str(ROOT / "assets" / "icons" / "cobaltkey.ico"),
        version=str(ROOT / "installer" / "windows" / "version_info.txt"),
    )
    coll = COLLECT(
        exe,
        a.binaries,
        a.datas,
        strip=False,
        upx=False,
        name="CobaltKey",
    )
else:
    exe = EXE(
        pyz,
        a.scripts,
        a.binaries,
        a.datas,
        [],
        name="CobaltKey",
        debug=False,
        bootloader_ignore_signals=False,
        strip=False,
        upx=False,
        console=False,
        icon=str(ROOT / "assets" / "icons" / "cobaltkey.ico"),
        version=str(ROOT / "installer" / "windows" / "version_info.txt"),
    )
