"""Onboarding, master password creation, and vault unlock screens."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.authentication import VaultAuthManager
from src.core.backup import restore_encrypted_backup
from src.core.exceptions import VaultError
from src.ui.icons import make_app_pixmap
from src.ui.widgets import PasswordStrengthMeter, SecretLineEdit, apply_card_shadow
from src.utils.security import MASTER_PASSWORD_MIN_LENGTH, check_password_rules


class WelcomeView(QWidget):
    """First-time welcome screen introducing local-only Argon2id + SQLCipher vault."""

    get_started = Signal()
    restore_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("AuthCard")
        apply_card_shadow(card)
        card.setMaximumWidth(520)
        card.setMinimumWidth(420)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(14)

        logo = QLabel()
        logo.setPixmap(make_app_pixmap(64))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Welcome to AegisVault")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(
            "Your 100% offline, local-storage password vault.\n"
            "Encrypted end-to-end with Argon2id and SQLCipher AES-256."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)

        features = QLabel(
            "• Zero cloud accounts, zero telemetry, works completely offline\n"
            "• Full database encryption (credentials, URLs, notes & metadata)\n"
            "• Independent Argon2id salts for verification & database key derivation\n"
            "• Encrypted backups, auto-lock, and clipboard auto-clear"
        )
        features.setObjectName("MutedText")
        features.setWordWrap(True)

        btn_start = QPushButton("Create New Vault")
        btn_start.setObjectName("PrimaryButton")
        btn_start.clicked.connect(self.get_started.emit)

        btn_restore = QPushButton("Restore from Encrypted Backup (.pmbak)")
        btn_restore.clicked.connect(self.restore_requested.emit)

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(6)
        layout.addWidget(features)
        layout.addSpacing(12)
        layout.addWidget(btn_start)
        layout.addWidget(btn_restore)
        root.addWidget(card)


class CreateMasterView(QWidget):
    """First-time master password setup with real-time rules and confirmation."""

    vault_created = Signal()
    back_requested = Signal()

    def __init__(self, auth_manager: VaultAuthManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._auth = auth_manager

        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("AuthCard")
        apply_card_shadow(card)
        card.setMaximumWidth(500)
        card.setMinimumWidth(420)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(28, 28, 28, 28)
        layout.setSpacing(10)

        title = QLabel("Create Master Password")
        title.setObjectName("PageTitle")

        warning = QLabel(
            "Important: Your master password cannot be recovered if forgotten. "
            "Store a physical backup or create encrypted backups regularly."
        )
        warning.setObjectName("MutedText")
        warning.setWordWrap(True)

        self._pwd_input = SecretLineEdit("Enter a strong master password")
        self._confirm_input = SecretLineEdit("Confirm master password")
        self._strength = PasswordStrengthMeter(min_length=MASTER_PASSWORD_MIN_LENGTH)

        self._rule_len = QLabel(f"• At least {MASTER_PASSWORD_MIN_LENGTH} characters")
        self._rule_upper = QLabel("• At least one uppercase letter (A-Z)")
        self._rule_lower = QLabel("• At least one lowercase letter (a-z)")
        self._rule_digit = QLabel("• At least one digit (0-9)")
        self._rule_special = QLabel("• At least one special character (!@#$...)")
        self._rule_match = QLabel("• Passwords match")
        self._rules = [
            self._rule_len,
            self._rule_upper,
            self._rule_lower,
            self._rule_digit,
            self._rule_special,
            self._rule_match,
        ]

        self._error_lbl = QLabel("")
        self._error_lbl.setStyleSheet("color: #EF4444; font-weight: 600;")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        self._pwd_input.input.textChanged.connect(self._update_rules)
        self._confirm_input.input.textChanged.connect(self._update_rules)
        self._confirm_input.input.returnPressed.connect(self._submit)

        btn_row = QHBoxLayout()
        btn_back = QPushButton("Back")
        btn_back.clicked.connect(self.back_requested.emit)
        self._btn_create = QPushButton("Initialize Encrypted Vault")
        self._btn_create.setObjectName("PrimaryButton")
        self._btn_create.clicked.connect(self._submit)
        btn_row.addWidget(btn_back)
        btn_row.addWidget(self._btn_create, 1)

        layout.addWidget(title)
        layout.addWidget(warning)
        layout.addWidget(QLabel("Master Password"))
        layout.addWidget(self._pwd_input)
        layout.addWidget(self._strength)
        layout.addWidget(QLabel("Confirm Master Password"))
        layout.addWidget(self._confirm_input)
        for lbl in self._rules:
            layout.addWidget(lbl)
        layout.addWidget(self._error_lbl)
        layout.addSpacing(8)
        layout.addLayout(btn_row)
        root.addWidget(card)
        self._update_rules()

    def reset_form(self) -> None:
        self._pwd_input.clear()
        self._confirm_input.clear()
        self._error_lbl.hide()
        self._update_rules()
        self._pwd_input.setFocus()

    def _update_rules(self) -> None:
        pwd = self._pwd_input.text()
        confirm = self._confirm_input.text()
        self._strength.update_password(pwd)
        checks = check_password_rules(pwd, min_length=MASTER_PASSWORD_MIN_LENGTH)
        pairs = [
            (self._rule_len, checks.min_length),
            (self._rule_upper, checks.has_upper),
            (self._rule_lower, checks.has_lower),
            (self._rule_digit, checks.has_digit),
            (self._rule_special, checks.has_special),
            (self._rule_match, bool(pwd) and pwd == confirm),
        ]
        for lbl, passed in pairs:
            color = "#10B981" if passed else "#94A3B8"
            lbl.setStyleSheet(f"color: {color}; font-size: 12px;")

    def _submit(self) -> None:
        self._error_lbl.hide()
        try:
            self._auth.create_vault(self._pwd_input.text(), self._confirm_input.text())
            self._pwd_input.clear()
            self._confirm_input.clear()
            self.vault_created.emit()
        except VaultError as exc:
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()


class LoginView(QWidget):
    """Master password login screen for unlocking an existing vault."""

    unlocked = Signal()
    vault_restored = Signal()

    def __init__(self, auth_manager: VaultAuthManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._auth = auth_manager

        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("AuthCard")
        apply_card_shadow(card)
        card.setMaximumWidth(460)
        card.setMinimumWidth(390)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(12)

        logo = QLabel()
        logo.setPixmap(make_app_pixmap(64))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Unlock AegisVault")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub = QLabel("Enter your master password to decrypt your local vault.")
        sub.setObjectName("PageSubtitle")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)

        self._pwd_input = SecretLineEdit("Master password")
        self._pwd_input.input.returnPressed.connect(self._attempt_unlock)

        self._error_lbl = QLabel("")
        self._error_lbl.setStyleSheet("color: #EF4444; font-weight: 600;")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        self._btn_unlock = QPushButton("Unlock Vault")
        self._btn_unlock.setObjectName("PrimaryButton")
        self._btn_unlock.clicked.connect(self._attempt_unlock)

        self._btn_restore = QPushButton("Restore from Backup...")
        self._btn_restore.clicked.connect(self._restore_backup)

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addSpacing(6)
        layout.addWidget(self._pwd_input)
        layout.addWidget(self._error_lbl)
        layout.addSpacing(4)
        layout.addWidget(self._btn_unlock)
        layout.addWidget(self._btn_restore)
        root.addWidget(card)

    def reset_form(self) -> None:
        self._pwd_input.clear()
        self._error_lbl.hide()
        self._pwd_input.setFocus()

    def _attempt_unlock(self) -> None:
        self._error_lbl.hide()
        pwd = self._pwd_input.text()
        try:
            self._auth.unlock_vault(pwd)
            self._pwd_input.clear()
            self.unlocked.emit()
        except VaultError as exc:
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()
            self._pwd_input.input.selectAll()

    def _restore_backup(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Encrypted Backup",
            str(self._auth.data_dir),
            "AegisVault Backup (*.pmbak)",
        )
        if not file_path:
            return
        pwd = self._pwd_input.text()
        if not pwd:
            QMessageBox.information(
                self,
                "Master Password Required",
                "Enter the backup's master password in the password field first, then click Restore.",
            )
            return

        if self._auth.vault_exists():
            reply = QMessageBox.warning(
                self,
                "Overwrite Existing Vault?",
                "Restoring this backup will replace your current local vault. Continue?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            overwrite = True
        else:
            overwrite = False

        try:
            self._auth.lock(reason="restore")
            result = restore_encrypted_backup(
                Path(file_path),
                pwd,
                self._auth.data_dir,
                overwrite=overwrite,
            )
            self._auth.unlock_vault(pwd)
            self._pwd_input.clear()
            QMessageBox.information(
                self,
                "Backup Restored",
                f"Restored {result.restored_accounts} encrypted accounts successfully.",
            )
            self.vault_restored.emit()
        except VaultError as exc:
            QMessageBox.critical(self, "Restore Failed", str(exc))
