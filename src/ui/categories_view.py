"""Categories management screen with in-place read-only password details."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.core.database import AccountRecord
from src.core.exceptions import VaultError
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import EmptyStateCard, PasswordDetailPanel, make_card
from src.utils.clipboard import SecureClipboardManager
from src.utils.security import analyze_password_strength


class CategoriesView(QWidget):
    """Create, rename, delete categories and browse saved passwords in read-only mode."""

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
        self._current_category_id: int | None = None
        self._current_category_name: str = ""
        self._selected_account_id: int | None = None
        self._accounts_by_id: dict[int, AccountRecord] = {}

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        self._stack = QStackedWidget()
        root.addWidget(self._stack, 1)

        self._categories_page = self._build_categories_page()
        self._passwords_page = self._build_passwords_page()
        self._detail_page = self._build_detail_page()

        self._stack.addWidget(self._categories_page)
        self._stack.addWidget(self._passwords_page)
        self._stack.addWidget(self._detail_page)
        self._update_buttons()

    # ---- Page Builders ----

    def _build_categories_page(self) -> QWidget:
        page = QWidget()
        layout_outer = QVBoxLayout(page)
        layout_outer.setContentsMargins(0, 0, 0, 0)
        layout_outer.setSpacing(16)

        title = QLabel("Categories")
        title.setObjectName("PageTitle")
        sub = QLabel("Group your logins by purpose. Open any category to browse its saved logins.")
        sub.setObjectName("PageSubtitle")
        layout_outer.addWidget(title)
        layout_outer.addWidget(sub)

        card, layout = make_card()
        add_row = QHBoxLayout()
        self._new_name = QLineEdit()
        self._new_name.setPlaceholderText("New category name (e.g., Travel, Subscriptions)...")
        self._new_name.returnPressed.connect(self._create_category)
        btn_add = QPushButton("Add Category")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(self._create_category)
        add_row.addWidget(self._new_name, 1)
        add_row.addWidget(btn_add)

        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(self._open_category)
        self._list.currentItemChanged.connect(self._update_buttons)

        btn_row = QHBoxLayout()
        self._btn_open = QPushButton("View Logins")
        self._btn_open.clicked.connect(self._open_selected)
        self._btn_rename = QPushButton("Rename")
        self._btn_rename.clicked.connect(self._rename_selected)
        self._btn_delete = QPushButton("Delete")
        self._btn_delete.setObjectName("DangerButton")
        self._btn_delete.clicked.connect(self._delete_selected)
        btn_row.addWidget(self._btn_open)
        btn_row.addWidget(self._btn_rename)
        btn_row.addWidget(self._btn_delete)
        btn_row.addStretch()

        layout.addLayout(add_row)
        layout.addWidget(self._list, 1)
        layout.addLayout(btn_row)
        layout_outer.addWidget(card, 1)
        return page

    def _build_passwords_page(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(14)

        top_bar = QHBoxLayout()
        self._btn_back_cats = QPushButton("← All Categories")
        self._btn_back_cats.clicked.connect(self.reset_to_categories)
        top_bar.addWidget(self._btn_back_cats, alignment=Qt.AlignmentFlag.AlignLeft)
        top_bar.addStretch()
        layout.addLayout(top_bar)

        self._cat_title = QLabel("Category")
        self._cat_title.setObjectName("PageTitle")
        self._cat_subtitle = QLabel("Select a saved login to view its details (read-only).")
        self._cat_subtitle.setObjectName("PageSubtitle")
        layout.addWidget(self._cat_title)
        layout.addWidget(self._cat_subtitle)

        filter_row = QHBoxLayout()
        self._pw_search = QLineEdit()
        self._pw_search.setPlaceholderText("Filter logins in this category...")
        self._pw_search.textChanged.connect(self._reload_category_passwords)

        self._pw_sort = QComboBox()
        self._pw_sort.addItem("Recently Updated", "updated_at DESC")
        self._pw_sort.addItem("Alphabetical (A–Z)", "title ASC")
        self._pw_sort.addItem("Recently Added", "created_at DESC")
        self._pw_sort.currentIndexChanged.connect(self._reload_category_passwords)

        filter_row.addWidget(self._pw_search, 1)
        filter_row.addWidget(self._pw_sort)
        layout.addLayout(filter_row)

        self._pw_stack = QStackedWidget()

        self._pw_table = QTableWidget(0, 4)
        self._pw_table.setHorizontalHeaderLabels(["Name", "Website", "Username", "Strength"])
        self._pw_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self._pw_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self._pw_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self._pw_table.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._pw_table.setAlternatingRowColors(True)
        self._pw_table.verticalHeader().setVisible(False)
        self._pw_table.verticalHeader().setDefaultSectionSize(40)
        hdr = self._pw_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self._pw_table.itemClicked.connect(self._on_password_item_clicked)
        self._pw_table.itemActivated.connect(self._on_password_item_clicked)

        self._pw_empty = EmptyStateCard(
            "folder",
            "No logins in this category",
            "Logins assigned to this category will appear here.",
            "",
        )
        self._pw_empty.action_clicked.connect(self._clear_pw_filter)

        self._pw_stack.addWidget(self._pw_table)
        self._pw_stack.addWidget(self._pw_empty)
        layout.addWidget(self._pw_stack, 1)
        return page

    def _build_detail_page(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        container.setObjectName("ScrollContainer")
        scroll.setWidget(container)

        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 0, 0)

        self._detail_panel = PasswordDetailPanel(back_label="Back to Category")
        self._detail_panel.back_requested.connect(self._back_to_category_list)
        self._detail_panel.copy_username_requested.connect(self._copy_username)
        self._detail_panel.copy_password_requested.connect(self._copy_password)
        layout.addWidget(self._detail_panel)
        return scroll

    # ---- Public Navigation / Refresh ----

    def reset_to_categories(self) -> None:
        """Return to the top-level categories list and clear transient detail state."""
        self._current_category_id = None
        self._current_category_name = ""
        self._selected_account_id = None
        self._pw_search.blockSignals(True)
        self._pw_search.clear()
        self._pw_search.blockSignals(False)
        self._detail_panel.clear()
        self._stack.setCurrentWidget(self._categories_page)
        self.refresh()

    def refresh(self) -> None:
        self._list.clear()
        accounts = self._service.list_accounts()
        counts: dict[int | None, int] = {}
        for acc in accounts:
            counts[acc.category_id] = counts.get(acc.category_id, 0) + 1

        categories = self._service.list_categories()
        cat_ids = {cat.id for cat in categories}
        for cat in categories:
            cnt = counts.get(cat.id, 0)
            noun = "login" if cnt == 1 else "logins"
            item = QListWidgetItem(f"{cat.name}  ({cnt} {noun})")
            item.setData(Qt.ItemDataRole.UserRole, (cat.id, cat.name))
            self._list.addItem(item)
        self._update_buttons()

        # Keep in-category / detail views synchronized if underlying data changed
        if self._current_category_id is not None:
            if self._current_category_id not in cat_ids:
                self.reset_to_categories()
                return
            self._reload_category_passwords()
            if self._stack.currentWidget() is self._detail_page and self._selected_account_id is not None:
                acc = self._accounts_by_id.get(self._selected_account_id)
                if acc is None:
                    self._back_to_category_list()
                else:
                    self._detail_panel.set_account(acc)

    # ---- Category List Actions ----

    def _update_buttons(self) -> None:
        has_sel = self._selected_category() is not None
        self._btn_open.setEnabled(has_sel)
        self._btn_rename.setEnabled(has_sel)
        self._btn_delete.setEnabled(has_sel)

    def _create_category(self) -> None:
        name = self._new_name.text().strip()
        if not name:
            QMessageBox.information(self, "Enter a Name", "Type a category name first.")
            return
        try:
            self._service.create_category(name)
            self._new_name.clear()
            self.refresh()
            self.status_message.emit(f"Category '{name}' added.")
        except VaultError as exc:
            QMessageBox.warning(self, "Could Not Add Category", str(exc))

    def _selected_category(self) -> tuple[int, str] | None:
        item = self._list.currentItem()
        if not item:
            return None
        data = item.data(Qt.ItemDataRole.UserRole)
        return data if isinstance(data, tuple) else None

    def _open_category(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if isinstance(data, tuple):
            self._enter_category(data[0], data[1])

    def _open_selected(self) -> None:
        cat = self._selected_category()
        if cat:
            self._enter_category(cat[0], cat[1])

    def _rename_selected(self) -> None:
        cat = self._selected_category()
        if not cat:
            return
        new_name, ok = QInputDialog.getText(
            self, "Rename Category", "New category name:", text=cat[1]
        )
        if not ok or not new_name.strip():
            return
        try:
            self._service.rename_category(cat[0], new_name)
            self.refresh()
            self.status_message.emit("Category renamed.")
        except VaultError as exc:
            QMessageBox.warning(self, "Rename Failed", str(exc))

    def _delete_selected(self) -> None:
        cat = self._selected_category()
        if not cat:
            return
        reply = QMessageBox.question(
            self,
            "Delete Category",
            f"Delete '{cat[1]}'? Any logins in this category will remain saved as Uncategorized.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_category(cat[0])
            self.refresh()
            self.status_message.emit(f"Category '{cat[1]}' deleted.")
        except VaultError as exc:
            QMessageBox.warning(self, "Delete Failed", str(exc))

    # ---- In-Category Password List & Read-Only Detail ----

    def _enter_category(self, category_id: int, category_name: str) -> None:
        self._current_category_id = category_id
        self._current_category_name = category_name
        self._selected_account_id = None
        self._detail_panel.clear()
        self._pw_search.blockSignals(True)
        self._pw_search.clear()
        self._pw_search.blockSignals(False)
        self._cat_title.setText(category_name)
        self._detail_panel.set_back_label(f"Back to {category_name}")
        self._reload_category_passwords()
        self._stack.setCurrentWidget(self._passwords_page)

    def _reload_category_passwords(self) -> None:
        if self._current_category_id is None:
            return
        query = self._pw_search.text()
        order_by = str(self._pw_sort.currentData() or "updated_at DESC")
        accounts = self._service.list_accounts(
            query=query,
            category_id=self._current_category_id,
            order_by=order_by,
        )
        self._accounts_by_id = {acc.id: acc for acc in accounts}
        self._pw_table.setRowCount(0)
        for acc in accounts:
            row = self._pw_table.rowCount()
            self._pw_table.insertRow(row)
            prefix = "★ " if acc.is_favorite else ""
            title_item = QTableWidgetItem(f"{prefix}{acc.title}")
            title_item.setData(Qt.ItemDataRole.UserRole, acc.id)
            site_text = acc.website_name or acc.website_url or "—"
            strength = analyze_password_strength(acc.password, min_length=8)

            self._pw_table.setItem(row, 0, title_item)
            self._pw_table.setItem(row, 1, QTableWidgetItem(site_text))
            self._pw_table.setItem(row, 2, QTableWidgetItem(acc.username))
            self._pw_table.setItem(row, 3, QTableWidgetItem(strength.label))

        if accounts:
            self._pw_stack.setCurrentWidget(self._pw_table)
        else:
            if query.strip():
                self._pw_empty.set_state(
                    "No matching logins",
                    "Try a different search term or clear your filter.",
                    "Clear Filter",
                )
            else:
                self._pw_empty.set_state(
                    "No logins in this category",
                    "Logins assigned to this category will appear here.",
                    "",
                )
            self._pw_stack.setCurrentWidget(self._pw_empty)

    def _clear_pw_filter(self) -> None:
        self._pw_search.clear()

    def _on_password_item_clicked(self, item: QTableWidgetItem) -> None:
        row_item = self._pw_table.item(item.row(), 0)
        if row_item is None:
            return
        account_id = row_item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(account_id, int):
            return
        try:
            acc = self._service.get_account(account_id)
        except VaultError:
            self._reload_category_passwords()
            return
        self._selected_account_id = acc.id
        self._detail_panel.set_back_label(f"Back to {self._current_category_name}")
        self._detail_panel.set_account(acc)
        self._stack.setCurrentWidget(self._detail_page)

    def _back_to_category_list(self) -> None:
        self._selected_account_id = None
        self._detail_panel.clear()
        self._reload_category_passwords()
        self._stack.setCurrentWidget(self._passwords_page)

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
