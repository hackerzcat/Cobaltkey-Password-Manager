"""Categories management screen."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.exceptions import VaultError
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import make_card


class CategoriesView(QWidget):
    """Create, rename, delete, and jump to filtered login categories."""

    category_selected = Signal(int)
    status_message = Signal(str)

    def __init__(self, service: PasswordManagerService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel("Categories")
        title.setObjectName("PageTitle")
        sub = QLabel("Group your logins by purpose. Double-click any category to filter its logins.")
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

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
        root.addWidget(card, 1)
        self._update_buttons()

    def refresh(self) -> None:
        self._list.clear()
        accounts = self._service.list_accounts()
        counts: dict[int | None, int] = {}
        for acc in accounts:
            counts[acc.category_id] = counts.get(acc.category_id, 0) + 1

        for cat in self._service.list_categories():
            cnt = counts.get(cat.id, 0)
            noun = "login" if cnt == 1 else "logins"
            item = QListWidgetItem(f"{cat.name}  ({cnt} {noun})")
            item.setData(Qt.ItemDataRole.UserRole, (cat.id, cat.name))
            self._list.addItem(item)
        self._update_buttons()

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
            self.category_selected.emit(data[0])

    def _open_selected(self) -> None:
        cat = self._selected_category()
        if cat:
            self.category_selected.emit(cat[0])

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
