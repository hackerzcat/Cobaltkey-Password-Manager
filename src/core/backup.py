"""SQLCipher-aware encrypted backup and verified restore system.

Backup archive format (`.pmbak` ZIP container):
- `vault.db`: AES-256 SQLCipher-encrypted database snapshot produced via `sqlcipher_export`
  with a fresh random Argon2id backup KDF salt. Never plaintext.
- `manifest.json`: Non-secret metadata (`format_version`, `created_at`, `vault_id`,
  `kdf`, `kdf_salt`, `verifier`, `db_sha256`, `account_count`).
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.core.authentication import METADATA_VERSION, VaultAuthManager, VaultMetadata, write_metadata_atomic
from src.core.database import VaultDatabase
from src.core.encryption import (
    Argon2Params,
    create_password_verifier,
    decode_salt,
    derive_database_key,
    encode_salt,
    generate_salt,
    verify_password_verifier,
)
from src.core.exceptions import (
    AuthenticationError,
    BackupError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
)
from src.utils.paths import get_vault_db_path, get_vault_meta_path
from src.utils.security import ensure_secure_directory, restrict_path_permissions, zero_bytearray

logger = logging.getLogger("aegisvault.backup")

BACKUP_FORMAT_VERSION = 1
BACKUP_EXTENSION = ".pmbak"
MANIFEST_ENTRY = "manifest.json"
DB_ENTRY = "vault.db"


@dataclass(frozen=True)
class BackupInfo:
    """Metadata extracted and verified from an encrypted backup archive."""

    path: Path
    format_version: int
    created_at: str
    vault_id: str
    account_count: int
    db_sha256: str
    kdf_params: Argon2Params
    kdf_salt: bytes
    verifier: str


@dataclass(frozen=True)
class RestoreResult:
    """Summary returned after restoring an encrypted backup."""

    restored_accounts: int
    vault_id: str
    backup_created_at: str


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def create_encrypted_backup(
    auth_manager: VaultAuthManager,
    master_password: str,
    destination_path: Path,
) -> BackupInfo:
    """Create a self-contained SQLCipher-encrypted backup archive (`.pmbak`)."""
    db = auth_manager.get_database()
    metadata = auth_manager.get_metadata()

    if not verify_password_verifier(metadata.verifier, master_password):
        raise AuthenticationError("Master password verification failed.")

    dest = Path(destination_path)
    if dest.suffix.lower() != BACKUP_EXTENSION:
        dest = dest.with_suffix(BACKUP_EXTENSION)
    ensure_secure_directory(dest.parent)

    kdf_params = metadata.kdf_params
    backup_kdf_salt = generate_salt()
    backup_verifier = create_password_verifier(master_password, kdf_params)
    backup_key = derive_database_key(master_password, backup_kdf_salt, kdf_params)

    with tempfile.TemporaryDirectory(prefix="aegis_bak_") as tmp_dir:
        tmp_root = Path(tmp_dir)
        exported_db_path = tmp_root / DB_ENTRY
        staging_zip_path = dest.parent / f".{dest.name}.tmp"

        try:
            db.export_encrypted_copy(exported_db_path, backup_key)

            # Verify the exported SQLCipher database opens cleanly and passes integrity check
            verify_db = VaultDatabase(exported_db_path)
            try:
                verify_db.open(backup_key, create_if_missing=False)
                verify_db.ensure_schema_valid()
                verify_db.verify_integrity()
                account_count = verify_db.count_accounts()
            finally:
                verify_db.close()

            db_hash = _sha256_file(exported_db_path)
            created_at = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
            manifest: dict[str, Any] = {
                "format_version": BACKUP_FORMAT_VERSION,
                "created_at": created_at,
                "vault_id": metadata.vault_id,
                "account_count": account_count,
                "db_sha256": db_hash,
                "kdf": kdf_params.to_dict(),
                "kdf_salt": encode_salt(backup_kdf_salt),
                "verifier": backup_verifier,
            }

            with zipfile.ZipFile(
                staging_zip_path, mode="w", compression=zipfile.ZIP_DEFLATED
            ) as zf:
                zf.write(exported_db_path, arcname=DB_ENTRY)
                zf.writestr(MANIFEST_ENTRY, json.dumps(manifest, indent=2, sort_keys=True))

            os.replace(staging_zip_path, dest)
            restrict_path_permissions(dest, is_dir=False)
            db.record_audit_event("BACKUP_CREATED", f"Encrypted backup created ({account_count} accounts).")
            logger.info("Encrypted backup created (%d accounts).", account_count)

            return BackupInfo(
                path=dest,
                format_version=BACKUP_FORMAT_VERSION,
                created_at=created_at,
                vault_id=metadata.vault_id,
                account_count=account_count,
                db_sha256=db_hash,
                kdf_params=kdf_params,
                kdf_salt=backup_kdf_salt,
                verifier=backup_verifier,
            )
        except Exception as exc:
            if staging_zip_path.exists():
                staging_zip_path.unlink(missing_ok=True)
            if isinstance(exc, (BackupError, AuthenticationError, VaultCorruptedError)):
                raise
            raise BackupError(f"Failed to create encrypted backup: {exc}") from exc
        finally:
            zero_bytearray(backup_key)


def inspect_backup(backup_path: Path) -> BackupInfo:
    """Validate a `.pmbak` archive structure and SHA-256 integrity without decrypting."""
    path = Path(backup_path)
    if not path.exists() or not path.is_file():
        raise BackupError("Backup file does not exist.")

    try:
        with zipfile.ZipFile(path, mode="r") as zf:
            names = set(zf.namelist())
            if MANIFEST_ENTRY not in names or DB_ENTRY not in names:
                raise BackupError("Backup archive is missing required encrypted entries.")

            manifest = json.loads(zf.read(MANIFEST_ENTRY).decode("utf-8"))
            db_bytes = zf.read(DB_ENTRY)
    except BackupError:
        raise
    except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, OSError) as exc:
        raise BackupError(f"Backup archive is corrupted or unreadable: {exc}") from exc

    if not isinstance(manifest, dict):
        raise BackupError("Backup manifest has invalid format.")

    try:
        fmt_ver = int(manifest["format_version"])
        if fmt_ver != BACKUP_FORMAT_VERSION:
            raise BackupError(f"Unsupported backup format version: {fmt_ver}")
        expected_hash = str(manifest["db_sha256"])
        actual_hash = _sha256_bytes(db_bytes)
        if actual_hash != expected_hash:
            raise BackupError("Backup integrity check failed: encrypted database checksum mismatch.")

        kdf_params = Argon2Params.from_dict(manifest["kdf"])
        kdf_salt = decode_salt(str(manifest["kdf_salt"]))
        verifier = str(manifest["verifier"])
        if not verifier.startswith("$argon2id$"):
            raise BackupError("Backup verifier does not use Argon2id.")

        # Ensure embedded vault.db is NOT a plaintext SQLite file
        if db_bytes.startswith(b"SQLite format 3\x00"):
            raise BackupError("Rejected unencrypted SQLite backup file.")

        return BackupInfo(
            path=path,
            format_version=fmt_ver,
            created_at=str(manifest.get("created_at", "")),
            vault_id=str(manifest["vault_id"]),
            account_count=int(manifest.get("account_count", 0)),
            db_sha256=expected_hash,
            kdf_params=kdf_params,
            kdf_salt=kdf_salt,
            verifier=verifier,
        )
    except BackupError:
        raise
    except (KeyError, TypeError, ValueError, VaultCorruptedError) as exc:
        raise BackupError(f"Backup manifest validation failed: {exc}") from exc


def restore_encrypted_backup(
    backup_path: Path,
    master_password: str,
    target_data_dir: Path,
    *,
    overwrite: bool = False,
) -> RestoreResult:
    """Validate and restore an encrypted backup archive into `target_data_dir`."""
    info = inspect_backup(backup_path)
    if not verify_password_verifier(info.verifier, master_password):
        raise AuthenticationError("Incorrect master password for this backup.")

    target_dir = ensure_secure_directory(Path(target_data_dir))
    target_db = get_vault_db_path(target_dir)
    target_meta = get_vault_meta_path(target_dir)

    if (target_db.exists() or target_meta.exists()) and not overwrite:
        raise VaultAlreadyExistsError(
            "An existing vault was found. Explicit overwrite confirmation is required to restore."
        )

    backup_key = derive_database_key(master_password, info.kdf_salt, info.kdf_params)
    with tempfile.TemporaryDirectory(prefix="aegis_restore_") as tmp_dir:
        staged_db = Path(tmp_dir) / DB_ENTRY
        try:
            with zipfile.ZipFile(backup_path, mode="r") as zf:
                staged_db.write_bytes(zf.read(DB_ENTRY))

            # Full SQLCipher decryption and page integrity check before touching live vault
            test_db = VaultDatabase(staged_db)
            try:
                test_db.open(backup_key, create_if_missing=False)
                test_db.ensure_schema_valid()
                test_db.verify_integrity()
                restored_count = test_db.count_accounts()
            finally:
                test_db.close()

            new_meta = VaultMetadata(
                version=METADATA_VERSION,
                vault_id=info.vault_id,
                kdf_params=info.kdf_params,
                kdf_salt=info.kdf_salt,
                verifier=info.verifier,
                created_at=info.created_at or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            )

            # Atomically move verified DB into place and write matching metadata
            staged_target_db = target_dir / ".restore_vault.db.tmp"
            shutil.copy2(staged_db, staged_target_db)
            os.replace(staged_target_db, target_db)
            restrict_path_permissions(target_db, is_dir=False)
            write_metadata_atomic(target_meta, new_meta)

            logger.info("Encrypted backup restored (%d accounts).", restored_count)
            return RestoreResult(
                restored_accounts=restored_count,
                vault_id=info.vault_id,
                backup_created_at=info.created_at,
            )
        except Exception as exc:
            if isinstance(exc, (BackupError, AuthenticationError, VaultAlreadyExistsError, VaultCorruptedError)):
                raise
            raise BackupError(f"Backup restoration failed: {exc}") from exc
        finally:
            zero_bytearray(backup_key)
