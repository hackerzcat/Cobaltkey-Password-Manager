"""Encrypted Backup and Restore screen."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.authentication import VaultAuthManager
from src.core.backup import create_encrypted_backup, inspect_backup, restore_encrypted_backup
from src.core.exceptions import VaultError
from src.ui.widgets import SecretLineEdit, make_card
from src.utils.paths import get_default_backup_dir


class BackupView(QWidget):
    """Create encrypted backups and restore verified `.pmbak` archives."""

    vault_restored = Signal(str)
    status_message = Signal(str)

    def __init__(self, auth_manager: VaultAuthManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._auth = auth_manager

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel("Backup & Recovery")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Backups are exported using SQLCipher and remain fully AES-256 encrypted. "
            "Plaintext exports are disabled."
        )
        sub.setObjectName("PageSubtitle")
        sub.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(sub)

        # Create backup card
        create_card, create_layout = make_card()
        c_title = QLabel("Create Encrypted Backup (.pmbak)")
        c_title.setObjectName("SectionTitle")
        c_desc = QLabel(
            "Verify your master password to create a portable, integrity-checked encrypted snapshot."
        )
        c_desc.setObjectName("MutedText")
        c_desc.setWordWrap(True)
        self._backup_pwd = SecretLineEdit("Enter master password to authorize backup")
        btn_create = QPushButton("Create Encrypted Backup...")
        btn_create.setObjectName("PrimaryButton")
        btn_create.clicked.connect(self._create_backup)

        create_layout.addWidget(c_title)
        create_layout.addWidget(c_desc)
        create_layout.addWidget(self._backup_pwd)
        create_layout.addWidget(btn_create)
        root.addWidget(create_card)

        # Restore backup card
        restore_card, restore_layout = make_card()
        r_title = QLabel("Verify & Restore Encrypted Backup")
        r_title.setObjectName("SectionTitle")
        r_desc = QLabel(
            "Backups are validated for SHA-256 checksum, Argon2id verifier, and SQLCipher HMAC "
            "integrity before replacing your current vault. Forgetting the master password means "
            "permanent loss of access."
        )
        r_desc.setObjectName("MutedText")
        r_desc.setWordWrap(True)
        self._restore_pwd = SecretLineEdit("Enter backup master password")

        r_btns = QHBoxLayout()
        btn_inspect = QPushButton("Verify Backup Integrity...")
        btn_inspect.clicked.connect(self._inspect_backup_file)
        btn_restore = QPushButton("Restore Backup...")
        btn_restore.setObjectName("DangerButton")
        btn_restore.clicked.connect(self._restore_backup_file)
        r_btns.addWidget(btn_inspect)
        r_btns.addWidget(btn_restore)
        r_btns.addStretch()

        restore_layout.addWidget(r_title)
        restore_layout.addWidget(r_desc)
        restore_layout.addWidget(self._restore_pwd)
        restore_layout.addLayout(r_btns)
        root.addWidget(restore_card)
        root.addStretch()

    def _create_backup(self) -> None:
        pwd = self._backup_pwd.text()
        if not pwd:
            QMessageBox.warning(self, "Password Required", "Enter your master password to create a backup.")
            return

        default_dir = get_default_backup_dir(self._auth.data_dir)
        default_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        default_file = default_dir / f"aegisvault_backup_{stamp}.pmbak"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Encrypted Backup",
            str(default_file),
            "AegisVault Backup (*.pmbak)",
        )
        if not file_path:
            return

        try:
            info = create_encrypted_backup(self._auth, pwd, Path(file_path))
            self._backup_pwd.clear()
            QMessageBox.information(
                self,
                "Backup Created",
                f"Encrypted backup saved with {info.account_count} accounts.\n"
                f"SHA-256: {info.db_sha256[:16]}...",
            )
            self.status_message.emit("Encrypted backup created.")
        except VaultError as exc:
            QMessageBox.critical(self, "Backup Failed", str(exc))

    def _inspect_backup_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Backup Archive",
            str(get_default_backup_dir(self._auth.data_dir)),
            "AegisVault Backup (*.pmbak)",
        )
        if not file_path:
            return
        try:
            info = inspect_backup(Path(file_path))
            QMessageBox.information(
                self,
                "Backup Verified",
                f"Backup archive is intact and encrypted.\n\n"
                f"Created: {info.created_at}\n"
                f"Accounts: {info.account_count}\n"
                f"Vault ID: {info.vault_id}\n"
                f"Encrypted DB SHA-256: {info.db_sha256[:24]}...",
            )
        except VaultError as exc:
            QMessageBox.critical(self, "Verification Failed", str(exc))

    def _restore_backup_file(self) -> None:
        pwd = self._restore_pwd.text()
        if not pwd:
            QMessageBox.warning(self, "Password Required", "Enter the backup's master password first.")
            return
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Backup Archive to Restore",
            str(get_default_backup_dir(self._auth.data_dir)),
            "AegisVault Backup (*.pmbak)",
        )
        if not file_path:
            return

        reply = QMessageBox.warning(
            self,
            "Confirm Vault Overwrite",
            "Restoring this backup will overwrite your active local vault after integrity verification.\n"
            "Make sure you have a backup of your current vault if needed.\n\nContinue?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            self._auth.lock(reason="restore")
            result = restore_encrypted_backup(
                Path(file_path),
                pwd,
                self._auth.data_dir,
                overwrite=True,
            )
            self._restore_pwd.clear()
            QMessageBox.information(
                self,
                "Restore Complete",
                f"Restored {result.restored_accounts} encrypted accounts. Re-unlocking vault.",
            )
            self.vault_restored.emit(pwd)
        except VaultError as exc:
            QMessageBox.critical(self, "Restore Failed", str(exc))
