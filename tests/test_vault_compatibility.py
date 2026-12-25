"""Compatibility and security regression tests for existing `.ckdata` vaults and logs."""

from __future__ import annotations

import json
import logging
import shutil
import zipfile
from pathlib import Path

import pytest

from src.core.accounts import AccountManager
from src.core.authentication import VaultAuthManager
from src.core.backup import create_encrypted_backup, inspect_backup, restore_encrypted_backup
from src.core.exceptions import AuthenticationError, PasswordSeparationError
from src.core.password_manager import PasswordManagerService
from src.main import migrate_storage_layout
from src.utils.logging_config import configure_logging
from src.utils.paths import (
    ACCOUNTS_REGISTRY_FILENAME,
    VAULT_DB_FILENAME,
    VAULT_META_FILENAME,
    VAULTS_SUBDIR_NAME,
    get_app_data_dir,
)
from tests.conftest import (
    STRONG_ACCOUNT_PWD,
    STRONG_MASTER_PWD,
    STRONG_MASTER_PWD_2,
    TEST_ARGON2_PARAMS,
)

ROOT = Path(__file__).resolve().parents[1]


def test_existing_ckdata_vault_opens_preserves_data_and_blocks_log_leaks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify an existing `.ckdata` directory opens cleanly and exposes no secrets in logs/files."""
    ckdata_dir = tmp_path / ".ckdata"
    monkeypatch.setenv("COBALTKEY_DATA_DIR", str(ckdata_dir))
    assert get_app_data_dir() == ckdata_dir.resolve()

    log_file = configure_logging(ckdata_dir, level=logging.DEBUG)

    # Create a previously populated `.ckdata` vault
    accounts_init = AccountManager(ckdata_dir, kdf_params=TEST_ARGON2_PARAMS)
    profile = accounts_init.register_account(
        "Existing User", "existing@example.org", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    mgr_init = accounts_init.create_vault_auth_manager(profile.account_id)
    mgr_init.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
    svc_init = PasswordManagerService(mgr_init)
    cat = svc_init.create_category("LegacyWork")
    svc_init.add_account(
        title="ExistingPortal",
        website_name="Portal",
        website_url="https://portal.example.org",
        username="existing_portal_user",
        password="Existing!Portal#Password99",
        notes="Existing vault note that must remain intact",
        category_id=cat.id,
        is_favorite=True,
    )
    mgr_init.lock(reason="initial_save")

    # Verify expected `.ckdata` concealed structure exists
    assert (ckdata_dir / ACCOUNTS_REGISTRY_FILENAME).is_file()
    vault_subdir = ckdata_dir / VAULTS_SUBDIR_NAME / profile.account_id
    assert (vault_subdir / VAULT_DB_FILENAME).is_file()
    assert (vault_subdir / VAULT_META_FILENAME).is_file()

    # Work on a safe copy to simulate reopening an existing user `.ckdata` directory
    copied_ckdata = tmp_path / "copied_ckdata" / ".ckdata"
    shutil.copytree(ckdata_dir, copied_ckdata)

    # Running in-place migration check on an already-migrated `.ckdata` must be a safe no-op
    assert migrate_storage_layout(copied_ckdata, copied_ckdata) is False

    accounts_reopen = AccountManager(copied_ckdata, kdf_params=TEST_ARGON2_PARAMS)
    signed = accounts_reopen.authenticate("existing@example.org", STRONG_ACCOUNT_PWD)
    assert signed.account_id == profile.account_id

    mgr_reopen = accounts_reopen.create_vault_auth_manager(signed.account_id)
    with pytest.raises(AuthenticationError):
        mgr_reopen.unlock_vault(STRONG_ACCOUNT_PWD)

    mgr_reopen.unlock_vault(STRONG_MASTER_PWD)
    svc_reopen = PasswordManagerService(mgr_reopen)
    entries = svc_reopen.list_accounts()
    assert len(entries) == 1
    fetched = svc_reopen.get_account(entries[0].id)
    assert fetched.title == "ExistingPortal"
    assert fetched.username == "existing_portal_user"
    assert fetched.password == "Existing!Portal#Password99"
    assert fetched.notes == "Existing vault note that must remain intact"
    assert fetched.category_name == "LegacyWork"
    assert fetched.is_favorite is True

    # Backup & restore from the reopened `.ckdata` vault
    backup_file = tmp_path / "compat_export.ckbak"
    create_encrypted_backup(
        mgr_reopen,
        STRONG_ACCOUNT_PWD,
        backup_file,
        account_name=signed.full_name,
        account_email=signed.email,
    )
    mgr_reopen.lock(reason="compat_done")

    for handler in logging.getLogger("cobaltkey").handlers:
        handler.flush()

    # Verify logs and non-database artifacts contain zero plaintext secrets
    log_text = log_file.read_text(encoding="utf-8")
    for secret in (
        STRONG_ACCOUNT_PWD,
        STRONG_MASTER_PWD,
        "Existing!Portal#Password99",
        "existing_portal_user",
        "Existing vault note that must remain intact",
    ):
        assert secret not in log_text
        for artifact in copied_ckdata.rglob("*"):
            if artifact.is_file():
                assert secret.encode("utf-8") not in artifact.read_bytes()


def test_legacy_v1_pmbak_backup_restore_compatibility(
    tmp_path: Path, unlocked_vault: tuple[VaultAuthManager, PasswordManagerService]
) -> None:
    """Verify legacy v1 `.pmbak` archives remain inspectable and restorable."""
    auth, svc = unlocked_vault
    svc.add_account(
        title="LegacyBackupItem",
        website_name="LegacySite",
        username="legacy_user",
        password="Legacy!Backup#Password1",
    )

    v2_backup = tmp_path / "source.ckbak"
    create_encrypted_backup(auth, STRONG_ACCOUNT_PWD, v2_backup)

    # Convert manifest to format_version=1 in a `.pmbak` archive to test backward compatibility
    v1_backup = tmp_path / "legacy_v1.pmbak"
    with zipfile.ZipFile(v2_backup, "r") as zin, zipfile.ZipFile(v1_backup, "w") as zout:
        manifest = json.loads(zin.read("manifest.json").decode("utf-8"))
        manifest["format_version"] = 1
        zout.writestr("vault.db", zin.read("vault.db"))
        zout.writestr("manifest.json", json.dumps(manifest, indent=2, sort_keys=True))

    info = inspect_backup(v1_backup)
    assert info.format_version == 1
    assert info.account_count == 1

    restored_dir = tmp_path / "restored_v1"
    with pytest.raises(PasswordSeparationError):
        restore_encrypted_backup(
            v1_backup,
            STRONG_ACCOUNT_PWD,
            restored_dir,
            new_master_password=STRONG_ACCOUNT_PWD,
            overwrite=False,
        )

    res = restore_encrypted_backup(
        v1_backup,
        STRONG_ACCOUNT_PWD,
        restored_dir,
        new_master_password=STRONG_MASTER_PWD_2,
        overwrite=False,
    )
    assert res.restored_accounts == 1

    restored_mgr = VaultAuthManager(restored_dir, kdf_params=TEST_ARGON2_PARAMS)
    restored_mgr.unlock_vault(STRONG_MASTER_PWD_2)
    try:
        items = PasswordManagerService(restored_mgr).list_accounts()
        assert len(items) == 1
        assert items[0].password == "Legacy!Backup#Password1"
    finally:
        restored_mgr.lock(reason="v1_compat_done")


def test_ci_and_signing_scripts_do_not_echo_secrets() -> None:
    """Ensure CI workflows and signing scripts never enable shell xtrace or print secret values."""
    files_to_check = [
        ROOT / "installer" / "macos_installer" / "build_dmg.sh",
        ROOT / "installer" / "windows_installer" / "sign_windows.ps1",
        ROOT / "build_scripts" / "audit_dependencies.py",
        ROOT / "build_scripts" / "verify_binary_launch.py",
        *sorted((ROOT / ".github" / "workflows").glob("*.yml")),
    ]
    for path in files_to_check:
        text = path.read_text(encoding="utf-8")
        assert "set -x" not in text, f"Shell xtrace ('set -x') must not be enabled in {path}"
        assert "printenv" not in text, f"'printenv' must not appear in {path}"
        for secret_echo in (
            "echo \"$WINDOWS_CERT",
            "echo \"$MACOS_CERT",
            "echo \"$APPLE_",
            "Write-Output $certBase64",
            "Write-Output $certPassword",
        ):
            assert secret_echo not in text, f"Potential secret echo found in {path}"
