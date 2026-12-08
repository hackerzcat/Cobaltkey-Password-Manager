"""Reusable custom PySide6 widgets for CobaltKey."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.ui.icons import make_icon
from src.utils.security import analyze_password_strength


class SecretLineEdit(QWidget):
    """Password input with an integrated show/hide toggle button."""

    def __init__(self, placeholder: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        self.input = QLineEdit()
        self.input.setEchoMode(QLineEdit.EchoMode.Password)
        if placeholder:
            self.input.setPlaceholderText(placeholder)

        self.toggle_btn = QPushButton("Show")
        self.toggle_btn.setObjectName("IconButton")
        self.toggle_btn.setCheckable(True)
        self.toggle_btn.setFixedWidth(68)
        self.toggle_btn.setToolTip("Show or hide password")
        self.toggle_btn.setIcon(make_icon("eye", "#94A3B8", 16))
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
        self._bar.setFixedHeight(7)

        layout.addLayout(top_row)
        layout.addWidget(self._bar)

    def update_password(self, password: str) -> None:
        if not password:
            self._bar.setValue(0)
            self._label.setText("Not entered")
            self._label.setStyleSheet("")
            self._entropy.setText("")
            return

        report = analyze_password_strength(password, min_length=self._min_length)
        self._bar.setValue(report.score)
        self._label.setText(report.label)
        self._entropy.setText(f"{len(password)} chars")

        if report.score >= 80:
            color = "#10B981"
        elif report.score >= 60:
            color = "#3B82F6"
        elif report.score >= 40:
            color = "#F59E0B"
        else:
            color = "#EF4444"

        self._label.setStyleSheet(f"color: {color}; font-weight: 600; font-size: 12px;")
        self._bar.setStyleSheet(
            f"QProgressBar::chunk {{ background-color: {color}; border-radius: 4px; }}"
        )


class StatCard(QFrame):
    """Dashboard metric card with subtle elevation shadow."""

    def __init__(
        self, title: str, value: str = "0", subtitle: str = "", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("StatCard")
        apply_card_shadow(self)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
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
            "info": ("BannerInfo", "#3B82F6"),
            "warning": ("BannerWarning", "#F59E0B"),
            "success": ("BannerSuccess", "#10B981"),
            "danger": ("BannerDanger", "#EF4444"),
        }
        obj_name, color = tone_map.get(tone, tone_map["info"])
        self.setObjectName(obj_name)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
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
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setContentsMargins(28, 32, 28, 32)
        layout.setSpacing(10)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(make_icon(icon_name, "#3B82F6", 40).pixmap(40, 40))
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
        layout.addSpacing(4)
        layout.addWidget(self._btn, alignment=Qt.AlignmentFlag.AlignCenter)

    def set_state(self, title: str, description: str, button_text: str = "") -> None:
        self._title_lbl.setText(title)
        self._desc_lbl.setText(description)
        self._btn.setText(button_text)
        self._btn.setVisible(bool(button_text))


def apply_card_shadow(widget: QWidget) -> None:
    """Attach a subtle drop shadow effect to elevate cards cleanly."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(16)
    shadow.setOffset(0, 3)
    shadow.setColor(QColor(0, 0, 0, 42))
    widget.setGraphicsEffect(shadow)


def make_card(parent: QWidget | None = None) -> tuple[QFrame, QVBoxLayout]:
    """Create a styled rounded card container with subtle elevation."""
    frame = QFrame(parent)
    frame.setObjectName("Card")
    apply_card_shadow(frame)
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(20, 18, 20, 18)
    layout.setSpacing(10)
    return frame, layout
