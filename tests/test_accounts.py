"""Tests for local account registration, authentication, password separation, and secure deletion."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core.accounts import AccountManager
from src.core.backup import create_encrypted_backup, restore_encrypted_backup
from src.core.exceptions import (
    AuthenticationError,
    DuplicateAccountError,
    PasswordSeparationError,
    ValidationError,
    WeakPasswordError,
)
from src.core.password_manager import PasswordManagerService
from tests.conftest import (
    STRONG_ACCOUNT_PWD,
    STRONG_ACCOUNT_PWD_2,
    STRONG_MASTER_PWD,
    STRONG_MASTER_PWD_2,
    TEST_ARGON2_PARAMS,
)


def test_account_registration_validation_and_duplicate_email(
    account_manager: AccountManager,
) -> None:
    profile = account_manager.register_account(
        "Alex Morgan",
        "Alex.Morgan@Example.COM",
        STRONG_ACCOUNT_PWD,
        STRONG_ACCOUNT_PWD,
    )
    assert profile.full_name == "Alex Morgan"
    assert profile.email == "alex.morgan@example.com"
    assert STRONG_ACCOUNT_PWD not in profile.password_verifier
    assert profile.password_verifier.startswith("$argon2id$")

    # Duplicate email (case-insensitive) must be rejected
    with pytest.raises(DuplicateAccountError):
        account_manager.register_account(
            "Other Name",
            "alex.morgan@example.com",
            STRONG_ACCOUNT_PWD,
            STRONG_ACCOUNT_PWD,
        )

    # Validation checks
    with pytest.raises(ValidationError):
        account_manager.register_account("A", "b@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD)
    with pytest.raises(ValidationError):
        account_manager.register_account("Valid Name", "not-an-email", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD)
    with pytest.raises(ValidationError):
        account_manager.register_account("Valid Name", "u@example.com", STRONG_ACCOUNT_PWD, "Mismatch!1")
    with pytest.raises(WeakPasswordError):
        account_manager.register_account("Valid Name", "u@example.com", "weak", "weak")


def test_account_login_and_persistent_brute_force_cooldown(tmp_path: Path) -> None:
    data_dir = tmp_path / "acct_data"
    mgr1 = AccountManager(data_dir, kdf_params=TEST_ARGON2_PARAMS)
    mgr1.register_account("Jordan Lee", "jordan@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD)

    signed = mgr1.authenticate("jordan@example.com", STRONG_ACCOUNT_PWD)
    assert signed.email == "jordan@example.com"

    # Trigger 5 failed attempts
    for _ in range(5):
        with pytest.raises(AuthenticationError):
            mgr1.authenticate("jordan@example.com", "Wrong!Account#1")

    # Persisted cooldown survives fresh AccountManager instance (app restart)
    mgr2 = AccountManager(data_dir, kdf_params=TEST_ARGON2_PARAMS)
    with pytest.raises(AuthenticationError, match="wait"):
        mgr2.authenticate("jordan@example.com", STRONG_ACCOUNT_PWD)


def test_account_password_and_master_password_must_be_distinct(
    account_manager: AccountManager,
) -> None:
    profile = account_manager.register_account(
        "Taylor Swift", "taylor@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    auth = account_manager.create_vault_auth_manager(profile.account_id)

    # Master Password matching Account Password must be rejected
    with pytest.raises(PasswordSeparationError):
        auth.create_vault(STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD)

    # Distinct Master Password succeeds
    auth.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)

    # Changing Master Password to equal Account Password must be rejected
    with pytest.raises(PasswordSeparationError):
        auth.change_master_password(STRONG_MASTER_PWD, STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD)

    # Changing Account Password to equal Master Password must be rejected
    with pytest.raises(PasswordSeparationError):
        account_manager.change_account_password(
            profile.account_id,
            STRONG_ACCOUNT_PWD,
            STRONG_MASTER_PWD,
            STRONG_MASTER_PWD,
            vault_auth=auth,
        )

    # Changing Account Password to another distinct strong password succeeds
    account_manager.change_account_password(
        profile.account_id,
        STRONG_ACCOUNT_PWD,
        STRONG_ACCOUNT_PWD_2,
        STRONG_ACCOUNT_PWD_2,
        vault_auth=auth,
    )
    assert account_manager.authenticate("taylor@example.com", STRONG_ACCOUNT_PWD_2).account_id == profile.account_id
    auth.lock()


def test_multi_account_isolation_and_deletion_with_backup(
    tmp_path: Path, account_manager: AccountManager
) -> None:
    p1 = account_manager.register_account("User One", "one@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD)
    p2 = account_manager.register_account("User Two", "two@example.com", STRONG_ACCOUNT_PWD_2, STRONG_ACCOUNT_PWD_2)

    auth1 = account_manager.create_vault_auth_manager(p1.account_id)
    auth1.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    svc1 = PasswordManagerService(auth1)
    svc1.add_account(title="User1Secret", website_name="User1Secret", username="u1", password="U1!Password#99")

    auth2 = account_manager.create_vault_auth_manager(p2.account_id)
    auth2.create_vault(STRONG_MASTER_PWD_2, STRONG_MASTER_PWD_2)
    svc2 = PasswordManagerService(auth2)
    svc2.add_account(title="User2Secret", website_name="User2Secret", username="u2", password="U2!Password#99")

    assert len(svc1.list_accounts()) == 1
    assert svc1.list_accounts()[0].title == "User1Secret"
    assert len(svc2.list_accounts()) == 1
    assert svc2.list_accounts()[0].title == "User2Secret"

    # Export verified backup for User One encrypted with Account Password (not Master Password)
    backup_file = tmp_path / "user1_export.ckbak"
    info = create_encrypted_backup(
        auth1,
        STRONG_ACCOUNT_PWD,
        backup_file,
        account_name=p1.full_name,
        account_email=p1.email,
    )
    assert info.account_count == 1
    assert backup_file.exists()

    # Wrong account password cannot delete account
    with pytest.raises(AuthenticationError):
        account_manager.delete_account(p1.account_id, "Wrong!Acct#Pass", vault_auth=auth1)
    assert account_manager.get_account(p1.account_id).email == "one@example.com"

    # Delete User One with correct Account Password
    vault1_dir = account_manager.get_vault_dir(p1.account_id)
    account_manager.delete_account(p1.account_id, STRONG_ACCOUNT_PWD, vault_auth=auth1)

    assert not vault1_dir.exists()
    assert account_manager.get_account_by_email("one@example.com") is None
    # User Two remains untouched
    assert account_manager.get_account_by_email("two@example.com") is not None
    assert svc2.list_accounts()[0].title == "User2Secret"
    auth2.lock()

    # Restore User One's backup into a brand-new account using Account Password + new Master Password
    p1_restored = account_manager.register_account(
        "User One Restored", "one@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    restored_auth = account_manager.create_vault_auth_manager(p1_restored.account_id)
    restore_encrypted_backup(
        backup_file,
        STRONG_ACCOUNT_PWD,
        restored_auth.data_dir,
        new_master_password=STRONG_MASTER_PWD_2,
        overwrite=True,
    )
    restored_auth.unlock_vault(STRONG_MASTER_PWD_2)
    restored_svc = PasswordManagerService(restored_auth)
    assert restored_svc.list_accounts()[0].password == "U1!Password#99"
    restored_auth.lock()


def test_prevent_saving_master_or_account_password_in_vault(
    account_manager: AccountManager,
) -> None:
    profile = account_manager.register_account(
        "Guard User", "guard@example.com", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    auth = account_manager.create_vault_auth_manager(profile.account_id)
    auth.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    svc = PasswordManagerService(auth)

    # Saving Master Password as a vault entry must be rejected
    with pytest.raises(PasswordSeparationError):
        svc.add_account(
            title="Self Master",
            website_name="Self Master",
            username="guard@example.com",
            password=STRONG_MASTER_PWD,
        )

    # Saving Account Password as a vault entry must be rejected
    with pytest.raises(PasswordSeparationError):
        svc.add_account(
            title="Self Account",
            website_name="Self Account",
            username="guard@example.com",
            password=STRONG_ACCOUNT_PWD,
        )
    assert len(svc.list_accounts()) == 0

    # Unrelated password is accepted
    saved = svc.add_account(
        title="GitHub",
        website_name="GitHub",
        username="guard@example.com",
        password="Unrelated!Vault#Password1",
    )
    assert len(svc.list_accounts()) == 1

    # Editing an existing entry to Master Password or Account Password is rejected
    with pytest.raises(PasswordSeparationError):
        svc.update_account(
            saved.id,
            title="GitHub",
            website_name="GitHub",
            username="guard@example.com",
            password=STRONG_MASTER_PWD,
        )
    with pytest.raises(PasswordSeparationError):
        svc.update_account(
            saved.id,
            title="GitHub",
            website_name="GitHub",
            username="guard@example.com",
            password=STRONG_ACCOUNT_PWD,
        )
    assert svc.get_account(saved.id).password == "Unrelated!Vault#Password1"

    # Normal lock/unlock still works
    auth.lock()
    auth.unlock_vault(STRONG_MASTER_PWD)
    assert auth.is_unlocked
    auth.lock()
