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

    # 5. Open Add Login screen and save an entry
    win.open_add_password()
    assert win._pages.currentWidget() is win._password_form_view
    win._password_form_view._title_input.setText("GitLab")
    win._password_form_view._site_name_input.setText("GitLab")
    win._password_form_view._site_url_input.setText("https://gitlab.com")
    win._password_form_view._username_input.setText("dev@gitlab.example")
    win._password_form_view._password_input.setText("GitLab!Secret#2026")
    win._password_form_view._save()

    # 6. Routed to All Passwords list and entry is selectable + copyable
    assert win._pages.currentWidget() is win._password_list_view
    assert win._password_list_view._table.rowCount() == 1
    win._password_list_view._copy_password()
    assert clipboard_backend.get_text() == "GitLab!Secret#2026"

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
    win.apply_theme("light")
    win.apply_theme("dark")

    # 10. Sign Out returns to AccountLoginView, then sign back in
    win.sign_out()
    _flush_qt_events()
    assert win.auth is None
    assert win._root_stack.currentWidget() is win._account_login_view

    win._account_login_view._email_input.setText("alex@example.com")
    win._account_login_view._pwd_input.setText(STRONG_ACCOUNT_PWD)
    win._account_login_view._attempt_sign_in()
    assert win._root_stack.currentWidget() is win._unlock_vault_view
    win._unlock_vault_view._pwd_input.setText(STRONG_MASTER_PWD)
    win._unlock_vault_view._attempt_unlock()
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


def test_master_password_verification_for_edit_and_delete(
    qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtWidgets import QDialog, QMessageBox
    from src.core.exceptions import AuthenticationError
    from src.ui.widgets import MasterPasswordDialog

    data_dir = tmp_path / "reauth_ui"
    win = MainWindow(
        data_dir=data_dir,
        clipboard=SecureClipboardManager(backend=InMemoryClipboardBackend()),
        kdf_params=TEST_ARGON2_PARAMS,
    )
    qtbot.addWidget(win)
    profile = win.accounts.register_account(
        "Reauth User", "reauth@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    win._on_account_authenticated(profile)
    assert win.auth is not None and win.service is not None
    win.auth.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    win._on_vault_unlocked()

    acc = win.service.add_account(
        title="Cloud", username="reauth@example.com", password="Cloud!Secret#1"
    )
    win.navigate_to("all")
    _flush_qt_events()

    # 1. Wrong password in MasterPasswordDialog -> blocks, shows error, clears input, allows retry
    dlg = MasterPasswordDialog(win.auth, action_description="edit 'Cloud'", parent=win)
    dlg.show()
    dlg._pwd_input.setText("Wrong!Master#1")
    dlg._verify()
    assert dlg.reauth_grant is None
    assert dlg._error_lbl.isVisible()
    assert dlg._pwd_input.text() == ""

    # Retry with correct password -> issues grant
    dlg._pwd_input.setText(STRONG_MASTER_PWD)
    dlg._verify()
    assert dlg.reauth_grant is not None
    assert dlg._pwd_input.text() == ""
    dlg.close()
    dlg.deleteLater()

    # 2. Cancel during Edit -> does NOT open PasswordFormView
    monkeypatch.setattr(MasterPasswordDialog, "request_grant", classmethod(lambda cls, *a, **kw: None))
    win.open_edit_password(acc.id)
    assert win._pages.currentWidget() is win._password_list_view

    # 3. Direct save without grant cannot bypass verification
    win._password_form_view._editing_account_id = acc.id
    win._password_form_view._reauth_grant = None
    with pytest.raises(AuthenticationError):
        win.service.update_account(
            acc.id, title="Bypass", username="reauth@example.com", password="Cloud!Secret#1"
        )

    # 4. Authorized Edit succeeds and persists
    monkeypatch.setattr(
        MasterPasswordDialog,
        "request_grant",
        classmethod(lambda cls, parent, auth, desc: auth.authorize_sensitive_action(STRONG_MASTER_PWD)),
    )
    win.open_edit_password(acc.id)
    assert win._pages.currentWidget() is win._password_form_view
    win._password_form_view._title_input.setText("Cloud Updated")
    win._password_form_view._save()
    assert win.service.get_account(acc.id).title == "Cloud Updated"

    # 5. Cancel during Delete -> does NOT delete
    monkeypatch.setattr(MasterPasswordDialog, "request_grant", classmethod(lambda cls, *a, **kw: None))
    win._password_list_view._delete_selected()
    assert len(win.service.list_accounts()) == 1

    # 6. Authorized Delete + QMessageBox.Yes -> deletes account
    monkeypatch.setattr(
        MasterPasswordDialog,
        "request_grant",
        classmethod(lambda cls, parent, auth, desc: auth.authorize_sensitive_action(STRONG_MASTER_PWD)),
    )
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **kw: QMessageBox.StandardButton.Yes)
    win._password_list_view._delete_selected()
    assert len(win.service.list_accounts()) == 0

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
    win1.service.add_account(title="Docker", username="ops", password="Docker!Pass#1")
    win1.close()
    _flush_qt_events()

    # Second launch opens on AccountLoginView, authenticates, then unlocks persisted vault
    win2 = MainWindow(data_dir=data_dir, clipboard=SecureClipboardManager(), kdf_params=TEST_ARGON2_PARAMS)
    qtbot.addWidget(win2)
    assert win2._root_stack.currentWidget() is win2._account_login_view
    win2._account_login_view._email_input.setText("ops@example.com")
    win2._account_login_view._pwd_input.setText(STRONG_ACCOUNT_PWD)
    win2._account_login_view._attempt_sign_in()
    assert win2._root_stack.currentWidget() is win2._unlock_vault_view
    win2._unlock_vault_view._pwd_input.setText(STRONG_MASTER_PWD)
    win2._unlock_vault_view._attempt_unlock()
    assert win2.auth is not None and win2.auth.is_unlocked
    assert win2.service is not None and len(win2.service.list_accounts()) == 1
    win2.close()
    _flush_qt_events()
