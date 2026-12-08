"""Cryptographically secure password generator view."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.core.exceptions import ValidationError
from src.core.password_generator import GeneratorOptions, generate_password
from src.ui.widgets import PasswordStrengthMeter, make_card
from src.utils.clipboard import SecureClipboardManager


class GeneratorView(QWidget):
    """Interactive password generator backed by Python `secrets`."""

    status_message = Signal(str)

    def __init__(self, clipboard: SecureClipboardManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._clipboard = clipboard

        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        title = QLabel("Password Generator")
        title.setObjectName("PageTitle")
        sub = QLabel("Generated locally using Python's cryptographically secure `secrets` module.")
        sub.setObjectName("PageSubtitle")
        root.addWidget(title)
        root.addWidget(sub)

        card, layout = make_card()

        output_row = QHBoxLayout()
        self._output = QLineEdit()
        self._output.setReadOnly(True)
        self._output.setStyleSheet("font-family: Consolas, monospace; font-size: 16px; font-weight: 600;")
        btn_regen = QPushButton("Regenerate")
        btn_regen.clicked.connect(self.regenerate)
        btn_copy = QPushButton("Copy Password")
        btn_copy.setObjectName("PrimaryButton")
        btn_copy.clicked.connect(self._copy_generated)
        output_row.addWidget(self._output, 1)
        output_row.addWidget(btn_regen)
        output_row.addWidget(btn_copy)

        self._strength = PasswordStrengthMeter(min_length=8)

        len_row = QHBoxLayout()
        len_lbl = QLabel("Password Length")
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setRange(8, 64)
        self._slider.setValue(20)
        self._spin = QSpinBox()
        self._spin.setRange(8, 64)
        self._spin.setValue(20)
        self._slider.valueChanged.connect(self._spin.setValue)
        self._spin.valueChanged.connect(self._slider.setValue)
        self._spin.valueChanged.connect(self.regenerate)
        len_row.addWidget(len_lbl)
        len_row.addWidget(self._slider, 1)
        len_row.addWidget(self._spin)

        self._chk_upper = QCheckBox("Uppercase Letters (A-Z)")
        self._chk_upper.setChecked(True)
        self._chk_lower = QCheckBox("Lowercase Letters (a-z)")
        self._chk_lower.setChecked(True)
        self._chk_digits = QCheckBox("Numbers (0-9)")
        self._chk_digits.setChecked(True)
        self._chk_special = QCheckBox("Special Characters (!@#$%^&*...)")
        self._chk_special.setChecked(True)
        self._chk_ambiguous = QCheckBox("Exclude Ambiguous Characters (0, O, o, 1, l, I, |)")
        self._chk_ambiguous.setChecked(False)

        for chk in (
            self._chk_upper,
            self._chk_lower,
            self._chk_digits,
            self._chk_special,
            self._chk_ambiguous,
        ):
            chk.toggled.connect(self.regenerate)

        self._error_lbl = QLabel("")
        self._error_lbl.setStyleSheet("color: #EF4444;")
        self._error_lbl.hide()

        layout.addLayout(output_row)
        layout.addWidget(self._strength)
        layout.addSpacing(8)
        layout.addLayout(len_row)
        layout.addWidget(self._chk_upper)
        layout.addWidget(self._chk_lower)
        layout.addWidget(self._chk_digits)
        layout.addWidget(self._chk_special)
        layout.addWidget(self._chk_ambiguous)
        layout.addWidget(self._error_lbl)

        root.addWidget(card)
        root.addStretch()
        self.regenerate()

    def regenerate(self) -> None:
        self._error_lbl.hide()
        opts = GeneratorOptions(
            length=self._spin.value(),
            use_uppercase=self._chk_upper.isChecked(),
            use_lowercase=self._chk_lower.isChecked(),
            use_digits=self._chk_digits.isChecked(),
            use_special=self._chk_special.isChecked(),
            exclude_ambiguous=self._chk_ambiguous.isChecked(),
        )
        try:
            pwd = generate_password(opts)
            self._output.setText(pwd)
            self._strength.update_password(pwd)
        except ValidationError as exc:
            self._output.clear()
            self._strength.update_password("")
            self._error_lbl.setText(str(exc))
            self._error_lbl.show()

    def _copy_generated(self) -> None:
        pwd = self._output.text()
        if not pwd:
            return
        self._clipboard.copy(pwd, is_secret=True)
        self.status_message.emit(
            f"Generated password copied — auto-clears in {self._clipboard.default_clear_seconds}s."
        )
