"""Domain-specific exceptions for AegisVault."""

from __future__ import annotations


class VaultError(Exception):
    """Base exception for all password vault errors."""


class CryptoDriverError(VaultError):
    """Raised when SQLCipher is missing or not active at runtime."""


class VaultNotInitializedError(VaultError):
    """Raised when attempting to unlock a vault that has not been created yet."""


class VaultAlreadyExistsError(VaultError):
    """Raised when attempting to overwrite an existing vault without authorization."""


class AuthenticationError(VaultError):
    """Raised when master password verification fails or rate-limit cooldown is active."""


class VaultLockedError(VaultError):
    """Raised when accessing vault data while the session is locked."""


class VaultCorruptedError(VaultError):
    """Raised when vault metadata or SQLCipher integrity checks fail."""


class WeakPasswordError(VaultError):
    """Raised when a master password fails strength policy."""


class ValidationError(VaultError):
    """Raised when input data fails validation constraints."""


class RecordNotFoundError(VaultError):
    """Raised when an account or category does not exist."""


class DuplicateRecordError(VaultError):
    """Raised when attempting to create a conflicting duplicate record."""


class BackupError(VaultError):
    """Raised when encrypted backup creation or verification fails."""


class MigrationError(VaultError):
    """Raised when legacy database inspection or migration fails."""
