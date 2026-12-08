"""About CobaltKey & security model screen."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from src.__init__ import __display_name__, __tagline__, __version__
from src.ui.icons import make_app_pixmap
from src.ui.widgets import make_card


class AboutView(QWidget):
    """Displays version, security model, and honest limitations."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel(f"About {__display_name__}")
        title.setObjectName("PageTitle")
        root.addWidget(title)

        card, layout = make_card()
        logo = QLabel()
        logo.setPixmap(make_app_pixmap(56))

        ver = QLabel(f"{__display_name__} v{__version__} — {__tagline__}")
        ver.setObjectName("SectionTitle")

        arch = QLabel(
            "How Your Data Is Protected:\n"
            "• Separate Account & Vault Credentials: Your Account Password signs you in and encrypts "
            "portable backups; your Master Password exclusively unlocks your vault.\n"
            "• Strong Key Derivation: Salted Argon2id protects your Account Password, Master Password, "
            "and database encryption key with independent random salts.\n"
            "• Full Vault Encryption: Logins, usernames, URLs, notes, and categories are encrypted on disk "
            "using SQLCipher 4 (AES-256) with integrity verification.\n"
            "• Offline by Design: Zero cloud servers, zero accounts on remote servers, and zero telemetry.\n\n"
            "Important Limitations to Know:\n"
            "• Local-first accounts cannot be reset by email. If you forget your Master Password, "
            "your vault cannot be decrypted.\n"
            "• No desktop software can protect against active malware or keyloggers already running "
            "on your computer.\n"
            "• Always keep verified encrypted backups (.ckbak) in a safe offline location."
        )
        arch.setObjectName("MutedText")
        arch.setWordWrap(True)

        layout.addWidget(logo)
        layout.addWidget(ver)
        layout.addWidget(arch)
        root.addWidget(card)
        root.addStretch()
