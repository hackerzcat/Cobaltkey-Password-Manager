"""Main application window coordinating authentication views, navigation, and auto-lock."""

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

from src.__init__ import __display_name__, __version__
from src.core.authentication import VaultAuthManager
from src.core.migration import detect_legacy_database
from src.core.password_manager import PasswordManagerService
from src.ui.about_view import AboutView
from src.ui.backup_view import BackupView
from src.ui.categories_view import CategoriesView
from src.ui.dashboard import DashboardView
from src.ui.generator_view import GeneratorView
from src.ui.icons import make_app_pixmap, make_icon
from src.ui.login import CreateMasterView, LoginView, WelcomeView
from src.ui.migration_dialog import MigrationDialog
from src.ui.password_form import PasswordFormView
from src.ui.password_list import PasswordListView
from src.ui.security_view import SecurityView
from src.ui.settings import SettingsView
from src.ui.themes import build_stylesheet
from src.utils.clipboard import QtClipboardBackend, SecureClipboardManager


class _ActivityFilter(QObject):
    """Tracks user input events to reset the inactivity auto-lock timer."""

    def __init__(self, auth_manager: VaultAuthManager, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._auth = auth_manager

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if self._auth.is_unlocked and event.type() in (
            QEvent.Type.MouseButtonPress,
            QEvent.Type.KeyPress,
            QEvent.Type.Wheel,
        ):
            self._auth.touch_activity()
        return super().eventFilter(watched, event)


class MainWindow(QMainWindow):
    """Top-level desktop window for AegisVault Password Manager."""

    def __init__(
        self,
        data_dir: Path,
        clipboard: SecureClipboardManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.data_dir = data_dir
        self.auth = VaultAuthManager(data_dir)
        self.service = PasswordManagerService(self.auth)
        self.clipboard = clipboard or SecureClipboardManager(
            backend=QtClipboardBackend(),
            default_clear_seconds=20,
            on_cleared=lambda: self.statusBar().showMessage("Clipboard cleared automatically.", 4000),
        )
        self._theme = "dark"
        self._legacy_prompt_shown = False

        self.setWindowTitle(f"{__display_name__} v{__version__}")
        self.setWindowIcon(QIcon(make_app_pixmap(64)))
        self.resize(1160, 740)
        self.setMinimumSize(920, 620)

        self._root_stack = QStackedWidget()
        self.setCentralWidget(self._root_stack)

        # Onboarding / Auth pages
        self._welcome_view = WelcomeView()
        self._create_master_view = CreateMasterView(self.auth)
        self._login_view = LoginView(self.auth)

        self._welcome_view.get_started.connect(self._show_create_master)
        self._welcome_view.restore_requested.connect(self._show_login_for_restore)
        self._create_master_view.back_requested.connect(self._show_welcome)
        self._create_master_view.vault_created.connect(self._on_vault_unlocked)
        self._login_view.unlocked.connect(self._on_vault_unlocked)
        self._login_view.vault_restored.connect(self._on_vault_unlocked)

        self._root_stack.addWidget(self._welcome_view)       # 0
        self._root_stack.addWidget(self._create_master_view) # 1
        self._root_stack.addWidget(self._login_view)         # 2

        # Unlocked Shell
        self._shell_widget = self._build_unlocked_shell()
        self._root_stack.addWidget(self._shell_widget)       # 3

        status = QStatusBar()
        self.setStatusBar(status)
        status.showMessage("100% Offline • Argon2id + SQLCipher AES-256")

        # Inactivity monitor
        self._activity_filter = _ActivityFilter(self.auth, self)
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
            lambda: self.lock_vault("manual") if self.auth.is_unlocked else None
        )
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(
            lambda: self.open_add_password() if self.auth.is_unlocked else None
        )
        QShortcut(QKeySequence("Ctrl+K"), self).activated.connect(self._focus_search)

    def _focus_search(self) -> None:
        if not self.auth.is_unlocked:
            return
        self.navigate_to("all")
        self._password_list_view._search_input.setFocus()

    def _build_unlocked_shell(self) -> QWidget:
        shell = QWidget()
        layout = QHBoxLayout(shell)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(230)
        sb_layout = QVBoxLayout(sidebar)
        sb_layout.setContentsMargins(14, 18, 14, 16)
        sb_layout.setSpacing(6)

        brand_row = QHBoxLayout()
        logo = QLabel()
        logo.setPixmap(make_app_pixmap(34))
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_lbl = QLabel("AegisVault")
        brand_lbl.setObjectName("SidebarBrand")
        sub_lbl = QLabel("Offline Password Vault")
        sub_lbl.setObjectName("SidebarSub")
        brand_text.addWidget(brand_lbl)
        brand_text.addWidget(sub_lbl)
        brand_row.addWidget(logo)
        brand_row.addLayout(brand_text)
        brand_row.addStretch()
        sb_layout.addLayout(brand_row)
        sb_layout.addSpacing(14)

        self._nav_buttons: dict[str, QPushButton] = {}
        self._nav_icons: dict[str, str] = {}
        nav_items = [
            ("dashboard", "Dashboard", "dashboard"),
            ("all", "All Passwords", "key"),
            ("favorites", "Favorites", "star"),
            ("categories", "Categories", "folder"),
            ("generator", "Password Generator", "dice"),
            ("security", "Security", "shield"),
            ("backup", "Backup && Restore", "backup"),
            ("settings", "Settings", "settings"),
            ("about", "About", "info"),
        ]
        for key, label, icon_name in nav_items:
            btn = QPushButton(f"  {label}")
            btn.setObjectName("NavButton")
            btn.setIcon(make_icon(icon_name, "#94A3B8", 18))
            btn.clicked.connect(lambda _=False, k=key: self.navigate_to(k))
            sb_layout.addWidget(btn)
            self._nav_buttons[key] = btn
            self._nav_icons[key] = icon_name

        sb_layout.addStretch()

        btn_lock = QPushButton("  Lock Vault")
        btn_lock.setObjectName("SidebarActionButton")
        btn_lock.setIcon(make_icon("lock", "#CBD5E1", 18))
        btn_lock.clicked.connect(lambda: self.lock_vault("manual"))

        btn_logout = QPushButton("  Secure Exit")
        btn_logout.setObjectName("SidebarActionButton")
        btn_logout.setIcon(make_icon("logout", "#EF4444", 18))
        btn_logout.clicked.connect(self.close)

        sb_layout.addWidget(btn_lock)
        sb_layout.addWidget(btn_logout)

        # Pages Stack
        self._pages = QStackedWidget()
        self._dashboard_view = DashboardView(self.service)
        self._password_list_view = PasswordListView(self.service, self.clipboard)
        self._password_form_view = PasswordFormView(self.service)
        self._generator_view = GeneratorView(self.clipboard)
        self._categories_view = CategoriesView(self.service)
        self._security_view = SecurityView(self.auth, self.service)
        self._backup_view = BackupView(self.auth)
        self._settings_view = SettingsView(self.auth, self.service, self.clipboard)
        self._about_view = AboutView()

        self._page_map: dict[str, QWidget] = {
            "dashboard": self._dashboard_view,
            "all": self._password_list_view,
            "favorites": self._password_list_view,
            "form": self._password_form_view,
            "generator": self._generator_view,
            "categories": self._categories_view,
            "security": self._security_view,
            "backup": self._backup_view,
            "settings": self._settings_view,
            "about": self._about_view,
        }
        for widget in (
            self._dashboard_view,
            self._password_list_view,
            self._password_form_view,
            self._generator_view,
            self._categories_view,
            self._security_view,
            self._backup_view,
            self._settings_view,
            self._about_view,
        ):
            self._pages.addWidget(widget)

        # Wire cross-view signals
        self._dashboard_view.quick_add_requested.connect(self.open_add_password)
        self._dashboard_view.search_requested.connect(self._open_search_results)
        self._dashboard_view.account_selected.connect(self._open_account_in_list)

        self._password_list_view.add_requested.connect(self.open_add_password)
        self._password_list_view.edit_requested.connect(self.open_edit_password)
        self._password_list_view.status_message.connect(self._show_status)

        self._password_form_view.saved.connect(self._on_account_saved)
        self._password_form_view.cancelled.connect(lambda: self.navigate_to("all"))

        self._generator_view.status_message.connect(self._show_status)
        self._categories_view.category_selected.connect(self._open_category_accounts)
        self._categories_view.status_message.connect(self._show_status)

        self._security_view.migration_requested.connect(self.open_migration_dialog)
        self._security_view.status_message.connect(self._show_status)

        self._backup_view.vault_restored.connect(self._on_backup_restored)
        self._backup_view.status_message.connect(self._show_status)

        self._settings_view.theme_changed.connect(self.apply_theme)
        self._settings_view.status_message.connect(self._show_status)

        layout.addWidget(sidebar)
        layout.addWidget(self._pages, 1)
        return shell

    def apply_theme(self, theme_name: str) -> None:
        self._theme = theme_name
        app = QGuiApplication.instance()
        if isinstance(app, QApplication):
            app.setStyleSheet(build_stylesheet(theme_name))
        else:
            self.setStyleSheet(build_stylesheet(theme_name))

    def _route_initial_screen(self) -> None:
        if self.auth.vault_exists():
            self._show_login()
        else:
            self._show_welcome()

    def _show_welcome(self) -> None:
        self._root_stack.setCurrentWidget(self._welcome_view)

    def _show_create_master(self) -> None:
        self._create_master_view.reset_form()
        self._root_stack.setCurrentWidget(self._create_master_view)

    def _show_login(self) -> None:
        self._login_view.reset_form()
        self._root_stack.setCurrentWidget(self._login_view)

    def _show_login_for_restore(self) -> None:
        self._login_view.reset_form()
        self._root_stack.setCurrentWidget(self._login_view)
        self._show_status("Enter the backup's master password, then click 'Restore from Backup...'.")

    def _on_vault_unlocked(self) -> None:
        settings = self.service.get_settings()
        self.clipboard.default_clear_seconds = settings.clipboard_clear_seconds
        self.apply_theme(settings.theme)
        self._root_stack.setCurrentWidget(self._shell_widget)
        self.navigate_to("dashboard")
        self._show_status("Vault unlocked locally.")
        self._maybe_prompt_legacy_migration()

    def _maybe_prompt_legacy_migration(self) -> None:
        if self._legacy_prompt_shown:
            return
        self._legacy_prompt_shown = True
        legacy_info = detect_legacy_database()
        if legacy_info is None or legacy_info.record_count == 0:
            return
        if self.auth.get_database().count_accounts() > 0:
            return

        reply = QMessageBox.question(
            self,
            "Legacy Password Database Detected",
            f"Found an existing legacy database with {legacy_info.record_count} accounts at:\n"
            f"{legacy_info.path}\n\n"
            "Would you like to review and authorize migrating those accounts into your encrypted vault?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.open_migration_dialog()

    def navigate_to(self, key: str) -> None:
        if not self.auth.is_unlocked:
            self._show_login()
            return

        for nav_key, btn in self._nav_buttons.items():
            is_active = nav_key == key
            btn.setProperty("active", is_active)
            icon_color = "#38BDF8" if is_active else "#94A3B8"
            btn.setIcon(make_icon(self._nav_icons[nav_key], icon_color, 18))
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        if key == "dashboard":
            self._dashboard_view.refresh()
        elif key == "all":
            self._password_list_view.set_mode(favorites_only=False)
        elif key == "favorites":
            self._password_list_view.set_mode(favorites_only=True)
        elif key == "categories":
            self._categories_view.refresh()
        elif key == "security":
            self._security_view.refresh()
        elif key == "settings":
            self._settings_view.refresh()

        widget = self._page_map.get(key, self._dashboard_view)
        self._pages.setCurrentWidget(widget)

    def open_add_password(self) -> None:
        self._password_form_view.load_for_add()
        self._pages.setCurrentWidget(self._password_form_view)

    def open_edit_password(self, account_id: int) -> None:
        acc = self.service.get_account(account_id)
        self._password_form_view.load_for_edit(acc)
        self._pages.setCurrentWidget(self._password_form_view)

    def _on_account_saved(self, account_id: int) -> None:
        self.navigate_to("all")
        self._password_list_view.select_account(account_id)
        self._show_status("Account saved to encrypted SQLCipher vault.")

    def _open_search_results(self, query: str) -> None:
        self.navigate_to("all")
        self._password_list_view.set_mode(favorites_only=False, initial_query=query)

    def _open_account_in_list(self, account_id: int) -> None:
        self.navigate_to("all")
        self._password_list_view.select_account(account_id)

    def _open_category_accounts(self, category_id: int) -> None:
        self.navigate_to("all")
        self._password_list_view.set_mode(favorites_only=False, category_id=category_id)

    def _on_backup_restored(self, master_password: str) -> None:
        self.auth.unlock_vault(master_password)
        self._on_vault_unlocked()

    def open_migration_dialog(self) -> None:
        dlg = MigrationDialog(self.service, self.data_dir, self)
        dlg.exec()
        if dlg.migrated_any:
            self.navigate_to("all")

    def lock_vault(self, reason: str = "manual") -> None:
        self.clipboard.shutdown()
        self.auth.lock(reason=reason)
        self._show_login()
        msg = (
            "Vault locked automatically due to inactivity."
            if reason == "inactivity"
            else "Vault locked."
        )
        self._show_status(msg)

    def _poll_auto_lock(self) -> None:
        if self.auth.is_unlocked and self.auth.is_inactivity_expired():
            self.lock_vault(reason="inactivity")

    def _show_status(self, message: str) -> None:
        self.statusBar().showMessage(message, 5000)

    def closeEvent(self, event: QCloseEvent) -> None:
        self._auto_lock_timer.stop()
        self.clipboard.shutdown()
        self.auth.lock(reason="exit")
        super().closeEvent(event)
