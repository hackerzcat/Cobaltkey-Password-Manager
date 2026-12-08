# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for macOS PasswordManager.app bundle."""

from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).resolve().parents[1]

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
    "tkinter",
]

a = Analysis(
    [str(ROOT / "src" / "main.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=excludes,
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PasswordManager",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="PasswordManager",
)

app = BUNDLE(
    coll,
    name="PasswordManager.app",
    icon=str(ROOT / "assets" / "icons" / "aegisvault.png"),
    bundle_identifier="org.aegisvault.passwordmanager",
    info_plist={
        "CFBundleName": "AegisVault Password Manager",
        "CFBundleDisplayName": "AegisVault Password Manager",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundleVersion": "1.0.0",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "12.0",
    },
)
