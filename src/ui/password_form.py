"""Add / Edit Login screen."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.authentication import ReauthGrant
from src.core.database import AccountRecord
from src.core.exceptions import VaultError
from src.core.password_generator import GeneratorOptions, generate_password
from src.core.password_manager import PasswordManagerService
from src.ui.widgets import PasswordStrengthMeter, SecretLineEdit, make_card


class PasswordFormView(QWidget):
    """Unified screen for adding and editing saved logins."""

    saved = Signal(int)
    cancelled = Signal()

    def __init__(self, service: PasswordManagerService, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._service = service
        self._editing_account_id: int | None = None
        self._reauth_grant: ReauthGrant | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 24, 28, 24)
        root.setSpacing(16)

        self._title_lbl = QLabel("Add New Login")
        self._title_lbl.setObjectName("PageTitle")
        self._sub_lbl = QLabel("Save credentials securely in your local vault.")
        self._sub_lbl.setObjectName("PageSubtitle")
        root.addWidget(self._title_lbl)
        root.addWidget(self._sub_lbl)

        card, card_layout = make_card()
        form = QFormLayout()
        form.setSpacing(12)

        self._title_input = QLineEdit()
        self._title_input.setPlaceholderText("e.g., GitHub, Gmail, Chase Bank")

        self._site_name_input = QLineEdit()
        self._site_name_input.setPlaceholderText("e.g., GitHub")

        self._site_url_input = QLineEdit()
        self._site_url_input.setPlaceholderText("https://github.com")

        self._username_input = QLineEdit()
        self._username_input.setPlaceholderText("username or email@example.com")

        pwd_row = QHBoxLayout()
        self._password_input = SecretLineEdit("Enter or generate a strong password")
        self._password_input.input.textChanged.connect(self._on_pwd_changed)
        btn_gen = QPushButton("Generate Strong")
        btn_gen.setToolTip("Generate a random 20-character password")
        btn_gen.clicked.connect(self._generate_inline)
        pwd_row.addWidget(self._password_input, 1)
        pwd_row.addWidget(btn_gen)

        self._strength = PasswordStrengthMeter(min_length=8)

        self._category_combo = QComboBox()
        self._favorite_chk = QCheckBox("Pin to Favorites")

        self._notes_input = QPlainTextEdit()
        self._notes_input.setPlaceholderText("Optional notes, recovery hints, or account details...")
        self._notes_input.setMaximumHeight(110)

        self._error_lbl = QLabel("")
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        form.addRow("Name *", self._title_input)
        form.addRow("Website or App", self._site_name_input)
        form.addRow("Website URL", self._site_url_input)
        form.addRow("Username / Email *", self._username_input)
        form.addRow("Password *", pwd_row)
        form.addRow("", self._strength)
        form.addRow("Category", self._category_combo)
        form.addRow("", self._favorite_chk)
        form.addRow("Notes", self._notes_input)

        card_layout.addLayout(form)
        card_layout.addWidget(self._error_lbl)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        btn_cancel = QPushButton("Cancel")
        btn_cancel.clicked.connect(self.cancelled.emit)
        self._btn_save = QPushButton("Save Login")
        self._btn_save.setObjectName("PrimaryButton")
        self._btn_save.clicked.connect(self._save)
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(self._btn_save)
        card_layout.addLayout(btn_row)

        root.addWidget(card)
        root.addStretch()

    def load_for_add(self) -> None:
        self._editing_account_id = None
        self._reauth_grant = None
        self._title_lbl.setText("Add New Login")
        self._sub_lbl.setText("Store a new website or app login in your vault.")
        self._btn_save.setText("Save Login")
        self._populate_categories(None)
        self._title_input.clear()
        self._site_name_input.clear()
        self._site_url_input.clear()
        self._username_input.clear()
        self._password_input.clear()
        self._notes_input.clear()
        self._favorite_chk.setChecked(False)
        self._error_lbl.hide()
        self._strength.update_password("")
        self._title_input.setFocus()

    def load_for_edit(
        self, account: AccountRecord, reauth_grant: ReauthGrant | None = None
    ) -> None:
        self._editing_account_id = account.id
        self._reauth_grant = reauth_grant
        self._title_lbl.setText(f"Edit Login: {account.title}")
        self._sub_lbl.setText("Update the saved credentials or notes for this login.")
        self._btn_save.setText("Save Changes")
        self._populate_categories(account.category_id)
        self._title_input.setText(account.title)
        self._site_name_input.setText(account.website_name)
        self._site_url_input.setText(account.website_url)
        self._username_input.setText(account.username)
        self._password_input.setText(account.password)
        self._notes_input.setPlainText(account.notes)
        self._favorite_chk.setChecked(account.is_favorite)
        self._error_lbl.hide()
        self._strength.update_password(account.password)

    def _populate_categories(self, selected_id: int | None) -> None:
        self._category_combo.clear()
        self._category_combo.addItem("Uncategorized", None)
        for cat in self._service.list_categories():
            self._category_combo.addItem(cat.name, cat.id)
        if selected_id is not None:
            idx = self._category_combo.findData(selected_id)
            if idx >= 0:
                self._category_combo.setCurrentIndex(idx)

    def _on_pwd_changed(self, text: str) -> None:
        self._strength.update_password(text)

    def _generate_inline(self) -> None:
        pwd = generate_password(GeneratorOptions(length=20))
        self._password_input.setText(pwd)

    def _save(self) -> None:
        self._error_lbl.hide()
        try:
            kwargs = dict(
                title=self._title_input.text(),
                website_name=self._site_name_input.text(),
                website_url=self._site_url_input.text(),
                username=self._username_input.text(),
                password=self._password_input.text(),
                notes=self._notes_input.toPlainText(),
                category_id=self._category_combo.currentData(),
                is_favorite=self._favorite_chk.isChecked(),
            )
            if self._editing_account_id is None:
                acc = self._service.add_account(**kwargs)
            else:
                acc = self._service.update_account(
                    self._editing_account_id,
                    reauth_grant=self._reauth_grant,
                    **kwargs,
                )
                self._reauth_grant = None
            self._password_input.clear()
            self.saved.emit(acc.id)
        except VaultError as exc:
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()
