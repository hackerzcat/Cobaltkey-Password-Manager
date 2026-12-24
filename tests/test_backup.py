"""Tests for SQLCipher-encrypted backup creation, integrity checking, and restore."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from src.core.authentication import VaultAuthManager
from src.core.backup import create_encrypted_backup, inspect_backup, restore_encrypted_backup
from src.core.exceptions import (
    AuthenticationError,
    BackupError,
    PasswordSeparationError,
    VaultAlreadyExistsError,
)
from src.core.password_manager import PasswordManagerService
from tests.conftest import (
    STRONG_ACCOUNT_PWD,
    STRONG_MASTER_PWD,
    STRONG_MASTER_PWD_2,
    TEST_ARGON2_PARAMS,
)


def test_encrypted_backup_creation_and_restoration(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, svc = unlocked_vault
    svc.add_account(
        title="Cloudflare",
        website_name="Cloudflare",
        website_url="https://dash.cloudflare.com",
        username="ops@example.com",
        password="CF!SuperSecret#Password2026",
        notes="API recovery info",
    )

    backup_file = tmp_path / "backups" / "my_vault.ckbak"
    # Using Master Password as backup password must be rejected
    with pytest.raises(PasswordSeparationError):
        create_encrypted_backup(auth, STRONG_MASTER_PWD, backup_file)

    info = create_encrypted_backup(
        auth,
        STRONG_ACCOUNT_PWD,
        backup_file,
        account_name="Alex Morgan",
        account_email="alex@example.com",
    )
    assert backup_file.exists()
    assert info.format_version == 2
    assert info.account_count == 1
    assert info.account_email == "alex@example.com"

    # Confirm archive does NOT contain plaintext SQLite or plaintext credentials
    raw_zip = backup_file.read_bytes()
    assert b"CF!SuperSecret#Password2026" not in raw_zip
    assert b"ops@example.com" not in raw_zip
    assert STRONG_ACCOUNT_PWD.encode() not in raw_zip
    assert STRONG_MASTER_PWD.encode() not in raw_zip

    with zipfile.ZipFile(backup_file, "r") as zf:
        db_bytes = zf.read("vault.db")
        assert not db_bytes.startswith(b"SQLite format 3\x00")
        assert b"CF!SuperSecret#Password2026" not in db_bytes

    inspected = inspect_backup(backup_file)
    assert inspected.db_sha256 == info.db_sha256

    # Restore into a brand new directory with a distinct Master Password
    restore_dir = tmp_path / "restored_vault"
    with pytest.raises(PasswordSeparationError):
        restore_encrypted_backup(
            backup_file,
            STRONG_ACCOUNT_PWD,
            restore_dir,
            new_master_password=STRONG_ACCOUNT_PWD,
            overwrite=False,
        )

    result = restore_encrypted_backup(
        backup_file,
        STRONG_ACCOUNT_PWD,
        restore_dir,
        new_master_password=STRONG_MASTER_PWD_2,
        overwrite=False,
    )
    assert result.restored_accounts == 1

    # Verify restored vault opens with new Master Password (NOT backup password) and preserves data
    restored_auth = VaultAuthManager(restore_dir, kdf_params=TEST_ARGON2_PARAMS)
    with pytest.raises(AuthenticationError):
        restored_auth.unlock_vault(STRONG_ACCOUNT_PWD)

    restored_auth.unlock_vault(STRONG_MASTER_PWD_2)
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
    svc.add_account(title="Email", website_name="Email", username="me@x.com", password="Email!Password1")
    backup_file = tmp_path / "vault.ckbak"

    create_encrypted_backup(auth, STRONG_ACCOUNT_PWD, backup_file)

    # Wrong backup password on restore
    fresh_dir = tmp_path / "fresh"
    with pytest.raises(AuthenticationError):
        restore_encrypted_backup(
            backup_file,
            "WrongPassword!1",
            fresh_dir,
            new_master_password=STRONG_MASTER_PWD_2,
            overwrite=False,
        )

    # Prevent accidental overwrite of existing vault
    with pytest.raises(VaultAlreadyExistsError):
        restore_encrypted_backup(
            backup_file,
            STRONG_ACCOUNT_PWD,
            auth.data_dir,
            new_master_password=STRONG_MASTER_PWD_2,
            overwrite=False,
        )


def test_backup_detects_tampering(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, _ = unlocked_vault
    backup_file = tmp_path / "tamper.ckbak"
    create_encrypted_backup(auth, STRONG_ACCOUNT_PWD, backup_file)

    # Rewrite vault.db entry inside ZIP with altered byte
    tampered_zip = tmp_path / "tampered.ckbak"
    with zipfile.ZipFile(backup_file, "r") as zin, zipfile.ZipFile(tampered_zip, "w") as zout:
        manifest = zin.read("manifest.json")
        db_data = bytearray(zin.read("vault.db"))
        db_data[-10] ^= 0xFF
        zout.writestr("vault.db", bytes(db_data))
        zout.writestr("manifest.json", manifest)

    with pytest.raises(BackupError, match="checksum"):
        inspect_backup(tampered_zip)


def test_legacy_v1_pmbak_backward_compatibility(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    """Verify legacy format_version=1 `.pmbak` archives still inspect and restore cleanly."""
    auth, svc = unlocked_vault
    svc.add_account(title="LegacySite", website_name="LegacySite", username="olduser", password="Legacy!Password#1")

    # Create a v2 backup and downgrade manifest to v1 layout to simulate an older .pmbak file
    v2_path = tmp_path / "v2.ckbak"
    create_encrypted_backup(auth, STRONG_MASTER_PWD_2, v2_path)
    legacy_pmbak = tmp_path / "legacy_v1.pmbak"
    with zipfile.ZipFile(v2_path, "r") as zin, zipfile.ZipFile(legacy_pmbak, "w") as zout:
        manifest = json.loads(zin.read("manifest.json").decode("utf-8"))
        manifest["format_version"] = 1
        manifest.pop("app", None)
        manifest.pop("account_name", None)
        manifest.pop("account_email", None)
        zout.writestr("vault.db", zin.read("vault.db"))
        zout.writestr("manifest.json", json.dumps(manifest))

    info = inspect_backup(legacy_pmbak)
    assert info.format_version == 1

    restore_dir = tmp_path / "legacy_restored"
    result = restore_encrypted_backup(legacy_pmbak, STRONG_MASTER_PWD_2, restore_dir, overwrite=False)
    assert result.restored_accounts == 1

    restored_auth = VaultAuthManager(restore_dir, kdf_params=TEST_ARGON2_PARAMS)
    restored_auth.unlock_vault(STRONG_MASTER_PWD_2)
    assert PasswordManagerService(restored_auth).list_accounts()[0].title == "LegacySite"
    restored_auth.lock()


def test_backup_dialog_default_directory_and_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from PySide6.QtCore import QStandardPaths
    from src.utils.paths import get_user_backup_dialog_dir

    fake_home = tmp_path / "home"
    fake_dl = fake_home / "Downloads"
    fake_docs = fake_home / "Documents"
    fake_dl.mkdir(parents=True)
    fake_docs.mkdir(parents=True)

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.setattr(QStandardPaths, "writableLocation", lambda loc: "")

    # Prefers Downloads when present
    assert get_user_backup_dialog_dir() == fake_dl

    # Falls back to Documents when Downloads is unavailable
    fake_dl.rmdir()
    assert get_user_backup_dialog_dir() == fake_docs

    # Falls back to Home when neither Downloads nor Documents exist
    fake_docs.rmdir()
    assert get_user_backup_dialog_dir() == fake_home
