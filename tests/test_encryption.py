"""Tests for Argon2id cryptography, SQLCipher verification, and tamper detection."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from src.core import database as db_module
from src.core.authentication import VaultAuthManager
from src.core.database import VaultDatabase
from src.core.encryption import (
    create_password_verifier,
    derive_database_key,
    generate_salt,
    verify_password_verifier,
)
from src.core.exceptions import AuthenticationError, CryptoDriverError, VaultCorruptedError
from src.core.password_manager import PasswordManagerService
from tests.conftest import STRONG_MASTER_PWD


def test_argon2id_verifier_and_independent_salts(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, _ = unlocked_vault
    meta = auth.get_metadata()
    assert meta.verifier.startswith("$argon2id$")

    # Extract verifier salt from PHC string: $argon2id$v=19$m=...,t=...,p=...$<b64salt>$<hash>
    parts = meta.verifier.split("$")
    assert len(parts) == 6
    verifier_salt_b64 = parts[4]
    import base64

    padded = verifier_salt_b64 + "=" * (-len(verifier_salt_b64) % 4)
    verifier_salt = base64.b64decode(padded)
    assert verifier_salt != meta.kdf_salt

    assert verify_password_verifier(meta.verifier, STRONG_MASTER_PWD) is True
    assert verify_password_verifier(meta.verifier, "WrongPassword!123") is False


def test_sqlcipher_active_and_database_not_plaintext_sqlite(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, service = unlocked_vault
    secret_pwd = "UltraSecretValue_XYZ_999!"
    service.add_account(
        title="SecretBank",
        website_name="SecretBank",
        website_url="https://secretbank.example",
        username="secret_user_abc",
        password=secret_pwd,
        notes="Confidential note 777",
    )
    db = auth.get_database()
    assert db.cipher_version != ""
    db_path = auth.db_path
    auth.lock()

    raw_bytes = db_path.read_bytes()
    assert not raw_bytes.startswith(b"SQLite format 3\x00")
    assert b"SecretBank" not in raw_bytes
    assert b"secret_user_abc" not in raw_bytes
    assert secret_pwd.encode() not in raw_bytes
    assert b"Confidential note 777" not in raw_bytes

    # Plain sqlite3 must NOT be able to read the file
    plain_conn = sqlite3.connect(str(db_path))
    try:
        with pytest.raises(sqlite3.DatabaseError):
            plain_conn.execute("SELECT * FROM sqlite_master").fetchall()
    finally:
        plain_conn.close()


def test_wrong_encryption_key_cannot_open_database(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, _ = unlocked_vault
    db_path = auth.db_path
    auth.lock()

    wrong_key = derive_database_key("Wrong!Key#1234", generate_salt())
    db = VaultDatabase(db_path)
    with pytest.raises((AuthenticationError, VaultCorruptedError)):
        db.open(wrong_key, create_if_missing=False)


def test_refuses_plain_sqlite_driver_without_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Simulate missing SQLCipher driver or plain sqlite3 impersonation
    monkeypatch.setattr(db_module, "sqlcipher", sqlite3)
    db = VaultDatabase(tmp_path / "should_fail.db")
    key = bytearray(b"a" * 32)
    with pytest.raises(CryptoDriverError):
        db.open(key, create_if_missing=True)


def test_database_tampering_detected_by_sqlcipher_hmac(
    unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    auth, service = unlocked_vault
    service.add_account(title="Site", website_name="Site", username="user", password="Password!123")
    db_path = auth.db_path
    auth.lock()

    # Flip a byte inside encrypted page 2 (or last page)
    buf = bytearray(db_path.read_bytes())
    buf[-64] ^= 0xFF
    db_path.write_bytes(bytes(buf))

    with pytest.raises((AuthenticationError, VaultCorruptedError)):
        auth.unlock_vault(STRONG_MASTER_PWD)


def test_verifier_rejects_non_argon2id_hash() -> None:
    with pytest.raises(VaultCorruptedError):
        verify_password_verifier("$2b$12$fakebcryptstring", "anything")
    assert verify_password_verifier(create_password_verifier("Abcdefg!1234"), "Abcdefg!1234")
