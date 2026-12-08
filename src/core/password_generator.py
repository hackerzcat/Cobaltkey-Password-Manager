"""Cryptographically secure password generator using Python's `secrets` module."""

from __future__ import annotations

import secrets
import string
from dataclasses import dataclass

from src.core.exceptions import ValidationError

UPPERCASE_CHARS = string.ascii_uppercase
LOWERCASE_CHARS = string.ascii_lowercase
DIGIT_CHARS = string.digits
SPECIAL_CHARS = "!@#$%^&*()-_=+[]{};:,.<>?/~"
AMBIGUOUS_CHARS = frozenset("0Ool1I|S5B8Z2")


@dataclass(frozen=True)
class GeneratorOptions:
    """Configuration options for generating a random password."""

    length: int = 16
    use_uppercase: bool = True
    use_lowercase: bool = True
    use_digits: bool = True
    use_special: bool = True
    exclude_ambiguous: bool = False


def _filter_chars(charset: str, exclude_ambiguous: bool) -> str:
    if not exclude_ambiguous:
        return charset
    return "".join(ch for ch in charset if ch not in AMBIGUOUS_CHARS)


def generate_password(options: GeneratorOptions | None = None) -> str:
    """Generate a cryptographically strong password using `secrets`."""
    opts = options or GeneratorOptions()
    if opts.length < 4 or opts.length > 128:
        raise ValidationError("Password length must be between 4 and 128 characters.")

    enabled_groups: list[str] = []
    if opts.use_uppercase:
        enabled_groups.append(_filter_chars(UPPERCASE_CHARS, opts.exclude_ambiguous))
    if opts.use_lowercase:
        enabled_groups.append(_filter_chars(LOWERCASE_CHARS, opts.exclude_ambiguous))
    if opts.use_digits:
        enabled_groups.append(_filter_chars(DIGIT_CHARS, opts.exclude_ambiguous))
    if opts.use_special:
        enabled_groups.append(_filter_chars(SPECIAL_CHARS, opts.exclude_ambiguous))

    enabled_groups = [grp for grp in enabled_groups if grp]
    if not enabled_groups:
        raise ValidationError("At least one character type must be enabled.")

    full_pool = "".join(enabled_groups)
    rng = secrets.SystemRandom()

    chars: list[str] = []
    # Guarantee at least one character from each enabled group when length permits
    if opts.length >= len(enabled_groups):
        for group in enabled_groups:
            chars.append(secrets.choice(group))

    remaining = opts.length - len(chars)
    for _ in range(remaining):
        chars.append(secrets.choice(full_pool))

    rng.shuffle(chars)
    return "".join(chars)
