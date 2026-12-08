"""Domain-specific exceptions for CobaltKey."""

from __future__ import annotations


class VaultError(Exception):
    """Base exception for all CobaltKey errors."""


class CryptoDriverError(VaultError):
    """Raised when SQLCipher is missing or not active at runtime."""


class VaultNotInitializedError(VaultError):
    """Raised when attempting to unlock a vault that has not been created yet."""


class VaultAlreadyExistsError(VaultError):
    """Raised when attempting to overwrite an existing vault without authorization."""


class AuthenticationError(VaultError):
    """Raised when password verification fails or rate-limit cooldown is active."""


class VaultLockedError(VaultError):
    """Raised when accessing vault data while the session is locked."""


class VaultCorruptedError(VaultError):
    """Raised when vault metadata or SQLCipher integrity checks fail."""


class WeakPasswordError(VaultError):
    """Raised when a password fails minimum strength rules."""


class ValidationError(VaultError):
    """Raised when input data fails validation constraints."""


class PasswordSeparationError(ValidationError):
    """Raised when the Account/Backup Password matches the Master Password."""


class AccountError(VaultError):
    """Base exception for local account management operations."""


class AccountNotFoundError(AccountError):
    """Raised when a requested local account does not exist."""


class DuplicateAccountError(AccountError):
    """Raised when registering or updating an account with an email already in use."""


class RecordNotFoundError(VaultError):
    """Raised when an account entry or category does not exist."""


class DuplicateRecordError(VaultError):
    """Raised when attempting to create a conflicting duplicate record."""


class BackupError(VaultError):
    """Raised when encrypted backup creation, verification, or restoration fails."""


class MigrationError(VaultError):
    """Raised when legacy database inspection or migration fails."""
