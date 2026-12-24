"""Reusable custom PySide6 widgets and lightweight transitions for CobaltKey."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.authentication import ReauthGrant, VaultAuthManager
from src.core.exceptions import VaultError
from src.ui.icons import make_icon
from src.utils.security import analyze_password_strength


class SecretLineEdit(QWidget):
    """Password input with an integrated show/hide toggle button."""

    def __init__(self, placeholder: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.input = QLineEdit()
        self.input.setEchoMode(QLineEdit.EchoMode.Password)
        if placeholder:
            self.input.setPlaceholderText(placeholder)

        self.toggle_btn = QPushButton("Show")
        self.toggle_btn.setObjectName("IconButton")
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setFixedWidth(74)
        self.toggle_btn.setToolTip("Show or hide password")
        self.toggle_btn.setIcon(make_icon("eye", "#98989D", 15))
        self.toggle_btn.toggled.connect(self._on_toggled)

        layout.addWidget(self.input, 1)
        layout.addWidget(self.toggle_btn)

    def _on_toggled(self, checked: bool) -> None:
        self.input.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.toggle_btn.setText("Hide" if checked else "Show")

    def text(self) -> str:
        return self.input.text()

    def setText(self, value: str) -> None:
        self.input.setText(value)

    def clear(self) -> None:
        self.input.clear()
        self.toggle_btn.setChecked(False)

    def setFocus(self) -> None:  # type: ignore[override]
        self.input.setFocus()


class PasswordStrengthMeter(QWidget):
    """Visual strength bar and label using `analyze_password_strength`."""

    def __init__(self, min_length: int = 10, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._min_length = min_length
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 2)
        layout.setSpacing(4)

        top_row = QHBoxLayout()
        self._title = QLabel("Strength:")
        self._title.setObjectName("MutedText")
        self._label = QLabel("Not entered")
        self._label.setObjectName("MutedText")
        self._entropy = QLabel("")
        self._entropy.setObjectName("MutedText")
        top_row.addWidget(self._title)
        top_row.addWidget(self._label)
        top_row.addStretch()
        top_row.addWidget(self._entropy)

        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._bar.setValue(0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(6)

        layout.addLayout(top_row)
        layout.addWidget(self._bar)

    def update_password(self, password: str) -> None:
        if not password:
            self._bar.setValue(0)
            self._label.setText("Not entered")
            self._label.setStyleSheet("")
            self._bar.setStyleSheet("")
            self._entropy.setText("")
            return

        report = analyze_password_strength(password, min_length=self._min_length)
        self._bar.setValue(report.score)
        self._label.setText(report.label)
        self._entropy.setText(f"{len(password)} chars")

        if report.score >= 80:
            color = "#30D158"
        elif report.score >= 60:
            color = "#0A84FF"
        elif report.score >= 40:
            color = "#FF9F0A"
        else:
            color = "#FF453A"

        self._label.setStyleSheet(f"color: {color}; font-weight: 600; font-size: 12px;")
        self._bar.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 3px; }}"
        )


class StatCard(QFrame):
    """Dashboard metric card with subtle Apple-inspired elevation."""

    def __init__(
        self, title: str, value: str = "0", subtitle: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        apply_card_shadow(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(4)

        self.title_lbl = QLabel(title)
        self.title_lbl.setObjectName("MutedText")
        self.value_lbl = QLabel(value)
        self.value_lbl.setObjectName("StatValue")
        self.sub_lbl = QLabel(subtitle)
        self.sub_lbl.setObjectName("MutedText")
        self.sub_lbl.setWordWrap(True)

        layout.addWidget(self.title_lbl)
        layout.addWidget(self.value_lbl)
        if subtitle:
            layout.addWidget(self.sub_lbl)
        else:
            self.sub_lbl.hide()

    def set_value(self, value: str, subtitle: str | None = None) -> None:
        self.value_lbl.setText(value)
        if subtitle is not None:
            self.sub_lbl.setText(subtitle)
            self.sub_lbl.setVisible(bool(subtitle))


class BannerBox(QFrame):
    """Clean callout banner for contextual guidance, warnings, or confirmations."""

    def __init__(
        self,
        title: str,
        message: str,
        tone: str = "info",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        tone_map = {
            "info": ("BannerInfo", "#0A84FF"),
            "warning": ("BannerWarning", "#FF9F0A"),
            "success": ("BannerSuccess", "#30D158"),
            "danger": ("BannerDanger", "#FF453A"),
        }
        obj_name, color = tone_map.get(tone, tone_map["info"])
        self.setObjectName(obj_name)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(3)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet(f"color: {color}; font-weight: 700; font-size: 12px;")
        self.msg_lbl = QLabel(message)
        self.msg_lbl.setWordWrap(True)
        self.msg_lbl.setStyleSheet("font-size: 12px;")

        layout.addWidget(self.title_lbl)
        layout.addWidget(self.msg_lbl)

    def set_content(self, title: str, message: str) -> None:
        self.title_lbl.setText(title)
        self.msg_lbl.setText(message)


class EmptyStateCard(QFrame):
    """Friendly empty state view with clear explanation and optional action button."""

    action_clicked = Signal()

    def __init__(
        self,
        icon_name: str,
        title: str,
        description: str,
        button_text: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        apply_card_shadow(self)
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(32, 36, 32, 36)
        layout.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_icon(icon_name, "#0A84FF", 40).pixmap(40, 40))
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName("SectionTitle")
        self._title_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._desc_lbl = QLabel(description)
        self._desc_lbl.setObjectName("MutedText")
        self._desc_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._desc_lbl.setWordWrap(True)
        self._desc_lbl.setMaximumWidth(380)

        self._btn = QPushButton(button_text)
        self._btn.setObjectName("PrimaryButton")
        self._btn.clicked.connect(self.action_clicked.emit)
        self._btn.setVisible(bool(button_text))

        layout.addWidget(icon_lbl)
        layout.addWidget(self._title_lbl)
        layout.addWidget(self._desc_lbl)
        layout.addSpacing(6)
        layout.addWidget(self._btn, alignment=Qt.AlignmentFlag.AlignCenter)

    def set_state(self, title: str, description: str, button_text: str = "") -> None:
        self._title_lbl.setText(title)
        self._desc_lbl.setText(description)
        self._btn.setText(button_text)
        self._btn.setVisible(bool(button_text))


def apply_card_shadow(widget: QWidget) -> None:
    """Attach a subtle, airy drop shadow effect to elevate cards cleanly."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(20)
    shadow.setOffset(0, 2)
    shadow.setColor(QColor(0, 0, 0, 24))
    widget.setGraphicsEffect(shadow)


def fade_in_widget(widget: QWidget, duration_ms: int = 130) -> None:
    """Run a lightweight opacity fade-in without blocking widget layout or tests."""
    if not widget.isVisible():
        return
    effect = QGraphicsOpacityEffect(widget)
    effect.setOpacity(0.88)
    widget.setGraphicsEffect(effect)
    anim = QPropertyAnimation(effect, b"opacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.88)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def _cleanup() -> None:
        if widget.graphicsEffect() is effect:
            widget.setGraphicsEffect(None)

    anim.finished.connect(_cleanup)
    anim.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)


def make_card(parent: QWidget | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Create a styled rounded card container with subtle elevation."""
    frame = QFrame(parent)
    frame.setObjectName("Card")
    apply_card_shadow(frame)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(22, 20, 22, 20)
    layout.setSpacing(12)
    return frame, layout


class PasswordDetailPanel(QWidget):
    """Password detail card for viewing, copying, and optionally initiating edit."""

    back_requested = Signal()
    edit_requested = Signal()
    copy_username_requested = Signal(str)
    copy_password_requested = Signal(str)

    def __init__(
        self,
        back_label: str = "Back",
        *,
        allow_edit: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self._allow_edit = allow_edit
        self._revealed = False
        self._password_value = ""
        self._username_value = ""

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(14)

        top_bar = QHBoxLayout()
        self._btn_back = QPushButton(f"← {back_label}")
        self._btn_back.clicked.connect(self.back_requested.emit)
        top_bar.addWidget(self._btn_back, alignment=Qt.AlignmentFlag.AlignLeft)
        top_bar.addStretch()
        self._readonly_badge = QLabel("Read-Only")
        self._readonly_badge.setObjectName("BadgeSuccess")
        self._readonly_badge.setVisible(not allow_edit)
        top_bar.addWidget(self._readonly_badge)

        self._btn_edit = QPushButton("Edit")
        self._btn_edit.setObjectName("PrimaryButton")
        self._btn_edit.setIcon(make_icon("edit", "#FFFFFF", 15))
        self._btn_edit.clicked.connect(self.edit_requested.emit)
        self._btn_edit.setVisible(allow_edit)
        top_bar.addWidget(self._btn_edit)
        root.addLayout(top_bar)

        card, card_layout = make_card()

        # Header with avatar, title, category
        hdr = QHBoxLayout()
        self._avatar = QLabel("CK")
        self._avatar.setObjectName("AvatarBadge")
        self._avatar.setFixedSize(40, 40)
        self._avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self._title_lbl = QLabel("—")
        self._title_lbl.setObjectName("SectionTitle")
        self._title_lbl.setWordWrap(True)
        self._meta_lbl = QLabel("")
        self._meta_lbl.setObjectName("MutedText")
        self._meta_lbl.setWordWrap(True)
        title_col.addWidget(self._title_lbl)
        title_col.addWidget(self._meta_lbl)

        hdr.addWidget(self._avatar)
        hdr.addSpacing(8)
        hdr.addLayout(title_col, 1)
        self._strength_badge = QLabel("")
        self._strength_badge.setObjectName("BadgeSuccess")
        hdr.addWidget(self._strength_badge)
        card_layout.addLayout(hdr)

        def _make_field_label(text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setObjectName("FieldLabel")
            return lbl

        def _make_value_label() -> QLabel:
            lbl = QLabel("—")
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            lbl.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
            return lbl

        self._site_name = _make_value_label()
        self._site_url = _make_value_label()
        self._username = _make_value_label()

        self._password = QLabel("••••••••••••")
        self._password.setObjectName("MonoText")
        self._password.setWordWrap(True)
        self._password.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self._password.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        self._notes = _make_value_label()
        self._notes.setObjectName("MutedText")
        self._dates = QLabel("")
        self._dates.setObjectName("MutedText")
        self._dates.setWordWrap(True)

        user_row = QHBoxLayout()
        user_row.addWidget(self._username, 1)
        self._btn_copy_user = QPushButton("Copy Username")
        self._btn_copy_user.clicked.connect(self._emit_copy_user)
        user_row.addWidget(self._btn_copy_user)

        pwd_row = QHBoxLayout()
        pwd_row.addWidget(self._password, 1)
        self._btn_reveal = QPushButton("Show Password")
        self._btn_reveal.clicked.connect(self._toggle_reveal)
        self._btn_copy_pwd = QPushButton("Copy Password")
        self._btn_copy_pwd.setObjectName("PrimaryButton")
        self._btn_copy_pwd.clicked.connect(self._emit_copy_pwd)
        pwd_row.addWidget(self._btn_reveal)
        pwd_row.addWidget(self._btn_copy_pwd)

        card_layout.addWidget(_make_field_label("Website or App"))
        card_layout.addWidget(self._site_name)
        card_layout.addWidget(_make_field_label("Website URL"))
        card_layout.addWidget(self._site_url)
        card_layout.addWidget(_make_field_label("Username or Email"))
        card_layout.addLayout(user_row)
        card_layout.addWidget(_make_field_label("Password"))
        card_layout.addLayout(pwd_row)
        card_layout.addWidget(_make_field_label("Notes"))
        card_layout.addWidget(self._notes)
        card_layout.addSpacing(4)
        card_layout.addWidget(self._dates)

        root.addWidget(card)
        root.addStretch()

    def set_back_label(self, label: str) -> None:
        self._btn_back.setText(f"← {label}")

    def set_account(self, account: object) -> None:
        """Populate the read-only detail view from an AccountRecord."""
        self._revealed = False
        self._btn_reveal.setText("Show Password")
        self._password_value = str(getattr(account, "password", ""))
        self._username_value = str(getattr(account, "username", ""))

        title = str(getattr(account, "title", ""))
        is_fav = bool(getattr(account, "is_favorite", False))
        cat_name = str(getattr(account, "category_name", "Uncategorized"))
        site_name = str(getattr(account, "website_name", "")) or "—"
        site_url = str(getattr(account, "website_url", "")) or "—"
        notes = str(getattr(account, "notes", "")) or "No notes added"
        created = str(getattr(account, "created_at", ""))[:10]
        updated = str(getattr(account, "updated_at", ""))[:10]

        initials = "".join(part[0].upper() for part in title.split()[:2]) or "CK"
        self._avatar.setText(initials)
        self._title_lbl.setText(f"{'★ ' if is_fav else ''}{title}")
        self._meta_lbl.setText(f"Category: {cat_name}")
        self._site_name.setText(site_name)
        self._site_url.setText(site_url)
        self._username.setText(self._username_value or "—")
        self._password.setText("••••••••••••")
        self._notes.setText(notes)
        self._dates.setText(f"Added: {created}  •  Updated: {updated}")

        report = analyze_password_strength(self._password_value, min_length=8)
        self._strength_badge.setText(report.label)
        if report.score >= 65:
            self._strength_badge.setObjectName("BadgeSuccess")
        elif report.score >= 45:
            self._strength_badge.setObjectName("BadgeWarning")
        else:
            self._strength_badge.setObjectName("BadgeDanger")
        self._strength_badge.style().unpolish(self._strength_badge)
        self._strength_badge.style().polish(self._strength_badge)

    def clear(self) -> None:
        self._revealed = False
        self._password_value = ""
        self._username_value = ""
        self._password.setText("••••••••••••")
        self._btn_reveal.setText("Show Password")

    def _toggle_reveal(self) -> None:
        if not self._password_value:
            return
        self._revealed = not self._revealed
        if self._revealed:
            self._password.setText(self._password_value)
            self._btn_reveal.setText("Hide Password")
        else:
            self._password.setText("••••••••••••")
            self._btn_reveal.setText("Show Password")

    def _emit_copy_user(self) -> None:
        if self._username_value:
            self.copy_username_requested.emit(self._username_value)

    def _emit_copy_pwd(self) -> None:
        if self._password_value:
            self.copy_password_requested.emit(self._password_value)


class MasterPasswordDialog(QDialog):
    """Modal Master Password re-authentication prompt for sensitive edit/delete actions."""

    def __init__(
        self,
        auth_manager: VaultAuthManager,
        action_description: str = "continue",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._auth = auth_manager
        self.reauth_grant: ReauthGrant | None = None

        self.setWindowTitle("Master Password Required")
        self.setMinimumWidth(420)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        title = QLabel("Verify Master Password")
        title.setObjectName("SectionTitle")
        desc = QLabel(f"Enter your Master Password to {action_description}.")
        desc.setObjectName("MutedText")
        desc.setWordWrap(True)

        lbl = QLabel("Master Password")
        lbl.setObjectName("FieldLabel")
        self._pwd_input = SecretLineEdit("Enter your Master Password")
        self._pwd_input.input.returnPressed.connect(self._verify)

        self._error_lbl = QLabel("")
        self._error_lbl.setObjectName("ErrorLabel")
        self._error_lbl.setWordWrap(True)
        self._error_lbl.hide()

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self._btn_cancel = QPushButton("Cancel")
        self._btn_cancel.clicked.connect(self._cancel)
        self._btn_verify = QPushButton("Verify")
        self._btn_verify.setObjectName("PrimaryButton")
        self._btn_verify.setDefault(True)
        self._btn_verify.clicked.connect(self._verify)
        btn_row.addWidget(self._btn_cancel)
        btn_row.addWidget(self._btn_verify)

        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addSpacing(2)
        layout.addWidget(lbl)
        layout.addWidget(self._pwd_input)
        layout.addWidget(self._error_lbl)
        layout.addSpacing(4)
        layout.addLayout(btn_row)
        self._pwd_input.setFocus()

    def _verify(self) -> None:
        self._error_lbl.hide()
        pwd = self._pwd_input.text()
        try:
            self.reauth_grant = self._auth.authorize_sensitive_action(pwd)
            self.accept()
        except VaultError as exc:
            self.reauth_grant = None
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()
            self._pwd_input.setFocus()
        except Exception:
            self.reauth_grant = None
            self._error_lbl.setText("Verification failed. Please try again.")
            self._error_lbl.show()
            self._pwd_input.setFocus()
        finally:
            self._pwd_input.clear()

    def _cancel(self) -> None:
        self.reauth_grant = None
        self._pwd_input.clear()
        self.reject()

    @classmethod
    def request_grant(
        cls,
        parent: QWidget | None,
        auth_manager: VaultAuthManager | None,
        action_description: str,
    ) -> ReauthGrant | None:
        """Show the dialog and return a single-use ReauthGrant on success, or None if cancelled."""
        if auth_manager is None or not auth_manager.is_unlocked:
            return None
        dlg = cls(auth_manager, action_description=action_description, parent=parent)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            return dlg.reauth_grant
        return None


SORT_OPTIONS: tuple[tuple[str, str], ...] = (
    ("Name — Ascending (A–Z)", "title ASC"),
    ("Name — Descending (Z–A)", "title DESC"),
    ("Date Modified — Ascending (Oldest first)", "updated_at ASC"),
    ("Date Modified — Descending (Newest first)", "updated_at DESC"),
)


def populate_sort_combo(combo: QComboBox, default_key: str = "updated_at DESC") -> None:
    """Populate a QComboBox with the standard Name and Date Modified sort options."""
    combo.blockSignals(True)
    combo.clear()
    for label, key in SORT_OPTIONS:
        combo.addItem(label, key)
    idx = combo.findData(default_key)
    if idx >= 0:
        combo.setCurrentIndex(idx)
    combo.blockSignals(False)
