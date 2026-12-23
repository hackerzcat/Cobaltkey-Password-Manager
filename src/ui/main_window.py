"""Main application window coordinating accounts, vault locking, navigation, and auto-lock."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent, QObject, Qt, QTimer
from PySide6.QtGui import QCloseEvent, QGuiApplication, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from src.__init__ import __display_name__, __tagline__, __version__
from src.core.accounts import AccountManager, AccountProfile
from src.core.authentication import VaultAuthManager
from src.core.encryption import Argon2Params
from src.core.migration import detect_legacy_database
from src.core.password_manager import PasswordManagerService
from src.ui.about_view import AboutView
from src.ui.account_view import AccountSettingsView, DeleteAccountDialog
from src.ui.backup_view import BackupView
from src.ui.categories_view import CategoriesView
from src.ui.dashboard import DashboardView
from src.ui.generator_view import GeneratorView
from src.ui.icons import make_app_pixmap, make_icon
from src.ui.login import (
    AccountLoginView,
    CreateMasterView,
    RegisterAccountView,
    RestoreBackupDialog,
    UnlockVaultView,
    WelcomeView,
)
from src.ui.migration_dialog import MigrationDialog
from src.ui.password_form import PasswordFormView
from src.ui.password_list import PasswordListView
from src.ui.security_view import SecurityView
from src.ui.settings import SettingsView
from src.ui.themes import build_stylesheet, get_palette
from src.ui.widgets import MasterPasswordDialog, fade_in_widget
from src.utils.clipboard import QtClipboardBackend, SecureClipboardManager


class _ActivityFilter(QObject):
    """Tracks user input events to reset the inactivity auto-lock timer."""

    def __init__(self, window: MainWindow, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._window: MainWindow | None = window

    def detach(self) -> None:
        self._window = None

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        window = self._window
        if window is None:
            return False
        auth = window.auth
        if auth is not None and auth.is_unlocked and event.type() in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.KeyPress,
            QEvent.Type.Wheel,
        ):
            auth.touch_activity()
        return super().eventFilter(watched, event)


class MainWindow(QMainWindow):
    """Top-level desktop window for CobaltKey."""

    def __init__(
        self,
        data_dir: Path,
        clipboard: SecureClipboardManager | None = None,
        kdf_params: Argon2Params | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_dir = data_dir
        self._kdf_params = kdf_params
        self.accounts = AccountManager(data_dir, kdf_params=kdf_params)
        self._active_profile: AccountProfile | None = None
        self.auth: VaultAuthManager | None = None
        self.service: PasswordManagerService | None = None

        self.clipboard = clipboard or SecureClipboardManager(
            backend=QtClipboardBackend(),
            default_clear_seconds=20,
            on_cleared=lambda: self._show_status("Clipboard cleared automatically."),
        )
        self._theme = "dark"
        self._current_nav_key = "dashboard"
        self._form_return_target = "all"
        self._form_return_account_id: int | None = None
        self._legacy_prompt_shown = False

        self.setWindowTitle(f"{__display_name__} v{__version__}")
        self.setWindowIcon(QIcon(make_app_pixmap(64)))
        self.resize(1180, 760)
        self.setMinimumSize(940, 640)

        self._root_stack = QStackedWidget()
        self.setCentralWidget(self._root_stack)

        # Unauthenticated / Lock screens
        self._welcome_view = WelcomeView()
        self._register_view = RegisterAccountView(self.accounts)
        self._account_login_view = AccountLoginView(self.accounts)
        self._create_master_view = CreateMasterView()
        self._unlock_vault_view = UnlockVaultView()

        self._welcome_view.create_account_requested.connect(self._show_register)
        self._welcome_view.restore_requested.connect(self._open_restore_dialog_unauth)

        self._register_view.back_requested.connect(self._on_register_back)
        self._register_view.sign_in_requested.connect(self._show_account_login)
        self._register_view.account_registered.connect(self._on_account_registered)

        self._account_login_view.signed_in.connect(self._on_account_authenticated)
        self._account_login_view.create_account_requested.connect(self._show_register)
        self._account_login_view.restore_requested.connect(self._open_restore_dialog_unauth)

        self._create_master_view.vault_created.connect(self._on_vault_unlocked)
        self._create_master_view.sign_out_requested.connect(self.sign_out)

        self._unlock_vault_view.unlocked.connect(self._on_vault_unlocked)
        self._unlock_vault_view.sign_out_requested.connect(self.sign_out)
        self._unlock_vault_view.delete_account_requested.connect(self._delete_from_lock_screen)
        self._unlock_vault_view.restore_requested.connect(self._open_restore_dialog_auth)

        self._root_stack.addWidget(self._welcome_view)
        self._root_stack.addWidget(self._register_view)
        self._root_stack.addWidget(self._account_login_view)
        self._root_stack.addWidget(self._create_master_view)
        self._root_stack.addWidget(self._unlock_vault_view)

        self._shell_widget: QWidget | None = None
        self._pages: QStackedWidget | None = None
        self._sb_avatar: QLabel | None = None
        self._sb_name: QLabel | None = None
        self._sb_email: QLabel | None = None
        self._dashboard_view: DashboardView | None = None
        self._password_list_view: PasswordListView | None = None
        self._password_form_view: PasswordFormView | None = None
        self._generator_view: GeneratorView | None = None
        self._categories_view: CategoriesView | None = None
        self._backup_view: BackupView | None = None
        self._security_view: SecurityView | None = None
        self._account_view: AccountSettingsView | None = None
        self._settings_view: SettingsView | None = None
        self._about_view: AboutView | None = None
        self._nav_buttons: dict[str, QPushButton] = {}
        self._nav_icons: dict[str, str] = {}
        self._page_map: dict[str, QWidget] = {}
        self._btn_lock: QPushButton | None = None
        self._btn_sign_out: QPushButton | None = None

        status = QStatusBar()
        self.setStatusBar(status)
        status.showMessage(f"{__display_name__} • Local Offline Encryption")

        # Inactivity monitor
        self._activity_filter = _ActivityFilter(self, self)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._activity_filter)

        self._auto_lock_timer = QTimer(self)
        self._auto_lock_timer.setInterval(5000)
        self._auto_lock_timer.timeout.connect(self._poll_auto_lock)
        self._auto_lock_timer.start()

        self.apply_theme("dark")
        self._setup_shortcuts()
        self._route_initial_screen()

    def _setup_shortcuts(self) -> None:
        QShortcut(QKeySequence("Ctrl+L"), self).activated.connect(
            lambda: self.lock_vault("manual") if (self.auth and self.auth.is_unlocked) else None
        )
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(
            lambda: self.open_add_password() if (self.auth and self.auth.is_unlocked) else None
        )
        QShortcut(QKeySequence("Ctrl+K"), self).activated.connect(self._focus_search)

    def _focus_search(self) -> None:
        if self.auth is None or not self.auth.is_unlocked or self._password_list_view is None:
            return
        self.navigate_to("all")
        self._password_list_view._search_input.setFocus()

    def _dispose_unlocked_shell(self) -> None:
        """Detach and schedule safe deletion of the unlocked shell and clear stale child references."""
        self._nav_buttons.clear()
        self._nav_icons.clear()
        self._page_map.clear()
        self._btn_lock = None
        self._btn_sign_out = None
        self._pages = None
        self._sb_avatar = None
        self._sb_name = None
        self._sb_email = None
        self._dashboard_view = None
        self._password_list_view = None
        self._password_form_view = None
        self._generator_view = None
        self._categories_view = None
        self._backup_view = None
        self._security_view = None
        self._account_view = None
        self._settings_view = None
        self._about_view = None
        if self._shell_widget is not None:
            self._root_stack.removeWidget(self._shell_widget)
            self._shell_widget.hide()
            self._shell_widget.deleteLater()
            self._shell_widget = None

    def _rebuild_unlocked_shell(self) -> None:
        assert self.auth is not None and self.service is not None and self._active_profile is not None

        self._dispose_unlocked_shell()

        shell = QWidget()
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(238)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 16)
        sb_layout.setSpacing(5)

        brand_row = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(make_app_pixmap(34))
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_lbl = QLabel(__display_name__)
        brand_lbl.setObjectName("SidebarBrand")
        sub_lbl = QLabel(__tagline__)
        sub_lbl.setObjectName("SidebarSub")
        brand_text.addWidget(brand_lbl)
        brand_text.addWidget(sub_lbl)
        brand_row.addWidget(logo)
        brand_row.addSpacing(8)
        brand_row.addLayout(brand_text)
        brand_row.addStretch()
        sb_layout.addLayout(brand_row)
        sb_layout.addSpacing(10)

        # Signed-in account chip
        user_chip = QFrame()
        user_chip.setObjectName("SidebarUserChip")
        uc_layout = QHBoxLayout(user_chip)
        uc_layout.setContentsMargins(10, 8, 10, 8)
        uc_layout.setSpacing(8)
        self._sb_avatar = QLabel("CK")
        self._sb_avatar.setObjectName("AvatarBadge")
        self._sb_avatar.setFixedSize(30, 30)
        self._sb_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        uc_text = QVBoxLayout()
        uc_text.setSpacing(0)
        self._sb_name = QLabel(self._active_profile.full_name)
        self._sb_name.setObjectName("SidebarUserName")
        self._sb_email = QLabel(self._active_profile.email)
        self._sb_email.setObjectName("MutedText")
        uc_text.addWidget(self._sb_name)
        uc_text.addWidget(self._sb_email)
        uc_layout.addWidget(self._sb_avatar)
        uc_layout.addLayout(uc_text, 1)
        sb_layout.addWidget(user_chip)
        self._refresh_sidebar_user_chip(self._active_profile)
        sb_layout.addSpacing(8)

        self._nav_buttons = {}
        self._nav_icons = {}
        nav_sections: list[tuple[str, list[tuple[str, str, str]]]] = [
            (
                "VAULT",
                [
                    ("dashboard", "Overview", "dashboard"),
                    ("all", "All Passwords", "key"),
                    ("favorites", "Favorites", "star"),
                    ("categories", "Categories", "folder"),
                ],
            ),
            (
                "TOOLS",
                [
                    ("generator", "Generator", "dice"),
                    ("backup", "Backup && Restore", "backup"),
                    ("security", "Security", "shield"),
                ],
            ),
            (
                "SYSTEM",
                [
                    ("account", "Account", "user"),
                    ("settings", "Preferences", "settings"),
                    ("about", "About", "info"),
                ],
            ),
        ]
        for section_title, items in nav_sections:
            sec_lbl = QLabel(section_title)
            sec_lbl.setObjectName("SidebarSectionLabel")
            sb_layout.addWidget(sec_lbl)
            for key, label, icon_name in items:
                btn = QPushButton(f"  {label}")
                btn.setObjectName("NavButton")
                btn.setIcon(make_icon(icon_name, "#98989D", 16))
                btn.clicked.connect(lambda _=False, k=key: self.navigate_to(k))
                sb_layout.addWidget(btn)
                self._nav_buttons[key] = btn
                self._nav_icons[key] = icon_name

        sb_layout.addStretch()

        self._btn_lock = QPushButton("  Lock Vault")
        self._btn_lock.setObjectName("SidebarActionButton")
        self._btn_lock.setToolTip("Lock your vault (Ctrl+L)")
        self._btn_lock.setIcon(make_icon("lock", "#0A84FF", 16))
        self._btn_lock.clicked.connect(lambda: self.lock_vault("manual"))

        self._btn_sign_out = QPushButton("  Sign Out")
        self._btn_sign_out.setObjectName("SidebarActionButton")
        self._btn_sign_out.setToolTip("Lock vault and sign out of your account")
        self._btn_sign_out.setIcon(make_icon("logout", "#FF453A", 16))
        self._btn_sign_out.clicked.connect(self.sign_out)

        sb_layout.addWidget(self._btn_lock)
        sb_layout.addWidget(self._btn_sign_out)

        # Pages Stack
        self._pages = QStackedWidget()
        self._dashboard_view = DashboardView(self.service, self.clipboard)
        self._password_list_view = PasswordListView(self.service, self.clipboard, self.auth)
        self._password_form_view = PasswordFormView(self.service)
        self._generator_view = GeneratorView(self.clipboard)
        self._categories_view = CategoriesView(self.service, self.clipboard)
        self._backup_view = BackupView(self.accounts, self.auth)
        self._security_view = SecurityView(self.auth, self.service)
        self._account_view = AccountSettingsView(self.accounts, self.auth)
        self._settings_view = SettingsView(self.auth, self.service, self.clipboard)
        self._about_view = AboutView()

        self._backup_view.set_account(self._active_profile)
        self._account_view.set_account(self._active_profile)
        self._dashboard_view.set_user_name(self._active_profile.full_name)

        self._page_map = {
            "dashboard": self._dashboard_view,
            "all": self._password_list_view,
            "favorites": self._password_list_view,
            "form": self._password_form_view,
            "generator": self._generator_view,
            "categories": self._categories_view,
            "backup": self._backup_view,
            "security": self._security_view,
            "account": self._account_view,
            "settings": self._settings_view,
            "about": self._about_view,
        }
        for widget in (
            self._dashboard_view,
            self._password_list_view,
            self._password_form_view,
            self._generator_view,
            self._categories_view,
            self._backup_view,
            self._security_view,
            self._account_view,
            self._settings_view,
            self._about_view,
        ):
            self._pages.addWidget(widget)

        # Wire cross-view signals
        self._dashboard_view.quick_add_requested.connect(self.open_add_password)
        self._dashboard_view.search_requested.connect(self._open_search_results)
        self._dashboard_view.edit_requested.connect(
            lambda acc_id: self.open_edit_password(acc_id, return_to="dashboard")
        )
        self._dashboard_view.status_message.connect(self._show_status)

        self._password_list_view.add_requested.connect(self.open_add_password)
        self._password_list_view.edit_requested.connect(self.open_edit_password)
        self._password_list_view.status_message.connect(self._show_status)

        self._password_form_view.saved.connect(self._on_account_saved)
        self._password_form_view.cancelled.connect(self._on_form_cancelled)

        self._generator_view.status_message.connect(self._show_status)
        self._categories_view.status_message.connect(self._show_status)

        self._security_view.migration_requested.connect(self.open_migration_dialog)
        self._security_view.status_message.connect(self._show_status)

        self._backup_view.vault_restored.connect(self._on_backup_restored)
        self._backup_view.status_message.connect(self._show_status)

        self._account_view.profile_updated.connect(self._on_profile_updated)
        self._account_view.account_deleted.connect(self._on_account_deleted)
        self._account_view.status_message.connect(self._show_status)

        self._settings_view.theme_changed.connect(self.apply_theme)
        self._settings_view.status_message.connect(self._show_status)

        layout.addWidget(sidebar)
        layout.addWidget(self._pages, 1)

        self._shell_widget = shell
        self._root_stack.addWidget(shell)

    def _refresh_sidebar_user_chip(self, profile: AccountProfile) -> None:
        if self._sb_avatar is None or self._sb_name is None or self._sb_email is None:
            return
        initials = "".join(part[0].upper() for part in profile.full_name.split()[:2]) or "CK"
        self._sb_avatar.setText(initials)
        self._sb_name.setText(profile.full_name)
        self._sb_email.setText(profile.email)

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        app = QGuiApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(build_stylesheet(theme_name))
        else:
            self.setStyleSheet(build_stylesheet(theme_name))
        self._refresh_nav_icons()

    def _refresh_nav_icons(self) -> None:
        palette = get_palette(self._theme)
        for nav_key, btn in self._nav_buttons.items():
            is_active = nav_key == self._current_nav_key
            icon_color = palette.accent if is_active else palette.sidebar_muted
            btn.setIcon(make_icon(self._nav_icons[nav_key], icon_color, 16))
        if hasattr(self, "_btn_lock") and self._btn_lock is not None:
            self._btn_lock.setIcon(make_icon("lock", palette.accent, 16))
        if hasattr(self, "_btn_sign_out") and self._btn_sign_out is not None:
            self._btn_sign_out.setIcon(make_icon("logout", palette.danger, 16))

    def _route_initial_screen(self) -> None:
        if self.accounts.has_accounts():
            self._show_account_login()
        else:
            self._show_welcome()

    def _show_welcome(self) -> None:
        self._welcome_view.set_legacy_vault_detected(self.accounts.has_legacy_standalone_vault())
        self._root_stack.setCurrentWidget(self._welcome_view)

    def _show_register(self) -> None:
        self._register_view.reset_form()
        self._root_stack.setCurrentWidget(self._register_view)

    def _on_register_back(self) -> None:
        if self.accounts.has_accounts():
            self._show_account_login()
        else:
            self._show_welcome()

    def _show_account_login(self) -> None:
        self._account_login_view.reset_form()
        self._root_stack.setCurrentWidget(self._account_login_view)

    def _on_account_registered(self, profile: AccountProfile) -> None:
        if self.accounts.has_legacy_standalone_vault():
            reply = QMessageBox.question(
                self,
                "Link Existing Local Vault?",
                "An existing local vault was found on this device.\n"
                "Would you like to attach it to your new CobaltKey account?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Yes:
                self.accounts.link_existing_vault(profile.account_id, self.data_dir)
        self._on_account_authenticated(profile)

    def _on_account_authenticated(self, profile: AccountProfile) -> None:
        self._active_profile = profile
        self.auth = self.accounts.create_vault_auth_manager(profile.account_id)
        self.service = PasswordManagerService(self.auth)
        self._rebuild_unlocked_shell()

        if self.auth.vault_exists():
            self._unlock_vault_view.set_context(profile, self.auth)
            self._root_stack.setCurrentWidget(self._unlock_vault_view)
            self._show_status(f"Signed in as {profile.full_name}. Enter your Master Password to unlock.")
        else:
            self._create_master_view.set_context(profile, self.auth)
            self._root_stack.setCurrentWidget(self._create_master_view)
            self._show_status("Account created. Set a separate Master Password for your vault.")

    def _on_vault_unlocked(self) -> None:
        assert self.service is not None and self._shell_widget is not None
        settings = self.service.get_settings()
        self.clipboard.default_clear_seconds = settings.clipboard_clear_seconds
        self.apply_theme(settings.theme)
        self._root_stack.setCurrentWidget(self._shell_widget)
        self.navigate_to("dashboard")
        self._show_status("Vault unlocked.")
        self._maybe_prompt_legacy_migration()

    def _maybe_prompt_legacy_migration(self) -> None:
        if self._legacy_prompt_shown or self.auth is None:
            return
        self._legacy_prompt_shown = True
        legacy_info = detect_legacy_database()
        if legacy_info is None or legacy_info.record_count == 0:
            return
        if self.auth.get_database().count_accounts() > 0:
            return

        reply = QMessageBox.question(
            self,
            "Legacy Password File Found",
            f"Found an older passwords.db file with {legacy_info.record_count} saved logins at:\n"
            f"{legacy_info.path}\n\n"
            "Would you like to import those logins into your encrypted vault?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.open_migration_dialog()

    def navigate_to(self, key: str) -> None:
        if self.auth is None or not self.auth.is_unlocked or self._shell_widget is None:
            if self._active_profile is not None and self.auth is not None:
                self._unlock_vault_view.set_context(self._active_profile, self.auth)
                self._root_stack.setCurrentWidget(self._unlock_vault_view)
            else:
                self._route_initial_screen()
            return

        self._current_nav_key = key
        for nav_key, btn in self._nav_buttons.items():
            is_active = nav_key == key
            btn.setProperty("active", is_active)
            btn.style().unpolish(btn)
            btn.style().polish(btn)
        self._refresh_nav_icons()

        if key == "dashboard" and self._dashboard_view is not None:
            self._dashboard_view.reset_to_overview()
        elif key == "all" and self._password_list_view is not None:
            self._password_list_view.set_mode(favorites_only=False)
        elif key == "favorites" and self._password_list_view is not None:
            self._password_list_view.set_mode(favorites_only=True)
        elif key == "categories" and self._categories_view is not None:
            self._categories_view.reset_to_categories()
        elif key == "security" and self._security_view is not None:
            self._security_view.refresh()
        elif key == "account" and self._account_view is not None:
            self._account_view.refresh()
        elif key == "settings" and self._settings_view is not None:
            self._settings_view.refresh()

        if self._pages is None or self._dashboard_view is None:
            return
        widget = self._page_map.get(key, self._dashboard_view)
        self._pages.setCurrentWidget(widget)
        fade_in_widget(widget)

    def open_add_password(self) -> None:
        if (
            self.auth is None
            or not self.auth.is_unlocked
            or self._password_form_view is None
            or self._pages is None
        ):
            return
        self._form_return_target = "all"
        self._form_return_account_id = None
        self._password_form_view.load_for_add()
        self._pages.setCurrentWidget(self._password_form_view)

    def open_edit_password(self, account_id: int, return_to: str = "all") -> None:
        if (
            self.auth is None
            or not self.auth.is_unlocked
            or self.service is None
            or self._password_form_view is None
            or self._pages is None
        ):
            return
        acc = self.service.get_account(account_id)
        grant = MasterPasswordDialog.request_grant(
            self, self.auth, f"edit '{acc.title}'"
        )
        if grant is None:
            return
        self._form_return_target = return_to
        self._form_return_account_id = account_id
        self._password_form_view.load_for_edit(acc, reauth_grant=grant)
        self._pages.setCurrentWidget(self._password_form_view)

    def _on_account_saved(self, account_id: int) -> None:
        if self._form_return_target == "dashboard" and self._dashboard_view is not None:
            self.navigate_to("dashboard")
            self._dashboard_view.show_account_details(account_id)
        else:
            self.navigate_to("all")
            if self._password_list_view is not None:
                self._password_list_view.select_account(account_id)
        self._form_return_target = "all"
        self._form_return_account_id = None
        self._show_status("Login saved to your vault.")

    def _on_form_cancelled(self) -> None:
        if (
            self._form_return_target == "dashboard"
            and self._dashboard_view is not None
            and self._form_return_account_id is not None
        ):
            acc_id = self._form_return_account_id
            self.navigate_to("dashboard")
            self._dashboard_view.show_account_details(acc_id)
        else:
            self.navigate_to("all")
        self._form_return_target = "all"
        self._form_return_account_id = None

    def _open_search_results(self, query: str) -> None:
        self.navigate_to("all")
        if self._password_list_view is not None:
            self._password_list_view.set_mode(favorites_only=False, initial_query=query)

    def _open_account_in_list(self, account_id: int) -> None:
        self.navigate_to("all")
        if self._password_list_view is not None:
            self._password_list_view.select_account(account_id)

    def _on_backup_restored(self, master_password: str) -> None:
        if self.auth is None:
            return
        self.auth.unlock_vault(master_password)
        self._on_vault_unlocked()

    def _open_restore_dialog_unauth(self) -> None:
        dlg = RestoreBackupDialog(self.accounts, parent=self)
        if dlg.exec() == RestoreBackupDialog.DialogCode.Accepted and dlg.restored_profile is not None:
            self._on_account_authenticated(dlg.restored_profile)
            if self.auth is not None and dlg.restored_master_password:
                self.auth.unlock_vault(dlg.restored_master_password)
                self._on_vault_unlocked()

    def _open_restore_dialog_auth(self) -> None:
        if self._active_profile is None or self.auth is None:
            return
        dlg = RestoreBackupDialog(
            self.accounts,
            active_profile=self._active_profile,
            active_auth=self.auth,
            parent=self,
        )
        if dlg.exec() == RestoreBackupDialog.DialogCode.Accepted and dlg.restored_master_password:
            self.auth.unlock_vault(dlg.restored_master_password)
            self._on_vault_unlocked()

    def _delete_from_lock_screen(self) -> None:
        if self._active_profile is None or self.auth is None:
            return
        dlg = DeleteAccountDialog(self.accounts, self._active_profile, self.auth, self)
        dlg.exec()
        if dlg.account_deleted:
            self._on_account_deleted()

    def _on_profile_updated(self, profile: AccountProfile) -> None:
        self._active_profile = profile
        self._refresh_sidebar_user_chip(profile)
        if self._dashboard_view is not None:
            self._dashboard_view.set_user_name(profile.full_name)
        if self._backup_view is not None:
            self._backup_view.set_account(profile)

    def _on_account_deleted(self) -> None:
        self.clipboard.shutdown()
        if self.auth is not None:
            self.auth.lock(reason="account_deleted")
        self._active_profile = None
        self.auth = None
        self.service = None
        self._legacy_prompt_shown = False
        self._dispose_unlocked_shell()
        self._route_initial_screen()
        self._show_status("Account and vault data permanently deleted.")

    def open_migration_dialog(self) -> None:
        if self.service is None or self.auth is None:
            return
        dlg = MigrationDialog(self.service, self.auth.data_dir, self)
        dlg.exec()
        if dlg.migrated_any:
            self.navigate_to("all")

    def lock_vault(self, reason: str = "manual") -> None:
        self.clipboard.shutdown()
        if self.auth is not None:
            self.auth.lock(reason=reason)
        if self._active_profile is not None and self.auth is not None:
            self._unlock_vault_view.set_context(self._active_profile, self.auth)
            self._root_stack.setCurrentWidget(self._unlock_vault_view)
        else:
            self._route_initial_screen()
        msg = (
            "Vault locked automatically due to inactivity."
            if reason == "inactivity"
            else "Vault locked."
        )
        self._show_status(msg)

    def sign_out(self) -> None:
        """Lock the active vault and sign out of the local account session."""
        self.clipboard.shutdown()
        if self.auth is not None:
            self.auth.lock(reason="sign_out")
        self._active_profile = None
        self.auth = None
        self.service = None
        self._legacy_prompt_shown = False
        self._dispose_unlocked_shell()
        self._route_initial_screen()
        self._show_status("Signed out safely.")

    def _poll_auto_lock(self) -> None:
        if self.auth is not None and self.auth.is_unlocked and self.auth.is_inactivity_expired():
            self.lock_vault(reason="inactivity")

    def _show_status(self, message: str) -> None:
        self.statusBar().showMessage(message, 5000)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._auto_lock_timer.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self._activity_filter)
        self._activity_filter.detach()
        self._dispose_unlocked_shell()
        self.clipboard.shutdown()
        if self.auth is not None:
            self.auth.lock(reason="exit")
        super().closeEvent(event)
