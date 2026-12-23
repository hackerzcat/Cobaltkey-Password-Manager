"""Local-first user account management with Argon2id hashing and isolated vaults.

Security design:
- Accounts are stored locally on this device (`accounts.json`) with zero network calls.
- Account passwords are hashed using salted Argon2id (`$argon2id$`) and NEVER stored in plaintext.
- Each account owns an isolated vault directory (`vaults/<account_id>/`) protected by a separate
  Master Password that derives the SQLCipher AES-256 encryption key.
- Account Passwords and Master Passwords are verified to be strictly distinct.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import tempfile
import time
import uuid
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from src.core.authentication import ReauthGrant, VaultAuthManager, load_metadata
from src.core.encryption import (
    Argon2Params,
    create_password_verifier,
    verify_password_verifier,
)
from src.core.exceptions import (
    AccountError,
    AccountNotFoundError,
    AuthenticationError,
    DuplicateAccountError,
    PasswordSeparationError,
    ValidationError,
    WeakPasswordError,
)
from src.utils.paths import (
    get_account_vault_dir,
    get_accounts_registry_path,
    get_vault_db_path,
    get_vault_meta_path,
)
from src.utils.security import (
    ensure_secure_directory,
    restrict_path_permissions,
    secure_delete_directory,
    secure_delete_file,
    validate_account_password,
    validate_email_address,
    validate_full_name,
)

logger = logging.getLogger("cobaltkey.accounts")

REGISTRY_VERSION = 1
MAX_LOGIN_COOLDOWN_SECONDS = 120


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class AccountProfile:
    """Non-secret local user profile plus Argon2id password verifier."""

    account_id: str
    full_name: str
    email: str
    password_verifier: str
    created_at: str
    updated_at: str
    failed_attempts: int = 0
    cooldown_until_epoch: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "account_id": self.account_id,
            "full_name": self.full_name,
            "email": self.email,
            "password_verifier": self.password_verifier,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }
        if self.failed_attempts > 0 or self.cooldown_until_epoch > 0.0:
            payload["failed_attempts"] = self.failed_attempts
            payload["cooldown_until_epoch"] = self.cooldown_until_epoch
        return payload

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AccountProfile:
        if not isinstance(data, dict):
            raise AccountError("Account profile record must be a JSON object.")
        try:
            account_id = str(data["account_id"]).strip()
            full_name = str(data["full_name"]).strip()
            email = str(data["email"]).strip().lower()
            verifier = str(data["password_verifier"])
            created_at = str(data.get("created_at", ""))
            updated_at = str(data.get("updated_at", created_at))
            failed_attempts = max(0, int(data.get("failed_attempts", 0)))
            cooldown_until_epoch = max(0.0, float(data.get("cooldown_until_epoch", 0.0)))
        except (KeyError, TypeError, ValueError) as exc:
            raise AccountError("Corrupted account record in local registry.") from exc

        if not account_id or not full_name or not email:
            raise AccountError("Account record is missing required identity fields.")
        if not verifier.startswith("$argon2id$"):
            raise AccountError("Invalid account password verifier format.")

        return cls(
            account_id=account_id,
            full_name=full_name,
            email=email,
            password_verifier=verifier,
            created_at=created_at,
            updated_at=updated_at,
            failed_attempts=failed_attempts,
            cooldown_until_epoch=cooldown_until_epoch,
        )


class AccountManager:
    """Manages local user accounts, authentication, brute-force limits, and account deletion."""

    def __init__(
        self,
        data_dir: Path,
        kdf_params: Argon2Params | None = None,
    ) -> None:
        self.data_dir = data_dir
        self.registry_path = get_accounts_registry_path(data_dir)
        self.kdf_params = kdf_params or Argon2Params()
        self._unknown_failed_attempts = 0
        self._unknown_cooldown_until = 0.0

    def has_accounts(self) -> bool:
        return len(self.list_accounts()) > 0

    def has_legacy_standalone_vault(self) -> bool:
        """Detect an unlinked pre-account v1 vault directly in `data_dir`."""
        return (
            not self.has_accounts()
            and get_vault_db_path(self.data_dir).exists()
            and get_vault_meta_path(self.data_dir).exists()
        )

    def list_accounts(self) -> list[AccountProfile]:
        if not self.registry_path.exists():
            return []
        try:
            raw = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AccountError("Could not read the local accounts registry.") from exc

        if not isinstance(raw, dict) or not isinstance(raw.get("accounts", []), list):
            raise AccountError("Local accounts registry has an invalid structure.")

        return [AccountProfile.from_dict(item) for item in raw.get("accounts", [])]

    def get_account(self, account_id: str) -> AccountProfile:
        for acc in self.list_accounts():
            if acc.account_id == account_id:
                return acc
        raise AccountNotFoundError("That account could not be found.")

    def get_account_by_email(self, email: str) -> AccountProfile | None:
        normalized = email.strip().lower()
        for acc in self.list_accounts():
            if acc.email == normalized:
                return acc
        return None

    def get_vault_dir(self, account_id: str) -> Path:
        return ensure_secure_directory(get_account_vault_dir(self.data_dir, account_id))

    def create_vault_auth_manager(self, account_id: str) -> VaultAuthManager:
        """Build a VaultAuthManager bound to an account with Master != Account password enforcement."""
        vault_dir = self.get_vault_dir(account_id)

        def _ensure_distinct(candidate_master_pwd: str) -> None:
            self.ensure_distinct_from_account_password(account_id, candidate_master_pwd)

        return VaultAuthManager(
            vault_dir,
            kdf_params=self.kdf_params,
            password_distinct_validator=_ensure_distinct,
        )

    def register_account(
        self,
        full_name: str,
        email: str,
        account_password: str,
        confirm_password: str,
    ) -> AccountProfile:
        """Create a new local account after validating name, unique email, and strong password."""
        ok_name, clean_name, name_err = validate_full_name(full_name)
        if not ok_name:
            raise ValidationError(name_err)

        ok_email, clean_email, email_err = validate_email_address(email)
        if not ok_email:
            raise ValidationError(email_err)

        existing = self.list_accounts()
        if any(acc.email == clean_email for acc in existing):
            raise DuplicateAccountError(
                "An account with this email address already exists on this device. Please sign in instead."
            )

        if account_password != confirm_password:
            raise ValidationError("Your Account Password entries don't match. Please re-enter them.")

        ok_pwd, pwd_errors = validate_account_password(account_password)
        if not ok_pwd:
            raise WeakPasswordError(" ".join(pwd_errors))

        now = _utc_now_iso()
        verifier = create_password_verifier(account_password, self.kdf_params)
        profile = AccountProfile(
            account_id=str(uuid.uuid4()),
            full_name=clean_name,
            email=clean_email,
            password_verifier=verifier,
            created_at=now,
            updated_at=now,
        )
        self.get_vault_dir(profile.account_id)
        existing.append(profile)
        self._save_accounts(existing)
        logger.info("Registered local account id=%s.", profile.account_id)
        return profile

    def authenticate(self, email: str, account_password: str) -> AccountProfile:
        """Verify email and Account Password with persistent brute-force cooldown."""
        now_mono = time.monotonic()
        if now_mono < self._unknown_cooldown_until:
            wait_sec = int(self._unknown_cooldown_until - now_mono) + 1
            raise AuthenticationError(
                f"Too many failed sign-in attempts. Please wait {wait_sec}s before trying again."
            )

        ok_email, clean_email, email_err = validate_email_address(email)
        if not ok_email:
            raise AuthenticationError(email_err)
        if not account_password:
            raise AuthenticationError("Please enter your Account Password.")

        accounts = self.list_accounts()
        idx = next((i for i, acc in enumerate(accounts) if acc.email == clean_email), None)
        if idx is None:
            self._unknown_failed_attempts += 1
            if self._unknown_failed_attempts >= 5:
                exp = min(self._unknown_failed_attempts - 5, 6)
                delay = min(MAX_LOGIN_COOLDOWN_SECONDS, 2 ** exp)
                self._unknown_cooldown_until = now_mono + delay
            logger.warning("Failed sign-in attempt for unknown email.")
            raise AuthenticationError(
                "We couldn't find an account matching that email and password."
            )

        profile = accounts[idx]
        now_epoch = time.time()
        if profile.cooldown_until_epoch > now_epoch:
            wait_sec = min(int(profile.cooldown_until_epoch - now_epoch) + 1, MAX_LOGIN_COOLDOWN_SECONDS)
            raise AuthenticationError(
                f"Too many failed sign-in attempts. Please wait {wait_sec}s before trying again."
            )

        if not verify_password_verifier(profile.password_verifier, account_password):
            attempts = profile.failed_attempts + 1
            cooldown_epoch = 0.0
            if attempts >= 5:
                exp = min(attempts - 5, 6)
                delay = min(MAX_LOGIN_COOLDOWN_SECONDS, 2 ** exp)
                cooldown_epoch = now_epoch + delay
            accounts[idx] = replace(
                profile,
                failed_attempts=attempts,
                cooldown_until_epoch=cooldown_epoch,
            )
            self._save_accounts(accounts)
            logger.warning("Failed sign-in attempt for account id=%s.", profile.account_id)
            raise AuthenticationError(
                "Incorrect email or Account Password. Remember, your Account Password may differ from your Master Password."
            )

        self._unknown_failed_attempts = 0
        self._unknown_cooldown_until = 0.0
        if profile.failed_attempts > 0 or profile.cooldown_until_epoch > 0.0:
            profile = replace(profile, failed_attempts=0, cooldown_until_epoch=0.0)
            accounts[idx] = profile
            self._save_accounts(accounts)

        logger.info("Signed in to account id=%s.", profile.account_id)
        return profile

    def verify_account_password(self, account_id: str, account_password: str) -> bool:
        """Verify an Account Password for a logged-in account (with cooldown protection)."""
        if not account_password:
            return False
        accounts = self.list_accounts()
        idx = next((i for i, a in enumerate(accounts) if a.account_id == account_id), None)
        if idx is None:
            raise AccountNotFoundError("That account could not be found.")
        profile = accounts[idx]
        now_epoch = time.time()
        if profile.cooldown_until_epoch > now_epoch:
            wait_sec = min(int(profile.cooldown_until_epoch - now_epoch) + 1, MAX_LOGIN_COOLDOWN_SECONDS)
            raise AuthenticationError(
                f"Too many incorrect password attempts. Please wait {wait_sec}s before trying again."
            )
        if not verify_password_verifier(profile.password_verifier, account_password):
            attempts = profile.failed_attempts + 1
            cooldown_epoch = 0.0
            if attempts >= 5:
                exp = min(attempts - 5, 6)
                cooldown_epoch = now_epoch + min(MAX_LOGIN_COOLDOWN_SECONDS, 2 ** exp)
            accounts[idx] = replace(
                profile,
                failed_attempts=attempts,
                cooldown_until_epoch=cooldown_epoch,
            )
            self._save_accounts(accounts)
            return False
        if profile.failed_attempts > 0 or profile.cooldown_until_epoch > 0.0:
            accounts[idx] = replace(profile, failed_attempts=0, cooldown_until_epoch=0.0)
            self._save_accounts(accounts)
        return True

    def ensure_distinct_from_account_password(
        self, account_id: str, candidate_master_password: str
    ) -> None:
        """Reject any Master Password that equals the user's Account Password."""
        profile = self.get_account(account_id)
        if verify_password_verifier(profile.password_verifier, candidate_master_password):
            raise PasswordSeparationError(
                "Your Master Password must be different from your Account Password. "
                "Keeping them separate protects your saved logins even if your sign-in password is exposed."
            )

    def update_profile(
        self,
        account_id: str,
        full_name: str,
        email: str,
        *,
        vault_auth: VaultAuthManager | None = None,
        reauth_grant: ReauthGrant | None = None,
        master_password: str | None = None,
    ) -> AccountProfile:
        """Update an account's display name or email address."""
        if vault_auth is not None and vault_auth.vault_exists():
            vault_auth.require_reauth(reauth_grant=reauth_grant, master_password=master_password)
        ok_name, clean_name, name_err = validate_full_name(full_name)
        if not ok_name:
            raise ValidationError(name_err)

        ok_email, clean_email, email_err = validate_email_address(email)
        if not ok_email:
            raise ValidationError(email_err)

        accounts = self.list_accounts()
        idx = next((i for i, a in enumerate(accounts) if a.account_id == account_id), None)
        if idx is None:
            raise AccountNotFoundError("That account could not be found.")

        if any(a.email == clean_email and a.account_id != account_id for a in accounts):
            raise DuplicateAccountError("Another account on this device already uses that email address.")

        updated = replace(
            accounts[idx],
            full_name=clean_name,
            email=clean_email,
            updated_at=_utc_now_iso(),
        )
        accounts[idx] = updated
        self._save_accounts(accounts)
        logger.info("Updated profile for account id=%s.", account_id)
        return updated

    def change_account_password(
        self,
        account_id: str,
        current_password: str,
        new_password: str,
        confirm_password: str,
        vault_auth: VaultAuthManager | None = None,
    ) -> AccountProfile:
        """Change the Account Password while ensuring it remains distinct from the Master Password."""
        if not self.verify_account_password(account_id, current_password):
            raise AuthenticationError("Your current Account Password is incorrect.")

        if new_password != confirm_password:
            raise ValidationError("Your new Account Password entries don't match.")
        if new_password == current_password:
            raise ValidationError("Your new Account Password must be different from your current one.")

        ok_pwd, pwd_errors = validate_account_password(new_password)
        if not ok_pwd:
            raise WeakPasswordError(" ".join(pwd_errors))

        # Ensure Account Password never matches the vault's Master Password
        if vault_auth is not None and vault_auth.vault_exists():
            meta = load_metadata(vault_auth.meta_path)
            if verify_password_verifier(meta.verifier, new_password):
                raise PasswordSeparationError(
                    "Your Account Password must be different from your Master Password."
                )

        accounts = self.list_accounts()
        idx = next((i for i, a in enumerate(accounts) if a.account_id == account_id), None)
        if idx is None:
            raise AccountNotFoundError("That account could not be found.")

        new_verifier = create_password_verifier(new_password, self.kdf_params)
        updated = replace(
            accounts[idx],
            password_verifier=new_verifier,
            updated_at=_utc_now_iso(),
            failed_attempts=0,
            cooldown_until_epoch=0.0,
        )
        accounts[idx] = updated
        self._save_accounts(accounts)
        logger.info("Changed Account Password for account id=%s.", account_id)
        return updated

    def link_existing_vault(self, account_id: str, source_vault_dir: Path) -> None:
        """Move a legacy v1 standalone vault into an account's isolated vault directory."""
        src_db = get_vault_db_path(source_vault_dir)
        src_meta = get_vault_meta_path(source_vault_dir)
        if not src_db.exists() or not src_meta.exists():
            raise AccountError("No existing vault database found to link.")

        target_dir = self.get_vault_dir(account_id)
        target_db = get_vault_db_path(target_dir)
        target_meta = get_vault_meta_path(target_dir)
        if target_db.exists() or target_meta.exists():
            raise AccountError("Target account already has an initialized vault.")

        shutil.copy2(src_db, target_db)
        shutil.copy2(src_meta, target_meta)
        restrict_path_permissions(target_db, is_dir=False)
        restrict_path_permissions(target_meta, is_dir=False)

        secure_delete_file(src_db)
        secure_delete_file(src_meta)
        logger.info("Linked standalone vault into account id=%s.", account_id)

    def delete_account(
        self,
        account_id: str,
        account_password: str,
        vault_auth: VaultAuthManager | None = None,
    ) -> None:
        """Verify Account Password, securely delete vault data, and remove the account."""
        if not self.verify_account_password(account_id, account_password):
            raise AuthenticationError("Incorrect Account Password. Account deletion was cancelled.")

        if vault_auth is not None:
            vault_auth.lock(reason="account_deleted")

        vault_dir = get_account_vault_dir(self.data_dir, account_id)
        secure_delete_directory(vault_dir)

        accounts = [acc for acc in self.list_accounts() if acc.account_id != account_id]
        self._save_accounts(accounts)
        logger.info("Permanently deleted local account id=%s and its vault data.", account_id)

    def _save_accounts(self, accounts: list[AccountProfile]) -> None:
        ensure_secure_directory(self.data_dir)
        payload = json.dumps(
            {
                "version": REGISTRY_VERSION,
                "accounts": [acc.to_dict() for acc in accounts],
            },
            indent=2,
            sort_keys=True,
        )
        fd, tmp_name = tempfile.mkstemp(
            prefix=".accounts_", suffix=".tmp", dir=str(self.data_dir)
        )
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_path, self.registry_path)
            restrict_path_permissions(self.registry_path, is_dir=False)
        except Exception:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            raise
