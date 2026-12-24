"""Master password authentication, vault creation, session lifecycle, and key rotation."""

from __future__ import annotations

import json
import logging
import os
import secrets
import shutil
import tempfile
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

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
    PasswordSeparationError,
    ValidationError,
    VaultAlreadyExistsError,
    VaultCorruptedError,
    VaultLockedError,
    VaultNotInitializedError,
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

logger = logging.getLogger("cobaltkey.auth")

METADATA_VERSION = 1
MAX_COOLDOWN_SECONDS = 120


@dataclass(frozen=True)
class ReauthGrant:
    """Opaque single-use authorization token issued after Master Password verification."""

    token: str


@dataclass(frozen=True)
class VaultMetadata:
    """Non-secret metadata required to verify master password and derive KDF key."""

    version: int
    vault_id: str
    kdf_params: Argon2Params
    kdf_salt: bytes
    verifier: str
    created_at: str
    failed_attempts: int = 0
    cooldown_until_epoch: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "version": self.version,
            "vault_id": self.vault_id,
            "kdf": self.kdf_params.to_dict(),
            "kdf_salt": encode_salt(self.kdf_salt),
            "verifier": self.verifier,
            "created_at": self.created_at,
        }
        if self.failed_attempts > 0 or self.cooldown_until_epoch > 0.0:
            payload["failed_attempts"] = self.failed_attempts
            payload["cooldown_until_epoch"] = self.cooldown_until_epoch
        return payload

    def with_lockout(self, failed_attempts: int, cooldown_until_epoch: float) -> VaultMetadata:
        return VaultMetadata(
            version=self.version,
            vault_id=self.vault_id,
            kdf_params=self.kdf_params,
            kdf_salt=self.kdf_salt,
            verifier=self.verifier,
            created_at=self.created_at,
            failed_attempts=failed_attempts,
            cooldown_until_epoch=cooldown_until_epoch,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> VaultMetadata:
        if not isinstance(data, dict):
            raise VaultCorruptedError("Vault metadata JSON must be an object.")
        try:
            version = int(data["version"])
            vault_id = str(data["vault_id"])
            kdf_params = Argon2Params.from_dict(data["kdf"])
            kdf_salt = decode_salt(str(data["kdf_salt"]))
            verifier = str(data["verifier"])
            created_at = str(data.get("created_at", ""))
            failed_attempts = max(0, int(data.get("failed_attempts", 0)))
            cooldown_until_epoch = max(0.0, float(data.get("cooldown_until_epoch", 0.0)))
        except VaultCorruptedError:
            raise
        except (KeyError, TypeError, ValueError) as exc:
            raise VaultCorruptedError("Vault metadata is missing required fields.") from exc

        if version != METADATA_VERSION:
            raise VaultCorruptedError(f"Unsupported vault metadata version: {version}")
        if not vault_id:
            raise VaultCorruptedError("Vault ID cannot be empty.")
        if not verifier.startswith("$argon2id$"):
            raise VaultCorruptedError("Invalid master password verifier format.")

        return cls(
            version=version,
            vault_id=vault_id,
            kdf_params=kdf_params,
            kdf_salt=kdf_salt,
            verifier=verifier,
            created_at=created_at,
            failed_attempts=failed_attempts,
            cooldown_until_epoch=cooldown_until_epoch,
        )


def write_metadata_atomic(meta_path: Path, metadata: VaultMetadata) -> None:
    """Atomically persist vault metadata with restrictive file permissions."""
    ensure_secure_directory(meta_path.parent)
    payload = json.dumps(metadata.to_dict(), indent=2, sort_keys=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".meta_", suffix=".tmp", dir=str(meta_path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, meta_path)
        restrict_path_permissions(meta_path, is_dir=False)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def load_metadata(meta_path: Path) -> VaultMetadata:
    """Load and validate vault metadata from disk."""
    if not meta_path.exists():
        raise VaultCorruptedError("Vault metadata file is missing.")
    try:
        raw_text = meta_path.read_text(encoding="utf-8")
        parsed = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise VaultCorruptedError("Vault metadata file is unreadable or corrupted.") from exc
    return VaultMetadata.from_dict(parsed)


class VaultAuthManager:
    """Coordinates vault initialization, unlocking, locking, and master password rotation."""

    def __init__(
        self,
        data_dir: Path,
        kdf_params: Argon2Params | None = None,
        password_distinct_validator: Callable[[str], None] | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.db_path = get_vault_db_path(data_dir)
        self.meta_path = get_vault_meta_path(data_dir)
        self.kdf_params = kdf_params or Argon2Params()
        self._password_distinct_validator = password_distinct_validator

        self._db: VaultDatabase | None = None
        self._metadata: VaultMetadata | None = None
        self._last_activity: float = 0.0
        self._auto_lock_seconds: int = 300
        self._failed_attempts: int = 0
        self._cooldown_until: float = 0.0
        self._reauth_grants: dict[str, float] = {}

    @property
    def is_unlocked(self) -> bool:
        return self._db is not None and self._db.is_open

    @property
    def failed_attempts(self) -> int:
        return self._failed_attempts

    @property
    def auto_lock_seconds(self) -> int:
        return self._auto_lock_seconds

    @auto_lock_seconds.setter
    def auto_lock_seconds(self, seconds: int) -> None:
        self._auto_lock_seconds = max(0, int(seconds))

    def vault_exists(self) -> bool:
        """Return True when either vault database or metadata exists on disk."""
        return self.db_path.exists() or self.meta_path.exists()

    def is_vault_complete(self) -> bool:
        """Return True only if both vault.db and vault.meta.json exist."""
        return self.db_path.exists() and self.meta_path.exists()

    def get_database(self) -> VaultDatabase:
        """Return the open database or raise VaultLockedError."""
        if not self.is_unlocked or self._db is None:
            raise VaultLockedError("Your vault is locked. Enter your Master Password to continue.")
        self.touch_activity()
        return self._db

    def get_metadata(self) -> VaultMetadata:
        if self._metadata is not None:
            return self._metadata
        return load_metadata(self.meta_path)

    def touch_activity(self) -> None:
        """Record user activity to reset the inactivity auto-lock timer."""
        self._last_activity = time.monotonic()

    def is_inactivity_expired(self) -> bool:
        """Check whether the active session has exceeded its auto-lock timeout."""
        if not self.is_unlocked or self._auto_lock_seconds <= 0:
            return False
        return (time.monotonic() - self._last_activity) >= self._auto_lock_seconds

    def check_auto_lock(self) -> bool:
        """Lock the vault if inactivity timeout elapsed. Returns True if locked now."""
        if self.is_inactivity_expired():
            self.lock(reason="inactivity")
            return True
        return False

    def create_vault(
        self,
        master_password: str,
        confirm_password: str,
        overwrite: bool = False,
    ) -> VaultDatabase:
        """Initialize a brand-new encrypted SQLCipher vault with Argon2id protection."""
        if self.vault_exists() and not overwrite:
            raise VaultAlreadyExistsError("A vault already exists for this account.")
        if master_password != confirm_password:
            raise ValidationError("Your Master Password entries don't match. Please re-enter them.")

        ok, errors = validate_master_password(master_password)
        if not ok:
            raise WeakPasswordError(" ".join(errors))

        if self._password_distinct_validator is not None:
            self._password_distinct_validator(master_password)

        ensure_secure_directory(self.data_dir)
        if overwrite:
            self.lock(reason="recreate")
            self.db_path.unlink(missing_ok=True)
            self.meta_path.unlink(missing_ok=True)

        kdf_salt = generate_salt()
        verifier = create_password_verifier(master_password, self.kdf_params)
        metadata = VaultMetadata(
            version=METADATA_VERSION,
            vault_id=str(uuid.uuid4()),
            kdf_params=self.kdf_params,
            kdf_salt=kdf_salt,
            verifier=verifier,
            created_at=datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        )

        raw_key = derive_database_key(master_password, kdf_salt, self.kdf_params)
        db = VaultDatabase(self.db_path)
        try:
            db.open(raw_key, create_if_missing=True)
            db.ensure_schema_valid()
            db.record_audit_event("VAULT_CREATED", "Encrypted vault created.")
            write_metadata_atomic(self.meta_path, metadata)
        except Exception:
            db.close()
            self.db_path.unlink(missing_ok=True)
            self.meta_path.unlink(missing_ok=True)
            raise
        finally:
            zero_bytearray(raw_key)

        self._db = db
        self._metadata = metadata
        self._failed_attempts = 0
        self._cooldown_until = 0.0
        self._auto_lock_seconds = int(db.get_setting("auto_lock_seconds", "300") or 300)
        self.touch_activity()
        logger.info("New encrypted vault created successfully.")
        return db

    def unlock_vault(self, master_password: str) -> VaultDatabase:
        """Verify master password via Argon2id and unlock the SQLCipher database."""
        now_mono = time.monotonic()
        if now_mono < self._cooldown_until:
            wait_sec = int(self._cooldown_until - now_mono) + 1
            raise AuthenticationError(
                f"Too many incorrect attempts. Please wait {wait_sec}s before trying again."
            )

        if not self.vault_exists():
            raise VaultNotInitializedError("No vault found yet. Set up your Master Password first.")
        if not self.db_path.exists():
            raise VaultCorruptedError(
                "Your encrypted vault database file is missing. You can restore it from a backup."
            )
        if not self.meta_path.exists():
            raise VaultCorruptedError(
                "Your vault metadata file is missing. You can restore your vault from a backup."
            )
        if not master_password:
            raise AuthenticationError("Please enter your Master Password.")

        metadata = load_metadata(self.meta_path)
        now_epoch = time.time()
        if metadata.cooldown_until_epoch > now_epoch:
            remaining = min(int(metadata.cooldown_until_epoch - now_epoch) + 1, MAX_COOLDOWN_SECONDS)
            self._cooldown_until = max(self._cooldown_until, now_mono + remaining)
            raise AuthenticationError(
                f"Too many incorrect attempts. Please wait {remaining}s before trying again."
            )

        if not verify_password_verifier(metadata.verifier, master_password):
            self._register_failed_attempt(metadata)
            logger.warning("Failed master password unlock attempt.")
            raise AuthenticationError("Incorrect Master Password. Please check and try again.")

        raw_key = derive_database_key(master_password, metadata.kdf_salt, metadata.kdf_params)
        db = VaultDatabase(self.db_path)
        try:
            db.open(raw_key, create_if_missing=False)
            db.ensure_schema_valid()
        except AuthenticationError:
            self._register_failed_attempt(metadata)
            db.close()
            raise
        except Exception:
            db.close()
            raise
        finally:
            zero_bytearray(raw_key)

        if metadata.failed_attempts > 0 or metadata.cooldown_until_epoch > 0.0:
            metadata = metadata.with_lockout(0, 0.0)
            write_metadata_atomic(self.meta_path, metadata)

        self._db = db
        self._metadata = metadata
        self._failed_attempts = 0
        self._cooldown_until = 0.0
        self._auto_lock_seconds = int(db.get_setting("auto_lock_seconds", "300") or 300)
        self.touch_activity()
        db.record_audit_event("VAULT_UNLOCKED", "Vault unlocked.")
        logger.info("Vault unlocked successfully.")
        return db

    def verify_master_password(self, master_password: str) -> bool:
        """Verify the Master Password for an unlocked vault with cooldown protection."""
        self.get_database()
        now_mono = time.monotonic()
        if now_mono < self._cooldown_until:
            wait_sec = int(self._cooldown_until - now_mono) + 1
            raise AuthenticationError(
                f"Too many incorrect attempts. Please wait {wait_sec}s before trying again."
            )
        if not master_password:
            raise AuthenticationError("Please enter your Master Password.")

        metadata = self.get_metadata()
        now_epoch = time.time()
        if metadata.cooldown_until_epoch > now_epoch:
            remaining = min(int(metadata.cooldown_until_epoch - now_epoch) + 1, MAX_COOLDOWN_SECONDS)
            self._cooldown_until = max(self._cooldown_until, now_mono + remaining)
            raise AuthenticationError(
                f"Too many incorrect attempts. Please wait {remaining}s before trying again."
            )

        if not verify_password_verifier(metadata.verifier, master_password):
            self._register_failed_attempt(metadata)
            logger.warning("Failed master password verification attempt.")
            raise AuthenticationError("Incorrect Master Password. Please check and try again.")

        if metadata.failed_attempts > 0 or metadata.cooldown_until_epoch > 0.0:
            metadata = metadata.with_lockout(0, 0.0)
            write_metadata_atomic(self.meta_path, metadata)
            self._metadata = metadata
        self._failed_attempts = 0
        self._cooldown_until = 0.0
        self.touch_activity()
        return True

    def ensure_not_auth_credential(self, candidate_password: str) -> None:
        """Reject any vault password entry matching the Master Password or Account Password."""
        if not candidate_password:
            return
        metadata = self.get_metadata()
        if verify_password_verifier(metadata.verifier, candidate_password):
            raise PasswordSeparationError(
                "CobaltKey authentication passwords cannot be saved as regular password entries."
            )
        if self._password_distinct_validator is not None:
            try:
                self._password_distinct_validator(candidate_password)
            except PasswordSeparationError as exc:
                raise PasswordSeparationError(
                    "CobaltKey authentication passwords cannot be saved as regular password entries."
                ) from exc

    def authorize_sensitive_action(
        self, master_password: str, ttl_seconds: float = 300.0
    ) -> ReauthGrant:
        """Verify Master Password and issue a short-lived, single-use authorization grant."""
        self.verify_master_password(master_password)
        token = secrets.token_urlsafe(24)
        self._reauth_grants[token] = time.monotonic() + max(10.0, float(ttl_seconds))
        return ReauthGrant(token=token)

    def require_reauth(
        self,
        *,
        reauth_grant: ReauthGrant | None = None,
        master_password: str | None = None,
    ) -> None:
        """Enforce Master Password verification via a valid grant or direct password."""
        self.get_database()
        if master_password is not None:
            self.verify_master_password(master_password)
            return
        if reauth_grant is not None and isinstance(reauth_grant, ReauthGrant):
            expires = self._reauth_grants.pop(reauth_grant.token, None)
            if expires is not None and time.monotonic() <= expires:
                self.touch_activity()
                return
        raise AuthenticationError("Master password verification is required to perform this action.")

    def lock(self, reason: str = "manual") -> None:
        """Close the database connection and clear active session state."""
        self._reauth_grants.clear()
        if self._db is not None:
            self._db.close()
            self._db = None
        self._metadata = None
        self._last_activity = 0.0
        logger.info("Vault locked (%s).", reason)

    def change_master_password(
        self,
        current_password: str,
        new_password: str,
        confirm_password: str,
    ) -> None:
        """Verify current password, rotate KDF salt & verifier, and rekey SQLCipher DB."""
        db = self.get_database()
        metadata = self.get_metadata()

        if not verify_password_verifier(metadata.verifier, current_password):
            logger.warning("Master password change rejected: current password incorrect.")
            raise AuthenticationError("Your current Master Password is incorrect.")

        if new_password != confirm_password:
            raise ValidationError("Your new Master Password entries don't match.")
        if new_password == current_password:
            raise ValidationError("Your new Master Password must be different from the current one.")

        ok, errors = validate_master_password(new_password)
        if not ok:
            raise WeakPasswordError(" ".join(errors))

        if self._password_distinct_validator is not None:
            self._password_distinct_validator(new_password)

        # Safety snapshot before rekeying so a mid-operation failure never bricks the vault
        backup_db_tmp = self.db_path.with_suffix(".rekey_bak")
        backup_meta_tmp = self.meta_path.with_suffix(".rekey_bak")
        shutil.copy2(self.db_path, backup_db_tmp)
        shutil.copy2(self.meta_path, backup_meta_tmp)
        restrict_path_permissions(backup_db_tmp, is_dir=False)
        restrict_path_permissions(backup_meta_tmp, is_dir=False)

        new_kdf_salt = generate_salt()
        new_verifier = create_password_verifier(new_password, self.kdf_params)
        new_metadata = VaultMetadata(
            version=METADATA_VERSION,
            vault_id=metadata.vault_id,
            kdf_params=self.kdf_params,
            kdf_salt=new_kdf_salt,
            verifier=new_verifier,
            created_at=metadata.created_at,
        )
        new_key = derive_database_key(new_password, new_kdf_salt, self.kdf_params)
        try:
            db.rekey(new_key)
            write_metadata_atomic(self.meta_path, new_metadata)
            db.record_audit_event("MASTER_PASSWORD_CHANGED", "Master Password updated.")
            self._metadata = new_metadata
            logger.info("Master password and SQLCipher encryption key rotated.")
        except Exception:
            db.close()
            self._db = None
            if backup_db_tmp.exists():
                shutil.move(str(backup_db_tmp), str(self.db_path))
                restrict_path_permissions(self.db_path, is_dir=False)
            if backup_meta_tmp.exists():
                shutil.move(str(backup_meta_tmp), str(self.meta_path))
                restrict_path_permissions(self.meta_path, is_dir=False)
            raise
        finally:
            zero_bytearray(new_key)
            secure_delete_file(backup_db_tmp)
            secure_delete_file(backup_meta_tmp)

        self.touch_activity()

    def _register_failed_attempt(self, metadata: VaultMetadata | None = None) -> None:
        base_attempts = metadata.failed_attempts if metadata is not None else 0
        self._failed_attempts = max(self._failed_attempts, base_attempts) + 1
        cooldown_epoch = 0.0
        if self._failed_attempts >= 5:
            exponent = min(self._failed_attempts - 5, 6)
            delay = min(MAX_COOLDOWN_SECONDS, 2 ** exponent)
            self._cooldown_until = time.monotonic() + delay
            cooldown_epoch = time.time() + delay
        if metadata is not None and self.meta_path.exists():
            try:
                write_metadata_atomic(
                    self.meta_path,
                    metadata.with_lockout(self._failed_attempts, cooldown_epoch),
                )
            except OSError:
                pass
