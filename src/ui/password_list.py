"""All Passwords & Favorites view with search, category filter, and secure actions."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.database import AccountRecord
from src.core.exceptions import VaultError
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import make_card
from src.utils.clipboard import SecureClipboardManager
from src.utils.security import analyze_password_strength


class PasswordListView(QWidget):
    """Displays saved credentials (masked by default) with search, filter, copy & detail panel."""

    add_requested = Signal()
    edit_requested = Signal(int)
    status_message = Signal(str)

    def __init__(
        self,
        service: PasswordManagerService,
        clipboard: SecureClipboardManager,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._clipboard = clipboard
        self._favorites_only = False
        self._accounts_by_id: dict[int, AccountRecord] = {}
        self._detail_revealed = False

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # Header
        header = QHBoxLayout()
        self._title_lbl = QLabel("All Passwords")
        self._title_lbl.setObjectName("PageTitle")
        btn_add = QPushButton("+ Add Account")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(self.add_requested.emit)
        header.addWidget(self._title_lbl)
        header.addStretch()
        header.addWidget(btn_add)
        root.addLayout(header)

        # Filter bar
        filter_row = QHBoxLayout()
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search by title, website, username, or notes...")
        self._search_input.textChanged.connect(self._reload_table)

        self._category_combo = QComboBox()
        self._category_combo.setMinimumWidth(180)
        self._category_combo.currentIndexChanged.connect(self._reload_table)

        filter_row.addWidget(self._search_input, 1)
        filter_row.addWidget(self._category_combo)
        root.addLayout(filter_row)

        # Table + Detail split
        body = QHBoxLayout()
        body.setSpacing(14)

        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["Title", "Website", "Username", "Category", "Strength"]
        )
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.verticalHeader().setVisible(False)
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        self._table.itemDoubleClicked.connect(self._on_double_click)
        body.addWidget(self._table, 3)

        # Detail card
        detail_card, detail_layout = make_card()
        detail_card.setMinimumWidth(300)
        detail_card.setMaximumWidth(360)

        self._detail_title = QLabel("Select an Account")
        self._detail_title.setObjectName("SectionTitle")
        self._detail_title.setWordWrap(True)

        self._detail_site = QLabel("—")
        self._detail_site.setObjectName("MutedText")
        self._detail_site.setWordWrap(True)

        self._detail_user = QLabel("—")
        self._detail_user.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._detail_pwd = QLabel("••••••••••••")
        self._detail_pwd.setStyleSheet("font-family: Consolas, monospace; font-size: 13px;")

        self._detail_notes = QLabel("—")
        self._detail_notes.setObjectName("MutedText")
        self._detail_notes.setWordWrap(True)

        self._detail_dates = QLabel("")
        self._detail_dates.setObjectName("MutedText")
        self._detail_dates.setWordWrap(True)

        btn_copy_user = QPushButton("Copy Username")
        btn_copy_user.clicked.connect(self._copy_username)
        btn_copy_pwd = QPushButton("Copy Password")
        btn_copy_pwd.setObjectName("PrimaryButton")
        btn_copy_pwd.clicked.connect(self._copy_password)
        self._btn_reveal = QPushButton("Show Password")
        self._btn_reveal.clicked.connect(self._toggle_reveal)
        self._btn_fav = QPushButton("Toggle Favorite")
        self._btn_fav.clicked.connect(self._toggle_favorite)
        btn_edit = QPushButton("Edit")
        btn_edit.clicked.connect(self._edit_selected)
        btn_delete = QPushButton("Delete")
        btn_delete.setObjectName("DangerButton")
        btn_delete.clicked.connect(self._delete_selected)

        action_row1 = QHBoxLayout()
        action_row1.addWidget(btn_copy_user)
        action_row1.addWidget(btn_copy_pwd)

        action_row2 = QHBoxLayout()
        action_row2.addWidget(self._btn_reveal)
        action_row2.addWidget(self._btn_fav)

        action_row3 = QHBoxLayout()
        action_row3.addWidget(btn_edit)
        action_row3.addWidget(btn_delete)

        detail_layout.addWidget(self._detail_title)
        detail_layout.addWidget(self._detail_site)
        detail_layout.addSpacing(6)
        detail_layout.addWidget(QLabel("Username / Email"))
        detail_layout.addWidget(self._detail_user)
        detail_layout.addWidget(QLabel("Password"))
        detail_layout.addWidget(self._detail_pwd)
        detail_layout.addWidget(QLabel("Notes"))
        detail_layout.addWidget(self._detail_notes)
        detail_layout.addWidget(self._detail_dates)
        detail_layout.addStretch()
        detail_layout.addLayout(action_row1)
        detail_layout.addLayout(action_row2)
        detail_layout.addLayout(action_row3)

        body.addWidget(detail_card, 2)
        root.addLayout(body, 1)

    def set_mode(
        self,
        *,
        favorites_only: bool = False,
        initial_query: str = "",
        category_id: int | None = None,
    ) -> None:
        self._favorites_only = favorites_only
        self._title_lbl.setText("Favorite Passwords" if favorites_only else "All Passwords")
        if initial_query:
            self._search_input.setText(initial_query)
        self.refresh(select_category_id=category_id)

    def refresh(self, select_category_id: int | None = None) -> None:
        current_cat = (
            select_category_id
            if select_category_id is not None
            else self._category_combo.currentData()
        )
        self._category_combo.blockSignals(True)
        self._category_combo.clear()
        self._category_combo.addItem("All Categories", None)
        for cat in self._service.list_categories():
            self._category_combo.addItem(cat.name, cat.id)
        if current_cat is not None:
            idx = self._category_combo.findData(current_cat)
            if idx >= 0:
                self._category_combo.setCurrentIndex(idx)
        self._category_combo.blockSignals(False)
        self._reload_table()

    def select_account(self, account_id: int) -> None:
        for row in range(self._table.rowCount()):
            item = self._table.item(row, 0)
            if item and item.data(Qt.ItemDataRole.UserRole) == account_id:
                self._table.selectRow(row)
                break

    def _reload_table(self) -> None:
        query = self._search_input.text()
        category_id = self._category_combo.currentData()
        accounts = self._service.list_accounts(
            query=query,
            category_id=category_id,
            favorites_only=self._favorites_only,
        )
        self._accounts_by_id = {acc.id: acc for acc in accounts}
        self._table.setRowCount(0)
        for acc in accounts:
            row = self._table.rowCount()
            self._table.insertRow(row)
            prefix = "★ " if acc.is_favorite else ""
            title_item = QTableWidgetItem(f"{prefix}{acc.title}")
            title_item.setData(Qt.ItemDataRole.UserRole, acc.id)
            site_text = acc.website_name or acc.website_url or "—"
            strength = analyze_password_strength(acc.password, min_length=8)

            self._table.setItem(row, 0, title_item)
            self._table.setItem(row, 1, QTableWidgetItem(site_text))
            self._table.setItem(row, 2, QTableWidgetItem(acc.username))
            self._table.setItem(row, 3, QTableWidgetItem(acc.category_name))
            self._table.setItem(row, 4, QTableWidgetItem(strength.label))

        if accounts:
            self._table.selectRow(0)
        else:
            self._clear_details()

    def _selected_account(self) -> AccountRecord | None:
        rows = self._table.selectionModel().selectedRows()
        if not rows:
            return None
        item = self._table.item(rows[0].row(), 0)
        if not item:
            return None
        acc_id = item.data(Qt.ItemDataRole.UserRole)
        return self._accounts_by_id.get(acc_id)

    def _on_selection_changed(self) -> None:
        self._detail_revealed = False
        self._btn_reveal.setText("Show Password")
        acc = self._selected_account()
        if acc is None:
            self._clear_details()
            return
        self._detail_title.setText(f"{'★ ' if acc.is_favorite else ''}{acc.title}")
        site = acc.website_url or acc.website_name or "No website specified"
        self._detail_site.setText(f"{acc.category_name} • {site}")
        self._detail_user.setText(acc.username)
        self._detail_pwd.setText("••••••••••••")
        self._detail_notes.setText(acc.notes or "No notes")
        self._detail_dates.setText(
            f"Created: {acc.created_at[:19].replace('T', ' ')}\n"
            f"Modified: {acc.updated_at[:19].replace('T', ' ')}"
        )
        self._btn_fav.setText("Unfavorite" if acc.is_favorite else "Favorite")

    def _clear_details(self) -> None:
        self._detail_revealed = False
        self._detail_title.setText("No Account Selected")
        self._detail_site.setText("—")
        self._detail_user.setText("—")
        self._detail_pwd.setText("••••••••••••")
        self._detail_notes.setText("—")
        self._detail_dates.setText("")

    def _toggle_reveal(self) -> None:
        acc = self._selected_account()
        if acc is None:
            return
        self._detail_revealed = not self._detail_revealed
        if self._detail_revealed:
            self._detail_pwd.setText(acc.password)
            self._btn_reveal.setText("Hide Password")
        else:
            self._detail_pwd.setText("••••••••••••")
            self._btn_reveal.setText("Show Password")

    def _copy_username(self) -> None:
        acc = self._selected_account()
        if acc is None:
            return
        self._clipboard.copy(acc.username, is_secret=False)
        self.status_message.emit("Username copied to clipboard.")

    def _copy_password(self) -> None:
        acc = self._selected_account()
        if acc is None:
            return
        settings = self._service.get_settings()
        self._clipboard.copy(
            acc.password,
            is_secret=True,
            clear_after_seconds=settings.clipboard_clear_seconds,
        )
        self.status_message.emit(
            f"Password copied — clipboard will auto-clear in {settings.clipboard_clear_seconds}s."
        )

    def _toggle_favorite(self) -> None:
        acc = self._selected_account()
        if acc is None:
            return
        self._service.toggle_favorite(acc.id)
        self._reload_table()
        self.select_account(acc.id)

    def _edit_selected(self) -> None:
        acc = self._selected_account()
        if acc is not None:
            self.edit_requested.emit(acc.id)

    def _on_double_click(self) -> None:
        self._edit_selected()

    def _delete_selected(self) -> None:
        acc = self._selected_account()
        if acc is None:
            return
        reply = QMessageBox.question(
            self,
            "Delete Account",
            f"Permanently delete '{acc.title}' ({acc.username}) from the encrypted vault?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_account(acc.id)
            self._reload_table()
            self.status_message.emit("Account deleted.")
        except VaultError as exc:
            QMessageBox.critical(self, "Delete Failed", str(exc))
