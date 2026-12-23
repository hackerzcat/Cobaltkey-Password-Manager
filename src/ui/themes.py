"""Apple-inspired minimalist Dark and Light theme design tokens and QSS stylesheets for CobaltKey."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ThemePalette:
    name: str
    bg_primary: str
    bg_secondary: str
    bg_card: str
    bg_input: str
    bg_hover: str
    border: str
    border_strong: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_pressed: str
    accent_soft: str
    accent_text: str
    success: str
    warning: str
    danger: str
    danger_soft: str
    sidebar_bg: str
    sidebar_border: str
    sidebar_text: str
    sidebar_muted: str
    sidebar_hover: str
    sidebar_active: str
    sidebar_action_bg: str
    scrollbar_thumb: str
    scrollbar_hover: str


DARK_PALETTE = ThemePalette(
    name="dark",
    bg_primary="#1C1C1E",
    bg_secondary="#242426",
    bg_card="#2C2C2E",
    bg_input="#1C1C1E",
    bg_hover="#3A3A3C",
    border="#38383A",
    border_strong="#48484A",
    text_primary="#F5F5F7",
    text_secondary="#D1D1D6",
    text_muted="#98989D",
    accent="#0A84FF",
    accent_hover="#3399FF",
    accent_pressed="#0070E0",
    accent_soft="rgba(10, 132, 255, 0.20)",
    accent_text="#FFFFFF",
    success="#30D158",
    warning="#FF9F0A",
    danger="#FF453A",
    danger_soft="rgba(255, 69, 58, 0.16)",
    sidebar_bg="#252528",
    sidebar_border="#38383A",
    sidebar_text="#F5F5F7",
    sidebar_muted="#98989D",
    sidebar_hover="rgba(255, 255, 255, 0.06)",
    sidebar_active="rgba(10, 132, 255, 0.20)",
    sidebar_action_bg="#2C2C2E",
    scrollbar_thumb="rgba(255, 255, 255, 0.20)",
    scrollbar_hover="rgba(255, 255, 255, 0.34)",
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg_primary="#F5F5F7",
    bg_secondary="#FFFFFF",
    bg_card="#FFFFFF",
    bg_input="#FFFFFF",
    bg_hover="#F0F0F5",
    border="#E5E5EA",
    border_strong="#D1D1D6",
    text_primary="#1D1D1F",
    text_secondary="#424245",
    text_muted="#86868B",
    accent="#007AFF",
    accent_hover="#0066D6",
    accent_pressed="#0051A8",
    accent_soft="rgba(0, 122, 255, 0.12)",
    accent_text="#FFFFFF",
    success="#248A3D",
    warning="#B25000",
    danger="#D70015",
    danger_soft="rgba(255, 59, 48, 0.10)",
    sidebar_bg="#EFEFF4",
    sidebar_border="#DCDCE2",
    sidebar_text="#1D1D1F",
    sidebar_muted="#6E6E73",
    sidebar_hover="rgba(0, 0, 0, 0.05)",
    sidebar_active="rgba(0, 122, 255, 0.13)",
    sidebar_action_bg="#FFFFFF",
    scrollbar_thumb="rgba(0, 0, 0, 0.18)",
    scrollbar_hover="rgba(0, 0, 0, 0.32)",
)


def get_palette(theme_name: str) -> ThemePalette:
    return LIGHT_PALETTE if theme_name == "light" else DARK_PALETTE


_FONT_FAMILY = (
    '"SF Pro Text", "SF Pro Display", "-apple-system", "Segoe UI Variable", '
    '"Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif'
)
_MONO_FAMILY = '"SF Mono", "JetBrains Mono", "Cascadia Mono", "Consolas", "Menlo", monospace'


def build_stylesheet(theme_name: str = "dark") -> str:
    p = get_palette(theme_name)
    return f"""
    QMainWindow, QDialog {{
        background-color: {p.bg_primary};
        color: {p.text_primary};
        font-family: {_FONT_FAMILY};
        font-size: 13px;
    }}
    QWidget {{
        color: {p.text_primary};
        font-family: {_FONT_FAMILY};
    }}
    QWidget#ScrollContainer {{
        background-color: {p.bg_primary};
    }}

    /* ---- Sidebar ---- */
    QFrame#Sidebar {{
        background-color: {p.sidebar_bg};
        border-right: 1px solid {p.sidebar_border};
    }}
    QLabel#SidebarBrand {{
        color: {p.sidebar_text};
        font-size: 15px;
        font-weight: 700;
        letter-spacing: -0.2px;
    }}
    QLabel#SidebarSub {{
        color: {p.sidebar_muted};
        font-size: 11px;
    }}
    QLabel#SidebarSectionLabel {{
        color: {p.sidebar_muted};
        font-size: 11px;
        font-weight: 600;
        padding: 6px 10px 2px 10px;
    }}
    QFrame#SidebarUserChip {{
        background-color: {p.sidebar_action_bg};
        border: 1px solid {p.sidebar_border};
        border-radius: 10px;
    }}
    QLabel#SidebarUserName {{
        color: {p.sidebar_text};
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#NavButton {{
        background-color: transparent;
        color: {p.sidebar_text};
        border: none;
        border-radius: 8px;
        padding: 8px 11px;
        text-align: left;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#NavButton:hover {{
        background-color: {p.sidebar_hover};
    }}
    QPushButton#NavButton[active="true"] {{
        background-color: {p.sidebar_active};
        color: {p.accent};
        font-weight: 600;
    }}
    QPushButton#SidebarActionButton {{
        background-color: {p.sidebar_action_bg};
        color: {p.sidebar_text};
        border: 1px solid {p.sidebar_border};
        border-radius: 8px;
        padding: 7px 12px;
        text-align: left;
        font-size: 12px;
        font-weight: 600;
    }}
    QPushButton#SidebarActionButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.border_strong};
    }}

    /* ---- Cards & Surfaces ---- */
    QFrame#Card, QFrame#AuthCard {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 14px;
    }}
    QFrame#StatCard {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 14px;
    }}
    QFrame#BannerInfo {{
        background-color: {p.accent_soft};
        border: 1px solid {p.accent};
        border-radius: 10px;
    }}
    QFrame#BannerWarning {{
        background-color: rgba(255, 159, 10, 0.12);
        border: 1px solid rgba(255, 159, 10, 0.35);
        border-radius: 10px;
    }}
    QFrame#BannerSuccess {{
        background-color: rgba(48, 209, 88, 0.12);
        border: 1px solid rgba(48, 209, 88, 0.35);
        border-radius: 10px;
    }}
    QFrame#BannerDanger {{
        background-color: {p.danger_soft};
        border: 1px solid rgba(255, 69, 58, 0.38);
        border-radius: 10px;
    }}

    /* ---- Typography ---- */
    QLabel#PageTitle {{
        font-size: 24px;
        font-weight: 700;
        letter-spacing: -0.3px;
        color: {p.text_primary};
    }}
    QLabel#PageSubtitle {{
        font-size: 13px;
        color: {p.text_muted};
    }}
    QLabel#SectionTitle {{
        font-size: 15px;
        font-weight: 600;
        letter-spacing: -0.1px;
        color: {p.text_primary};
    }}
    QLabel#MutedText {{
        color: {p.text_muted};
        font-size: 12px;
    }}
    QLabel#FieldLabel {{
        color: {p.text_secondary};
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#ErrorLabel {{
        color: {p.danger};
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#MonoText, QLineEdit#MonoInput {{
        font-family: {_MONO_FAMILY};
        font-size: 14px;
        font-weight: 600;
    }}
    QLabel#StatValue {{
        font-size: 26px;
        font-weight: 700;
        letter-spacing: -0.4px;
        color: {p.text_primary};
    }}
    QLabel#AvatarBadge {{
        background-color: {p.accent_soft};
        color: {p.accent};
        border-radius: 18px;
        font-weight: 700;
        font-size: 13px;
    }}
    QLabel#BadgeSuccess {{
        background-color: rgba(48, 209, 88, 0.14);
        color: {p.success};
        border: 1px solid rgba(48, 209, 88, 0.35);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeWarning {{
        background-color: rgba(255, 159, 10, 0.14);
        color: {p.warning};
        border: 1px solid rgba(255, 159, 10, 0.35);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeDanger {{
        background-color: {p.danger_soft};
        color: {p.danger};
        border: 1px solid rgba(255, 69, 58, 0.38);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}

    /* ---- Inputs ---- */
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background-color: {p.bg_input};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 7px 11px;
        min-height: 20px;
        selection-background-color: {p.accent};
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1.5px solid {p.accent};
    }}
    QLineEdit:read-only {{
        background-color: {p.bg_secondary};
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_card};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 4px;
        selection-background-color: {p.accent_soft};
        selection-color: {p.text_primary};
    }}

    /* ---- Buttons ---- */
    QPushButton {{
        background-color: {p.bg_secondary};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 7px 15px;
        min-height: 20px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.border_strong};
    }}
    QPushButton:pressed {{
        background-color: {p.border};
    }}
    QPushButton:disabled {{
        color: {p.text_muted};
        background-color: {p.bg_input};
        border-color: {p.border};
    }}
    QPushButton#PrimaryButton {{
        background-color: {p.accent};
        color: {p.accent_text};
        border: 1px solid {p.accent};
        border-radius: 8px;
        padding: 8px 18px;
        font-weight: 600;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {p.accent_hover};
        border-color: {p.accent_hover};
    }}
    QPushButton#PrimaryButton:pressed {{
        background-color: {p.accent_pressed};
        border-color: {p.accent_pressed};
    }}
    QPushButton#PrimaryButton:disabled {{
        background-color: {p.bg_hover};
        border-color: {p.border};
        color: {p.text_muted};
    }}
    QPushButton#LinkButton {{
        background-color: transparent;
        color: {p.accent};
        border: none;
        padding: 4px 6px;
        font-weight: 600;
    }}
    QPushButton#LinkButton:hover {{
        color: {p.accent_hover};
        text-decoration: underline;
    }}
    QPushButton#DangerButton {{
        background-color: {p.danger_soft};
        color: {p.danger};
        border: 1px solid rgba(255, 69, 58, 0.35);
        border-radius: 8px;
        padding: 7px 15px;
        font-weight: 600;
    }}
    QPushButton#DangerButton:hover {{
        background-color: {p.danger};
        border-color: {p.danger};
        color: #FFFFFF;
    }}
    QPushButton#DangerButton:disabled {{
        background-color: {p.bg_input};
        color: {p.text_muted};
        border-color: {p.border};
    }}
    QPushButton#IconButton {{
        background-color: transparent;
        border: 1px solid {p.border};
        border-radius: 7px;
        padding: 5px 9px;
        min-height: 20px;
    }}
    QPushButton#IconButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.border_strong};
    }}

    /* ---- Tables & Lists ---- */
    QTableWidget, QListWidget {{
        background-color: {p.bg_card};
        alternate-background-color: {p.bg_secondary};
        border: 1px solid {p.border};
        border-radius: 12px;
        gridline-color: transparent;
        outline: none;
        padding: 4px;
    }}
    QTableWidget::item, QListWidget::item {{
        padding: 8px 10px;
        border-bottom: 1px solid {p.border};
        border-radius: 6px;
    }}
    QTableWidget::item:selected, QListWidget::item:selected {{
        background-color: {p.accent_soft};
        color: {p.text_primary};
    }}
    QTableWidget::item:hover, QListWidget::item:hover {{
        background-color: {p.bg_hover};
    }}
    QHeaderView::section {{
        background-color: {p.bg_card};
        color: {p.text_muted};
        border: none;
        border-bottom: 1px solid {p.border};
        padding: 9px 10px;
        font-weight: 600;
        font-size: 11px;
        text-transform: uppercase;
    }}

    /* ---- Progress & Sliders ---- */
    QProgressBar {{
        background-color: {p.bg_input};
        border: 1px solid {p.border};
        border-radius: 5px;
        text-align: center;
        height: 8px;
    }}
    QProgressBar::chunk {{
        border-radius: 4px;
        background-color: {p.accent};
    }}
    QSlider::groove:horizontal {{
        height: 5px;
        background: {p.border};
        border-radius: 3px;
    }}
    QSlider::sub-page:horizontal {{
        background: {p.accent};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: #FFFFFF;
        border: 1.5px solid {p.accent};
        width: 16px;
        height: 16px;
        margin: -6px 0;
        border-radius: 9px;
    }}

    /* ---- Status Bar & Scroll ---- */
    QStatusBar {{
        background-color: {p.sidebar_bg};
        color: {p.text_muted};
        border-top: 1px solid {p.sidebar_border};
        font-size: 12px;
    }}
    QScrollArea {{
        border: none;
        background-color: {p.bg_primary};
    }}
    QScrollArea > QWidget > QWidget {{
        background-color: {p.bg_primary};
    }}
    QScrollBar:vertical {{
        background: transparent;
        width: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:vertical {{
        background: {p.scrollbar_thumb};
        border-radius: 4px;
        min-height: 28px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: {p.scrollbar_hover};
    }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
        background: transparent;
        height: 0px;
    }}
    QScrollBar:horizontal {{
        background: transparent;
        height: 8px;
        margin: 2px;
    }}
    QScrollBar::handle:horizontal {{
        background: {p.scrollbar_thumb};
        border-radius: 4px;
        min-width: 28px;
    }}
    QScrollBar::handle:horizontal:hover {{
        background: {p.scrollbar_hover};
    }}
    QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
    QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{
        background: transparent;
        width: 0px;
    }}
    QCheckBox, QRadioButton {{
        spacing: 8px;
    }}
    QMessageBox {{
        background-color: {p.bg_card};
    }}
    """
