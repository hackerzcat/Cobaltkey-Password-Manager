"""Reusable custom PySide6 widgets."""

from __future__ import annotations

from PySide6.QtCore import Qt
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
        self.toggle_btn.setFixedWidth(64)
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
        self._label = QLabel("Very Weak")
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
        self._bar.setFixedHeight(8)

        layout.addLayout(top_row)
        layout.addWidget(self._bar)

    def update_password(self, password: str) -> None:
        report = analyze_password_strength(password, min_length=self._min_length)
        self._bar.setValue(report.score)
        self._label.setText(report.label)
        self._entropy.setText(f"{report.entropy_bits:.0f} bits" if password else "")

        if report.score >= 80:
            color = "#10B981"
        elif report.score >= 60:
            color = "#38BDF8"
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


def apply_card_shadow(widget: QWidget) -> None:
    """Attach a subtle drop shadow effect to elevate cards cleanly."""
    shadow = QGraphicsDropShadowEffect(widget)
    shadow.setBlurRadius(18)
    shadow.setOffset(0, 4)
    shadow.setColor(QColor(0, 0, 0, 55))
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
