"""Main Dashboard screen displaying metrics, health overview, and recent activity."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.password_manager import PasswordManagerService
from src.ui.widgets import StatCard, make_card


class DashboardView(QWidget):
    """Overview screen — never displays plaintext passwords in previews."""

    quick_add_requested = Signal()
    search_requested = Signal(str)
    account_selected = Signal(int)

    def __init__(self, service: PasswordManagerService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        # Header + Search + Quick Add
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        title = QLabel("Security Dashboard")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Local-only encrypted vault overview")
        subtitle.setObjectName("PageSubtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search accounts, websites, or usernames...")
        self._search_input.setMaximumWidth(320)
        self._search_input.returnPressed.connect(
            lambda: self.search_requested.emit(self._search_input.text())
        )

        btn_add = QPushButton("+ Add Password")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(self.quick_add_requested.emit)

        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(self._search_input)
        header.addWidget(btn_add)
        root.addLayout(header)

        # Stat Cards Row
        stats_grid = QGridLayout()
        stats_grid.setSpacing(12)
        self._card_total = StatCard("Total Saved Accounts", "0", "Encrypted in SQLCipher")
        self._card_strong = StatCard("Strong Passwords", "0", "Score 65+")
        self._card_weak = StatCard("Needs Attention", "0", "Weak or reused")
        self._card_security = StatCard("Vault Encryption", "AES-256", "Argon2id + SQLCipher")
        stats_grid.addWidget(self._card_total, 0, 0)
        stats_grid.addWidget(self._card_strong, 0, 1)
        stats_grid.addWidget(self._card_weak, 0, 2)
        stats_grid.addWidget(self._card_security, 0, 3)
        root.addLayout(stats_grid)

        # Strength Health Card
        health_card, health_layout = make_card()
        health_header = QHBoxLayout()
        health_title = QLabel("Password Strength Overview")
        health_title.setObjectName("SectionTitle")
        self._health_badge = QLabel("Healthy")
        self._health_badge.setObjectName("BadgeSuccess")
        health_header.addWidget(health_title)
        health_header.addStretch()
        health_header.addWidget(self._health_badge)

        self._health_bar = QProgressBar()
        self._health_bar.setRange(0, 100)
        self._health_bar.setTextVisible(False)
        self._health_bar.setFixedHeight(10)

        self._health_caption = QLabel("No accounts added yet.")
        self._health_caption.setObjectName("MutedText")
        health_layout.addLayout(health_header)
        health_layout.addWidget(self._health_bar)
        health_layout.addWidget(self._health_caption)
        root.addWidget(health_card)

        # Recent Lists Row
        lists_row = QHBoxLayout()
        lists_row.setSpacing(14)

        added_card, added_layout = make_card()
        added_lbl = QLabel("Recently Added")
        added_lbl.setObjectName("SectionTitle")
        self._added_list = QListWidget()
        self._added_list.itemDoubleClicked.connect(self._on_item_activated)
        added_layout.addWidget(added_lbl)
        added_layout.addWidget(self._added_list)

        mod_card, mod_layout = make_card()
        mod_lbl = QLabel("Recently Modified")
        mod_lbl.setObjectName("SectionTitle")
        self._modified_list = QListWidget()
        self._modified_list.itemDoubleClicked.connect(self._on_item_activated)
        mod_layout.addWidget(mod_lbl)
        mod_layout.addWidget(self._modified_list)

        lists_row.addWidget(added_card, 1)
        lists_row.addWidget(mod_card, 1)
        root.addLayout(lists_row, 1)

    def refresh(self) -> None:
        summary = self._service.get_dashboard_summary()
        ov = summary.overview

        self._card_total.set_value(str(ov.total_accounts), f"{ov.favorites_count} favorites")
        self._card_strong.set_value(str(ov.strong_count), f"{ov.fair_count} fair strength")
        attention = ov.weak_count + ov.reused_count
        self._card_weak.set_value(
            str(attention),
            f"{ov.weak_count} weak • {ov.reused_count} reused",
        )
        self._card_security.set_value(
            "SQLCipher 4",
            f"v{summary.cipher_version} • Offline",
        )

        if ov.total_accounts == 0:
            self._health_bar.setValue(100)
            self._health_badge.setText("Ready")
            self._health_badge.setObjectName("BadgeSuccess")
            self._health_caption.setText("Add your first account to track password health.")
        else:
            ratio = int((ov.strong_count / ov.total_accounts) * 100)
            self._health_bar.setValue(ratio)
            if ov.weak_count == 0 and ov.reused_count == 0:
                self._health_badge.setText("Strong")
                self._health_badge.setObjectName("BadgeSuccess")
            elif ov.weak_count <= 2:
                self._health_badge.setText("Review Recommended")
                self._health_badge.setObjectName("BadgeWarning")
            else:
                self._health_badge.setText("Weak Passwords Found")
                self._health_badge.setObjectName("BadgeDanger")
            self._health_caption.setText(
                f"{ov.strong_count} strong, {ov.fair_count} fair, {ov.weak_count} weak, "
                f"and {ov.reused_count} reused credentials."
            )
        self._health_badge.style().unpolish(self._health_badge)
        self._health_badge.style().polish(self._health_badge)

        self._added_list.clear()
        for acc in summary.recently_added:
            item = QListWidgetItem(f"{acc.title}  —  {acc.username}  ({acc.category_name})")
            item.setData(Qt.ItemDataRole.UserRole, acc.id)
            self._added_list.addItem(item)

        self._modified_list.clear()
        for acc in summary.recently_modified:
            item = QListWidgetItem(f"{acc.title}  —  {acc.updated_at[:10]}")
            item.setData(Qt.ItemDataRole.UserRole, acc.id)
            self._modified_list.addItem(item)

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        account_id = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(account_id, int):
            self.account_selected.emit(account_id)
