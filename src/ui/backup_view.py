"""Encrypted Backup and Restore screen."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.accounts import AccountManager, AccountProfile
from src.core.authentication import VaultAuthManager
from src.core.backup import create_encrypted_backup, inspect_backup
from src.core.exceptions import VaultError
from src.ui.login import RestoreBackupDialog
from src.ui.widgets import BannerBox, SecretLineEdit, make_card
from src.utils.paths import get_default_backup_dir
from src.utils.security import ensure_secure_directory


class BackupView(QWidget):
    """Create encrypted backups and restore verified `.ckbak` / `.pmbak` archives."""

    vault_restored = Signal(str)
    status_message = Signal(str)

    def __init__(
        self,
        account_manager: AccountManager,
        auth_manager: VaultAuthManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._accounts = account_manager
        self._auth = auth_manager
        self._profile: AccountProfile | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        title = QLabel("Backup & Recovery")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Keep an encrypted copy of your vault on a USB drive or secondary folder so you never lose access."
        )
        sub.setObjectName("PageSubtitle")
        sub.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(sub)

        # Create backup card
        create_card, create_layout = make_card()
        c_title = QLabel("Download Encrypted Backup (.ckbak)")
        c_title.setObjectName("SectionTitle")
        c_banner = BannerBox(
            "Protected by Your Account Password",
            "Backups are encrypted using your Account Password (never plaintext, and separate from your "
            "Master Password). Enter your Account Password below to export and verify a backup file.",
            tone="info",
        )
        self._backup_pwd = SecretLineEdit("Enter your Account Password")
        self._custom_pwd_chk = QCheckBox(
            "Use a one-time custom backup password instead of my Account Password"
        )
        self._custom_pwd_chk.toggled.connect(self._on_custom_toggled)

        btn_create = QPushButton("Save & Verify Backup...")
        btn_create.setObjectName("PrimaryButton")
        btn_create.clicked.connect(self._create_backup)

        create_layout.addWidget(c_title)
        create_layout.addWidget(c_banner)
        create_layout.addWidget(self._backup_pwd)
        create_layout.addWidget(self._custom_pwd_chk)
        create_layout.addWidget(btn_create, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(create_card)

        # Restore backup card
        restore_card, restore_layout = make_card()
        r_title = QLabel("Verify or Restore a Backup")
        r_title.setObjectName("SectionTitle")
        r_desc = QLabel(
            "Check whether an existing backup file is intact, or restore your saved logins from a "
            ".ckbak or legacy .pmbak archive."
        )
        r_desc.setObjectName("MutedText")
        r_desc.setWordWrap(True)

        r_btns = QHBoxLayout()
        btn_inspect = QPushButton("Verify Backup File...")
        btn_inspect.clicked.connect(self._inspect_backup_file)
        btn_restore = QPushButton("Restore from Backup...")
        btn_restore.setObjectName("DangerButton")
        btn_restore.clicked.connect(self._open_restore_dialog)
        r_btns.addWidget(btn_inspect)
        r_btns.addWidget(btn_restore)
        r_btns.addStretch()

        restore_layout.addWidget(r_title)
        restore_layout.addWidget(r_desc)
        restore_layout.addLayout(r_btns)
        root.addWidget(restore_card)
        root.addStretch()

    def set_account(self, profile: AccountProfile | None) -> None:
        self._profile = profile

    def _on_custom_toggled(self, checked: bool) -> None:
        if checked:
            self._backup_pwd.input.setPlaceholderText(
                "Enter a custom backup password (must differ from Master Password)"
            )
        else:
            self._backup_pwd.input.setPlaceholderText("Enter your Account Password")

    def _create_backup(self) -> None:
        pwd = self._backup_pwd.text()
        if not pwd:
            QMessageBox.warning(
                self,
                "Password Required",
                "Enter your Account Password (or custom backup password) to protect this backup.",
            )
            return

        if not self._custom_pwd_chk.isChecked() and self._profile is not None:
            try:
                if not self._accounts.verify_account_password(self._profile.account_id, pwd):
                    QMessageBox.warning(
                        self,
                        "Incorrect Account Password",
                        "That password doesn't match your Account Password. Check it and try again, "
                        "or select the custom backup password option.",
                    )
                    return
            except VaultError as exc:
                QMessageBox.critical(self, "Verification Error", str(exc))
                return

        default_dir = ensure_secure_directory(get_default_backup_dir(self._auth.data_dir))
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        default_file = default_dir / f"CK_Archive_{stamp}.ckbak"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Encrypted Backup",
            str(default_file),
            "CobaltKey Encrypted Backup (*.ckbak)",
        )
        if not file_path:
            return

        try:
            info = create_encrypted_backup(
                self._auth,
                pwd,
                Path(file_path),
                account_name=self._profile.full_name if self._profile else "",
                account_email=self._profile.email if self._profile else "",
                require_distinct_from_master=True,
            )
            self._backup_pwd.clear()
            QMessageBox.information(
                self,
                "Backup Saved & Verified",
                f"Your encrypted backup was saved and verified with {info.account_count} logins.\n\n"
                f"Location: {info.path}\n"
                "To restore this file later, you'll need the backup password you just entered.",
            )
            self.status_message.emit("Encrypted backup saved and verified.")
        except VaultError as exc:
            QMessageBox.critical(self, "Backup Failed", str(exc))

    def _inspect_backup_file(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Backup Archive",
            str(get_default_backup_dir(self._auth.data_dir)),
            "CobaltKey Backups (*.ckbak *.pmbak);;All Files (*)",
        )
        if not file_path:
            return
        try:
            info = inspect_backup(Path(file_path))
            created = info.created_at[:19].replace("T", " ") if info.created_at else "Unknown"
            owner = f"\nAccount: {info.account_name} ({info.account_email})" if info.account_email else ""
            QMessageBox.information(
                self,
                "Backup Integrity Verified",
                f"This backup archive is intact and encrypted.\n\n"
                f"Created: {created}\n"
                f"Saved Logins: {info.account_count}{owner}\n"
                f"Format Version: v{info.format_version}\n"
                f"Checksum: {info.db_sha256[:24]}...",
            )
        except VaultError as exc:
            QMessageBox.critical(self, "Verification Failed", str(exc))

    def _open_restore_dialog(self) -> None:
        dlg = RestoreBackupDialog(
            self._accounts,
            active_profile=self._profile,
            active_auth=self._auth,
            parent=self,
        )
        if dlg.exec() == RestoreBackupDialog.DialogCode.Accepted and dlg.restored_master_password:
            self.vault_restored.emit(dlg.restored_master_password)
