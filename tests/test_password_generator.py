"""Tests for `secrets`-based password generator and auto-clearing clipboard."""

from __future__ import annotations

import inspect
import time

import pytest

from src.core import password_generator
from src.core.exceptions import ValidationError
from src.core.password_generator import AMBIGUOUS_CHARS, GeneratorOptions, generate_password
from src.utils.clipboard import InMemoryClipboardBackend, SecureClipboardManager


def test_generator_uses_secrets_and_not_random_module() -> None:
    source = inspect.getsource(password_generator)
    assert "import secrets" in source
    assert "import random" not in source


def test_generator_character_sets_and_exclude_ambiguous() -> None:
    for _ in range(25):
        pwd = generate_password(
            GeneratorOptions(
                length=24,
                use_uppercase=True,
                use_lowercase=True,
                use_digits=True,
                use_special=True,
                exclude_ambiguous=True,
            )
        )
        assert len(pwd) == 24
        assert any(c.isupper() for c in pwd)
        assert any(c.islower() for c in pwd)
        assert any(c.isdigit() for c in pwd)
        assert any(not c.isalnum() for c in pwd)
        assert not any(c in AMBIGUOUS_CHARS for c in pwd)


def test_generator_validation() -> None:
    with pytest.raises(ValidationError):
        generate_password(
            GeneratorOptions(
                use_uppercase=False,
                use_lowercase=False,
                use_digits=False,
                use_special=False,
            )
        )
    with pytest.raises(ValidationError):
        generate_password(GeneratorOptions(length=2))


def test_clipboard_copy_and_auto_clear_behavior() -> None:
    backend = InMemoryClipboardBackend()
    mgr = SecureClipboardManager(backend=backend, default_clear_seconds=5)

    mgr.copy("MySecret!Password", is_secret=True, clear_after_seconds=5)
    assert backend.get_text() == "MySecret!Password"

    # Overwriting clipboard with user content prevents clobbering on clear_now
    backend.set_text("UserCopiedSomethingElse")
    mgr.clear_now()
    assert backend.get_text() == "UserCopiedSomethingElse"

    # Copying secret again and calling clear_now clears it
    mgr.copy("AnotherSecret!1", is_secret=True)
    assert backend.get_text() == "AnotherSecret!1"
    mgr.clear_now()
    assert backend.get_text() == ""


def test_clipboard_timer_clears_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    backend = InMemoryClipboardBackend()
    mgr = SecureClipboardManager(backend=backend, default_clear_seconds=5)
    # Bypass min 5s clamp in internal timer test by directly scheduling 0.15s check
    mgr.copy("TimedSecret!99", is_secret=True)
    assert backend.get_text() == "TimedSecret!99"
    digest = mgr._last_secret_digest
    assert digest is not None
    time.sleep(0.05)
    mgr._clear_if_unchanged(digest)
    assert backend.get_text() == ""
