"""Tests for master password creation, login, locking, restart persistence, and key rotation."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from src.core.authentication import VaultAuthManager
from src.core.exceptions import (
    AuthenticationError,
    ValidationError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
    VaultLockedError,
    VaultNotInitializedError,
    WeakPasswordError,
)
from src.core.password_manager import PasswordManagerService
from tests.conftest import STRONG_MASTER_PWD, STRONG_MASTER_PWD_2, TEST_ARGON2_PARAMS


def test_first_time_vault_creation_and_duplicate_guard(auth_manager: VaultAuthManager) -> None:
    assert not auth_manager.vault_exists()
    db = auth_manager.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    assert db.is_open
    assert auth_manager.is_unlocked
    assert auth_manager.vault_exists()
    assert auth_manager.is_vault_complete()

    with pytest.raises(VaultAlreadyExistsError):
        auth_manager.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)


def test_master_password_validation_and_confirmation(auth_manager: VaultAuthManager) -> None:
    with pytest.raises(ValidationError):
        auth_manager.create_vault(STRONG_MASTER_PWD, "Mismatch!1234")

    for bad_pwd in ["short", "alllowercase1!", "ALLUPPERCASE1!", "NoDigitsHere!!", "NoSpecial1234", "Password123!"]:
        with pytest.raises(WeakPasswordError):
            auth_manager.create_vault(bad_pwd, bad_pwd)


def test_login_success_and_wrong_password_rejection(
    vault_dir: Path, auth_manager: VaultAuthManager
) -> None:
    auth_manager.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    auth_manager.lock()
    assert not auth_manager.is_unlocked

    with pytest.raises(AuthenticationError):
        auth_manager.unlock_vault("Wrong!Master#Password1")

    db = auth_manager.unlock_vault(STRONG_MASTER_PWD)
    assert db.is_open


def test_failed_login_cooldown(auth_manager: VaultAuthManager) -> None:
    auth_manager.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    auth_manager.lock()

    for _ in range(5):
        with pytest.raises(AuthenticationError):
            auth_manager.unlock_vault("Wrong!Master#Password1")

    with pytest.raises(AuthenticationError, match="wait"):
        auth_manager.unlock_vault(STRONG_MASTER_PWD)


def test_manual_and_automatic_vault_locking(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, service = unlocked_vault
    acc = service.add_account(title="GitHub", website_name="GitHub", username="alice", password="Secret!Password9")
    assert acc.id > 0

    auth.lock(reason="manual")
    assert not auth.is_unlocked
    with pytest.raises(VaultLockedError):
        service.list_accounts()

    auth.unlock_vault(STRONG_MASTER_PWD)
    auth.auto_lock_seconds = 1
    auth._last_activity = time.monotonic() - 5  # simulate 5s idle
    assert auth.check_auto_lock() is True
    assert not auth.is_unlocked


def test_persistence_across_application_restart(vault_dir: Path) -> None:
    mgr1 = VaultAuthManager(vault_dir, kdf_params=TEST_ARGON2_PARAMS)
    mgr1.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    svc1 = PasswordManagerService(mgr1)
    saved = svc1.add_account(
        title="Proton",
        website_name="Proton Mail",
        website_url="https://mail.proton.me",
        username="alice@proton.me",
        password="Pr0ton!Secret#Password",
        notes="Recovery note",
        is_favorite=True,
    )
    mgr1.lock(reason="restart")

    # Simulate fresh process / second VaultAuthManager
    mgr2 = VaultAuthManager(vault_dir, kdf_params=TEST_ARGON2_PARAMS)
    mgr2.unlock_vault(STRONG_MASTER_PWD)
    svc2 = PasswordManagerService(mgr2)
    loaded = svc2.get_account(saved.id)
    assert loaded.title == "Proton"
    assert loaded.password == "Pr0ton!Secret#Password"
    assert loaded.notes == "Recovery note"
    assert loaded.is_favorite is True
    mgr2.lock()


def test_master_password_change_and_key_rotation(
    vault_dir: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, service = unlocked_vault
    acc = service.add_account(title="Bank", website_name="Bank", username="u1", password="Bank!Secret#1")
    old_meta = auth.get_metadata()

    with pytest.raises(AuthenticationError):
        auth.change_master_password("WrongCurrent!1", STRONG_MASTER_PWD_2, STRONG_MASTER_PWD_2)

    auth.change_master_password(STRONG_MASTER_PWD, STRONG_MASTER_PWD_2, STRONG_MASTER_PWD_2)
    new_meta = auth.get_metadata()
    assert new_meta.kdf_salt != old_meta.kdf_salt
    assert new_meta.verifier != old_meta.verifier
    auth.lock()

    # Old password must no longer unlock
    with pytest.raises(AuthenticationError):
        auth.unlock_vault(STRONG_MASTER_PWD)

    # New password unlocks and retains data
    auth.unlock_vault(STRONG_MASTER_PWD_2)
    assert service.get_account(acc.id).password == "Bank!Secret#1"


def test_missing_and_corrupted_metadata_and_db_handling(vault_dir: Path) -> None:
    mgr = VaultAuthManager(vault_dir, kdf_params=TEST_ARGON2_PARAMS)
    with pytest.raises(VaultNotInitializedError):
        mgr.unlock_vault(STRONG_MASTER_PWD)

    mgr.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    mgr.lock()

    # Corrupted metadata JSON
    meta_backup = mgr.meta_path.read_text(encoding="utf-8")
    mgr.meta_path.write_text("{corrupt json", encoding="utf-8")
    with pytest.raises(VaultCorruptedError):
        mgr.unlock_vault(STRONG_MASTER_PWD)

    # Missing metadata
    mgr.meta_path.unlink()
    with pytest.raises(VaultCorruptedError):
        mgr.unlock_vault(STRONG_MASTER_PWD)

    # Restore metadata, remove DB file
    mgr.meta_path.write_text(meta_backup, encoding="utf-8")
    data = json.loads(meta_backup)
    assert data["kdf"]["algorithm"] == "argon2id"
    mgr.db_path.unlink()
    with pytest.raises(VaultCorruptedError):
        mgr.unlock_vault(STRONG_MASTER_PWD)


def test_reauth_grant_single_use_and_bypass_prevention(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    from src.core.authentication import ReauthGrant

    auth, service = unlocked_vault
    acc = service.add_account(title="Email", website_name="Email", username="u@example.com", password="Mail!Password#1")

    # Wrong master password must be rejected and not issue a grant
    with pytest.raises(AuthenticationError):
        auth.authorize_sensitive_action("Wrong!Master#Pwd")

    # Forged grant must be rejected by require_reauth
    with pytest.raises(AuthenticationError):
        auth.require_reauth(reauth_grant=ReauthGrant(token="forged-token"))

    # Valid grant succeeds once and cannot be replayed
    grant = auth.authorize_sensitive_action(STRONG_MASTER_PWD)
    auth.require_reauth(reauth_grant=grant)
    with pytest.raises(AuthenticationError):
        auth.require_reauth(reauth_grant=grant)

    # Locking invalidates any unused grant
    unused_grant = auth.authorize_sensitive_action(STRONG_MASTER_PWD)
    auth.lock(reason="manual")
    auth.unlock_vault(STRONG_MASTER_PWD)
    with pytest.raises(AuthenticationError):
        auth.require_reauth(reauth_grant=unused_grant)

    # Editing and deleting saved entries work directly once vault is unlocked
    updated = service.update_account(
        acc.id,
        title="Email Work",
        website_name="Email",
        username="u@example.com",
        password="Mail!Password#1",
    )
    assert updated.title == "Email Work"
    service.delete_account(acc.id)
    assert len(service.list_accounts()) == 0
