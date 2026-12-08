"""Application entry point for AegisVault Password Manager."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from src.__init__ import __display_name__, __version__
from src.ui.main_window import MainWindow
from src.utils.logging_config import configure_logging
from src.utils.paths import get_app_data_dir
from src.utils.security import ensure_secure_directory


def run_app(data_dir: Path | None = None) -> int:
    """Initialize local storage, logging, and launch the desktop GUI."""
    resolved_dir = ensure_secure_directory(get_app_data_dir(data_dir))
    configure_logging(resolved_dir)

    app = QApplication.instance()
    owns_app = app is None
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName(__display_name__)
    app.setApplicationVersion(__version__)
    app.setOrganizationName("AegisVault")

    window = MainWindow(data_dir=resolved_dir)
    window.show()
    return app.exec() if owns_app else 0


def main() -> None:
    sys.exit(run_app())


if __name__ == "__main__":
    main()
