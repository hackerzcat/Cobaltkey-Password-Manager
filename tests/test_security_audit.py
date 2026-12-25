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


def test_opaque_filenames_concealment_attributes_and_platform_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import ctypes
    import platform
    from src.utils import paths

    # 1. Verify platform-specific concealed directories (mocked for macOS & Linux)
    monkeypatch.delenv("COBALTKEY_DATA_DIR", raising=False)
    monkeypatch.delenv("AEGISVAULT_DATA_DIR", raising=False)

    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "WinLocal"))
    assert paths.get_app_data_dir() == tmp_path / "WinLocal" / ".ckdata"

    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    assert paths.get_app_data_dir() == Path.home() / "Library" / "Application Support" / ".ckdata"

    monkeypatch.setattr(platform, "system", lambda: "Linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "XdgData"))
    assert paths.get_app_data_dir() == tmp_path / "XdgData" / ".ckdata"

    monkeypatch.undo()

    # 2. Verify opaque filenames and Windows hidden attribute on actual created vault
    data_dir = tmp_path / "concealed_vault"
    accounts = AccountManager(data_dir, kdf_params=TEST_ARGON2_PARAMS)
    profile = accounts.register_account(
        "Stealth User", "stealth@example.org", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    mgr = accounts.create_vault_auth_manager(profile.account_id)
    mgr.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    mgr.lock(reason="test_done")

    file_names = {p.name for p in data_dir.rglob("*") if p.is_file()}
    assert ".reg.dat" in file_names
    assert ".s0.dat" in file_names
    assert ".s0.idx" in file_names
    for obvious in ("accounts.json", "vault.db", "vault.meta.json", "passwords.db", "app.log"):
        assert obvious not in file_names

    if platform.system() == "Windows":
        FILE_ATTRIBUTE_HIDDEN = 0x02
        dir_attrs = ctypes.windll.kernel32.GetFileAttributesW(str(mgr.data_dir))
        assert dir_attrs != -1 and (dir_attrs & FILE_ATTRIBUTE_HIDDEN)


def test_safe_migration_from_legacy_layout_preserves_all_data(tmp_path: Path) -> None:
    from src.main import migrate_storage_layout

    legacy_dir = tmp_path / "CobaltKey"
    acct_id = "11111111-2222-3333-4444-555555555555"
    old_vault_dir = legacy_dir / "vaults" / acct_id
    old_vault_dir.mkdir(parents=True)

    # Create a real encrypted vault, then move to legacy filenames to simulate pre-Task-7 installation
    accounts_old = AccountManager(legacy_dir, kdf_params=TEST_ARGON2_PARAMS)
    profile = accounts_old.register_account(
        "Mig User", "mig@example.org", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    cur_vdir = legacy_dir / ".stores" / profile.account_id
    mgr_tmp = accounts_old.create_vault_auth_manager(profile.account_id)
    mgr_tmp.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    svc_tmp = PasswordManagerService(mgr_tmp)
    svc_tmp.add_account(title="MigratedLogin", website_name="MigratedLogin", username="mig_u", password="Mig!Password#1")
    mgr_tmp.lock(reason="prep_migration")

    (legacy_dir / ".reg.dat").replace(legacy_dir / "accounts.json")
    target_old_vdir = legacy_dir / "vaults" / profile.account_id
    target_old_vdir.mkdir(parents=True, exist_ok=True)
    (cur_vdir / ".s0.dat").replace(target_old_vdir / "vault.db")
    (cur_vdir / ".s0.idx").replace(target_old_vdir / "vault.meta.json")

    # Migrate to new concealed directory
    concealed_dir = tmp_path / ".ckdata"
    assert migrate_storage_layout(legacy_dir, concealed_dir) is True

    # Originals removed only after verification; new concealed vault unlocks & retains data
    assert not (legacy_dir / "accounts.json").exists()
    assert not (target_old_vdir / "vault.db").exists()

    accounts_new = AccountManager(concealed_dir, kdf_params=TEST_ARGON2_PARAMS)
    signed = accounts_new.authenticate("mig@example.org", STRONG_ACCOUNT_PWD)
    mgr_new = accounts_new.create_vault_auth_manager(signed.account_id)
    mgr_new.unlock_vault(STRONG_MASTER_PWD)
    svc_new = PasswordManagerService(mgr_new)
    items = svc_new.list_accounts()
    assert len(items) == 1
    assert items[0].title == "MigratedLogin"
    assert items[0].password == "Mig!Password#1"
    mgr_new.lock(reason="mig_verified")


def test_security_audit_path_traversal_and_zip_bomb_guards(tmp_path: Path) -> None:
    import zipfile
    from src.core import backup as backup_mod
    from src.core.exceptions import BackupError
    from src.utils.paths import get_account_vault_dir

    # 1. Path traversal in account_id must be rejected
    for bad_id in ("", ".", "..", "../escape", "a/b", "a\\b"):
        with pytest.raises(ValueError):
            get_account_vault_dir(tmp_path, bad_id)

    # 2. Oversized manifest or vault.db in backup archive must be rejected before full read
    bad_zip = tmp_path / "oversized.ckbak"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("manifest.json", "{}")
        zf.writestr("vault.db", b"0" * 64)

    orig_limit = backup_mod.MAX_BACKUP_DB_BYTES
    try:
        backup_mod.MAX_BACKUP_DB_BYTES = 16
        with pytest.raises(BackupError, match="maximum allowed size"):
            backup_mod.inspect_backup(bad_zip)
    finally:
        backup_mod.MAX_BACKUP_DB_BYTES = orig_limit
