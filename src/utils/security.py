"""Security utilities: password policy, strength analysis, permissions, buffer clearing."""

from __future__ import annotations

import logging
import math
import os
import platform
import re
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

    # Penalize simple repeats like "aaaa" or sequential patterns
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


def validate_master_password(password: str) -> tuple[bool, list[str]]:
    """Validate master password strength and return (ok, list_of_error_messages)."""
    if not password:
        return False, ["Master password cannot be empty."]

    checks = check_password_rules(password, min_length=MASTER_PASSWORD_MIN_LENGTH)
    errors: list[str] = []
    if not checks.min_length:
        errors.append(f"Must be at least {MASTER_PASSWORD_MIN_LENGTH} characters long.")
    if not checks.has_upper:
        errors.append("Must include at least one uppercase letter.")
    if not checks.has_lower:
        errors.append("Must include at least one lowercase letter.")
    if not checks.has_digit:
        errors.append("Must include at least one digit.")
    if not checks.has_special:
        errors.append("Must include at least one special character.")
    if not checks.not_common:
        errors.append("Must not be a common or overly repetitive password.")

    return len(errors) == 0, errors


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


def restrict_path_permissions(path: Path, is_dir: bool = False) -> bool:
    """Apply restrictive owner-only filesystem permissions where supported.

    Returns True if permissions were applied cleanly, False otherwise.
    """
    if not path.exists():
        return False

    system = platform.system()
    if system != "Windows":
        try:
            mode = (stat.S_IRWXU) if is_dir else (stat.S_IRUSR | stat.S_IWUSR)
            os.chmod(path, mode)
            return True
        except OSError as exc:
            logger.warning("Failed to set POSIX permissions on %s: %s", path.name, exc)
            return False

    # Windows: restrict ACL to current user and SYSTEM via icacls.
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
