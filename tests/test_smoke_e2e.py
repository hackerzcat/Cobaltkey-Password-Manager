"""End-to-end application and security smoke tests.

Verifies core cryptographic, storage, backup/restore, and Qt SVG/icon rendering
components using strictly isolated temporary data directories.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from PySide6.QtCore import QByteArray
from PySide6.QtGui import QIcon, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

from src.core.accounts import AccountManager
from src.core.authentication import VaultAuthManager
from src.core.backup import create_encrypted_backup, inspect_backup, restore_encrypted_backup
from src.core.encryption import derive_database_key, verify_password_verifier
from src.core.exceptions import AuthenticationError
from src.core.password_manager import PasswordManagerService
from src.ui.icons import _SVG_PATHS, get_app_emblem_svg, make_app_pixmap, make_icon
from src.utils.paths import get_vault_db_path
from tests.conftest import (
    STRONG_ACCOUNT_PWD,
    STRONG_MASTER_PWD,
    STRONG_MASTER_PWD_2,
    TEST_ARGON2_PARAMS,
)

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _isolate_app_data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Ensure smoke tests never touch or inspect any real user vault directory."""
    isolated = tmp_path / "isolated_appdata"
    isolated.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("COBALTKEY_DATA_DIR", str(isolated))
    monkeypatch.setenv("AEGISVAULT_DATA_DIR", str(isolated))
    return isolated


def _pixmap_has_visible_pixels(pixmap: QPixmap) -> bool:
    image = pixmap.toImage()
    if image.isNull():
        return False
    for y in range(0, image.height(), max(1, image.height() // 8)):
        for x in range(0, image.width(), max(1, image.width() // 8)):
            if image.pixelColor(x, y).alpha() > 0:
                return True
    return False


@pytest.mark.smoke
def test_smoke_argon2id_kdf_and_unlock(tmp_path: Path) -> None:
    """Verify Argon2id key derivation, metadata verifier, and vault unlock/lock."""
    vault_dir = tmp_path / "smoke_argon2_vault"
    mgr = VaultAuthManager(vault_dir, kdf_params=TEST_ARGON2_PARAMS)
    try:
        mgr.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
        meta = mgr.get_metadata()
        assert meta.kdf_params.algorithm == "argon2id", "Vault metadata must use Argon2id."
        assert verify_password_verifier(meta.verifier, STRONG_MASTER_PWD)

        derived = derive_database_key(STRONG_MASTER_PWD, meta.kdf_salt, meta.kdf_params)
        try:
            assert len(derived) == 32, "Derived SQLCipher key must be 256 bits (32 bytes)."
        finally:
            derived[:] = b"\x00" * len(derived)

        mgr.lock(reason="smoke_lock")
        assert not mgr.is_unlocked

        with pytest.raises(AuthenticationError):
            mgr.unlock_vault("Wrong!Master#Password1")
        assert not mgr.is_unlocked

        mgr.unlock_vault(STRONG_MASTER_PWD)
        assert mgr.is_unlocked
    finally:
        mgr.lock(reason="smoke_cleanup")


@pytest.mark.smoke
def test_smoke_sqlcipher_encryption_and_crud(tmp_path: Path) -> None:
    """Verify SQLCipher encrypted DB creation, cipher configuration, and read/write."""
    vault_dir = tmp_path / "smoke_sqlcipher_vault"
    mgr = VaultAuthManager(vault_dir, kdf_params=TEST_ARGON2_PARAMS)
    try:
        mgr.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
        db = mgr.get_database()

        assert db.cipher_version, "SQLCipher cipher_version must be reported."
        conn = db._require_conn()
        hmac_enabled = conn.execute("PRAGMA cipher_use_hmac;").fetchone()[0]
        page_size = conn.execute("PRAGMA cipher_page_size;").fetchone()[0]
        secure_delete = conn.execute("PRAGMA secure_delete;").fetchone()[0]
        assert int(hmac_enabled) == 1, "SQLCipher per-page HMAC must be enabled."
        assert int(page_size) == 4096, f"Expected SQLCipher page size 4096, got {page_size}."
        assert int(secure_delete) == 1, "PRAGMA secure_delete must be enabled."

        db_file = get_vault_db_path(vault_dir)
        assert db_file.is_file()
        header = db_file.read_bytes()[:16]
        assert not header.startswith(b"SQLite format 3\x00"), "Vault DB must not be plaintext SQLite."

        # Confirm standard sqlite3 cannot read the encrypted database
        with sqlite3.connect(str(db_file)) as plain_conn:
            with pytest.raises(sqlite3.DatabaseError):
                plain_conn.execute("SELECT count(*) FROM sqlite_master;").fetchall()

        svc = PasswordManagerService(mgr)
        cat = svc.create_category("SmokeCategory")
        created = svc.add_account(
            title="SmokeEntry",
            website_name="Example",
            website_url="https://example.org",
            username="smoke_user@example.org",
            password="Smoke!Password#2026",
            notes="Encrypted smoke note",
            category_id=cat.id,
            is_favorite=True,
        )
        svc.update_account(
            created.id,
            title="SmokeEntryUpdated",
            website_name="Example",
            website_url="https://example.org",
            username="smoke_user@example.org",
            password="Smoke!Password#2026",
            notes="Updated encrypted note",
            category_id=cat.id,
            is_favorite=True,
        )

        mgr.lock(reason="smoke_relock")
        mgr.unlock_vault(STRONG_MASTER_PWD)
        svc_reopened = PasswordManagerService(mgr)
        items = svc_reopened.list_accounts()
        assert len(items) == 1
        fetched = svc_reopened.get_account(items[0].id)
        assert fetched.title == "SmokeEntryUpdated"
        assert fetched.password == "Smoke!Password#2026"
        assert fetched.notes == "Updated encrypted note"
        assert fetched.category_name == "SmokeCategory"
    finally:
        mgr.lock(reason="smoke_cleanup")


@pytest.mark.smoke
def test_smoke_backup_and_restore(tmp_path: Path) -> None:
    """Verify encrypted .ckbak backup creation and verified restoration."""
    data_dir = tmp_path / "smoke_backup_src"
    accounts = AccountManager(data_dir, kdf_params=TEST_ARGON2_PARAMS)
    profile = accounts.register_account(
        "Smoke User", "smoke@example.org", STRONG_ACCOUNT_PWD, STRONG_ACCOUNT_PWD
    )
    mgr = accounts.create_vault_auth_manager(profile.account_id)
    backup_path = tmp_path / "smoke_backup.ckbak"
    restored_dir = tmp_path / "smoke_restored_vault"

    try:
        mgr.create_vault(STRONG_MASTER_PWD, STRONG_MASTER_PWD)
        svc = PasswordManagerService(mgr)
        svc.add_account(
            title="VaultBackupCheck",
            website_name="BackupSite",
            website_url="https://backup.example.org",
            username="backup_user",
            password="Backup!Secret#2026",
            notes="Must survive backup and restore",
        )

        info = create_encrypted_backup(
            mgr,
            STRONG_ACCOUNT_PWD,
            backup_path,
            account_name=profile.full_name,
            account_email=profile.email,
        )
        assert backup_path.is_file()
        assert info.format_version == 2
        assert info.account_count == 1

        inspected = inspect_backup(backup_path)
        assert inspected.db_sha256 == info.db_sha256
        assert inspected.account_count == 1
    finally:
        mgr.lock(reason="smoke_source_done")

    restore_res = restore_encrypted_backup(
        backup_path,
        STRONG_ACCOUNT_PWD,
        restored_dir,
        new_master_password=STRONG_MASTER_PWD_2,
        overwrite=False,
    )
    assert restore_res.restored_accounts == 1

    restored_mgr = VaultAuthManager(restored_dir, kdf_params=TEST_ARGON2_PARAMS)
    try:
        restored_mgr.unlock_vault(STRONG_MASTER_PWD_2)
        restored_svc = PasswordManagerService(restored_mgr)
        accounts_list = restored_svc.list_accounts()
        assert len(accounts_list) == 1
        restored_entry = restored_svc.get_account(accounts_list[0].id)
        assert restored_entry.title == "VaultBackupCheck"
        assert restored_entry.username == "backup_user"
        assert restored_entry.password == "Backup!Secret#2026"
        assert restored_entry.notes == "Must survive backup and restore"
    finally:
        restored_mgr.lock(reason="smoke_restore_done")


@pytest.mark.smoke
def test_smoke_qt_svg_and_icon_rendering(qapp: QApplication) -> None:
    """Verify Qt SVG rendering, vector UI icons, and application icon assets."""
    assert qapp is not None

    emblem_svg = get_app_emblem_svg(size=64)
    renderer = QSvgRenderer(QByteArray(emblem_svg.encode("utf-8")))
    assert renderer.isValid(), "CobaltKey emblem SVG failed to parse in QSvgRenderer."
    assert not renderer.defaultSize().isEmpty()

    emblem_pixmap = make_app_pixmap(size=64)
    assert not emblem_pixmap.isNull()
    assert emblem_pixmap.width() == 64 and emblem_pixmap.height() == 64
    assert _pixmap_has_visible_pixels(emblem_pixmap), "Rendered emblem pixmap has no visible pixels."

    for icon_name in _SVG_PATHS:
        icon = make_icon(icon_name, color="#FFFFFF", size=24)
        assert not icon.isNull(), f"Icon '{icon_name}' rendered as null QIcon."
        pm = icon.pixmap(24, 24)
        assert not pm.isNull() and pm.width() == 24 and pm.height() == 24
        assert _pixmap_has_visible_pixels(pm), f"Icon '{icon_name}' rendered empty pixmap."

    png_path = ROOT / "assets" / "icons" / "cobaltkey.png"
    ico_path = ROOT / "assets" / "icons" / "cobaltkey.ico"
    assert png_path.is_file(), f"Missing PNG icon asset: {png_path}"
    assert ico_path.is_file(), f"Missing ICO icon asset: {ico_path}"

    png_pixmap = QPixmap(str(png_path))
    assert not png_pixmap.isNull() and png_pixmap.width() > 0 and png_pixmap.height() > 0
    ico_icon = QIcon(str(ico_path))
    assert not ico_icon.isNull() and not ico_icon.pixmap(32, 32).isNull()
