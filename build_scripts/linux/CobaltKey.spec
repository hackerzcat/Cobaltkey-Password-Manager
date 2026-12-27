# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for Linux standalone CobaltKey distribution."""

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
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[str(ROOT / "build_scripts" / "linux" / "rthook_linux_gio.py")],
    excludes=excludes,
    noarchive=False,
    optimize=2,
)

# Never bundle host GVFS or GIO modules that can conflict across GLib versions.
a.binaries = [
    entry
    for entry in a.binaries
    if "libgvfs" not in entry[0].lower() and "gio/modules" not in entry[0].replace("\\", "/").lower()
]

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
    name="CobaltKey-Linux",
)
