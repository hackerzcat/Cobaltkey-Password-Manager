"""Onboarding, account registration, account sign-in, Master Password setup, and vault unlock views."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.accounts import AccountManager, AccountProfile
from src.core.authentication import VaultAuthManager
from src.core.backup import BackupInfo, inspect_backup, restore_encrypted_backup
from src.core.exceptions import VaultError
from src.ui.icons import make_app_pixmap
from src.ui.widgets import BannerBox, PasswordStrengthMeter, SecretLineEdit, apply_card_shadow
from src.utils.paths import get_user_backup_dialog_dir
from src.utils.security import (
    ACCOUNT_PASSWORD_MIN_LENGTH,
    MASTER_PASSWORD_MIN_LENGTH,
    check_password_rules,
)


class WelcomeView(QWidget):
    """First-time welcome screen introducing CobaltKey."""

    create_account_requested = Signal()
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
        logo.setPixmap(make_app_pixmap(68))
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel("Welcome to CobaltKey")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(
            "Keep your passwords organized, private, and safely encrypted on your own device."
        )
        subtitle.setObjectName("PageSubtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)

        self._legacy_banner = BannerBox(
            "Existing Vault Found",
            "We found an existing local vault on this computer. Create your CobaltKey account "
            "to link and keep all of your saved logins.",
            tone="info",
        )
        self._legacy_banner.hide()

        features = QLabel(
            "• Two separate keys: an Account Password for account setup & backups, and a Master Password for your vault\n"
            "• 100% local storage — works offline with no cloud tracking or subscriptions\n"
            "• Built-in password generator, health checks, and verified encrypted backups"
        )
        features.setObjectName("MutedText")
        features.setWordWrap(True)

        btn_start = QPushButton("Create Your Account")
        btn_start.setObjectName("PrimaryButton")
        btn_start.clicked.connect(self.create_account_requested.emit)

        btn_restore = QPushButton("Restore from Backup...")
        btn_restore.clicked.connect(self.restore_requested.emit)

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addWidget(self._legacy_banner)
        layout.addSpacing(4)
        layout.addWidget(features)
        layout.addSpacing(10)
        layout.addWidget(btn_start)
        layout.addWidget(btn_restore)
        root.addWidget(card)

    def set_legacy_vault_detected(self, detected: bool) -> None:
        self._legacy_banner.setVisible(detected)


class RegisterAccountView(QWidget):
    """Step 1: Account creation asking for Full Name, Email Address, and Account Password."""

    account_registered = Signal(object)  # AccountProfile
    back_requested = Signal()
    sign_in_requested = Signal()

    def __init__(self, account_manager: AccountManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accounts = account_manager

        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("AuthCard")
        apply_card_shadow(card)
        card.setMaximumWidth(520)
        card.setMinimumWidth(430)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(10)

        title = QLabel("Create Your Account")
        title.setObjectName("PageTitle")
        sub = QLabel("Step 1 of 2 — Set up your local CobaltKey account.")
        sub.setObjectName("PageSubtitle")

        info = BannerBox(
            "Separate from Your Master Password",
            "Your Account Password is used to sign in and protect encrypted backups. "
            "On the next screen, you'll create a different Master Password exclusively for locking your vault.",
            tone="info",
        )

        self._name_input = QLineEdit()
        self._name_input.setPlaceholderText("e.g., Alex Morgan")

        self._email_input = QLineEdit()
        self._email_input.setPlaceholderText("alex@example.com")

        self._pwd_input = SecretLineEdit("Create an Account Password")
        self._confirm_input = SecretLineEdit("Confirm Account Password")
        self._strength = PasswordStrengthMeter(min_length=ACCOUNT_PASSWORD_MIN_LENGTH)

        self._rule_len = QLabel(f"• At least {ACCOUNT_PASSWORD_MIN_LENGTH} characters")
        self._rule_mix = QLabel("• Uppercase, lowercase, number, and symbol")
        self._rule_match = QLabel("• Passwords match")
        self._rules = [self._rule_len, self._rule_mix, self._rule_match]

        self._pwd_input.input.textChanged.connect(self._update_rules)
        self._confirm_input.input.textChanged.connect(self._update_rules)
        self._confirm_input.input.returnPressed.connect(self._submit)

        self._error_lbl = QLabel("")
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        btn_row = QHBoxLayout()
        self._btn_back = QPushButton("Back")
        self._btn_back.clicked.connect(self.back_requested.emit)
        self._btn_create = QPushButton("Continue")
        self._btn_create.setObjectName("PrimaryButton")
        self._btn_create.clicked.connect(self._submit)
        btn_row.addWidget(self._btn_back)
        btn_row.addWidget(self._btn_create, 1)

        sign_in_row = QHBoxLayout()
        sign_in_row.addStretch()
        have_lbl = QLabel("Already have an account?")
        have_lbl.setObjectName("MutedText")
        self._btn_sign_in = QPushButton("Sign In")
        self._btn_sign_in.setObjectName("LinkButton")
        self._btn_sign_in.clicked.connect(self.sign_in_requested.emit)
        sign_in_row.addWidget(have_lbl)
        sign_in_row.addWidget(self._btn_sign_in)
        sign_in_row.addStretch()

        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addWidget(info)
        layout.addWidget(QLabel("Full Name"))
        layout.addWidget(self._name_input)
        layout.addWidget(QLabel("Email Address"))
        layout.addWidget(self._email_input)
        layout.addWidget(QLabel("Account Password"))
        layout.addWidget(self._pwd_input)
        layout.addWidget(self._strength)
        layout.addWidget(QLabel("Confirm Account Password"))
        layout.addWidget(self._confirm_input)
        for lbl in self._rules:
            layout.addWidget(lbl)
        layout.addWidget(self._error_lbl)
        layout.addSpacing(6)
        layout.addLayout(btn_row)
        layout.addLayout(sign_in_row)
        root.addWidget(card)
        self._update_rules()

    def reset_form(self) -> None:
        self._name_input.clear()
        self._email_input.clear()
        self._pwd_input.clear()
        self._confirm_input.clear()
        self._error_lbl.hide()
        has_existing = self._accounts.has_accounts()
        self._btn_sign_in.setVisible(has_existing)
        self._update_rules()
        self._name_input.setFocus()

    def _update_rules(self) -> None:
        pwd = self._pwd_input.text()
        confirm = self._confirm_input.text()
        self._strength.update_password(pwd)
        checks = check_password_rules(pwd, min_length=ACCOUNT_PASSWORD_MIN_LENGTH)
        pairs = [
            (self._rule_len, checks.min_length),
            (
                self._rule_mix,
                checks.has_upper and checks.has_lower and checks.has_digit and checks.has_special,
            ),
            (self._rule_match, bool(pwd) and pwd == confirm),
        ]
        for lbl, passed in pairs:
            color = "#30D158" if passed else "#98989D"
            lbl.setStyleSheet(f"color: {color}; font-size: 12px;")

    def _submit(self) -> None:
        self._error_lbl.hide()
        try:
            profile = self._accounts.register_account(
                self._name_input.text(),
                self._email_input.text(),
                self._pwd_input.text(),
                self._confirm_input.text(),
            )
            self._pwd_input.clear()
            self._confirm_input.clear()
            self.account_registered.emit(profile)
        except VaultError as exc:
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()


class AccountLoginView(QWidget):
    """Vault unlock screen for returning users, requiring only the Master Password."""

    signed_in = Signal(object)  # AccountProfile (used when vault is not yet initialized)
    vault_unlocked = Signal(object, object)  # AccountProfile, VaultAuthManager
    create_account_requested = Signal()
    restore_requested = Signal()

    def __init__(self, account_manager: AccountManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._accounts = account_manager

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

        title = QLabel("Unlock CobaltKey")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        sub = QLabel("Enter your Master Password to unlock your vault.")
        sub.setObjectName("PageSubtitle")
        sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        sub.setWordWrap(True)

        self._saved_combo = QComboBox()
        self._saved_combo.currentIndexChanged.connect(self._on_saved_picked)
        self._saved_combo.hide()

        self._email_input = QLineEdit()
        self._email_input.setPlaceholderText("Email address")

        self._pwd_input = SecretLineEdit("Enter your Master Password")
        self._pwd_input.input.returnPressed.connect(self._attempt_sign_in)

        self._error_lbl = QLabel("")
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        self._btn_sign_in = QPushButton("Unlock Vault")
        self._btn_sign_in.setObjectName("PrimaryButton")
        self._btn_sign_in.clicked.connect(self._attempt_sign_in)

        bottom_row = QHBoxLayout()
        btn_create = QPushButton("Create Account")
        btn_create.clicked.connect(self.create_account_requested.emit)
        btn_restore = QPushButton("Restore Backup...")
        btn_restore.clicked.connect(self.restore_requested.emit)
        bottom_row.addWidget(btn_create)
        bottom_row.addWidget(btn_restore)

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addSpacing(4)
        layout.addWidget(self._saved_combo)
        layout.addWidget(QLabel("Email Address"))
        layout.addWidget(self._email_input)
        layout.addWidget(QLabel("Master Password"))
        layout.addWidget(self._pwd_input)
        layout.addWidget(self._error_lbl)
        layout.addSpacing(4)
        layout.addWidget(self._btn_sign_in)
        layout.addLayout(bottom_row)
        root.addWidget(card)

    def reset_form(self) -> None:
        self._pwd_input.clear()
        self._error_lbl.hide()
        accounts = self._accounts.list_accounts()
        self._saved_combo.blockSignals(True)
        self._saved_combo.clear()
        if len(accounts) > 1:
            self._saved_combo.addItem("Choose a saved account...", "")
            for acc in accounts:
                self._saved_combo.addItem(f"{acc.full_name} ({acc.email})", acc.email)
            self._saved_combo.show()
            self._email_input.clear()
            self._email_input.setFocus()
        elif len(accounts) == 1:
            self._saved_combo.hide()
            self._email_input.setText(accounts[0].email)
            self._pwd_input.setFocus()
        else:
            self._saved_combo.hide()
            self._email_input.clear()
            self._email_input.setFocus()
        self._saved_combo.blockSignals(False)

    def _on_saved_picked(self) -> None:
        email = str(self._saved_combo.currentData() or "")
        if email:
            self._email_input.setText(email)
            self._pwd_input.setFocus()

    def _attempt_sign_in(self) -> None:
        self._error_lbl.hide()
        email = self._email_input.text().strip().lower()
        if not email:
            self._error_lbl.setText("Please enter your email address.")
            self._error_lbl.show()
            return

        profile = self._accounts.get_account_by_email(email)
        if profile is None:
            self._error_lbl.setText("No account found with that email address.")
            self._error_lbl.show()
            return

        auth = self._accounts.create_vault_auth_manager(profile.account_id)
        if not auth.vault_exists():
            self._pwd_input.clear()
            self.signed_in.emit(profile)
            return

        try:
            auth.unlock_vault(self._pwd_input.text())
            self._pwd_input.clear()
            self.vault_unlocked.emit(profile, auth)
        except VaultError as exc:
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()
            self._pwd_input.input.selectAll()


class CreateMasterView(QWidget):
    """Step 2: Create a separate Master Password for encrypting and unlocking the vault."""

    vault_created = Signal()
    sign_out_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._auth: VaultAuthManager | None = None
        self._profile: AccountProfile | None = None

        root = QVBoxLayout(self)
        root.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("AuthCard")
        apply_card_shadow(card)
        card.setMaximumWidth(520)
        card.setMinimumWidth(430)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(30, 28, 30, 28)
        layout.setSpacing(10)

        top_row = QHBoxLayout()
        self._acct_lbl = QLabel("Signed in")
        self._acct_lbl.setObjectName("MutedText")
        btn_sign_out = QPushButton("Sign Out")
        btn_sign_out.setObjectName("LinkButton")
        btn_sign_out.clicked.connect(self.sign_out_requested.emit)
        top_row.addWidget(self._acct_lbl)
        top_row.addStretch()
        top_row.addWidget(btn_sign_out)

        title = QLabel("Create Your Master Password")
        title.setObjectName("PageTitle")
        sub = QLabel("Step 2 of 2 — Protect your password vault.")
        sub.setObjectName("PageSubtitle")

        warning = BannerBox(
            "Must Differ From Your Account Password",
            "Your Master Password is the only key that unlocks your saved logins. "
            "It cannot be the same as your Account Password, and it cannot be recovered if forgotten.",
            tone="warning",
        )

        self._pwd_input = SecretLineEdit("Create a strong Master Password")
        self._confirm_input = SecretLineEdit("Confirm Master Password")
        self._strength = PasswordStrengthMeter(min_length=MASTER_PASSWORD_MIN_LENGTH)

        self._rule_len = QLabel(f"• At least {MASTER_PASSWORD_MIN_LENGTH} characters")
        self._rule_upper = QLabel("• At least one uppercase letter (A-Z)")
        self._rule_lower = QLabel("• At least one lowercase letter (a-z)")
        self._rule_digit = QLabel("• At least one number (0-9)")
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
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        self._pwd_input.input.textChanged.connect(self._update_rules)
        self._confirm_input.input.textChanged.connect(self._update_rules)
        self._confirm_input.input.returnPressed.connect(self._submit)

        self._btn_create = QPushButton("Create Vault & Finish Setup")
        self._btn_create.setObjectName("PrimaryButton")
        self._btn_create.clicked.connect(self._submit)

        layout.addLayout(top_row)
        layout.addWidget(title)
        layout.addWidget(sub)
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
        layout.addWidget(self._btn_create)
        root.addWidget(card)
        self._update_rules()

    def set_context(self, profile: AccountProfile, auth_manager: VaultAuthManager) -> None:
        self._profile = profile
        self._auth = auth_manager
        self._acct_lbl.setText(f"Signed in as {profile.full_name} ({profile.email})")
        self.reset_form()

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
            color = "#30D158" if passed else "#98989D"
            lbl.setStyleSheet(f"color: {color}; font-size: 12px;")

    def _submit(self) -> None:
        if self._auth is None:
            return
        self._error_lbl.hide()
        try:
            self._auth.create_vault(self._pwd_input.text(), self._confirm_input.text())
            self._pwd_input.clear()
            self._confirm_input.clear()
            self.vault_created.emit()
        except VaultError as exc:
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()


class UnlockVaultView(QWidget):
    """Master Password prompt for an already-signed-in user."""

    unlocked = Signal()
    sign_out_requested = Signal()
    restore_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._auth: VaultAuthManager | None = None
        self._profile: AccountProfile | None = None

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

        title = QLabel("Unlock Your Vault")
        title.setObjectName("PageTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._user_lbl = QLabel("Signed in")
        self._user_lbl.setObjectName("PageSubtitle")
        self._user_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._user_lbl.setWordWrap(True)

        self._pwd_input = SecretLineEdit("Enter your Master Password")
        self._pwd_input.input.returnPressed.connect(self._attempt_unlock)

        self._error_lbl = QLabel("")
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        self._btn_unlock = QPushButton("Unlock Vault")
        self._btn_unlock.setObjectName("PrimaryButton")
        self._btn_unlock.clicked.connect(self._attempt_unlock)

        secondary_row = QHBoxLayout()
        btn_sign_out = QPushButton("Sign Out")
        btn_sign_out.clicked.connect(self.sign_out_requested.emit)
        btn_restore = QPushButton("Restore Backup...")
        btn_restore.clicked.connect(self.restore_requested.emit)
        secondary_row.addWidget(btn_sign_out)
        secondary_row.addWidget(btn_restore)

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addWidget(self._user_lbl)
        layout.addSpacing(4)
        layout.addWidget(self._pwd_input)
        layout.addWidget(self._error_lbl)
        layout.addSpacing(4)
        layout.addWidget(self._btn_unlock)
        layout.addLayout(secondary_row)
        root.addWidget(card)

    def set_context(self, profile: AccountProfile, auth_manager: VaultAuthManager) -> None:
        self._profile = profile
        self._auth = auth_manager
        self._user_lbl.setText(
            f"Signed in as {profile.full_name} ({profile.email})\n"
            "Enter your Master Password to open your saved logins."
        )
        self.reset_form()

    def reset_form(self) -> None:
        self._pwd_input.clear()
        self._error_lbl.hide()
        self._pwd_input.setFocus()

    def _attempt_unlock(self) -> None:
        if self._auth is None:
            return
        self._error_lbl.hide()
        try:
            self._auth.unlock_vault(self._pwd_input.text())
            self._pwd_input.clear()
            self.unlocked.emit()
        except VaultError as exc:
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()
            self._pwd_input.input.selectAll()


class RestoreBackupDialog(QDialog):
    """Guided encrypted backup restore dialog usable from Welcome, Login, or inside the app."""

    def __init__(
        self,
        account_manager: AccountManager,
        active_profile: AccountProfile | None = None,
        active_auth: VaultAuthManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._accounts = account_manager
        self._active_profile = active_profile
        self._active_auth = active_auth
        self._info: BackupInfo | None = None

        self.restored_profile: AccountProfile | None = None
        self.restored_master_password: str = ""

        self.setWindowTitle("Restore from Encrypted Backup")
        self.setMinimumWidth(520)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(12)

        title = QLabel("Restore an Encrypted Backup")
        title.setObjectName("PageTitle")
        sub = QLabel(
            "Select a CobaltKey (.ckbak) or legacy (.pmbak) backup archive to verify and restore."
        )
        sub.setObjectName("PageSubtitle")
        sub.setWordWrap(True)

        path_row = QHBoxLayout()
        self._path_input = QLineEdit()
        self._path_input.setPlaceholderText("Choose a .ckbak or .pmbak file...")
        self._path_input.setReadOnly(True)
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse)
        path_row.addWidget(self._path_input, 1)
        path_row.addWidget(btn_browse)

        self._summary_banner = BannerBox("", "", tone="info")
        self._summary_banner.hide()

        self._backup_pwd_lbl = QLabel("Account / Backup Password")
        self._backup_pwd_lbl.setObjectName("FieldLabel")
        self._backup_pwd = SecretLineEdit("Enter the password used to protect this backup")

        # When restoring into a fresh or new account, collect profile details if needed
        self._acct_section = QWidget()
        acct_layout = QVBoxLayout(self._acct_section)
        acct_layout.setContentsMargins(0, 0, 0, 0)
        acct_layout.setSpacing(6)
        acct_layout.addWidget(QLabel("Account Name (for this device)"))
        self._restore_name = QLineEdit()
        self._restore_name.setPlaceholderText("e.g., Alex Morgan")
        acct_layout.addWidget(self._restore_name)
        acct_layout.addWidget(QLabel("Account Email"))
        self._restore_email = QLineEdit()
        self._restore_email.setPlaceholderText("alex@example.com")
        acct_layout.addWidget(self._restore_email)
        self._acct_section.setVisible(active_profile is None)

        self._master_section = QWidget()
        m_layout = QVBoxLayout(self._master_section)
        m_layout.setContentsMargins(0, 0, 0, 0)
        m_layout.setSpacing(6)
        m_note = BannerBox(
            "Set Vault Master Password",
            "Choose a Master Password (different from your Account/Backup Password) to lock the restored vault.",
            tone="warning",
        )
        self._new_master = SecretLineEdit("Master Password (10+ characters)")
        self._confirm_master = SecretLineEdit("Confirm Master Password")
        m_layout.addWidget(m_note)
        m_layout.addWidget(QLabel("Master Password"))
        m_layout.addWidget(self._new_master)
        m_layout.addWidget(QLabel("Confirm Master Password"))
        m_layout.addWidget(self._confirm_master)

        self._error_lbl = QLabel("")
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.reject)
        self._btn_restore = QPushButton("Verify & Restore")
        self._btn_restore.setObjectName("PrimaryButton")
        self._btn_restore.setEnabled(False)
        self._btn_restore.clicked.connect(self._execute_restore)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self._btn_restore)

        layout.addWidget(title)
        layout.addWidget(sub)
        layout.addLayout(path_row)
        layout.addWidget(self._summary_banner)
        layout.addWidget(self._backup_pwd_lbl)
        layout.addWidget(self._backup_pwd)
        layout.addWidget(self._acct_section)
        layout.addWidget(self._master_section)
        layout.addWidget(self._error_lbl)
        layout.addLayout(btn_row)

    def _browse(self) -> None:
        self._error_lbl.hide()
        start_dir = str(get_user_backup_dialog_dir())
        chosen, _ = QFileDialog.getOpenFileName(
            self,
            "Select Encrypted Backup",
            start_dir,
            "CobaltKey Backups (*.ckbak *.pmbak);;All Files (*)",
        )
        if not chosen:
            return
        try:
            info = inspect_backup(Path(chosen))
        except VaultError as exc:
            self._info = None
            self._btn_restore.setEnabled(False)
            self._summary_banner.hide()
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()
            return

        self._info = info
        self._path_input.setText(chosen)
        created = info.created_at[:19].replace("T", " ") if info.created_at else "Unknown date"
        owner = f"\nAccount: {info.account_name} ({info.account_email})" if info.account_email else ""
        self._summary_banner.set_content(
            "Backup File Verified",
            f"Saved logins: {info.account_count}  •  Created: {created}{owner}",
        )
        self._summary_banner.show()

        if self._active_profile is None:
            if info.account_name:
                self._restore_name.setText(info.account_name)
            if info.account_email:
                self._restore_email.setText(info.account_email)

        if info.format_version == 1:
            self._backup_pwd_lbl.setText("Legacy Backup Master Password")
            self._master_section.setVisible(False)
        else:
            self._backup_pwd_lbl.setText("Account / Backup Password")
            self._master_section.setVisible(True)

        self._btn_restore.setEnabled(True)

    def _execute_restore(self) -> None:
        if self._info is None:
            return
        self._error_lbl.hide()
        backup_pwd = self._backup_pwd.text()
        if not backup_pwd:
            self._error_lbl.setText("Please enter the password for this backup file.")
            self._error_lbl.show()
            return

        if self._info.format_version >= 2:
            master_pwd = self._new_master.text()
            if master_pwd != self._confirm_master.text():
                self._error_lbl.setText("Your Master Password entries don't match.")
                self._error_lbl.show()
                return
        else:
            master_pwd = backup_pwd

        target_profile = self._active_profile
        created_new_account = False

        try:
            if target_profile is None:
                email = self._restore_email.text().strip()
                existing = self._accounts.get_account_by_email(email) if email else None
                if existing is not None:
                    reply = QMessageBox.warning(
                        self,
                        "Replace Existing Account Vault?",
                        f"An account for {existing.email} already exists on this device.\n"
                        "Restoring will replace that account's saved logins with this backup. Continue?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                        QMessageBox.StandardButton.No,
                    )
                    if reply != QMessageBox.StandardButton.Yes:
                        return
                    # Verify they own the existing account using backup/account password
                    if not self._accounts.verify_account_password(existing.account_id, backup_pwd):
                        raise VaultError(
                            "To overwrite an existing account on this device, enter its matching Account Password."
                        )
                    target_profile = existing
                else:
                    # Register new local account using the backup password as Account Password
                    # (if v1 legacy backup, still create distinct account password or reuse? Wait:
                    # for v2 backup_pwd IS their Account Password and differs from master_pwd!)
                    if self._info.format_version == 1:
                        raise VaultError(
                            "Please create an account first or sign in, then restore your legacy .pmbak backup from Backup & Restore."
                        )
                    target_profile = self._accounts.register_account(
                        self._restore_name.text() or "Restored User",
                        email,
                        backup_pwd,
                        backup_pwd,
                    )
                    created_new_account = True

            target_auth = (
                self._active_auth
                if self._active_auth is not None
                else self._accounts.create_vault_auth_manager(target_profile.account_id)
            )

            if target_auth.vault_exists() and not created_new_account:
                reply = QMessageBox.warning(
                    self,
                    "Replace Current Vault?",
                    "Restoring this backup will replace your current saved logins on this device.\n\nContinue?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    QMessageBox.StandardButton.No,
                )
                if reply != QMessageBox.StandardButton.Yes:
                    return

            target_auth.lock(reason="restore")
            result = restore_encrypted_backup(
                self._info.path,
                backup_pwd,
                target_auth.data_dir,
                new_master_password=master_pwd if self._info.format_version >= 2 else None,
                overwrite=True,
            )
            self.restored_profile = target_profile
            self.restored_master_password = master_pwd
            QMessageBox.information(
                self,
                "Backup Restored",
                f"Successfully restored {result.restored_accounts} encrypted logins.",
            )
            self.accept()
        except VaultError as exc:
            if created_new_account and target_profile is not None:
                # Roll back newly created empty account if restore failed
                try:
                    self._accounts.delete_account(target_profile.account_id, backup_pwd)
                except Exception:
                    pass
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()
