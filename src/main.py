"""Application entry point for CobaltKey."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.__init__ import __display_name__, __version__
from src.ui.main_window import MainWindow
from src.utils.logging_config import configure_logging
from src.utils.paths import (
    get_accounts_registry_path,
    get_app_data_dir,
    get_legacy_v1_app_data_dir,
    get_vault_db_path,
    get_vault_meta_path,
)
from src.utils.security import ensure_secure_directory, restrict_path_permissions


def _migrate_v1_data_dir_if_needed(resolved_dir: Path) -> None:
    """If upgrading from pre-rebrand PasswordManager dir, copy unlinked vault files safely."""
    if (
        get_accounts_registry_path(resolved_dir).exists()
        or get_vault_db_path(resolved_dir).exists()
    ):
        return

    legacy_v1_dir = get_legacy_v1_app_data_dir()
    if legacy_v1_dir == resolved_dir or not legacy_v1_dir.exists():
        return

    old_db = get_vault_db_path(legacy_v1_dir)
    old_meta = get_vault_meta_path(legacy_v1_dir)
    if old_db.exists() and old_meta.exists():
        ensure_secure_directory(resolved_dir)
        new_db = get_vault_db_path(resolved_dir)
        new_meta = get_vault_meta_path(resolved_dir)
        shutil.copy2(old_db, new_db)
        shutil.copy2(old_meta, new_meta)
        restrict_path_permissions(new_db, is_dir=False)
        restrict_path_permissions(new_meta, is_dir=False)


def run_app(data_dir: Path | None = None) -> int:
    """Initialize local storage, logging, and launch the desktop GUI."""
    resolved_dir = ensure_secure_directory(get_app_data_dir(data_dir))
    if data_dir is None:
        _migrate_v1_data_dir_if_needed(resolved_dir)
    configure_logging(resolved_dir)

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
