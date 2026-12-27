"""PyInstaller runtime hook to isolate bundled GLib/GIO from incompatible host GIO/GVFS modules."""

from __future__ import annotations

import os
import sys


def _isolate_linux_gio_modules() -> None:
    if not sys.platform.startswith("linux"):
        return

    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        gio_dir = os.path.join(bundle_root, "gio_modules")
        if not os.path.isdir(gio_dir):
            gio_dir = os.path.join(bundle_root, "__cobaltkey_no_gio_modules__")
        os.environ["GIO_MODULE_DIR"] = gio_dir

    # Prevent desktop session GIO_EXTRA_MODULES from loading host libgvfsdbus.so
    # compiled against a newer host GLib than the bundled Ubuntu 22.04 GLib.
    os.environ.pop("GIO_EXTRA_MODULES", None)
    os.environ.setdefault("GIO_USE_VFS", "local")
    os.environ.setdefault("GVFS_DISABLE_FUSE", "1")


_isolate_linux_gio_modules()
