"""Security center screen: master password change, cipher status, migration, audit log."""

from __future__ import annotations

from PySide6.QtCore import Signal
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
from src.ui.widgets import PasswordStrengthMeter, SecretLineEdit, make_card


class SecurityView(QWidget):
    """Master password rotation, encryption telemetry, migration, and audit history."""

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

        title = QLabel("Security Center")
        title.setObjectName("PageTitle")
        sub = QLabel("Manage master password key rotation, database encryption status, and legacy migration.")
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

        # Master password change card
        pwd_card, pwd_layout = make_card()
        sec_title = QLabel("Change Master Password & Rotate Encryption Key")
        sec_title.setObjectName("SectionTitle")
        pwd_layout.addWidget(sec_title)

        form = QFormLayout()
        form.setSpacing(10)
        self._current_pwd = SecretLineEdit("Current master password")
        self._new_pwd = SecretLineEdit("New master password (min 10 chars, mixed)")
        self._confirm_pwd = SecretLineEdit("Confirm new master password")
        self._strength = PasswordStrengthMeter(min_length=10)
        self._new_pwd.input.textChanged.connect(self._strength.update_password)

        form.addRow("Current Password", self._current_pwd)
        form.addRow("New Password", self._new_pwd)
        form.addRow("", self._strength)
        form.addRow("Confirm Password", self._confirm_pwd)
        pwd_layout.addLayout(form)

        btn_rotate = QPushButton("Change Master Password")
        btn_rotate.setObjectName("PrimaryButton")
        btn_rotate.clicked.connect(self._change_master_password)
        pwd_layout.addWidget(btn_rotate)
        root.addWidget(pwd_card)

        # Status & Migration row
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(14)

        info_card, info_layout = make_card()
        info_title = QLabel("Cryptographic Guarantees & Migration")
        info_title.setObjectName("SectionTitle")
        self._crypto_status = QLabel("")
        self._crypto_status.setObjectName("MutedText")
        self._crypto_status.setWordWrap(True)
        btn_migrate = QPushButton("Import / Migrate Legacy passwords.db...")
        btn_migrate.clicked.connect(self.migration_requested.emit)
        info_layout.addWidget(info_title)
        info_layout.addWidget(self._crypto_status)
        info_layout.addStretch()
        info_layout.addWidget(btn_migrate)

        audit_card, audit_layout = make_card()
        audit_title = QLabel("Encrypted Vault Activity Log")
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
            f"• Database Driver: SQLCipher {db.cipher_version} (AES-256 + HMAC-SHA512)\n"
            f"• Key Derivation: Argon2id (t={meta.kdf_params.time_cost}, "
            f"m={meta.kdf_params.memory_cost} KiB, p={meta.kdf_params.parallelism})\n"
            f"• Independent Random Salts: Verifier salt ≠ KDF salt\n"
            f"• Network Connections: None (100% offline local storage)"
        )
        self._audit_list.clear()
        for event_type, summary, created_at in self._service.list_audit_events(25):
            self._audit_list.addItem(f"[{created_at[:19].replace('T', ' ')}] {event_type}: {summary}")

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
                "Your master password was changed and the entire SQLCipher database was re-encrypted.",
            )
            self.status_message.emit("Master password rotated successfully.")
        except VaultError as exc:
            QMessageBox.critical(self, "Master Password Change Failed", str(exc))
