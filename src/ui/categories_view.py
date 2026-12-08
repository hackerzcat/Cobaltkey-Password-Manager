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
    """Create, rename, delete, and jump to filtered account categories."""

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
        sub = QLabel("Organize accounts into logical groups. Double-click a category to view its passwords.")
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

        card, layout = make_card()
        add_row = QHBoxLayout()
        self._new_name = QLineEdit()
        self._new_name.setPlaceholderText("New category name...")
        self._new_name.returnPressed.connect(self._create_category)
        btn_add = QPushButton("Add Category")
        btn_add.setObjectName("PrimaryButton")
        btn_add.clicked.connect(self._create_category)
        add_row.addWidget(self._new_name, 1)
        add_row.addWidget(btn_add)

        self._list = QListWidget()
        self._list.itemDoubleClicked.connect(self._open_category)

        btn_row = QHBoxLayout()
        btn_open = QPushButton("View Accounts")
        btn_open.clicked.connect(self._open_selected)
        btn_rename = QPushButton("Rename")
        btn_rename.clicked.connect(self._rename_selected)
        btn_delete = QPushButton("Delete")
        btn_delete.setObjectName("DangerButton")
        btn_delete.clicked.connect(self._delete_selected)
        btn_row.addWidget(btn_open)
        btn_row.addWidget(btn_rename)
        btn_row.addWidget(btn_delete)
        btn_row.addStretch()

        layout.addLayout(add_row)
        layout.addWidget(self._list, 1)
        layout.addLayout(btn_row)
        root.addWidget(card, 1)

    def refresh(self) -> None:
        self._list.clear()
        accounts = self._service.list_accounts()
        counts: dict[int | None, int] = {}
        for acc in accounts:
            counts[acc.category_id] = counts.get(acc.category_id, 0) + 1

        for cat in self._service.list_categories():
            cnt = counts.get(cat.id, 0)
            item = QListWidgetItem(f"{cat.name}  ({cnt} accounts)")
            item.setData(Qt.ItemDataRole.UserRole, (cat.id, cat.name))
            self._list.addItem(item)

    def _create_category(self) -> None:
        name = self._new_name.text().strip()
        if not name:
            return
        try:
            self._service.create_category(name)
            self._new_name.clear()
            self.refresh()
            self.status_message.emit(f"Category '{name}' created.")
        except VaultError as exc:
            QMessageBox.warning(self, "Category Error", str(exc))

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
            f"Delete category '{cat[1]}'? Accounts in this category will become Uncategorized.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self._service.delete_category(cat[0])
            self.refresh()
            self.status_message.emit("Category deleted.")
        except VaultError as exc:
            QMessageBox.warning(self, "Delete Failed", str(exc))
