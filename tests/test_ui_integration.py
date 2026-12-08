"""End-to-end UI integration tests using pytest-qt."""

from __future__ import annotations

from pathlib import Path

from pytestqt.qtbot import QtBot

from src.ui.main_window import MainWindow
from src.utils.clipboard import InMemoryClipboardBackend, SecureClipboardManager
from tests.conftest import STRONG_MASTER_PWD


def test_full_gui_workflow_create_add_search_copy_lock_unlock(
    qtbot: QtBot, tmp_path: Path
) -> None:
    clipboard_backend = InMemoryClipboardBackend()
    clipboard = SecureClipboardManager(backend=clipboard_backend, default_clear_seconds=15)

    win = MainWindow(data_dir=tmp_path / "ui_vault", clipboard=clipboard)
    qtbot.addWidget(win)
    win.show()

    # 1. Starts on Welcome screen
    assert win._root_stack.currentWidget() is win._welcome_view

    # 2. Go to Create Master Password
    win._welcome_view.get_started.emit()
    assert win._root_stack.currentWidget() is win._create_master_view

    win._create_master_view._pwd_input.setText(STRONG_MASTER_PWD)
    win._create_master_view._confirm_input.setText(STRONG_MASTER_PWD)
    win._create_master_view._submit()

    # 3. Unlocked onto Dashboard
    assert win.auth.is_unlocked
    assert win._root_stack.currentWidget() is win._shell_widget
    assert win._pages.currentWidget() is win._dashboard_view

    # 4. Open Add Password screen and save an account
    win.open_add_password()
    assert win._pages.currentWidget() is win._password_form_view
    win._password_form_view._title_input.setText("GitLab")
    win._password_form_view._site_name_input.setText("GitLab")
    win._password_form_view._site_url_input.setText("https://gitlab.com")
    win._password_form_view._username_input.setText("dev@gitlab.example")
    win._password_form_view._password_input.setText("GitLab!Secret#2026")
    win._password_form_view._save()

    # 5. Routed to All Passwords list and account is selectable + copyable
    assert win._pages.currentWidget() is win._password_list_view
    assert win._password_list_view._table.rowCount() == 1
    win._password_list_view._copy_password()
    assert clipboard_backend.get_text() == "GitLab!Secret#2026"

    # 6. Manual lock clears clipboard and returns to LoginView
    win.lock_vault("manual")
    assert not win.auth.is_unlocked
    assert clipboard_backend.get_text() == ""
    assert win._root_stack.currentWidget() is win._login_view

    # 7. Unlock again with master password
    win._login_view._pwd_input.setText(STRONG_MASTER_PWD)
    win._login_view._attempt_unlock()
    assert win.auth.is_unlocked
    assert win.service.list_accounts()[0].title == "GitLab"

    # 8. Navigate every sidebar screen + toggle light/dark theme
    for nav_key in ("dashboard", "all", "favorites", "categories", "generator", "security", "backup", "settings", "about"):
        win.navigate_to(nav_key)
    win.apply_theme("light")
    win.apply_theme("dark")
    win.close()


def test_multiple_application_launches_on_same_vault(
    qtbot: QtBot, tmp_path: Path
) -> None:
    vault_dir = tmp_path / "multi_launch"
    win1 = MainWindow(data_dir=vault_dir, clipboard=SecureClipboardManager())
    qtbot.addWidget(win1)
    win1.auth.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    win1.service.add_account(title="Docker", username="ops", password="Docker!Pass#1")
    win1.close()

    # Second launch opens on LoginView and unlocks the persisted SQLCipher vault
    win2 = MainWindow(data_dir=vault_dir, clipboard=SecureClipboardManager())
    qtbot.addWidget(win2)
    assert win2._root_stack.currentWidget() is win2._login_view
    win2._login_view._pwd_input.setText(STRONG_MASTER_PWD)
    win2._login_view._attempt_unlock()
    assert win2.auth.is_unlocked
    assert len(win2.service.list_accounts()) == 1
    win2.close()
