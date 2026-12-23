"""Vault overview dashboard with health insights, empty state, and in-place password details."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.exceptions import VaultError
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import EmptyStateCard, PasswordDetailPanel, StatCard, make_card
from src.utils.clipboard import SecureClipboardManager


class DashboardView(QWidget):
    """Overview screen with in-place password details and edit handoff."""

    quick_add_requested = Signal()
    search_requested = Signal(str)
    edit_requested = Signal(int)
    status_message = Signal(str)

    def __init__(
        self,
        service: PasswordManagerService,
        clipboard: SecureClipboardManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._clipboard = clipboard
        self._user_first_name = ""
        self._selected_account_id: int | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(28, 24, 28, 24)
        outer.setSpacing(18)

        self._stack = QStackedWidget()
        outer.addWidget(self._stack, 1)

        self._overview_page = self._build_overview_page()
        self._detail_page = self._build_detail_page()
        self._stack.addWidget(self._overview_page)
        self._stack.addWidget(self._detail_page)

    def _build_overview_page(self) -> QWidget:
        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(18)

        # Header + Search
        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)
        self._title_lbl = QLabel("Vault Overview")
        self._title_lbl.setObjectName("PageTitle")
        self._subtitle_lbl = QLabel("Your logins are encrypted locally on this device.")
        self._subtitle_lbl.setObjectName("PageSubtitle")
        title_box.addWidget(self._title_lbl)
        title_box.addWidget(self._subtitle_lbl)

        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search logins, websites, or usernames...")
        self._search_input.setMaximumWidth(320)
        self._search_input.returnPressed.connect(
            lambda: self.search_requested.emit(self._search_input.text())
        )

        header.addLayout(title_box)
        header.addStretch()
        header.addWidget(self._search_input)
        root.addLayout(header)

        # Stat Cards Row
        stats_grid = QGridLayout()
        stats_grid.setSpacing(12)
        self._card_total = StatCard("Saved Logins", "0", "Stored locally")
        self._card_strong = StatCard("Strong Passwords", "0", "Good protection")
        self._card_weak = StatCard("Needs Attention", "0", "Weak or reused")
        self._card_security = StatCard("Vault Status", "Protected", "Encrypted offline")
        stats_grid.addWidget(self._card_total, 0, 0)
        stats_grid.addWidget(self._card_strong, 0, 1)
        stats_grid.addWidget(self._card_weak, 0, 2)
        stats_grid.addWidget(self._card_security, 0, 3)
        root.addLayout(stats_grid)

        # Strength Health Card
        health_card, health_layout = make_card()
        health_header = QHBoxLayout()
        health_title = QLabel("Password Health")
        health_title.setObjectName("SectionTitle")
        self._health_badge = QLabel("Ready")
        self._health_badge.setObjectName("BadgeSuccess")
        health_header.addWidget(health_title)
        health_header.addStretch()
        health_header.addWidget(self._health_badge)

        self._health_bar = QProgressBar()
        self._health_bar.setRange(0, 100)
        self._health_bar.setTextVisible(False)
        self._health_bar.setFixedHeight(9)

        self._health_caption = QLabel("Add your first login to track password health.")
        self._health_caption.setObjectName("MutedText")
        health_layout.addLayout(health_header)
        health_layout.addWidget(self._health_bar)
        health_layout.addWidget(self._health_caption)
        root.addWidget(health_card)

        # Empty state when no passwords exist yet
        self._empty_card = EmptyStateCard(
            "key",
            "Your vault is empty",
            "Save your first website login or generate a unique password to get started.",
            "Add First Login",
        )
        self._empty_card.action_clicked.connect(self.quick_add_requested.emit)
        root.addWidget(self._empty_card, 1)

        # Recent Lists Row + Add Login footer action
        self._lists_widget = QWidget()
        lists_outer = QVBoxLayout(self._lists_widget)
        lists_outer.setContentsMargins(0, 0, 0, 0)
        lists_outer.setSpacing(12)

        lists_row = QHBoxLayout()
        lists_row.setContentsMargins(0, 0, 0, 0)
        lists_row.setSpacing(14)

        added_card, added_layout = make_card()
        added_lbl = QLabel("Recently Added")
        added_lbl.setObjectName("SectionTitle")
        self._added_list = QListWidget()
        self._added_list.itemClicked.connect(self._on_item_activated)
        self._added_list.itemActivated.connect(self._on_item_activated)
        added_layout.addWidget(added_lbl)
        added_layout.addWidget(self._added_list)

        mod_card, mod_layout = make_card()
        mod_lbl = QLabel("Recently Updated")
        mod_lbl.setObjectName("SectionTitle")
        self._modified_list = QListWidget()
        self._modified_list.itemClicked.connect(self._on_item_activated)
        self._modified_list.itemActivated.connect(self._on_item_activated)
        mod_layout.addWidget(mod_lbl)
        mod_layout.addWidget(self._modified_list)

        lists_row.addWidget(added_card, 1)
        lists_row.addWidget(mod_card, 1)

        self._btn_add = QPushButton("+ Add Login")
        self._btn_add.setObjectName("PrimaryButton")
        self._btn_add.clicked.connect(self.quick_add_requested.emit)

        lists_outer.addLayout(lists_row, 1)
        lists_outer.addWidget(self._btn_add, alignment=Qt.AlignmentFlag.AlignLeft)
        root.addWidget(self._lists_widget, 1)
        return page

    def _build_detail_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("ScrollContainer")
        scroll.setWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)

        self._detail_panel = PasswordDetailPanel(
            back_label="Back to Overview",
            allow_edit=True,
        )
        self._detail_panel.back_requested.connect(self.reset_to_overview)
        self._detail_panel.edit_requested.connect(self._on_edit_clicked)
        self._detail_panel.copy_username_requested.connect(self._copy_username)
        self._detail_panel.copy_password_requested.connect(self._copy_password)
        layout.addWidget(self._detail_panel)
        return scroll

    def set_user_name(self, full_name: str) -> None:
        first = full_name.strip().split()[0] if full_name.strip() else ""
        self._user_first_name = first
        if first:
            self._title_lbl.setText(f"Welcome back, {first}")
        else:
            self._title_lbl.setText("Vault Overview")

    def reset_to_overview(self) -> None:
        """Return to the Overview list and clear transient detail state."""
        self._selected_account_id = None
        self._detail_panel.clear()
        self._stack.setCurrentWidget(self._overview_page)
        self.refresh()

    def show_account_details(self, account_id: int) -> None:
        """Load and display the given password's details inside Overview."""
        try:
            acc = self._service.get_account(account_id)
        except VaultError:
            self.reset_to_overview()
            return
        self._selected_account_id = acc.id
        self._detail_panel.set_account(acc)
        self._stack.setCurrentWidget(self._detail_page)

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
        self._card_security.set_value("Protected", "Encrypted offline")

        has_entries = ov.total_accounts > 0
        self._empty_card.setVisible(not has_entries)
        self._lists_widget.setVisible(has_entries)

        if not has_entries:
            self._health_bar.setValue(100)
            self._health_badge.setText("Ready")
            self._health_badge.setObjectName("BadgeSuccess")
            self._health_caption.setText("Add your first login to start tracking password health.")
        else:
            ratio = int((ov.strong_count / ov.total_accounts) * 100)
            self._health_bar.setValue(ratio)
            if ov.weak_count == 0 and ov.reused_count == 0:
                self._health_badge.setText("Healthy")
                self._health_badge.setObjectName("BadgeSuccess")
            elif ov.weak_count <= 2 and ov.reused_count == 0:
                self._health_badge.setText("Good — Minor Improvements")
                self._health_badge.setObjectName("BadgeWarning")
            else:
                self._health_badge.setText("Needs Attention")
                self._health_badge.setObjectName("BadgeDanger")
            self._health_caption.setText(
                f"{ov.strong_count} strong, {ov.fair_count} fair, {ov.weak_count} weak, "
                f"and {ov.reused_count} reused passwords."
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

        if self._stack.currentWidget() is self._detail_page and self._selected_account_id is not None:
            try:
                acc = self._service.get_account(self._selected_account_id)
                self._detail_panel.set_account(acc)
            except VaultError:
                self.reset_to_overview()

    def _on_item_activated(self, item: QListWidgetItem) -> None:
        account_id = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(account_id, int):
            self.show_account_details(account_id)

    def _on_edit_clicked(self) -> None:
        if self._selected_account_id is not None:
            self.edit_requested.emit(self._selected_account_id)

    def _copy_username(self, username: str) -> None:
        if self._clipboard is None:
            return
        self._clipboard.copy(username, is_secret=False)
        self.status_message.emit("Username copied to clipboard.")

    def _copy_password(self, password: str) -> None:
        if self._clipboard is None:
            return
        settings = self._service.get_settings()
        self._clipboard.copy(
            password,
            is_secret=True,
            clear_after_seconds=settings.clipboard_clear_seconds,
        )
        self.status_message.emit(
            f"Password copied — clears automatically in {settings.clipboard_clear_seconds}s."
        )
