"""Build a native Debian (.deb) package for CobaltKey on Linux."""

from __future__ import annotations

import argparse
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT_MARKER_FILES = (
    Path("build_scripts") / "windows" / "build_production.py",
    Path("src") / "__init__.py",
    Path("build_scripts") / "linux" / "CobaltKey.spec",
)


def _is_repo_root(candidate: Path) -> bool:
    return all((candidate / marker).is_file() for marker in ROOT_MARKER_FILES)


def _resolve_project_root() -> Path:
    """Locate the CobaltKey repository root using this script's resolved path."""
    script_path = Path(__file__).resolve()
    candidates = [script_path.parents[1], script_path.parent, *script_path.parents[2:]]
    for candidate in candidates:
        if _is_repo_root(candidate):
            return candidate

    print(
        "Error: Could not locate the CobaltKey repository root from "
        f"'{script_path}'.\n"
        "Missing required directory/file: 'build_scripts/windows/build_production.py'.\n"
        "Run this script from its location inside the CobaltKey repository, for example:\n"
        "  python3 /path/to/cobaltkey/build_scripts/linux/build_deb.py",
        file=sys.stderr,
    )
    raise SystemExit(1)


ROOT = _resolve_project_root()
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build_scripts.verify_binary_launch import verify_linux_glibc_compatibility  # noqa: E402
from build_scripts.windows.build_production import build_production  # noqa: E402
from src.__init__ import __version__  # noqa: E402

DEB_DEPENDS = (
    "libc6 (>= 2.35), libegl1, libgl1, libxkbcommon0, libxkbcommon-x11-0, "
    "libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, "
    "libxcb-randr0, libxcb-render-util0, libxcb-shape0, libxcb-xinerama0, "
    "libxcb-xfixes0, libdbus-1-3, libfontconfig1, libfreetype6, "
    "libglib2.0-0 | libglib2.0-0t64, libx11-6, libx11-xcb1, libxi6, "
    "libxrender1, zlib1g"
)

POSTINST_SCRIPT = """#!/bin/sh
set -e

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi

if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
fi
"""

POSTRM_SCRIPT = """#!/bin/sh
set -e

# Never delete user vaults, account registries, or backups (~/.local/share/.ckdata)
# during package upgrade or removal.
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications || true
    fi

    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t -f /usr/share/icons/hicolor || true
    fi
fi
"""


def _dir_size_kib(path: Path) -> int:
    total_bytes = sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())
    return max(1, (total_bytes + 1023) // 1024)


def _write_lf_text(path: Path, content: str, *, executable: bool = False) -> None:
    path.write_bytes(content.replace("\r\n", "\n").encode("utf-8"))
    if os.name != "nt":
        os.chmod(path, 0o755 if executable else 0o644)


def assemble_deb_tree(
    bundle_dir: Path,
    deb_root: Path,
    *,
    version: str = __version__,
    arch: str = "amd64",
) -> Path:
    """Assemble the Debian package filesystem tree in `deb_root`."""
    desktop_src = ROOT / "build_scripts" / "linux" / "cobaltkey.desktop"
    icon_src = ROOT / "assets" / "icons" / "cobaltkey.png"
    for required in (bundle_dir / "CobaltKey", desktop_src, icon_src):
        if not required.exists():
            raise FileNotFoundError(f"Required packaging input not found: {required}")

    debian_dir = deb_root / "DEBIAN"
    opt_dir = deb_root / "opt" / "cobaltkey"
    usr_bin = deb_root / "usr" / "bin"
    apps_dir = deb_root / "usr" / "share" / "applications"
    hicolor_dir = deb_root / "usr" / "share" / "icons" / "hicolor" / "512x512" / "apps"
    pixmaps_dir = deb_root / "usr" / "share" / "pixmaps"

    for d in (debian_dir, usr_bin, apps_dir, hicolor_dir, pixmaps_dir):
        d.mkdir(parents=True, exist_ok=True)

    shutil.copytree(bundle_dir, opt_dir, symlinks=True, dirs_exist_ok=True)
    gio_modules_dir = opt_dir / "_internal" / "gio_modules"
    gio_modules_dir.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        os.chmod(opt_dir / "CobaltKey", 0o755)
        os.chmod(gio_modules_dir, 0o755)
        (usr_bin / "cobaltkey").symlink_to("/opt/cobaltkey/CobaltKey")

    shutil.copy2(desktop_src, apps_dir / "cobaltkey.desktop")
    shutil.copy2(icon_src, hicolor_dir / "cobaltkey.png")
    shutil.copy2(icon_src, pixmaps_dir / "cobaltkey.png")
    if os.name != "nt":
        for f in (
            apps_dir / "cobaltkey.desktop",
            hicolor_dir / "cobaltkey.png",
            pixmaps_dir / "cobaltkey.png",
        ):
            os.chmod(f, stat.S_IRUSR | stat.S_IWUSR | stat.S_IRGRP | stat.S_IROTH)

    installed_size = _dir_size_kib(deb_root)
    control_text = (
        f"Package: cobaltkey\n"
        f"Version: {version}\n"
        f"Section: utils\n"
        f"Priority: optional\n"
        f"Architecture: {arch}\n"
        f"Maintainer: CobaltKey Contributors <maintainers@cobaltkey.org>\n"
        f"Installed-Size: {installed_size}\n"
        f"Depends: {DEB_DEPENDS}\n"
        f"Description: Private offline desktop password manager\n"
        f" CobaltKey is a private, offline-first desktop password manager powered by\n"
        f" Argon2id key derivation and SQLCipher 4 (AES-256) encrypted vaults.\n"
        f" All user accounts, vaults, and encrypted backups stay strictly local.\n"
    )
    _write_lf_text(debian_dir / "control", control_text, executable=False)
    _write_lf_text(debian_dir / "postinst", POSTINST_SCRIPT, executable=True)
    _write_lf_text(debian_dir / "postrm", POSTRM_SCRIPT, executable=True)
    return deb_root


def build_deb_package(out_dir: Path | None = None, *, use_pyarmor: bool = False) -> Path:
    """Build and validate `cobaltkey_<version>_amd64.deb` on Linux."""
    if platform.system() != "Linux":
        raise RuntimeError("Building a Linux .deb package requires a Linux host with dpkg-deb.")
    if shutil.which("dpkg-deb") is None:
        raise RuntimeError("dpkg-deb is required to build the .deb package (install dpkg).")

    release_dir = (out_dir or (ROOT / "releases" / "linux")).resolve()
    release_dir.mkdir(parents=True, exist_ok=True)
    deb_out = release_dir / f"cobaltkey_{__version__}_amd64.deb"

    with tempfile.TemporaryDirectory(prefix="ck_deb_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        bundle_dir = build_production(tmp_root / "dist", use_pyarmor=use_pyarmor)
        verify_linux_glibc_compatibility(bundle_dir)
        deb_root = assemble_deb_tree(bundle_dir, tmp_root / "deb_pkg")

        help_out = subprocess.run(
            ["dpkg-deb", "--help"], capture_output=True, text=True, check=False
        )
        cmd = ["dpkg-deb", "--build"]
        if "--root-owner-group" in help_out.stdout:
            cmd.append("--root-owner-group")
        cmd.extend([str(deb_root), str(deb_out)])
        subprocess.run(cmd, check=True)

        if shutil.which("desktop-file-validate") is not None:
            subprocess.run(
                ["desktop-file-validate", str(deb_root / "usr" / "share" / "applications" / "cobaltkey.desktop")],
                check=True,
            )

    subprocess.run(["dpkg-deb", "--info", str(deb_out)], check=True)
    return deb_out


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the CobaltKey Linux .deb installer package.")
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "releases" / "linux",
        help="Output directory for the .deb package (default: releases/linux)",
    )
    parser.add_argument("--pyarmor", action="store_true", help="Enable PyArmor layer if installed")
    args = parser.parse_args()

    deb_path = build_deb_package(args.out, use_pyarmor=args.pyarmor)
    print(f"Linux Debian package created at: {deb_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
