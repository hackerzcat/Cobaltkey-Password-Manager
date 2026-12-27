"""Application entry point and safe storage migration for CobaltKey."""

from __future__ import annotations

import json
import logging
import os
import shutil
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.__init__ import __display_name__, __version__
from src.ui.main_window import MainWindow
from src.utils.logging_config import configure_logging
from src.utils.paths import (
    LEGACY_ACCOUNTS_REGISTRY_FILENAME,
    LEGACY_BACKUP_DIR_NAME,
    LEGACY_VAULTS_SUBDIR_NAME,
    LEGACY_VAULT_DB_FILENAME,
    LEGACY_VAULT_META_FILENAME,
    get_account_vault_dir,
    get_accounts_registry_path,
    get_app_data_dir,
    get_default_backup_dir,
    get_legacy_v1_app_data_dir,
    get_legacy_v2_app_data_dir,
    get_vault_db_path,
    get_vault_meta_path,
)
from src.utils.security import (
    ensure_secure_directory,
    restrict_path_permissions,
    secure_delete_file,
)


def _copy_and_verify_file(src: Path, dst: Path, *, is_json: bool = False) -> None:
    """Copy a file to a staging path, verify readability/integrity, and atomically move into place."""
    if not src.exists() or not src.is_file():
        return
    ensure_secure_directory(dst.parent)
    if dst.exists() and dst.stat().st_size > 0:
        return
    staged = dst.with_name(f".{dst.name}.mig_tmp")
    shutil.copy2(src, staged)
    if not staged.exists() or staged.stat().st_size != src.stat().st_size:
        staged.unlink(missing_ok=True)
        raise OSError(f"Size verification failed while migrating {src.name}")
    if is_json:
        json.loads(staged.read_text(encoding="utf-8"))
    staged.replace(dst)
    restrict_path_permissions(dst, is_dir=False)


def migrate_storage_layout(source_dir: Path, target_dir: Path) -> bool:
    """Safely migrate pre-concealment CobaltKey data into opaque storage paths.

    Originals are only removed after every migrated file is verified at the destination.
    Returns True if any data was migrated.
    """
    if not source_dir.exists():
        return False

    migrated = False
    verified_sources: list[Path] = []

    old_reg = source_dir / LEGACY_ACCOUNTS_REGISTRY_FILENAME
    new_reg = get_accounts_registry_path(target_dir)
    if old_reg.exists() and not new_reg.exists():
        _copy_and_verify_file(old_reg, new_reg, is_json=True)
        verified_sources.append(old_reg)
        migrated = True

    old_vaults = source_dir / LEGACY_VAULTS_SUBDIR_NAME
    if old_vaults.exists() and old_vaults.is_dir():
        for old_vdir in old_vaults.iterdir():
            if not old_vdir.is_dir():
                continue
            new_vdir = ensure_secure_directory(get_account_vault_dir(target_dir, old_vdir.name))
            old_db = old_vdir / LEGACY_VAULT_DB_FILENAME
            old_meta = old_vdir / LEGACY_VAULT_META_FILENAME
            new_db = get_vault_db_path(new_vdir)
            new_meta = get_vault_meta_path(new_vdir)
            if old_db.exists() and not new_db.exists():
                _copy_and_verify_file(old_db, new_db)
                verified_sources.append(old_db)
                migrated = True
            if old_meta.exists() and not new_meta.exists():
                _copy_and_verify_file(old_meta, new_meta, is_json=True)
                verified_sources.append(old_meta)
                migrated = True

            old_v_bak = old_vdir / LEGACY_BACKUP_DIR_NAME
            if old_v_bak.exists() and old_v_bak.is_dir():
                new_v_bak = ensure_secure_directory(get_default_backup_dir(new_vdir))
                for f in old_v_bak.iterdir():
                    if f.is_file():
                        _copy_and_verify_file(f, new_v_bak / f.name)
                        verified_sources.append(f)
                        migrated = True

    # Standalone pre-account v1 or v2 vault directly in source_dir
    old_root_db = source_dir / LEGACY_VAULT_DB_FILENAME
    old_root_meta = source_dir / LEGACY_VAULT_META_FILENAME
    if old_root_db.exists() and old_root_meta.exists():
        new_root_db = get_vault_db_path(target_dir)
        new_root_meta = get_vault_meta_path(target_dir)
        if not new_root_db.exists() and not new_root_meta.exists():
            _copy_and_verify_file(old_root_db, new_root_db)
            _copy_and_verify_file(old_root_meta, new_root_meta, is_json=True)
            verified_sources.extend([old_root_db, old_root_meta])
            migrated = True

    # Only remove old sensitive files after all copies & verifications succeed
    for src_file in verified_sources:
        secure_delete_file(src_file)

    return migrated


def _migrate_existing_data_if_needed(resolved_dir: Path) -> None:
    """Detect and safely migrate pre-concealment v2 or legacy v1 data directories."""
    # In-place filename migration if custom/existing dir contains legacy filenames
    migrate_storage_layout(resolved_dir, resolved_dir)

    if (
        get_accounts_registry_path(resolved_dir).exists()
        or get_vault_db_path(resolved_dir).exists()
    ):
        return

    for legacy_dir in (get_legacy_v2_app_data_dir(), get_legacy_v1_app_data_dir()):
        if legacy_dir != resolved_dir and legacy_dir.exists():
            if migrate_storage_layout(legacy_dir, resolved_dir):
                break


def configure_linux_runtime_env() -> bool:
    """Isolate bundled Linux GLib/GIO from incompatible host GIO/GVFS modules.

    Returns True when isolation was applied (frozen Linux bundle), False otherwise.
    """
    if not sys.platform.startswith("linux") or not getattr(sys, "frozen", False):
        return False

    bundle_root = getattr(sys, "_MEIPASS", None)
    if bundle_root:
        gio_dir = os.path.join(bundle_root, "gio_modules")
        if not os.path.isdir(gio_dir):
            gio_dir = os.path.join(bundle_root, "__cobaltkey_no_gio_modules__")
        os.environ["GIO_MODULE_DIR"] = gio_dir

    os.environ.pop("GIO_EXTRA_MODULES", None)
    os.environ.setdefault("GIO_USE_VFS", "local")
    os.environ.setdefault("GVFS_DISABLE_FUSE", "1")
    return True


def run_app(data_dir: Path | None = None) -> int:
    """Initialize concealed local storage, logging, and launch the desktop GUI."""
    gio_isolated = configure_linux_runtime_env()
    resolved_dir = ensure_secure_directory(get_app_data_dir(data_dir))
    if data_dir is None:
        _migrate_existing_data_if_needed(resolved_dir)
    else:
        migrate_storage_layout(resolved_dir, resolved_dir)
    configure_logging(resolved_dir)
    if gio_isolated:
        logging.getLogger("cobaltkey.runtime").info(
            "Linux GIO module isolation active (GIO_USE_VFS=%s, GIO_MODULE_DIR=%s)",
            os.environ.get("GIO_USE_VFS", ""),
            os.environ.get("GIO_MODULE_DIR", ""),
        )

    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName(__display_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(__display_name__)

    window = MainWindow(data_dir=resolved_dir)
    window.show()
    return app.exec() if owns_app else 0


def main() -> None:
    sys.exit(run_app())


if __name__ == "__main__":
    main()
