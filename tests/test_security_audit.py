"""Security audit tests: no plaintext secrets in logs/files, offline guarantees."""

from __future__ import annotations

import logging
import socket
from pathlib import Path

import pytest

from src.core.accounts import AccountManager
from src.core.password_manager import PasswordManagerService
from src.utils.logging_config import configure_logging
from tests.conftest import STRONG_ACCOUNT_PWD, STRONG_MASTER_PWD, TEST_ARGON2_PARAMS


def test_no_plaintext_secrets_or_keys_on_disk_or_in_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Enforce 100% offline: block socket connections to verify zero network dependency
    def _deny_network(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise AssertionError("Offline password manager attempted a network connection!")

    monkeypatch.setattr(socket, "create_connection", _deny_network)

    data_dir = tmp_path / "secure_vault"
    log_file = configure_logging(data_dir, level=logging.DEBUG)

    accounts = AccountManager(data_dir, kdf_params=TEST_ARGON2_PARAMS)
    profile = accounts.register_account(
        "Audit User", "audit@example.org", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    mgr = accounts.create_vault_auth_manager(profile.account_id)
    mgr.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    svc = PasswordManagerService(mgr)

    secret_password = "TopSecret_Account_Password_9876!"
    secret_username = "hidden_audit_user@example.org"
    secret_notes = "Sensitive recovery phrase alpha-beta-gamma"

    svc.add_account(
        title="AuditTarget",
        website_name="AuditSite",
        website_url="https://audit.example.org",
        username=secret_username,
        password=secret_password,
        notes=secret_notes,
    )

    # Trigger an artificial log line containing a sensitive key=value pattern to verify filter
    logging.getLogger("cobaltkey.test").info(
        "Debug check password=%s account_password=%s", secret_password, STRONG_ACCOUNT_PWD
    )

    mgr.lock(reason="audit_check")

    # Flush logging handlers
    for handler in logging.getLogger("cobaltkey").handlers:
        handler.flush()

    log_text = log_file.read_text(encoding="utf-8")
    assert STRONG_ACCOUNT_PWD not in log_text
    assert STRONG_MASTER_PWD not in log_text
    assert secret_password not in log_text
    assert secret_username not in log_text
    assert secret_notes not in log_text

    # Scan every file created in data_dir for plaintext passwords or secrets
    for file_path in data_dir.rglob("*"):
        if file_path.is_file():
            raw = file_path.read_bytes()
            assert STRONG_ACCOUNT_PWD.encode() not in raw, f"Account password leaked in {file_path}"
            assert STRONG_MASTER_PWD.encode() not in raw, f"Master password leaked in {file_path}"
            assert secret_password.encode() not in raw, f"Secret leaked in {file_path}"
            assert secret_username.encode() not in raw, f"Username leaked in {file_path}"
            assert secret_notes.encode() not in raw, f"Notes leaked in {file_path}"
