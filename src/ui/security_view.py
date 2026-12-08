"""Security center screen: Master Password rotation, protection overview, import, and activity log."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.authentication import VaultAuthManager
from src.core.exceptions import VaultError
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import BannerBox, PasswordStrengthMeter, SecretLineEdit, make_card

_EVENT_LABELS: dict[str, str] = {
    "VAULT_CREATED": "Vault created",
    "VAULT_UNLOCKED": "Vault unlocked",
    "MASTER_PASSWORD_CHANGED": "Master Password updated",
    "ACCOUNT_ADDED": "Login saved",
    "ACCOUNT_UPDATED": "Login updated",
    "ACCOUNT_DELETED": "Login deleted",
    "CATEGORY_CREATED": "Category added",
    "CATEGORY_DELETED": "Category removed",
    "BACKUP_CREATED": "Encrypted backup exported",
}


class SecurityView(QWidget):
    """Master password rotation, vault protection overview, legacy import, and activity log."""

    migration_requested = Signal()
    status_message = Signal(str)

    def __init__(
        self,
        auth_manager: VaultAuthManager,
        service: PasswordManagerService,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._auth = auth_manager
        self._service = service

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel("Security")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Update your vault's Master Password, review protection status, and check recent activity."
        )
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

        # Master password change card
        pwd_card, pwd_layout = make_card()
        sec_title = QLabel("Change Master Password")
        sec_title.setObjectName("SectionTitle")
        sec_note = BannerBox(
            "Master Password vs. Account Password",
            "Changing your Master Password re-encrypts your entire vault with a new key. "
            "Your new Master Password must be different from your Account Password.",
            tone="info",
        )
        pwd_layout.addWidget(sec_title)
        pwd_layout.addWidget(sec_note)

        form = QFormLayout()
        form.setSpacing(10)
        self._current_pwd = SecretLineEdit("Current Master Password")
        self._new_pwd = SecretLineEdit("New Master Password (10+ characters)")
        self._confirm_pwd = SecretLineEdit("Confirm new Master Password")
        self._strength = PasswordStrengthMeter(min_length=10)
        self._new_pwd.input.textChanged.connect(self._strength.update_password)

        form.addRow("Current Master Password", self._current_pwd)
        form.addRow("New Master Password", self._new_pwd)
        form.addRow("", self._strength)
        form.addRow("Confirm New Password", self._confirm_pwd)
        pwd_layout.addLayout(form)

        btn_rotate = QPushButton("Update Master Password")
        btn_rotate.setObjectName("PrimaryButton")
        btn_rotate.clicked.connect(self._change_master_password)
        pwd_layout.addWidget(btn_rotate, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(pwd_card)

        # Status & Activity row
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(14)

        info_card, info_layout = make_card()
        info_title = QLabel("Vault Protection & Import")
        info_title.setObjectName("SectionTitle")
        self._crypto_status = QLabel("")
        self._crypto_status.setObjectName("MutedText")
        self._crypto_status.setWordWrap(True)
        btn_migrate = QPushButton("Import Legacy Database...")
        btn_migrate.clicked.connect(self.migration_requested.emit)
        info_layout.addWidget(info_title)
        info_layout.addWidget(self._crypto_status)
        info_layout.addStretch()
        info_layout.addWidget(btn_migrate, alignment=Qt.AlignmentFlag.AlignLeft)

        audit_card, audit_layout = make_card()
        audit_title = QLabel("Recent Vault Activity")
        audit_title.setObjectName("SectionTitle")
        self._audit_list = QListWidget()
        audit_layout.addWidget(audit_title)
        audit_layout.addWidget(self._audit_list)

        bottom_row.addWidget(info_card, 1)
        bottom_row.addWidget(audit_card, 1)
        root.addLayout(bottom_row, 1)

    def refresh(self) -> None:
        db = self._auth.get_database()
        meta = self._auth.get_metadata()
        self._crypto_status.setText(
            f"• Vault Encryption: SQLCipher {db.cipher_version} (AES-256 with integrity verification)\n"
            f"• Key Protection: Argon2id (t={meta.kdf_params.time_cost}, "
            f"m={meta.kdf_params.memory_cost // 1024} MiB)\n"
            f"• Separate Account & Vault Keys: Independent random salts\n"
            f"• Network Activity: None (100% offline local storage)"
        )
        self._audit_list.clear()
        events = self._service.list_audit_events(25)
        if not events:
            self._audit_list.addItem("No recorded activity yet.")
        else:
            for event_type, summary, created_at in events:
                label = _EVENT_LABELS.get(event_type, summary)
                stamp = created_at[:16].replace("T", " ")
                self._audit_list.addItem(f"{stamp}  —  {label}")

    def _change_master_password(self) -> None:
        try:
            self._auth.change_master_password(
                self._current_pwd.text(),
                self._new_pwd.text(),
                self._confirm_pwd.text(),
            )
            self._current_pwd.clear()
            self._new_pwd.clear()
            self._confirm_pwd.clear()
            self._strength.update_password("")
            self.refresh()
            QMessageBox.information(
                self,
                "Master Password Updated",
                "Your Master Password has been changed and your vault has been re-encrypted.",
            )
            self.status_message.emit("Master Password updated.")
        except VaultError as exc:
            QMessageBox.critical(self, "Could Not Update Master Password", str(exc))
