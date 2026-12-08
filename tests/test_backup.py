"""Tests for SQLCipher-encrypted backup creation, integrity checking, and restore."""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from src.core.authentication import VaultAuthManager
from src.core.backup import create_encrypted_backup, inspect_backup, restore_encrypted_backup
from src.core.exceptions import AuthenticationError, BackupError, VaultAlreadyExistsError
from src.core.password_manager import PasswordManagerService
from tests.conftest import STRONG_MASTER_PWD, TEST_ARGON2_PARAMS


def test_encrypted_backup_creation_and_restoration(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, svc = unlocked_vault
    svc.add_account(
        title="Cloudflare",
        website_url="https://dash.cloudflare.com",
        username="ops@example.com",
        password="CF!SuperSecret#Password2026",
        notes="API recovery info",
    )

    backup_file = tmp_path / "backups" / "my_vault.pmbak"
    info = create_encrypted_backup(auth, STRONG_MASTER_PWD, backup_file)
    assert backup_file.exists()
    assert info.account_count == 1

    # Confirm archive does NOT contain plaintext SQLite or plaintext credentials
    raw_zip = backup_file.read_bytes()
    assert b"CF!SuperSecret#Password2026" not in raw_zip
    assert b"ops@example.com" not in raw_zip

    with zipfile.ZipFile(backup_file, "r") as zf:
        db_bytes = zf.read("vault.db")
        assert not db_bytes.startswith(b"SQLite format 3\x00")
        assert b"CF!SuperSecret#Password2026" not in db_bytes

    inspected = inspect_backup(backup_file)
    assert inspected.db_sha256 == info.db_sha256

    # Restore into a brand new directory
    restore_dir = tmp_path / "restored_vault"
    result = restore_encrypted_backup(backup_file, STRONG_MASTER_PWD, restore_dir, overwrite=False)
    assert result.restored_accounts == 1

    # Verify restored vault opens with master password and preserves data
    restored_auth = VaultAuthManager(restore_dir, kdf_params=TEST_ARGON2_PARAMS)
    restored_auth.unlock_vault(STRONG_MASTER_PWD)
    restored_svc = PasswordManagerService(restored_auth)
    accounts = restored_svc.list_accounts()
    assert len(accounts) == 1
    assert accounts[0].password == "CF!SuperSecret#Password2026"
    assert accounts[0].notes == "API recovery info"
    restored_auth.lock()


def test_backup_rejects_wrong_password_and_prevents_accidental_overwrite(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, svc = unlocked_vault
    svc.add_account(title="Email", username="me@x.com", password="Email!Password1")
    backup_file = tmp_path / "vault.pmbak"

    with pytest.raises(AuthenticationError):
        create_encrypted_backup(auth, "WrongPassword!1", backup_file)

    create_encrypted_backup(auth, STRONG_MASTER_PWD, backup_file)

    # Wrong password on restore
    fresh_dir = tmp_path / "fresh"
    with pytest.raises(AuthenticationError):
        restore_encrypted_backup(backup_file, "WrongPassword!1", fresh_dir, overwrite=False)

    # Prevent accidental overwrite of existing vault
    with pytest.raises(VaultAlreadyExistsError):
        restore_encrypted_backup(backup_file, STRONG_MASTER_PWD, auth.data_dir, overwrite=False)


def test_backup_detects_tampering(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, _ = unlocked_vault
    backup_file = tmp_path / "tamper.pmbak"
    create_encrypted_backup(auth, STRONG_MASTER_PWD, backup_file)

    # Rewrite vault.db entry inside ZIP with altered byte
    tampered_zip = tmp_path / "tampered.pmbak"
    with zipfile.ZipFile(backup_file, "r") as zin, zipfile.ZipFile(tampered_zip, "w") as zout:
        manifest = zin.read("manifest.json")
        db_data = bytearray(zin.read("vault.db"))
        db_data[-10] ^= 0xFF
        zout.writestr("vault.db", bytes(db_data))
        zout.writestr("manifest.json", manifest)

    with pytest.raises(BackupError, match="checksum"):
        inspect_backup(tampered_zip)
