"""Dialog for explicitly authorized legacy `passwords.db` migration."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.exceptions import VaultError
from src.core.migration import detect_legacy_database, migrate_legacy_database
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import SecretLineEdit
from src.utils.paths import get_default_backup_dir, get_legacy_db_path


class MigrationDialog(QDialog):
    """Requests explicit user consent and legacy master password before migrating."""

    def __init__(
        self,
        service: PasswordManagerService,
        data_dir: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._data_dir = data_dir
        self.migrated_any = False

        self.setWindowTitle("Migrate Legacy Database (passwords.db)")
        self.setMinimumWidth(480)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        info = QLabel(
            "Migrate accounts from an older PasswordManagerApp `passwords.db` file into "
            "your new AES-256 SQLCipher vault.\n\n"
            "• The original `passwords.db` file will NOT be modified or deleted.\n"
            "• No plaintext intermediate files will be created.\n"
            "• A safety backup copy of `passwords.db` is saved before reading."
        )
        info.setWordWrap(True)

        path_row = QHBoxLayout()
        self._path_input = QLineEdit(str(get_legacy_db_path()))
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse)
        path_row.addWidget(self._path_input, 1)
        path_row.addWidget(btn_browse)

        self._status_lbl = QLabel("")
        self._status_lbl.setObjectName("MutedText")

        self._pwd_input = SecretLineEdit("Enter legacy master password")
        self._consent_chk = QCheckBox(
            "I authorize reading the legacy database locally and importing its accounts."
        )

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Close")
        btn_cancel.clicked.connect(self.reject)
        self._btn_migrate = QPushButton("Migrate Accounts")
        self._btn_migrate.setObjectName("PrimaryButton")
        self._btn_migrate.clicked.connect(self._run_migration)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self._btn_migrate)

        layout.addWidget(info)
        layout.addWidget(QLabel("Legacy Database File"))
        layout.addLayout(path_row)
        layout.addWidget(self._status_lbl)
        layout.addWidget(QLabel("Legacy Master Password"))
        layout.addWidget(self._pwd_input)
        layout.addWidget(self._consent_chk)
        layout.addLayout(btn_row)

        self._inspect_selected()

    def _browse(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(
            self, "Select Legacy passwords.db", self._path_input.text(), "SQLite DB (*.db)"
        )
        if chosen:
            self._path_input.setText(chosen)
            self._inspect_selected()

    def _inspect_selected(self) -> None:
        info = detect_legacy_database(Path(self._path_input.text()))
        if info is None:
            self._status_lbl.setText("No compatible legacy database found at this path.")
        else:
            self._status_lbl.setText(f"Detected legacy database with {info.record_count} stored accounts.")

    def _run_migration(self) -> None:
        if not self._consent_chk.isChecked():
            QMessageBox.warning(self, "Authorization Required", "Please check the authorization box first.")
            return
        try:
            report = migrate_legacy_database(
                legacy_db_path=Path(self._path_input.text()),
                legacy_master_password=self._pwd_input.text(),
                service=self._service,
                authorized=True,
                safety_backup_dir=get_default_backup_dir(self._data_dir),
            )
            self._pwd_input.clear()
            self.migrated_any = report.migrated_count > 0
            msg = (
                f"Total records found: {report.total_found}\n"
                f"Migrated: {report.migrated_count}\n"
                f"Skipped (duplicates): {report.skipped_count}\n"
                f"Failed: {report.failed_count}"
            )
            if report.safety_backup_path:
                msg += f"\nSafety copy: {report.safety_backup_path}"
            QMessageBox.information(self, "Migration Report", msg)
            if report.success:
                self.accept()
        except VaultError as exc:
            QMessageBox.critical(self, "Migration Failed", str(exc))
