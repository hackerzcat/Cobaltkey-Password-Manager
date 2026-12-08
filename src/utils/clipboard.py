"""Clipboard management with automatic timed clearing of copied secrets."""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Callable
from typing import Protocol


class ClipboardBackend(Protocol):
    """Protocol abstracting system clipboard read/write operations."""

    def get_text(self) -> str: ...

    def set_text(self, text: str) -> None: ...

    def clear(self) -> None: ...


class InMemoryClipboardBackend:
    """Thread-safe in-memory clipboard backend for headless tests."""

    def __init__(self) -> None:
        self._text = ""
        self._lock = threading.Lock()

    def get_text(self) -> str:
        with self._lock:
            return self._text

    def set_text(self, text: str) -> None:
        with self._lock:
            self._text = text

    def clear(self) -> None:
        with self._lock:
            self._text = ""


class QtClipboardBackend:
    """PySide6 QClipboard backend."""

    def __init__(self) -> None:
        from PySide6.QtGui import QGuiApplication

        self._app = QGuiApplication

    def get_text(self) -> str:
        clipboard = self._app.clipboard()
        return clipboard.text() if clipboard is not None else ""

    def set_text(self, text: str) -> None:
        clipboard = self._app.clipboard()
        if clipboard is not None:
            clipboard.setText(text)

    def clear(self) -> None:
        clipboard = self._app.clipboard()
        if clipboard is not None:
            clipboard.clear()
            clipboard.setText("")


class SecureClipboardManager:
    """Copies text to clipboard and schedules auto-clearing for secrets."""

    def __init__(
        self,
        backend: ClipboardBackend | None = None,
        default_clear_seconds: int = 20,
        on_cleared: Callable[[], None] | None = None,
    ) -> None:
        self._backend = backend if backend is not None else InMemoryClipboardBackend()
        self._default_clear_seconds = max(5, default_clear_seconds)
        self._on_cleared = on_cleared
        self._lock = threading.Lock()
        self._timer: threading.Timer | None = None
        self._last_secret_digest: str | None = None

    @property
    def default_clear_seconds(self) -> int:
        return self._default_clear_seconds

    @default_clear_seconds.setter
    def default_clear_seconds(self, seconds: int) -> None:
        self._default_clear_seconds = max(5, min(300, int(seconds)))

    def copy(self, text: str, is_secret: bool = True, clear_after_seconds: int | None = None) -> None:
        """Copy text to the clipboard; schedule auto-clear if `is_secret` is True."""
        with self._lock:
            self._cancel_timer_locked()
            self._backend.set_text(text)

            if not is_secret:
                self._last_secret_digest = None
                return

            digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
            self._last_secret_digest = digest
            delay = (
                max(5, int(clear_after_seconds))
                if clear_after_seconds is not None
                else self._default_clear_seconds
            )
            timer = threading.Timer(delay, self._clear_if_unchanged, args=(digest,))
            timer.daemon = True
            timer.start()
            self._timer = timer

    def clear_now(self) -> None:
        """Immediately clear the clipboard if it holds a previously copied secret."""
        with self._lock:
            self._cancel_timer_locked()
            expected_digest = self._last_secret_digest
            self._last_secret_digest = None

        if expected_digest is None:
            return

        current = self._backend.get_text()
        if current and hashlib.sha256(current.encode("utf-8")).hexdigest() == expected_digest:
            self._backend.clear()
            if self._on_cleared is not None:
                self._on_cleared()

    def shutdown(self) -> None:
        """Cancel timers and clear any lingering secret on lock/exit."""
        self.clear_now()

    def _cancel_timer_locked(self) -> None:
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def _clear_if_unchanged(self, expected_digest: str) -> None:
        cleared = False
        with self._lock:
            self._timer = None
            if self._last_secret_digest != expected_digest:
                return
            current = self._backend.get_text()
            if current and hashlib.sha256(current.encode("utf-8")).hexdigest() == expected_digest:
                self._backend.clear()
                cleared = True
            self._last_secret_digest = None

        if cleared and self._on_cleared is not None:
            self._on_cleared()
