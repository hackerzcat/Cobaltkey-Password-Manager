"""Account settings view and step-by-step Account Deletion + Verified Backup wizard."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.accounts import AccountManager, AccountProfile
from src.core.authentication import VaultAuthManager
from src.core.backup import BackupInfo, create_encrypted_backup
from src.core.exceptions import VaultError
from src.ui.widgets import (
    BannerBox,
    MasterPasswordDialog,
    PasswordStrengthMeter,
    SecretLineEdit,
    make_card,
)
from src.utils.paths import get_default_backup_dir
from src.utils.security import ACCOUNT_PASSWORD_MIN_LENGTH, ensure_secure_directory


class DeleteAccountDialog(QDialog):
    """Multi-step account deletion dialog with mandatory verified backup export option."""

    def __init__(
        self,
        account_manager: AccountManager,
        profile: AccountProfile,
        auth_manager: VaultAuthManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._accounts = account_manager
        self._profile = profile
        self._auth = auth_manager
        self._verified_backup: BackupInfo | None = None
        self.account_deleted = False

        self.setWindowTitle("Delete Account")
        self.setMinimumWidth(540)
        self.setModal(True)

        root = QVBoxLayout(self)
        root.setContentsMargins(22, 20, 22, 20)
        root.setSpacing(12)

        self._stack = QStackedWidget()
        root.addWidget(self._stack)

        self._step1 = self._build_step1()
        self._step2 = self._build_step2()
        self._stack.addWidget(self._step1)
        self._stack.addWidget(self._step2)
        self._refresh_step1_state()

    def _build_step1(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        title = QLabel("Before You Delete Your Account")
        title.setObjectName("PageTitle")

        warning = BannerBox(
            "Permanent Local Deletion",
            f"Deleting {self._profile.full_name} ({self._profile.email}) permanently removes your "
            "local account profile, all saved logins, categories, and activity history from this computer. "
            "This cannot be undone.",
            tone="danger",
        )

        # Authorization password(s)
        auth_lbl = QLabel("Verify Your Account Password")
        auth_lbl.setObjectName("FieldLabel")
        self._acct_pwd = SecretLineEdit("Enter your Account Password")
        self._acct_pwd.input.textChanged.connect(self._refresh_step1_state)

        self._master_pwd_lbl = QLabel("Master Password (needed to unlock & export your vault)")
        self._master_pwd_lbl.setObjectName("FieldLabel")
        self._master_pwd = SecretLineEdit("Enter your Master Password")
        self._master_pwd.input.textChanged.connect(self._refresh_step1_state)
        needs_unlock = self._auth.vault_exists() and not self._auth.is_unlocked
        self._master_pwd_lbl.setVisible(needs_unlock)
        self._master_pwd.setVisible(needs_unlock)

        # Backup option selection
        choice_lbl = QLabel("Back Up Your Vault First")
        choice_lbl.setObjectName("SectionTitle")

        self._radio_backup = QRadioButton(
            "Download an encrypted backup (.ckbak) before deleting (Recommended)"
        )
        self._radio_backup.setChecked(True)
        self._radio_skip = QRadioButton(
            "Delete my account permanently without saving a backup"
        )
        grp = QButtonGroup(self)
        grp.addButton(self._radio_backup)
        grp.addButton(self._radio_skip)
        self._radio_backup.toggled.connect(self._on_choice_changed)

        self._backup_box = QWidget()
        bak_layout = QVBoxLayout(self._backup_box)
        bak_layout.setContentsMargins(20, 4, 0, 4)
        bak_layout.setSpacing(8)

        backup_info = BannerBox(
            "How Backup Protection Works",
            "Your backup file is encrypted with your Account Password (kept separate from your Master Password). "
            "To restore your logins later in CobaltKey, select 'Restore from Backup' and enter this Account Password.",
            tone="info",
        )
        self._btn_download_backup = QPushButton("Download & Verify Encrypted Backup...")
        self._btn_download_backup.setObjectName("PrimaryButton")
        self._btn_download_backup.clicked.connect(self._download_backup)

        self._backup_status = BannerBox("", "", tone="success")
        self._backup_status.hide()

        self._backup_error = QLabel("")
        self._backup_error.setObjectName("ErrorLabel")
        self._backup_error.setWordWrap(True)
        self._backup_error.hide()

        bak_layout.addWidget(backup_info)
        bak_layout.addWidget(self._btn_download_backup)
        bak_layout.addWidget(self._backup_status)
        bak_layout.addWidget(self._backup_error)

        self._skip_confirm_chk = QCheckBox(
            "I understand all saved passwords will be permanently lost without a backup."
        )
        self._skip_confirm_chk.toggled.connect(self._refresh_step1_state)
        self._skip_confirm_chk.hide()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        self._btn_next = QPushButton("Continue to Confirmation")
        self._btn_next.setObjectName("DangerButton")
        self._btn_next.clicked.connect(self._go_to_step2)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self._btn_next)

        layout.addWidget(title)
        layout.addWidget(warning)
        layout.addWidget(auth_lbl)
        layout.addWidget(self._acct_pwd)
        layout.addWidget(self._master_pwd_lbl)
        layout.addWidget(self._master_pwd)
        layout.addSpacing(4)
        layout.addWidget(choice_lbl)
        layout.addWidget(self._radio_backup)
        layout.addWidget(self._backup_box)
        layout.addWidget(self._radio_skip)
        layout.addWidget(self._skip_confirm_chk)
        layout.addStretch()
        layout.addLayout(btn_row)
        return page

    def _build_step2(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        title = QLabel("Confirm Permanent Account Deletion")
        title.setObjectName("PageTitle")

        self._step2_summary = BannerBox("", "", tone="warning")

        prompt = QLabel(
            f"Type DELETE below to permanently erase {self._profile.email} and its local vault:"
        )
        prompt.setWordWrap(True)
        self._confirm_text = QLineEdit()
        self._confirm_text.setPlaceholderText("Type DELETE to confirm")
        self._confirm_text.textChanged.connect(self._on_confirm_text_changed)

        self._step2_error = QLabel("")
        self._step2_error.setObjectName("ErrorLabel")
        self._step2_error.setWordWrap(True)
        self._step2_error.hide()

        btn_row = QHBoxLayout()
        btn_back = QPushButton("Back")
        btn_back.clicked.connect(lambda: self._stack.setCurrentWidget(self._step1))
        btn_row.addWidget(btn_back)
        btn_row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        self._btn_delete_final = QPushButton("Permanently Delete Account")
        self._btn_delete_final.setObjectName("DangerButton")
        self._btn_delete_final.setEnabled(False)
        self._btn_delete_final.clicked.connect(self._execute_deletion)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self._btn_delete_final)

        layout.addWidget(title)
        layout.addWidget(self._step2_summary)
        layout.addWidget(prompt)
        layout.addWidget(self._confirm_text)
        layout.addWidget(self._step2_error)
        layout.addStretch()
        layout.addLayout(btn_row)
        return page

    def _on_choice_changed(self) -> None:
        want_backup = self._radio_backup.isChecked()
        self._backup_box.setVisible(want_backup)
        self._skip_confirm_chk.setVisible(not want_backup)
        needs_unlock = want_backup and self._auth.vault_exists() and not self._auth.is_unlocked
        self._master_pwd_lbl.setVisible(needs_unlock)
        self._master_pwd.setVisible(needs_unlock)
        self._refresh_step1_state()

    def _refresh_step1_state(self) -> None:
        has_acct_pwd = bool(self._acct_pwd.text())
        if self._radio_backup.isChecked():
            can_continue = has_acct_pwd and self._verified_backup is not None
        else:
            can_continue = has_acct_pwd and self._skip_confirm_chk.isChecked()
        self._btn_next.setEnabled(can_continue)

    def _download_backup(self) -> None:
        self._backup_error.hide()
        acct_pwd = self._acct_pwd.text()
        if not acct_pwd:
            self._backup_error.setText("Enter your Account Password first to encrypt and verify the backup.")
            self._backup_error.show()
            return

        if not self._accounts.verify_account_password(self._profile.account_id, acct_pwd):
            self._backup_error.setText("Your Account Password is incorrect. Please check and try again.")
            self._backup_error.show()
            return

        if not self._auth.vault_exists():
            self._backup_error.setText("No vault has been created for this account yet.")
            self._backup_error.show()
            return

        temp_unlocked = False
        if not self._auth.is_unlocked:
            master_pwd = self._master_pwd.text()
            if not master_pwd:
                self._backup_error.setText("Enter your Master Password to unlock the vault for backup.")
                self._backup_error.show()
                return
            try:
                self._auth.unlock_vault(master_pwd)
                temp_unlocked = True
            except VaultError as exc:
                self._backup_error.setText(str(exc))
                self._backup_error.show()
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
            if temp_unlocked:
                self._auth.lock(reason="backup_cancelled")
            return

        try:
            info = create_encrypted_backup(
                self._auth,
                acct_pwd,
                Path(file_path),
                account_name=self._profile.full_name,
                account_email=self._profile.email,
                require_distinct_from_master=True,
            )
            self._verified_backup = info
            self._backup_status.set_content(
                "Backup Saved & Verified",
                f"Saved {info.account_count} encrypted logins to:\n{info.path}\n"
                f"Integrity checksum: {info.db_sha256[:16]}...",
            )
            self._backup_status.show()
            self._refresh_step1_state()
        except VaultError as exc:
            self._verified_backup = None
            self._backup_status.hide()
            self._backup_error.setText(f"Backup could not be saved or verified: {exc}")
            self._backup_error.show()
            self._refresh_step1_state()
        finally:
            if temp_unlocked:
                self._auth.lock(reason="backup_export_complete")

    def _go_to_step2(self) -> None:
        self._backup_error.hide()
        acct_pwd = self._acct_pwd.text()
        try:
            if not self._accounts.verify_account_password(self._profile.account_id, acct_pwd):
                self._backup_error.setText("Your Account Password is incorrect. Please check and try again.")
                self._backup_error.show()
                return
        except VaultError as exc:
            self._backup_error.setText(str(exc))
            self._backup_error.show()
            return

        if self._radio_backup.isChecked():
            if self._verified_backup is None or not self._verified_backup.path.exists():
                self._backup_error.setText(
                    "Please download and verify your encrypted backup before proceeding."
                )
                self._backup_error.show()
                self._verified_backup = None
                self._refresh_step1_state()
                return
            self._step2_summary.set_content(
                "Verified Backup Ready",
                f"Account: {self._profile.full_name} ({self._profile.email})\n"
                f"Backup file: {self._verified_backup.path}\n"
                f"Saved logins included: {self._verified_backup.account_count}\n\n"
                "To restore this backup later, use your Account Password.",
            )
        else:
            self._step2_summary.set_content(
                "No Backup Saved — Final Warning",
                f"Account: {self._profile.full_name} ({self._profile.email})\n"
                "You chose to delete without a backup. All saved logins and notes will be permanently lost.",
            )

        self._confirm_text.clear()
        self._step2_error.hide()
        self._stack.setCurrentWidget(self._step2)
        self._confirm_text.setFocus()

    def _on_confirm_text_changed(self, text: str) -> None:
        self._btn_delete_final.setEnabled(text.strip() == "DELETE")

    def _execute_deletion(self) -> None:
        self._step2_error.hide()
        try:
            self._accounts.delete_account(
                self._profile.account_id,
                self._acct_pwd.text(),
                vault_auth=self._auth,
            )
            self._acct_pwd.clear()
            self._master_pwd.clear()
            self.account_deleted = True
            self.accept()
        except VaultError as exc:
            self._step2_error.setText(str(exc))
            self._step2_error.show()


class AccountSettingsView(QWidget):
    """Manage user profile, Account Password, and Account Deletion."""

    profile_updated = Signal(object)  # AccountProfile
    account_deleted = Signal()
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
        self._current_profile: AccountProfile | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        container = QWidget()
        container.setObjectName("ScrollContainer")
        scroll.setWidget(container)
        root = QVBoxLayout(container)
        root.setContentsMargins(28, 24, 28, 28)
        root.setSpacing(16)

        title = QLabel("Account Settings")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Manage your local CobaltKey profile, Account Password, and account deletion."
        )
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

        # Profile Card
        prof_card, prof_layout = make_card()
        header_row = QHBoxLayout()
        self._avatar = QLabel("CK")
        self._avatar.setObjectName("AvatarBadge")
        self._avatar.setFixedSize(40, 40)
        self._avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)

        meta_box = QVBoxLayout()
        meta_box.setSpacing(1)
        self._display_name = QLabel("User")
        self._display_name.setObjectName("SectionTitle")
        self._member_since = QLabel("")
        self._member_since.setObjectName("MutedText")
        meta_box.addWidget(self._display_name)
        meta_box.addWidget(self._member_since)

        header_row.addWidget(self._avatar)
        header_row.addSpacing(8)
        header_row.addLayout(meta_box)
        header_row.addStretch()
        prof_layout.addLayout(header_row)

        prof_form = QFormLayout()
        prof_form.setSpacing(10)
        self._name_input = QLineEdit()
        self._email_input = QLineEdit()
        prof_form.addRow("Full Name", self._name_input)
        prof_form.addRow("Email Address", self._email_input)
        prof_layout.addLayout(prof_form)

        btn_save_prof = QPushButton("Save Profile")
        btn_save_prof.setObjectName("PrimaryButton")
        btn_save_prof.clicked.connect(self._save_profile)
        prof_layout.addWidget(btn_save_prof, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(prof_card)

        # Change Account Password Card
        pwd_card, pwd_layout = make_card()
        pwd_title = QLabel("Change Account Password")
        pwd_title.setObjectName("SectionTitle")
        pwd_note = QLabel(
            "Your Account Password is used to sign in and encrypt backups. "
            "It must stay different from your vault's Master Password."
        )
        pwd_note.setObjectName("MutedText")
        pwd_note.setWordWrap(True)

        pwd_form = QFormLayout()
        pwd_form.setSpacing(10)
        self._cur_acct_pwd = SecretLineEdit("Current Account Password")
        self._new_acct_pwd = SecretLineEdit("New Account Password (8+ characters)")
        self._conf_acct_pwd = SecretLineEdit("Confirm new Account Password")
        self._pwd_strength = PasswordStrengthMeter(min_length=ACCOUNT_PASSWORD_MIN_LENGTH)
        self._new_acct_pwd.input.textChanged.connect(self._pwd_strength.update_password)

        pwd_form.addRow("Current Password", self._cur_acct_pwd)
        pwd_form.addRow("New Password", self._new_acct_pwd)
        pwd_form.addRow("", self._pwd_strength)
        pwd_form.addRow("Confirm Password", self._conf_acct_pwd)

        btn_change_pwd = QPushButton("Update Account Password")
        btn_change_pwd.setObjectName("PrimaryButton")
        btn_change_pwd.clicked.connect(self._change_account_password)

        pwd_layout.addWidget(pwd_title)
        pwd_layout.addWidget(pwd_note)
        pwd_layout.addLayout(pwd_form)
        pwd_layout.addWidget(btn_change_pwd, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(pwd_card)

        # Local Account Notice
        local_notice = BannerBox(
            "Local-Only Account Storage",
            "Your CobaltKey account is stored exclusively on this device with salted Argon2id hashing. "
            "There is no cloud server or email password reset — keep regular encrypted backups (.ckbak) "
            "in a safe place.",
            tone="info",
        )
        root.addWidget(local_notice)

        # Danger Zone Card
        danger_card, danger_layout = make_card()
        d_title = QLabel("Delete Account")
        d_title.setObjectName("SectionTitle")
        d_desc = QLabel(
            "Permanently delete your CobaltKey account and its encrypted vault from this computer. "
            "You'll have the option to download and verify a complete encrypted backup before deletion."
        )
        d_desc.setObjectName("MutedText")
        d_desc.setWordWrap(True)

        btn_delete = QPushButton("Delete Account...")
        btn_delete.setObjectName("DangerButton")
        btn_delete.clicked.connect(self._open_delete_wizard)

        danger_layout.addWidget(d_title)
        danger_layout.addWidget(d_desc)
        danger_layout.addWidget(btn_delete, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(danger_card)
        root.addStretch()

    def set_account(self, profile: AccountProfile | None) -> None:
        self._current_profile = profile
        self.refresh()

    def refresh(self) -> None:
        if self._current_profile is None:
            return
        try:
            self._current_profile = self._accounts.get_account(self._current_profile.account_id)
        except VaultError:
            return
        p = self._current_profile
        initials = "".join(part[0].upper() for part in p.full_name.split()[:2]) or "CK"
        self._avatar.setText(initials)
        self._display_name.setText(p.full_name)
        created = p.created_at[:10] if p.created_at else "Local account"
        self._member_since.setText(f"{p.email}  •  Created {created}")
        self._name_input.setText(p.full_name)
        self._email_input.setText(p.email)

    def _save_profile(self) -> None:
        if self._current_profile is None:
            return
        grant = None
        if self._auth.vault_exists() and self._auth.is_unlocked:
            grant = MasterPasswordDialog.request_grant(
                self, self._auth, "save changes to your account profile"
            )
            if grant is None:
                return
        try:
            updated = self._accounts.update_profile(
                self._current_profile.account_id,
                self._name_input.text(),
                self._email_input.text(),
                vault_auth=self._auth,
                reauth_grant=grant,
            )
            self._current_profile = updated
            self.refresh()
            self.profile_updated.emit(updated)
            self.status_message.emit("Profile details updated.")
            QMessageBox.information(self, "Profile Saved", "Your account details have been updated.")
        except VaultError as exc:
            QMessageBox.warning(self, "Could Not Update Profile", str(exc))

    def _change_account_password(self) -> None:
        if self._current_profile is None:
            return
        try:
            updated = self._accounts.change_account_password(
                self._current_profile.account_id,
                self._cur_acct_pwd.text(),
                self._new_acct_pwd.text(),
                self._conf_acct_pwd.text(),
                vault_auth=self._auth,
            )
            self._current_profile = updated
            self._cur_acct_pwd.clear()
            self._new_acct_pwd.clear()
            self._conf_acct_pwd.clear()
            self._pwd_strength.update_password("")
            self.status_message.emit("Account Password updated.")
            QMessageBox.information(
                self,
                "Account Password Updated",
                "Your Account Password has been updated. Use your new password when signing in or creating future backups.",
            )
        except VaultError as exc:
            QMessageBox.warning(self, "Password Change Failed", str(exc))

    def _open_delete_wizard(self) -> None:
        if self._current_profile is None:
            return
        if self._auth.vault_exists() and self._auth.is_unlocked:
            grant = MasterPasswordDialog.request_grant(
                self, self._auth, f"delete account '{self._current_profile.email}'"
            )
            if grant is None:
                return
        dlg = DeleteAccountDialog(self._accounts, self._current_profile, self._auth, self)
        dlg.exec()
        if dlg.account_deleted:
            self._current_profile = None
            self.account_deleted.emit()
