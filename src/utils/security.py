"""Security utilities: password policy, input validation, strength analysis, permissions, deletion."""

from __future__ import annotations

import logging
import math
import os
import platform
import re
import shutil
import stat
import subprocess
from dataclasses import dataclass
from pathlib import Path

logger = logging.getLogger(__name__)

COMMON_WEAK_PASSWORDS = frozenset(
    {
        "password",
        "password123",
        "password123!",
        "12345678",
        "123456789",
        "1234567890",
        "qwerty123",
        "admin123",
        "letmein",
        "welcome1",
        "iloveyou",
        "changeme",
        "master123",
        "passw0rd",
        "passw0rd!",
    }
)

MASTER_PASSWORD_MIN_LENGTH = 10
ACCOUNT_PASSWORD_MIN_LENGTH = 8

_EMAIL_REGEX = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


@dataclass(frozen=True)
class PasswordRuleCheck:
    """Detailed rule evaluation for a password."""

    min_length: bool
    has_upper: bool
    has_lower: bool
    has_digit: bool
    has_special: bool
    not_common: bool

    @property
    def is_valid(self) -> bool:
        return (
            self.min_length
            and self.has_upper
            and self.has_lower
            and self.has_digit
            and self.has_special
            and self.not_common
        )


@dataclass(frozen=True)
class PasswordStrengthReport:
    """Human-readable strength analysis of a password."""

    score: int  # 0..100
    label: str  # Very Weak, Weak, Fair, Strong, Very Strong
    entropy_bits: float
    checks: PasswordRuleCheck


def validate_full_name(full_name: str) -> tuple[bool, str, str]:
    """Validate and normalize a user's full name."""
    cleaned = " ".join(full_name.strip().split())
    if not cleaned:
        return False, "", "Please enter your full name."
    if len(cleaned) < 2:
        return False, "", "Full name must be at least 2 characters long."
    if len(cleaned) > 100:
        return False, "", "Full name must be 100 characters or fewer."
    if any(ord(ch) < 32 for ch in cleaned):
        return False, "", "Full name contains unsupported control characters."
    return True, cleaned, ""


def validate_email_address(email: str) -> tuple[bool, str, str]:
    """Validate and normalize an email address to lowercase."""
    cleaned = email.strip().lower()
    if not cleaned:
        return False, "", "Please enter your email address."
    if len(cleaned) > 254 or not _EMAIL_REGEX.match(cleaned):
        return False, "", "Please enter a valid email address (for example, alex@example.com)."
    return True, cleaned, ""


def check_password_rules(
    password: str, min_length: int = MASTER_PASSWORD_MIN_LENGTH
) -> PasswordRuleCheck:
    """Evaluate password against complexity and common-password rules."""
    lowered = password.lower().strip()
    alnum_only = re.sub(r"[^a-z0-9]", "", lowered)
    return PasswordRuleCheck(
        min_length=len(password) >= min_length,
        has_upper=bool(re.search(r"[A-Z]", password)),
        has_lower=bool(re.search(r"[a-z]", password)),
        has_digit=bool(re.search(r"[0-9]", password)),
        has_special=bool(re.search(r"[^A-Za-z0-9]", password)),
        not_common=(
            lowered not in COMMON_WEAK_PASSWORDS
            and alnum_only not in COMMON_WEAK_PASSWORDS
            and len(set(password)) > 3
        ),
    )


def analyze_password_strength(
    password: str, min_length: int = MASTER_PASSWORD_MIN_LENGTH
) -> PasswordStrengthReport:
    """Compute a password strength score (0-100), label, and estimated entropy."""
    checks = check_password_rules(password, min_length=min_length)
    if not password:
        return PasswordStrengthReport(score=0, label="Very Weak", entropy_bits=0.0, checks=checks)

    pool_size = 0
    if checks.has_lower:
        pool_size += 26
    if checks.has_upper:
        pool_size += 26
    if checks.has_digit:
        pool_size += 10
    if checks.has_special:
        pool_size += 32
    pool_size = max(pool_size, 1)

    entropy_bits = len(password) * math.log2(pool_size)
    if not checks.not_common:
        entropy_bits = min(entropy_bits, 20.0)

    unique_ratio = len(set(password)) / len(password)
    effective_entropy = entropy_bits * (0.5 + 0.5 * unique_ratio)

    score = int(min(100, max(0, (effective_entropy / 85.0) * 100)))
    if not checks.not_common:
        score = min(score, 20)

    if score < 25:
        label = "Very Weak"
    elif score < 45:
        label = "Weak"
    elif score < 65:
        label = "Fair"
    elif score < 85:
        label = "Strong"
    else:
        label = "Very Strong"

    return PasswordStrengthReport(
        score=score,
        label=label,
        entropy_bits=round(effective_entropy, 1),
        checks=checks,
    )


def _validate_password_with_min_length(
    password: str, min_length: int, subject: str
) -> tuple[bool, list[str]]:
    if not password:
        return False, [f"{subject} cannot be empty."]

    checks = check_password_rules(password, min_length=min_length)
    errors: list[str] = []
    if not checks.min_length:
        errors.append(f"Use at least {min_length} characters.")
    if not checks.has_upper:
        errors.append("Include at least one uppercase letter (A-Z).")
    if not checks.has_lower:
        errors.append("Include at least one lowercase letter (a-z).")
    if not checks.has_digit:
        errors.append("Include at least one number (0-9).")
    if not checks.has_special:
        errors.append("Include at least one special character (e.g., !@#$%).")
    if not checks.not_common:
        errors.append("Avoid common words or overly repetitive characters.")

    return len(errors) == 0, errors


def validate_master_password(password: str) -> tuple[bool, list[str]]:
    """Validate master password strength and return (ok, list_of_error_messages)."""
    return _validate_password_with_min_length(
        password, MASTER_PASSWORD_MIN_LENGTH, "Master password"
    )


def validate_account_password(password: str) -> tuple[bool, list[str]]:
    """Validate account password strength and return (ok, list_of_error_messages)."""
    return _validate_password_with_min_length(
        password, ACCOUNT_PASSWORD_MIN_LENGTH, "Account password"
    )


def zero_bytearray(buffer: bytearray | None) -> None:
    """Best-effort in-place zeroing of a mutable bytearray.

    Note: Python strings and immutable bytes objects cannot be guaranteed
    to be erased from process memory by CPython. Minimizing secret lifetime
    and zeroing mutable key buffers reduces exposure windows.
    """
    if buffer is None:
        return
    for idx in range(len(buffer)):
        buffer[idx] = 0


def secure_delete_file(path: Path) -> None:
    """Best-effort zero-overwrite before removing a local sensitive file."""
    if not path.exists() or not path.is_file():
        return
    try:
        size = path.stat().st_size
        if size > 0:
            with path.open("r+b") as handle:
                remaining = size
                zeros = b"\x00" * min(65536, size)
                while remaining > 0:
                    chunk = zeros if remaining >= len(zeros) else b"\x00" * remaining
                    handle.write(chunk)
                    remaining -= len(chunk)
                handle.flush()
                os.fsync(handle.fileno())
    except OSError as exc:
        logger.warning("Best-effort overwrite failed for %s: %s", path.name, exc)
    finally:
        path.unlink(missing_ok=True)


def secure_delete_directory(directory: Path) -> None:
    """Best-effort overwrite and removal of an entire local vault directory."""
    if not directory.exists():
        return
    for item in sorted(directory.rglob("*"), reverse=True):
        if item.is_file():
            secure_delete_file(item)
        elif item.is_dir():
            try:
                item.rmdir()
            except OSError:
                pass
    shutil.rmtree(directory, ignore_errors=True)


def hide_path(path: Path) -> bool:
    """Apply OS-supported hidden attributes to a file or directory (concealment layer)."""
    if not path.exists():
        return False

    system = platform.system()
    if system == "Windows":
        try:
            import ctypes

            FILE_ATTRIBUTE_HIDDEN = 0x02
            kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
            attrs = kernel32.GetFileAttributesW(str(path))
            if attrs == -1:
                return False
            if attrs & FILE_ATTRIBUTE_HIDDEN:
                return True
            return bool(kernel32.SetFileAttributesW(str(path), attrs | FILE_ATTRIBUTE_HIDDEN))
        except (AttributeError, OSError):
            return False

    if system == "Darwin":
        if hasattr(os, "chflags"):
            try:
                UF_HIDDEN = 0x8000
                st = path.stat()
                os.chflags(path, getattr(st, "st_flags", 0) | UF_HIDDEN)  # type: ignore[attr-defined]
                return True
            except OSError:
                return False
        return path.name.startswith(".")

    return path.name.startswith(".")


def restrict_path_permissions(path: Path, is_dir: bool = False) -> bool:
    """Apply restrictive owner-only filesystem permissions and directory concealment.

    On Windows, FILE_ATTRIBUTE_HIDDEN is applied to directories so internal files are
    concealed from ordinary browsing without triggering Windows CREATE_ALWAYS
    PermissionError when existing files are reopened for writing (e.g. logs, SQLCipher).
    """
    if not path.exists():
        return False

    system = platform.system()
    if is_dir or system != "Windows":
        hide_path(path)
    if system != "Windows":
        try:
            mode = (stat.S_IRWXU) if is_dir else (stat.S_IRUSR | stat.S_IWUSR)
            os.chmod(path, mode)
            return True
        except OSError as exc:
            logger.warning("Failed to set POSIX permissions on %s: %s", path.name, exc)
            return False

    # Windows: restrict ACL to current user via icacls.
    user = os.environ.get("USERNAME")
    domain = os.environ.get("USERDOMAIN")
    principal = f"{domain}\\{user}" if domain and user else user
    if not principal:
        return False

    grant_spec = f"{principal}:(OI)(CI)F" if is_dir else f"{principal}:F"
    try:
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        result = subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", grant_spec],
            capture_output=True,
            text=True,
            check=False,
            creationflags=creationflags,
            timeout=5,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        logger.warning("Failed to tighten Windows ACL on %s: %s", path.name, exc)
        return False


def ensure_secure_directory(directory: Path) -> Path:
    """Create a directory if missing and apply restrictive owner permissions."""
    directory.mkdir(parents=True, exist_ok=True)
    restrict_path_permissions(directory, is_dir=True)
    return directory
