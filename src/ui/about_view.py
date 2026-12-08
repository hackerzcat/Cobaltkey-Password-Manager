"""About application & security architecture overview screen."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from src.__init__ import __display_name__, __version__
from src.ui.icons import make_app_pixmap
from src.ui.widgets import make_card


class AboutView(QWidget):
    """Displays version, cryptography stack, and honest security limitations."""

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

        ver = QLabel(f"Version {__version__} — Offline Desktop Edition")
        ver.setObjectName("SectionTitle")

        arch = QLabel(
            "Security Architecture:\n"
            "• Master Password Verification: Argon2id with independent 128-bit cryptographic salt\n"
            "• Database Key Derivation: Argon2id (256-bit key) with separate independent salt\n"
            "• Full Database Encryption: SQLCipher 4 AES-256 with HMAC-SHA512 per-page authentication\n"
            "• Password Generation: Python `secrets` CSPRNG\n"
            "• Privacy Guarantee: 100% local storage, zero cloud sync, zero telemetry\n\n"
            "Security Assumptions & Limitations:\n"
            "• No password manager can fully protect against active malware, keyloggers, "
            "or a compromised operating system.\n"
            "• Python's garbage-collected strings prevent guaranteed immediate RAM erasure; "
            "lock the vault when stepping away.\n"
            "• There is no master password recovery backdoor. Keep encrypted backups and remember "
            "your master password."
        )
        arch.setObjectName("MutedText")
        arch.setWordWrap(True)

        layout.addWidget(logo)
        layout.addWidget(ver)
        layout.addWidget(arch)
        root.addWidget(card)
        root.addStretch()
