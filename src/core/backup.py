"""SQLCipher-aware encrypted backup and verified restore system.

Backup archive formats:
- v2 (`.ckbak`, CobaltKey Account Backup):
  - `vault.db`: AES-256 SQLCipher-encrypted database snapshot produced via `sqlcipher_export`
    using a key derived from the user's Account/Backup Password (separate from the Master Password).
  - `manifest.json`: Non-secret metadata (`format_version=2`, `app`, `created_at`, `vault_id`,
    `account_name`, `account_email`, `account_count`, `db_sha256`, `kdf`, `kdf_salt`, `verifier`).
- v1 (`.pmbak`, legacy pre-rebrand backup):
  - Fully supported on inspect and restore for backward compatibility.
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
    PasswordSeparationError,
    ValidationError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
    WeakPasswordError,
)
from src.utils.paths import get_vault_db_path, get_vault_meta_path
from src.utils.security import (
    ensure_secure_directory,
    restrict_path_permissions,
    secure_delete_file,
    validate_master_password,
    zero_bytearray,
)

logger = logging.getLogger("cobaltkey.backup")

BACKUP_FORMAT_VERSION = 2
SUPPORTED_FORMAT_VERSIONS = (1, 2)
BACKUP_EXTENSION = ".ckbak"
LEGACY_BACKUP_EXTENSION = ".pmbak"
MANIFEST_ENTRY = "manifest.json"
DB_ENTRY = "vault.db"
MAX_MANIFEST_BYTES = 1 * 1024 * 1024  # 1 MiB
MAX_BACKUP_DB_BYTES = 256 * 1024 * 1024  # 256 MiB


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
    account_name: str = ""
    account_email: str = ""


@dataclass(frozen=True)
class RestoreResult:
    """Summary returned after restoring an encrypted backup."""

    restored_accounts: int
    vault_id: str
    backup_created_at: str
    account_name: str = ""
    account_email: str = ""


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
    backup_password: str,
    destination_path: Path,
    *,
    account_name: str = "",
    account_email: str = "",
    require_distinct_from_master: bool = True,
) -> BackupInfo:
    """Create and verify a SQLCipher-encrypted backup archive (`.ckbak`).

    The backup is encrypted with `backup_password` (typically the user's Account Password
    or a dedicated backup passphrase), kept strictly separate from the Master Password.
    """
    db = auth_manager.get_database()
    metadata = auth_manager.get_metadata()

    if not backup_password:
        raise AuthenticationError("Please enter your Account/Backup Password to encrypt the backup.")

    if require_distinct_from_master and verify_password_verifier(metadata.verifier, backup_password):
        raise PasswordSeparationError(
            "Your backup password must be different from your Master Password. "
            "Use your Account Password or a separate backup password."
        )

    dest = Path(destination_path)
    if dest.suffix.lower() not in (BACKUP_EXTENSION, LEGACY_BACKUP_EXTENSION):
        dest = dest.with_suffix(BACKUP_EXTENSION)
    ensure_secure_directory(dest.parent)

    kdf_params = metadata.kdf_params
    backup_kdf_salt = generate_salt()
    backup_verifier = create_password_verifier(backup_password, kdf_params)
    backup_key = derive_database_key(backup_password, backup_kdf_salt, kdf_params)

    with tempfile.TemporaryDirectory(prefix=".ck_bak_") as tmp_dir:
        tmp_root = ensure_secure_directory(Path(tmp_dir))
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
                "app": "CobaltKey",
                "created_at": created_at,
                "vault_id": metadata.vault_id,
                "account_name": account_name,
                "account_email": account_email,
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

            # Verify archive structure, checksum, and verifier before moving into final destination
            verified_info = inspect_backup(staging_zip_path)
            if not verify_password_verifier(verified_info.verifier, backup_password):
                raise BackupError("Backup verification check failed after archive creation.")

            os.replace(staging_zip_path, dest)
            restrict_path_permissions(dest, is_dir=False)
            if not dest.exists() or dest.stat().st_size == 0:
                raise BackupError("Backup file could not be verified at the destination path.")

            db.record_audit_event("BACKUP_CREATED", f"Encrypted backup exported ({account_count} logins).")
            logger.info("Encrypted backup created and verified (%d logins).", account_count)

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
                account_name=account_name,
                account_email=account_email,
            )
        except Exception as exc:
            if staging_zip_path.exists():
                staging_zip_path.unlink(missing_ok=True)
            if isinstance(
                exc,
                (BackupError, AuthenticationError, VaultCorruptedError, PasswordSeparationError),
            ):
                raise
            raise BackupError(f"Could not create encrypted backup: {exc}") from exc
        finally:
            zero_bytearray(backup_key)
            secure_delete_file(exported_db_path)


def inspect_backup(backup_path: Path) -> BackupInfo:
    """Validate a `.ckbak` or legacy `.pmbak` archive structure and SHA-256 integrity."""
    path = Path(backup_path)
    if not path.exists() or not path.is_file():
        raise BackupError("The selected backup file does not exist.")

    try:
        with zipfile.ZipFile(path, mode="r") as zf:
            names = set(zf.namelist())
            if MANIFEST_ENTRY not in names or DB_ENTRY not in names:
                raise BackupError("This backup file is incomplete or missing required data.")

            manifest_info = zf.getinfo(MANIFEST_ENTRY)
            db_info = zf.getinfo(DB_ENTRY)
            if manifest_info.file_size > MAX_MANIFEST_BYTES:
                raise BackupError("Backup manifest exceeds maximum allowed size.")
            if db_info.file_size > MAX_BACKUP_DB_BYTES:
                raise BackupError("Backup database exceeds maximum allowed size.")

            manifest = json.loads(zf.read(MANIFEST_ENTRY).decode("utf-8"))
            db_bytes = zf.read(DB_ENTRY)
    except BackupError:
        raise
    except (zipfile.BadZipFile, UnicodeDecodeError, json.JSONDecodeError, OSError) as exc:
        raise BackupError(f"This backup file appears damaged or unreadable: {exc}") from exc

    if not isinstance(manifest, dict):
        raise BackupError("Backup manifest has an invalid format.")

    try:
        fmt_ver = int(manifest["format_version"])
        if fmt_ver not in SUPPORTED_FORMAT_VERSIONS:
            raise BackupError(f"Unsupported backup format version: {fmt_ver}")
        expected_hash = str(manifest["db_sha256"])
        actual_hash = _sha256_bytes(db_bytes)
        if actual_hash != expected_hash:
            raise BackupError(
                "Backup integrity check failed: the encrypted database checksum does not match."
            )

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
            account_name=str(manifest.get("account_name", "")),
            account_email=str(manifest.get("account_email", "")),
        )
    except BackupError:
        raise
    except (KeyError, TypeError, ValueError, VaultCorruptedError) as exc:
        raise BackupError(f"Backup manifest validation failed: {exc}") from exc


def restore_encrypted_backup(
    backup_path: Path,
    backup_password: str,
    target_data_dir: Path,
    *,
    new_master_password: str | None = None,
    overwrite: bool = False,
) -> RestoreResult:
    """Validate and restore an encrypted backup archive into `target_data_dir`.

    For v2 (`.ckbak`) backups, `backup_password` decrypts the backup archive and
    `new_master_password` (distinct from `backup_password`) rekeys the restored vault.
    For v1 (`.pmbak`) backups, `new_master_password` may be omitted to keep the
    backup's original Master Password.
    """
    info = inspect_backup(backup_path)
    if not verify_password_verifier(info.verifier, backup_password):
        raise AuthenticationError(
            "Incorrect backup password. Please enter the Account or Backup Password used when this backup was created."
        )

    if new_master_password is not None:
        if new_master_password == backup_password:
            raise PasswordSeparationError(
                "Your vault's Master Password must be different from your Backup/Account Password."
            )
        ok, errors = validate_master_password(new_master_password)
        if not ok:
            raise WeakPasswordError(" ".join(errors))
    elif info.format_version >= 2:
        raise ValidationError(
            "Please set a separate Master Password to protect your restored vault."
        )

    target_dir = ensure_secure_directory(Path(target_data_dir))
    target_db = get_vault_db_path(target_dir)
    target_meta = get_vault_meta_path(target_dir)

    if (target_db.exists() or target_meta.exists()) and not overwrite:
        raise VaultAlreadyExistsError(
            "An existing vault was found at this location. Confirm overwrite to replace it."
        )

    backup_key = derive_database_key(backup_password, info.kdf_salt, info.kdf_params)
    master_key: bytearray | None = None
    with tempfile.TemporaryDirectory(prefix=".ck_rst_") as tmp_dir:
        tmp_root = ensure_secure_directory(Path(tmp_dir))
        staged_db = tmp_root / DB_ENTRY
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

                if new_master_password is not None:
                    master_salt = generate_salt()
                    master_verifier = create_password_verifier(
                        new_master_password, info.kdf_params
                    )
                    master_key = derive_database_key(
                        new_master_password, master_salt, info.kdf_params
                    )
                    test_db.rekey(master_key)
                    test_db.verify_integrity()
                else:
                    master_salt = info.kdf_salt
                    master_verifier = info.verifier
            finally:
                test_db.close()

            new_meta = VaultMetadata(
                version=METADATA_VERSION,
                vault_id=info.vault_id,
                kdf_params=info.kdf_params,
                kdf_salt=master_salt,
                verifier=master_verifier,
                created_at=info.created_at
                or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            )

            # Atomically move verified DB into place and write matching metadata
            staged_target_db = target_dir / ".restore_vault.db.tmp"
            shutil.copy2(staged_db, staged_target_db)
            os.replace(staged_target_db, target_db)
            restrict_path_permissions(target_db, is_dir=False)
            write_metadata_atomic(target_meta, new_meta)

            logger.info("Encrypted backup restored (%d logins).", restored_count)
            return RestoreResult(
                restored_accounts=restored_count,
                vault_id=info.vault_id,
                backup_created_at=info.created_at,
                account_name=info.account_name,
                account_email=info.account_email,
            )
        except Exception as exc:
            if isinstance(
                exc,
                (
                    BackupError,
                    AuthenticationError,
                    VaultAlreadyExistsError,
                    VaultCorruptedError,
                    ValidationError,
                ),
            ):
                raise
            raise BackupError(f"Backup restoration failed: {exc}") from exc
        finally:
            zero_bytearray(backup_key)
            zero_bytearray(master_key)
            secure_delete_file(staged_db)
