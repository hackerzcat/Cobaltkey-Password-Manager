"""Tests for legacy `passwords.db` detection and authorized migration."""

from __future__ import annotations

import base64
import hashlib
import os
import sqlite3
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

from src.core.authentication import VaultAuthManager
from src.core.exceptions import AuthenticationError, MigrationError
from src.core.migration import detect_legacy_database, migrate_legacy_database
from src.core.password_manager import PasswordManagerService


def _create_legacy_db(path: Path, master_pwd: str, entries: list[tuple[str, str, str]]) -> None:
    salt = os.urandom(16)
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=390000)
    key = base64.urlsafe_b64encode(kdf.derive(master_pwd.encode("utf-8")))
    fernet = Fernet(key)

    conn = sqlite3.connect(str(path))
    conn.execute(
        """
        CREATE TABLE passwords (
            username TEXT NOT NULL,
            website TEXT NOT NULL,
            password BLOB NOT NULL,
            PRIMARY KEY(username, website)
        )
        """
    )
    conn.execute("CREATE TABLE master (id INTEGER PRIMARY KEY, password BLOB, salt BLOB)")
    conn.execute(
        "INSERT INTO master (id, password, salt) VALUES (1, ?, ?)",
        (fernet.encrypt(master_pwd.encode("utf-8")), salt),
    )
    for username, website, pwd in entries:
        conn.execute(
            "INSERT INTO passwords (username, website, password) VALUES (?, ?, ?)",
            (username, website, fernet.encrypt(pwd.encode("utf-8"))),
        )
    conn.commit()
    conn.close()


def test_legacy_migration_workflow_and_original_preservation(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, svc = unlocked_vault
    legacy_path = tmp_path / "passwords.db"
    legacy_pwd = "OldMaster!99"
    entries = [
        ("alice@gmail.com", "https://mail.google.com", "Gmail!Pass1"),
        ("bob_dev", "GitHub", "GitHub!Pass2"),
    ]
    _create_legacy_db(legacy_path, legacy_pwd, entries)
    original_sha = hashlib.sha256(legacy_path.read_bytes()).hexdigest()

    info = detect_legacy_database(legacy_path)
    assert info is not None
    assert info.record_count == 2
    assert info.has_master is True

    # Requires explicit user authorization
    with pytest.raises(MigrationError):
        migrate_legacy_database(
            legacy_db_path=legacy_path,
            legacy_master_password=legacy_pwd,
            service=svc,
            authorized=False,
        )

    # Wrong legacy password rejected
    with pytest.raises(AuthenticationError):
        migrate_legacy_database(
            legacy_db_path=legacy_path,
            legacy_master_password="WrongOldPassword!",
            service=svc,
            authorized=True,
        )

    # Authorized migration succeeds
    backup_dir = tmp_path / "migration_backups"
    report = migrate_legacy_database(
        legacy_db_path=legacy_path,
        legacy_master_password=legacy_pwd,
        service=svc,
        authorized=True,
        safety_backup_dir=backup_dir,
    )
    assert report.success is True
    assert report.total_found == 2
    assert report.migrated_count == 2
    assert report.skipped_count == 0
    assert report.failed_count == 0
    assert report.safety_backup_path is not None and report.safety_backup_path.exists()

    # Original file is completely untouched
    assert hashlib.sha256(legacy_path.read_bytes()).hexdigest() == original_sha

    # Accounts exist inside the new SQLCipher vault
    migrated_accounts = svc.list_accounts()
    assert len(migrated_accounts) == 2
    assert {a.password for a in migrated_accounts} == {"Gmail!Pass1", "GitHub!Pass2"}

    # Re-running skips duplicates cleanly
    report2 = migrate_legacy_database(
        legacy_db_path=legacy_path,
        legacy_master_password=legacy_pwd,
        service=svc,
        authorized=True,
    )
    assert report2.migrated_count == 0
    assert report2.skipped_count == 2
