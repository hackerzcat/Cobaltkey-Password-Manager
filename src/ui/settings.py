"""Application settings screen (auto-lock, clipboard clear timeout, theme, storage path)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.core.authentication import VaultAuthManager
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import make_card
from src.utils.clipboard import SecureClipboardManager


class SettingsView(QWidget):
    """Preferences stored securely inside the encrypted vault."""

    theme_changed = Signal(str)
    status_message = Signal(str)

    def __init__(
        self,
        auth_manager: VaultAuthManager,
        service: PasswordManagerService,
        clipboard: SecureClipboardManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._auth = auth_manager
        self._service = service
        self._clipboard = clipboard

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        title = QLabel("Preferences")
        title.setObjectName("PageTitle")
        sub = QLabel("Adjust automatic locking, clipboard clearing, appearance, and local storage.")
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

        card, layout = make_card()
        form = QFormLayout()
        form.setSpacing(12)

        self._auto_lock_spin = QSpinBox()
        self._auto_lock_spin.setRange(1, 60)
        self._auto_lock_spin.setSuffix(" minutes")

        self._clipboard_spin = QSpinBox()
        self._clipboard_spin.setRange(5, 120)
        self._clipboard_spin.setSuffix(" seconds")

        self._theme_combo = QComboBox()
        self._theme_combo.addItem("Dark Theme", "dark")
        self._theme_combo.addItem("Light Theme", "light")

        storage_row = QHBoxLayout()
        self._storage_lbl = QLabel("")
        self._storage_lbl.setObjectName("MutedText")
        self._storage_lbl.setWordWrap(True)
        btn_open_dir = QPushButton("Open Folder")
        btn_open_dir.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self._auth.data_dir)))
        )
        storage_row.addWidget(self._storage_lbl, 1)
        storage_row.addWidget(btn_open_dir)

        form.addRow("Lock vault after inactivity", self._auto_lock_spin)
        form.addRow("Clear copied passwords after", self._clipboard_spin)
        form.addRow("Appearance", self._theme_combo)
        form.addRow("Vault folder", storage_row)

        btn_save = QPushButton("Save Preferences")
        btn_save.setObjectName("PrimaryButton")
        btn_save.clicked.connect(self._save)

        layout.addLayout(form)
        layout.addWidget(btn_save, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(card)
        root.addStretch()

    def refresh(self) -> None:
        settings = self._service.get_settings()
        self._auto_lock_spin.setValue(max(1, settings.auto_lock_seconds // 60))
        self._clipboard_spin.setValue(settings.clipboard_clear_seconds)
        idx = self._theme_combo.findData(settings.theme)
        if idx >= 0:
            self._theme_combo.setCurrentIndex(idx)
        self._storage_lbl.setText(str(self._auth.data_dir))

    def _save(self) -> None:
        theme = str(self._theme_combo.currentData())
        clip_sec = int(self._clipboard_spin.value())
        auto_lock_sec = int(self._auto_lock_spin.value()) * 60
        updated = self._service.update_settings(
            auto_lock_seconds=auto_lock_sec,
            clipboard_clear_seconds=clip_sec,
            theme=theme,
        )
        self._clipboard.default_clear_seconds = updated.clipboard_clear_seconds
        self.theme_changed.emit(updated.theme)
        self.status_message.emit("Preferences saved.")
