"""Argon2id master password hashing and database key derivation.

Security design:
- Uses Argon2id (Type.ID) via argon2-cffi for both verification and key derivation.
- Master password verification and SQLCipher encryption key derivation ALWAYS use
  independently generated cryptographic salts (`secrets.token_bytes`).
- Neither the master password nor the derived key is ever persisted to disk.
"""

from __future__ import annotations

import base64
import secrets
from dataclasses import asdict, dataclass
from typing import Any

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.low_level import hash_secret_raw

from src.core.exceptions import VaultCorruptedError, VaultError

KEY_LENGTH_BYTES = 32  # 256-bit key for SQLCipher AES-256
SALT_LENGTH_BYTES = 16  # 128-bit cryptographic random salt


@dataclass(frozen=True)
class Argon2Params:
    """Parameters governing Argon2id KDF and password verification."""

    algorithm: str = "argon2id"
    time_cost: int = 3
    memory_cost: int = 65536  # 64 MiB
    parallelism: int = 4
    hash_len: int = KEY_LENGTH_BYTES
    salt_len: int = SALT_LENGTH_BYTES

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Argon2Params:
        try:
            algorithm = str(data.get("algorithm", "argon2id")).lower()
            if algorithm != "argon2id":
                raise VaultCorruptedError(f"Unsupported KDF algorithm: {algorithm}")
            time_cost = int(data["time_cost"])
            memory_cost = int(data["memory_cost"])
            parallelism = int(data["parallelism"])
            hash_len = int(data.get("hash_len", KEY_LENGTH_BYTES))
            salt_len = int(data.get("salt_len", SALT_LENGTH_BYTES))
        except (KeyError, TypeError, ValueError) as exc:
            raise VaultCorruptedError("Invalid Argon2id KDF parameters in metadata.") from exc

        if time_cost < 1 or memory_cost < 8192 or parallelism < 1 or hash_len != KEY_LENGTH_BYTES:
            raise VaultCorruptedError("Argon2id parameters violate minimum security floor.")

        return cls(
            algorithm="argon2id",
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
            hash_len=hash_len,
            salt_len=salt_len,
        )


def generate_salt(length: int = SALT_LENGTH_BYTES) -> bytes:
    """Generate a cryptographically secure random salt."""
    if length < 16:
        raise ValueError("Salt length must be at least 16 bytes.")
    return secrets.token_bytes(length)


def encode_salt(salt: bytes) -> str:
    """Encode raw salt bytes as URL-safe base64 ASCII string."""
    return base64.b64encode(salt).decode("ascii")


def decode_salt(encoded: str) -> bytes:
    """Decode base64-encoded salt string and validate minimum length."""
    try:
        raw = base64.b64decode(encoded.encode("ascii"), validate=True)
    except Exception as exc:
        raise VaultCorruptedError("Corrupted salt encoding in vault metadata.") from exc
    if len(raw) < 16:
        raise VaultCorruptedError("Salt length below minimum 16-byte threshold.")
    return raw


def create_password_verifier(
    master_password: str, params: Argon2Params | None = None
) -> str:
    """Create a salted Argon2id PHC verifier string (uses its own random salt)."""
    if not master_password:
        raise VaultError("Master password cannot be empty.")
    cfg = params or Argon2Params()
    hasher = PasswordHasher(
        time_cost=cfg.time_cost,
        memory_cost=cfg.memory_cost,
        parallelism=cfg.parallelism,
        hash_len=cfg.hash_len,
        salt_len=cfg.salt_len,
        type=Type.ID,
    )
    return hasher.hash(master_password)


def verify_password_verifier(verifier_hash: str, master_password: str) -> bool:
    """Verify a master password against an Argon2id PHC verifier string."""
    if not verifier_hash or not master_password:
        return False
    if not verifier_hash.startswith("$argon2id$"):
        raise VaultCorruptedError("Master password verifier is not Argon2id.")
    hasher = PasswordHasher(type=Type.ID)
    try:
        return bool(hasher.verify(verifier_hash, master_password))
    except VerifyMismatchError:
        return False
    except (VerificationError, InvalidHashError) as exc:
        raise VaultCorruptedError("Corrupted Argon2id verifier in vault metadata.") from exc


def derive_database_key(
    master_password: str,
    kdf_salt: bytes,
    params: Argon2Params | None = None,
) -> bytearray:
    """Derive a 256-bit SQLCipher encryption key using Argon2id.

    Returns a mutable bytearray so callers can zero out key bytes after
    applying them to the SQLCipher connection.
    """
    if not master_password:
        raise VaultError("Master password cannot be empty.")
    if len(kdf_salt) < 16:
        raise VaultError("KDF salt must be at least 16 bytes.")

    cfg = params or Argon2Params()
    raw_key = hash_secret_raw(
        secret=master_password.encode("utf-8"),
        salt=kdf_salt,
        time_cost=cfg.time_cost,
        memory_cost=cfg.memory_cost,
        parallelism=cfg.parallelism,
        hash_len=cfg.hash_len,
        type=Type.ID,
    )
    if len(raw_key) != KEY_LENGTH_BYTES:
        raise VaultError("Derived key length mismatch.")
    return bytearray(raw_key)


def format_sqlcipher_hex_key(raw_key: bytes | bytearray) -> str:
    """Format a 256-bit key into SQLCipher raw hex key syntax: x'<64 hex>'."""
    if len(raw_key) != KEY_LENGTH_BYTES:
        raise VaultError("SQLCipher key must be exactly 32 bytes (256 bits).")
    return f"x'{bytes(raw_key).hex()}'"
