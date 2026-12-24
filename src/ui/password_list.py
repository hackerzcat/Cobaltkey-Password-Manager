"""All Logins & Favorites view with search, category filter, empty states, and quick copy."""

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
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.authentication import VaultAuthManager
from src.core.database import AccountRecord
from src.core.exceptions import VaultError
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import EmptyStateCard, make_card, populate_sort_combo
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
        auth_manager: VaultAuthManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._clipboard = clipboard
        self._auth = auth_manager
        self._favorites_only = False
        self._sort_by_mode: dict[bool, str] = {False: "updated_at DESC", True: "updated_at DESC"}
        self._accounts_by_id: dict[int, AccountRecord] = {}
        self._detail_revealed = False

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        # Header
        header = QHBoxLayout()
        self._title_lbl = QLabel("All Passwords")
        self._title_lbl.setObjectName("PageTitle")
        header.addWidget(self._title_lbl)
        header.addStretch()
        root.addLayout(header)

        # Stacked view: listing only (no preview) -> full detail page on click
        self._view_stack = QStackedWidget()
        self._list_page = QWidget()
        list_page_layout = QVBoxLayout(self._list_page)
        list_page_layout.setContentsMargins(0, 0, 0, 0)
        list_page_layout.setSpacing(14)

        # Filter bar
        filter_row = QHBoxLayout()
        self._search_input = QLineEdit()
        self._search_input.setPlaceholderText("Search by name, website, or notes... (Ctrl+K)")
        self._search_input.textChanged.connect(self._reload_table)

        self._category_combo = QComboBox()
        self._category_combo.setMinimumWidth(160)
        self._category_combo.currentIndexChanged.connect(self._reload_table)

        self._sort_combo = QComboBox()
        populate_sort_combo(self._sort_combo)
        self._sort_combo.currentIndexChanged.connect(self._on_sort_changed)

        filter_row.addWidget(self._search_input, 1)
        filter_row.addWidget(self._category_combo)
        filter_row.addWidget(self._sort_combo)
        list_page_layout.addLayout(filter_row)

        # Stack between Table and EmptyStateCard
        self._left_stack = QStackedWidget()

        self._table = QTableWidget(0, 4)
        self._table.setHorizontalHeaderLabels(
            ["Name", "Website", "Category", "Strength"]
        )
        self._table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._table.setAlternatingRowColors(True)
        self._table.setCursor(Qt.CursorShape.PointingHandCursor)
        self._table.verticalHeader().setVisible(False)
        self._table.verticalHeader().setDefaultSectionSize(40)
        hdr = self._table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._table.itemSelectionChanged.connect(self._on_selection_changed)
        self._table.cellClicked.connect(lambda _r, _c: self._open_selected_detail())
        self._table.itemDoubleClicked.connect(self._on_double_click)

        self._empty_state = EmptyStateCard(
            "key",
            "No saved logins yet",
            "Click '+ Add Login' to save your first website username and password.",
            "Add First Login",
        )
        self._empty_state.action_clicked.connect(self._on_empty_action)

        self._table_page, table_page_layout = make_card()
        table_page_layout.setContentsMargins(16, 16, 16, 16)
        table_page_layout.setSpacing(12)
        table_page_layout.addWidget(self._table, 1)

        self._btn_add = QPushButton("+ Add Login")
        self._btn_add.setObjectName("PrimaryButton")
        self._btn_add.clicked.connect(self.add_requested.emit)
        table_page_layout.addWidget(self._btn_add, alignment=Qt.AlignmentFlag.AlignHCenter)

        self._left_stack.addWidget(self._table_page)
        self._left_stack.addWidget(self._empty_state)
        list_page_layout.addWidget(self._left_stack, 1)

        # Detail page (opened only when an entry is clicked)
        self._detail_page = QWidget()
        detail_page_layout = QVBoxLayout(self._detail_page)
        detail_page_layout.setContentsMargins(0, 0, 0, 0)
        detail_page_layout.setSpacing(12)

        self._btn_back = QPushButton("← Back")
        self._btn_back.clicked.connect(self._back_to_list)
        detail_page_layout.addWidget(self._btn_back, alignment=Qt.AlignmentFlag.AlignLeft)

        detail_card, detail_layout = make_card()
        detail_card.setMaximumWidth(620)

        detail_top = QHBoxLayout()
        self._detail_badge = QLabel("CK")
        self._detail_badge.setObjectName("AvatarBadge")
        self._detail_badge.setFixedSize(36, 36)
        self._detail_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        self._detail_title = QLabel("Select a Login")
        self._detail_title.setObjectName("SectionTitle")
        self._detail_title.setWordWrap(True)
        self._detail_site = QLabel("Choose an item from the list to view details.")
        self._detail_site.setObjectName("MutedText")
        self._detail_site.setWordWrap(True)
        title_col.addWidget(self._detail_title)
        title_col.addWidget(self._detail_site)

        detail_top.addWidget(self._detail_badge)
        detail_top.addSpacing(6)
        detail_top.addLayout(title_col, 1)

        self._detail_user = QLabel("—")
        self._detail_user.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)

        self._detail_pwd = QLabel("••••••••••••")
        self._detail_pwd.setObjectName("MonoText")

        self._detail_notes = QLabel("—")
        self._detail_notes.setObjectName("MutedText")
        self._detail_notes.setWordWrap(True)

        self._detail_dates = QLabel("")
        self._detail_dates.setObjectName("MutedText")
        self._detail_dates.setWordWrap(True)

        self._btn_copy_user = QPushButton("Copy Username")
        self._btn_copy_user.clicked.connect(self._copy_username)
        self._btn_copy_pwd = QPushButton("Copy Password")
        self._btn_copy_pwd.setObjectName("PrimaryButton")
        self._btn_copy_pwd.clicked.connect(self._copy_password)
        self._btn_reveal = QPushButton("Show Password")
        self._btn_reveal.clicked.connect(self._toggle_reveal)
        self._btn_fav = QPushButton("Add to Favorites")
        self._btn_fav.clicked.connect(self._toggle_favorite)
        self._btn_edit = QPushButton("Edit")
        self._btn_edit.clicked.connect(self._edit_selected)
        self._btn_delete = QPushButton("Delete")
        self._btn_delete.setObjectName("DangerButton")
        self._btn_delete.clicked.connect(self._delete_selected)

        self._detail_buttons = [
            self._btn_copy_user,
            self._btn_copy_pwd,
            self._btn_reveal,
            self._btn_fav,
            self._btn_edit,
            self._btn_delete,
        ]

        action_row1 = QHBoxLayout()
        action_row1.addWidget(self._btn_copy_user)
        action_row1.addWidget(self._btn_copy_pwd)

        action_row2 = QHBoxLayout()
        action_row2.addWidget(self._btn_reveal)
        action_row2.addWidget(self._btn_fav)

        action_row3 = QHBoxLayout()
        action_row3.addWidget(self._btn_edit)
        action_row3.addWidget(self._btn_delete)

        detail_layout.addLayout(detail_top)
        detail_layout.addSpacing(8)
        detail_layout.addWidget(QLabel("Username or Email"))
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

        detail_page_layout.addWidget(detail_card)
        detail_page_layout.addStretch()

        self._view_stack.addWidget(self._list_page)
        self._view_stack.addWidget(self._detail_page)
        root.addWidget(self._view_stack, 1)

    def set_mode(
        self,
        *,
        favorites_only: bool = False,
        initial_query: str = "",
        category_id: int | None = None,
    ) -> None:
        self._favorites_only = favorites_only
        self._title_lbl.setText("Favorites" if favorites_only else "All Passwords")
        if initial_query:
            self._search_input.setText(initial_query)
        saved_sort = self._sort_by_mode.get(favorites_only, "updated_at DESC")
        self._sort_combo.blockSignals(True)
        idx = self._sort_combo.findData(saved_sort)
        if idx >= 0:
            self._sort_combo.setCurrentIndex(idx)
        self._sort_combo.blockSignals(False)
        self._back_to_list()
        self.refresh(select_category_id=category_id)

    def _on_sort_changed(self) -> None:
        self._sort_by_mode[self._favorites_only] = str(
            self._sort_combo.currentData() or "updated_at DESC"
        )
        self._reload_table()

    def _open_selected_detail(self) -> None:
        acc = self._selected_account()
        if acc is not None:
            self._on_selection_changed()
            self._view_stack.setCurrentWidget(self._detail_page)

    def _back_to_list(self) -> None:
        self._detail_revealed = False
        self._btn_reveal.setText("Show Password")
        self._detail_pwd.setText("••••••••••••")
        self._view_stack.setCurrentWidget(self._list_page)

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
                self._open_selected_detail()
                break

    def _reload_table(self) -> None:
        query = self._search_input.text()
        category_id = self._category_combo.currentData()
        order_by = str(self._sort_combo.currentData() or "updated_at DESC")
        accounts = self._service.list_accounts(
            query=query,
            category_id=category_id,
            favorites_only=self._favorites_only,
            order_by=order_by,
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
            self._table.setItem(row, 2, QTableWidgetItem(acc.category_name))
            self._table.setItem(row, 3, QTableWidgetItem(strength.label))

        if accounts:
            self._left_stack.setCurrentWidget(self._table_page)
            self._table.clearSelection()
            self._clear_details()
        else:
            self._update_empty_state(query=query.strip(), category_id=category_id)
            self._left_stack.setCurrentWidget(self._empty_state)
            self._clear_details()
            self._view_stack.setCurrentWidget(self._list_page)

    def _update_empty_state(self, *, query: str, category_id: int | None) -> None:
        if query or category_id is not None:
            self._empty_state.set_state(
                "No matching logins",
                "Try a different search term or clear your category filter.",
                "Clear Filters",
            )
        elif self._favorites_only:
            self._empty_state.set_state(
                "No favorites yet",
                "Star any login in All Passwords to pin it here for quick access.",
                "",
            )
        else:
            self._empty_state.set_state(
                "No saved logins yet",
                "Click '+ Add Login' to save your first website username and password.",
                "Add First Login",
            )

    def _on_empty_action(self) -> None:
        if self._search_input.text().strip() or self._category_combo.currentData() is not None:
            self._search_input.clear()
            self._category_combo.setCurrentIndex(0)
        else:
            self.add_requested.emit()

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
        for btn in self._detail_buttons:
            btn.setEnabled(True)

        initials = "".join(part[0].upper() for part in acc.title.split()[:2]) or "CK"
        self._detail_badge.setText(initials)
        self._detail_title.setText(f"{'★ ' if acc.is_favorite else ''}{acc.title}")
        site = acc.website_url or acc.website_name or "No website URL"
        self._detail_site.setText(f"{acc.category_name} • {site}")
        self._detail_user.setText(acc.username)
        self._detail_pwd.setText("••••••••••••")
        self._detail_notes.setText(acc.notes or "No notes added")
        self._detail_dates.setText(
            f"Added: {acc.created_at[:10]}  •  Updated: {acc.updated_at[:10]}"
        )
        self._btn_fav.setText("Remove Favorite" if acc.is_favorite else "Add to Favorites")

    def _clear_details(self) -> None:
        self._detail_revealed = False
        self._detail_badge.setText("CK")
        self._detail_title.setText("No Login Selected")
        self._detail_site.setText("Select a saved login to view or copy its details.")
        self._detail_user.setText("—")
        self._detail_pwd.setText("••••••••••••")
        self._detail_notes.setText("—")
        self._detail_dates.setText("")
        for btn in self._detail_buttons:
            btn.setEnabled(False)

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
            f"Password copied — clears automatically in {settings.clipboard_clear_seconds}s."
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
            "Delete Login",
            f"Are you sure you want to permanently delete '{acc.title}' ({acc.username})?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_account(acc.id)
            self._reload_table()
            self._back_to_list()
            self.status_message.emit(f"Deleted '{acc.title}'.")
        except VaultError as exc:
            QMessageBox.critical(self, "Could Not Delete Login", str(exc))
