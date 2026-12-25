"""End-to-end UI integration tests using pytest-qt."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QFileDialog
import pytest
from pytestqt.qtbot import QtBot

from src.core.backup import inspect_backup, restore_encrypted_backup
from src.ui.account_view import DeleteAccountDialog
from src.ui.main_window import MainWindow
from src.utils.clipboard import InMemoryClipboardBackend, SecureClipboardManager
from tests.conftest import (
    STRONG_ACCOUNT_PWD,
    STRONG_MASTER_PWD,
    STRONG_MASTER_PWD_2,
    TEST_ARGON2_PARAMS,
)


def _flush_qt_events() -> None:
    """Process pending Qt events and deferred deletions cleanly."""
    app = QApplication.instance()
    if app is not None:
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()


def test_full_gui_workflow_register_vault_crud_lock_signout_and_delete(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clipboard_backend = InMemoryClipboardBackend()
    clipboard = SecureClipboardManager(backend=clipboard_backend, default_clear_seconds=15)

    win = MainWindow(
        data_dir=tmp_path / "ui_vault",
        clipboard=clipboard,
        kdf_params=TEST_ARGON2_PARAMS,
    )
    qtbot.addWidget(win)
    win.show()
    _flush_qt_events()

    # 1. Starts on Welcome screen
    assert win._root_stack.currentWidget() is win._welcome_view

    # 2. Navigate to Account Registration (Full Name, Email, Account Password)
    win._welcome_view.create_account_requested.emit()
    assert win._root_stack.currentWidget() is win._register_view

    win._register_view._name_input.setText("Alex Morgan")
    win._register_view._email_input.setText("alex@example.com")
    win._register_view._pwd_input.setText(STRONG_ACCOUNT_PWD)
    win._register_view._confirm_input.setText(STRONG_ACCOUNT_PWD)
    win._register_view._submit()

    # 3. Routed to Step 2: Create Master Password (must reject matching Account Password)
    assert win._root_stack.currentWidget() is win._create_master_view
    win._create_master_view._pwd_input.setText(STRONG_ACCOUNT_PWD)
    win._create_master_view._confirm_input.setText(STRONG_ACCOUNT_PWD)
    win._create_master_view._submit()
    assert win.auth is not None and not win.auth.is_unlocked
    assert win._create_master_view._error_lbl.isVisible()

    # Use distinct Master Password
    win._create_master_view._pwd_input.setText(STRONG_MASTER_PWD)
    win._create_master_view._confirm_input.setText(STRONG_MASTER_PWD)
    win._create_master_view._submit()

    # 4. Unlocked onto Dashboard
    assert win.auth.is_unlocked
    assert win._root_stack.currentWidget() is win._shell_widget
    assert win._pages.currentWidget() is win._dashboard_view
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QLineEdit
    assert not win._dashboard_view.findChildren(QLineEdit)
    dash_lists_layout = win._dashboard_view._lists_widget.layout()
    assert dash_lists_layout is not None
    dash_btn_idx = dash_lists_layout.indexOf(win._dashboard_view._btn_add)
    assert dash_btn_idx >= 0
    assert dash_lists_layout.itemAt(dash_btn_idx).alignment() & Qt.AlignmentFlag.AlignLeft

    # 5. Open Add Login screen and save an entry
    win.open_add_password()
    assert win._pages.currentWidget() is win._password_form_view
    win._password_form_view._title_input.setText("GitLab")
    win._password_form_view._site_name_input.setText("GitLab")
    win._password_form_view._site_url_input.setText("https://gitlab.com")
    win._password_form_view._username_input.setText("dev@gitlab.example")
    win._password_form_view._password_input.setText("GitLab!Secret#2026")
    win._password_form_view._save()

    # 6. Routed to All Passwords (detail view opened for newly saved account), copyable & revealable
    assert win._pages.currentWidget() is win._password_list_view
    assert win._password_list_view._table.rowCount() == 1
    assert win._password_list_view._table.columnCount() == 4
    from PySide6.QtCore import Qt
    tbl_layout = win._password_list_view._table_page.layout()
    assert tbl_layout is not None
    btn_idx = tbl_layout.indexOf(win._password_list_view._btn_add)
    assert btn_idx > tbl_layout.indexOf(win._password_list_view._table)
    assert tbl_layout.itemAt(btn_idx).alignment() & Qt.AlignmentFlag.AlignHCenter
    win._password_list_view._copy_password()
    assert clipboard_backend.get_text() == "GitLab!Secret#2026"

    # Navigating to All Passwords / Favorites shows listing only (no preview)
    win.navigate_to("all")
    assert win._password_list_view._view_stack.currentWidget() is win._password_list_view._list_page
    win._password_list_view._table.selectRow(0)
    win._password_list_view._open_selected_detail()
    assert win._password_list_view._view_stack.currentWidget() is win._password_list_view._detail_page
    win._password_list_view._toggle_reveal()
    assert win._password_list_view._detail_pwd.text() == "GitLab!Secret#2026"
    win._password_list_view._toggle_reveal()
    assert win._password_list_view._detail_pwd.text() == "••••••••••••"
    win._password_list_view._back_to_list()
    assert win._password_list_view._view_stack.currentWidget() is win._password_list_view._list_page
    win.navigate_to("favorites")
    assert win._password_list_view._view_stack.currentWidget() is win._password_list_view._list_page

    # 7. Manual lock clears clipboard and returns to UnlockVaultView
    win.lock_vault("manual")
    assert not win.auth.is_unlocked
    assert clipboard_backend.get_text() == ""
    assert win._root_stack.currentWidget() is win._unlock_vault_view

    # 8. Unlock again with Master Password
    win._unlock_vault_view._pwd_input.setText(STRONG_MASTER_PWD)
    win._unlock_vault_view._attempt_unlock()
    assert win.auth.is_unlocked
    assert win.service is not None
    assert win.service.list_accounts()[0].title == "GitLab"

    # 9. Navigate every sidebar screen + toggle light/dark theme
    for nav_key in (
        "dashboard",
        "all",
        "favorites",
        "categories",
        "generator",
        "backup",
        "security",
        "account",
        "settings",
        "about",
    ):
        win.navigate_to(nav_key)
    from PySide6.QtWidgets import QPushButton
    assert not any("import" in b.text().lower() for b in win._security_view.findChildren(QPushButton))
    win.apply_theme("light")
    win.apply_theme("dark")

    # 10. Sign Out returns to AccountLoginView, then unlock directly with Master Password only
    win.sign_out()
    _flush_qt_events()
    assert win.auth is None
    assert win._root_stack.currentWidget() is win._account_login_view

    win._account_login_view._email_input.setText("alex@example.com")
    # Account password must NOT unlock the vault
    win._account_login_view._pwd_input.setText(STRONG_ACCOUNT_PWD)
    win._account_login_view._attempt_sign_in()
    assert win.auth is None
    assert win._account_login_view._error_lbl.isVisible()

    # Correct Master Password unlocks directly
    win._account_login_view._pwd_input.setText(STRONG_MASTER_PWD)
    win._account_login_view._attempt_sign_in()
    assert win.auth is not None and win.auth.is_unlocked

    # 11. Test DeleteAccountDialog with mandatory verified backup download before deletion
    exported_backup = tmp_path / "deleted_account_backup.ckbak"
    assert win._active_profile is not None
    dlg = DeleteAccountDialog(win.accounts, win._active_profile, win.auth, win)

    # Step 1: Option A (backup) is selected by default -> Continue disabled until backup succeeds
    assert dlg._radio_backup.isChecked()
    assert not dlg._btn_next.isEnabled()

    # Simulate cancelling file save dialog -> still cannot continue
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: ("", ""))
    dlg._acct_pwd.setText(STRONG_ACCOUNT_PWD)
    dlg._download_backup()
    assert not dlg._btn_next.isEnabled()

    # Simulate choosing destination file -> backup created & verified -> Continue enabled
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **kw: (str(exported_backup), ""))
    dlg._download_backup()
    assert exported_backup.exists()
    assert dlg._btn_next.isEnabled()
    assert inspect_backup(exported_backup).account_count == 1

    # Proceed to Step 2 and confirm permanent deletion
    dlg._go_to_step2()
    assert not dlg._btn_delete_final.isEnabled()
    dlg._confirm_text.setText("DELETE")
    assert dlg._btn_delete_final.isEnabled()
    dlg._execute_deletion()
    assert dlg.account_deleted
    dlg.close()
    dlg.deleteLater()

    win._on_account_deleted()
    assert not win.accounts.has_accounts()
    assert win._root_stack.currentWidget() is win._welcome_view
    win.close()
    _flush_qt_events()

    # Verify exported backup can be restored cleanly after account deletion
    restored_dir = tmp_path / "post_delete_restore"
    res = restore_encrypted_backup(
        exported_backup,
        STRONG_ACCOUNT_PWD,
        restored_dir,
        new_master_password=STRONG_MASTER_PWD_2,
        overwrite=False,
    )
    assert res.restored_accounts == 1


def test_edit_and_delete_without_repeated_master_password(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtWidgets import QMessageBox

    data_dir = tmp_path / "edit_delete_ui"
    win = MainWindow(
        data_dir=data_dir,
        clipboard=SecureClipboardManager(backend=InMemoryClipboardBackend()),
        kdf_params=TEST_ARGON2_PARAMS,
    )
    qtbot.addWidget(win)
    profile = win.accounts.register_account(
        "Vault User", "vault@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    win._on_account_authenticated(profile)
    assert win.auth is not None and win.service is not None
    win.auth.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    win._on_vault_unlocked()

    acc1 = win.service.add_account(
        title="Cloud", website_name="Cloud", username="vault@example.com", password="Cloud!Secret#1"
    )
    acc2 = win.service.add_account(
        title="Notes", website_name="Notes", username="notes@example.com", password="Notes!Secret#2"
    )
    win.navigate_to("all")
    _flush_qt_events()

    # 1. Edit opens and saves directly without Master Password prompt
    win.open_edit_password(acc1.id)
    assert win._pages.currentWidget() is win._password_form_view
    win._password_form_view._title_input.setText("Cloud Updated")
    win._password_form_view._site_name_input.setText("Cloud App")
    win._password_form_view._username_input.setText("new@example.com")
    win._password_form_view._password_input.setText("Cloud!Updated#2")
    win._password_form_view._save()
    updated = win.service.get_account(acc1.id)
    assert updated.title == "Cloud Updated"
    assert updated.website_name == "Cloud App"
    assert updated.username == "new@example.com"
    assert updated.password == "Cloud!Updated#2"

    # 2. Delete confirmation dialog still protects against accidental deletion
    win.navigate_to("all")
    win._password_list_view.select_account(acc1.id)
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.No)
    win._password_list_view._delete_selected()
    assert len(win.service.list_accounts()) == 2

    # 3. Confirming Delete removes only the selected entry without Master Password prompt
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
    win._password_list_view._delete_selected()
    remaining = win.service.list_accounts()
    assert len(remaining) == 1
    assert remaining[0].id == acc2.id

    # 4. Locking still requires correct Master Password to unlock
    win.lock_vault("manual")
    assert not win.auth.is_unlocked
    win._unlock_vault_view._pwd_input.setText("Wrong!Master#1")
    win._unlock_vault_view._attempt_unlock()
    assert not win.auth.is_unlocked
    win._unlock_vault_view._pwd_input.setText(STRONG_MASTER_PWD)
    win._unlock_vault_view._attempt_unlock()
    assert win.auth.is_unlocked

    win.close()
    _flush_qt_events()


def test_multiple_application_launches_on_same_account_and_vault(
    qtbot: QtBot, tmp_path: Path
) -> None:
    data_dir = tmp_path / "multi_launch"
    win1 = MainWindow(data_dir=data_dir, clipboard=SecureClipboardManager(), kdf_params=TEST_ARGON2_PARAMS)
    qtbot.addWidget(win1)
    profile = win1.accounts.register_account("Ops User", "ops@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD)
    win1._on_account_authenticated(profile)
    assert win1.auth is not None and win1.service is not None
    win1.auth.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    win1.service.add_account(title="Docker", website_name="Docker", username="ops", password="Docker!Pass#1")
    win1.close()
    _flush_qt_events()

    # Second launch opens directly on UnlockVaultView (Master Password only, no Account Password)
    win2 = MainWindow(data_dir=data_dir, clipboard=SecureClipboardManager(), kdf_params=TEST_ARGON2_PARAMS)
    qtbot.addWidget(win2)
    assert win2._root_stack.currentWidget() is win2._unlock_vault_view
    from PySide6.QtWidgets import QPushButton
    assert not any("delete" in b.text().lower() for b in win2._unlock_vault_view.findChildren(QPushButton))
    assert not any("delete" in b.text().lower() for b in win2._account_login_view.findChildren(QPushButton))

    # Incorrect Master Password (and Account Password) must NOT unlock
    win2._unlock_vault_view._pwd_input.setText("Wrong!Master#1")
    win2._unlock_vault_view._attempt_unlock()
    assert win2.auth is not None and not win2.auth.is_unlocked
    assert not win2._unlock_vault_view._error_lbl.isHidden()
    assert "Incorrect Master Password" in win2._unlock_vault_view._error_lbl.text()

    win2._unlock_vault_view._pwd_input.setText(STRONG_ACCOUNT_PWD)
    win2._unlock_vault_view._attempt_unlock()
    assert not win2.auth.is_unlocked

    # Correct Master Password unlocks persisted vault
    win2._unlock_vault_view._pwd_input.setText(STRONG_MASTER_PWD)
    win2._unlock_vault_view._attempt_unlock()
    assert win2.auth is not None and win2.auth.is_unlocked
    assert win2.service is not None and len(win2.service.list_accounts()) == 1
    assert win2.service.list_accounts()[0].title == "Docker"

    # Lock and unlock again with Master Password
    win2.lock_vault("manual")
    assert not win2.auth.is_unlocked
    assert win2._root_stack.currentWidget() is win2._unlock_vault_view
    win2._unlock_vault_view._pwd_input.setText(STRONG_MASTER_PWD)
    win2._unlock_vault_view._attempt_unlock()
    assert win2.auth.is_unlocked

    win2.close()
    _flush_qt_events()


def test_sorting_all_passwords_favorites_and_categories(
    qtbot: QtBot, tmp_path: Path
) -> None:
    from src.core.database import AccountRecord
    from src.core.password_manager import sort_accounts

    # Unit check: sort_accounts handles case-insensitivity, missing names, and invalid timestamps safely
    r1 = AccountRecord(1, "zeta", "", "", "u1", "p1", "", None, "", False, "2026-01-01T00:00:00+00:00", "2026-01-02T00:00:00+00:00")
    r2 = AccountRecord(2, "Alpha", "", "", "u2", "p2", "", None, "", False, "2026-01-03T00:00:00+00:00", "invalid-ts")
    r3 = AccountRecord(3, "", "", "", "u3", "p3", "", None, "", False, "2026-01-02T00:00:00+00:00", "2026-01-05T00:00:00+00:00")
    assert [r.id for r in sort_accounts([r1, r2, r3], "title ASC")] == [3, 2, 1]
    assert [r.id for r in sort_accounts([r1, r2, r3], "title DESC")] == [1, 2, 3]
    assert [r.id for r in sort_accounts([r1, r2, r3], "updated_at ASC")] == [2, 1, 3]
    assert [r.id for r in sort_accounts([r1, r2, r3], "updated_at DESC")] == [3, 1, 2]

    win = MainWindow(
        data_dir=tmp_path / "sort_ui",
        clipboard=SecureClipboardManager(backend=InMemoryClipboardBackend()),
        kdf_params=TEST_ARGON2_PARAMS,
    )
    qtbot.addWidget(win)
    profile = win.accounts.register_account(
        "Sort User", "sort@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    win._on_account_authenticated(profile)
    assert win.auth is not None and win.service is not None
    win.auth.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    win._on_vault_unlocked()

    cat = win.service.create_category("Projects")
    # Empty sections do not error when sorting
    win.navigate_to("all")
    for idx in range(4):
        win._password_list_view._sort_combo.setCurrentIndex(idx)
    assert win._password_list_view._table.rowCount() == 0

    a_beta = win.service.add_account(title="beta", website_name="beta", username="u1", password="Password!Beta1", category_id=cat.id, is_favorite=True)
    a_alpha = win.service.add_account(title="Alpha", website_name="Alpha", username="u2", password="Password!Alpha2", category_id=cat.id, is_favorite=True)
    a_gamma = win.service.add_account(title="Gamma", website_name="Gamma", username="u3", password="Password!Gamma3", category_id=cat.id, is_favorite=False)

    # Set distinct updated_at timestamps directly in DB to verify Date Modified vs Created
    db = win.auth.get_database()
    db._require_conn().execute("UPDATE accounts SET updated_at = '2026-01-01T10:00:00+00:00' WHERE id = ?", (a_alpha.id,))
    db._require_conn().execute("UPDATE accounts SET updated_at = '2026-01-03T10:00:00+00:00' WHERE id = ?", (a_beta.id,))
    db._require_conn().execute("UPDATE accounts SET updated_at = '2026-01-02T10:00:00+00:00' WHERE id = ?", (a_gamma.id,))
    db._require_conn().commit()

    def _table_titles(tbl) -> list[str]:
        return [tbl.item(r, 0).text().lstrip("★ ") for r in range(tbl.rowCount())]

    def _select_sort(combo, key: str) -> None:
        combo.setCurrentIndex(combo.findData(key))

    # 1. All Passwords: all 4 sort options
    win.navigate_to("all")
    _select_sort(win._password_list_view._sort_combo, "title ASC")
    assert _table_titles(win._password_list_view._table) == ["Alpha", "beta", "Gamma"]
    _select_sort(win._password_list_view._sort_combo, "title DESC")
    assert _table_titles(win._password_list_view._table) == ["Gamma", "beta", "Alpha"]
    _select_sort(win._password_list_view._sort_combo, "updated_at ASC")
    assert _table_titles(win._password_list_view._table) == ["Alpha", "Gamma", "beta"]
    _select_sort(win._password_list_view._sort_combo, "updated_at DESC")
    assert _table_titles(win._password_list_view._table) == ["beta", "Gamma", "Alpha"]

    # 2. Favorites: independent sort preference and all 4 sort options
    win.navigate_to("favorites")
    _select_sort(win._password_list_view._sort_combo, "title ASC")
    assert _table_titles(win._password_list_view._table) == ["Alpha", "beta"]
    _select_sort(win._password_list_view._sort_combo, "title DESC")
    assert _table_titles(win._password_list_view._table) == ["beta", "Alpha"]
    _select_sort(win._password_list_view._sort_combo, "updated_at ASC")
    assert _table_titles(win._password_list_view._table) == ["Alpha", "beta"]
    _select_sort(win._password_list_view._sort_combo, "updated_at DESC")
    assert _table_titles(win._password_list_view._table) == ["beta", "Alpha"]

    # Verify All Passwords kept its own sort selection
    _select_sort(win._password_list_view._sort_combo, "title ASC")
    win.navigate_to("all")
    assert win._password_list_view._sort_combo.currentData() == "updated_at DESC"

    # 3. Categories: all 4 sort options inside selected category
    win.navigate_to("categories")
    win._categories_view._enter_category(cat.id, cat.name)
    _select_sort(win._categories_view._pw_sort, "title ASC")
    assert _table_titles(win._categories_view._pw_table) == ["Alpha", "beta", "Gamma"]
    _select_sort(win._categories_view._pw_sort, "title DESC")
    assert _table_titles(win._categories_view._pw_table) == ["Gamma", "beta", "Alpha"]
    _select_sort(win._categories_view._pw_sort, "updated_at ASC")
    assert _table_titles(win._categories_view._pw_table) == ["Alpha", "Gamma", "beta"]
    _select_sort(win._categories_view._pw_sort, "updated_at DESC")
    assert _table_titles(win._categories_view._pw_table) == ["beta", "Gamma", "Alpha"]

    win.close()
    _flush_qt_events()
