"""Modern cybersecurity-inspired Dark and Light theme stylesheets."""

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
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    success: str
    warning: str
    danger: str
    sidebar_bg: str
    sidebar_active: str


DARK_PALETTE = ThemePalette(
    name="dark",
    bg_primary="#0B1120",
    bg_secondary="#111827",
    bg_card="#162033",
    bg_input="#0F172A",
    bg_hover="#1E293B",
    border="#26334D",
    text_primary="#F1F5F9",
    text_secondary="#CBD5E1",
    text_muted="#94A3B8",
    accent="#38BDF8",
    accent_hover="#0EA5E9",
    accent_soft="#16324F",
    success="#10B981",
    warning="#F59E0B",
    danger="#EF4444",
    sidebar_bg="#090E1A",
    sidebar_active="#172542",
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg_primary="#F4F7FB",
    bg_secondary="#FFFFFF",
    bg_card="#FFFFFF",
    bg_input="#F8FAFC",
    bg_hover="#EFF4FA",
    border="#DCE4F0",
    text_primary="#0F172A",
    text_secondary="#334155",
    text_muted="#64748B",
    accent="#0284C7",
    accent_hover="#0369A1",
    accent_soft="#E0F2FE",
    success="#059669",
    warning="#D97706",
    danger="#DC2626",
    sidebar_bg="#0F172A",
    sidebar_active="#1E293B",
)


def get_palette(theme_name: str) -> ThemePalette:
    return LIGHT_PALETTE if theme_name == "light" else DARK_PALETTE


def build_stylesheet(theme_name: str = "dark") -> str:
    p = get_palette(theme_name)
    sidebar_text = "#F1F5F9"
    sidebar_muted = "#94A3B8"
    return f"""
    QMainWindow, QDialog {{
        background-color: {p.bg_primary};
        color: {p.text_primary};
        font-family: "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
        font-size: 13px;
    }}
    QWidget {{
        color: {p.text_primary};
        font-family: "Segoe UI", "Inter", "SF Pro Text", "Helvetica Neue", Arial, sans-serif;
    }}
    QFrame#Sidebar {{
        background-color: {p.sidebar_bg};
        border-right: 1px solid {p.border};
    }}
    QLabel#SidebarBrand {{
        color: {sidebar_text};
        font-size: 16px;
        font-weight: 700;
        letter-spacing: 0.4px;
    }}
    QLabel#SidebarSub {{
        color: {sidebar_muted};
        font-size: 11px;
    }}
    QPushButton#NavButton {{
        background-color: transparent;
        color: {sidebar_muted};
        border: none;
        border-radius: 8px;
        padding: 10px 14px;
        text-align: left;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#NavButton:hover {{
        background-color: {p.sidebar_active};
        color: {sidebar_text};
    }}
    QPushButton#NavButton[active="true"] {{
        background-color: {p.sidebar_active};
        color: {p.accent};
        font-weight: 600;
        border-left: 3px solid {p.accent};
    }}
    QPushButton#SidebarActionButton {{
        background-color: #162033;
        color: {sidebar_text};
        border: 1px solid #26334D;
        border-radius: 8px;
        padding: 8px 12px;
        text-align: left;
        font-weight: 600;
    }}
    QPushButton#SidebarActionButton:hover {{
        background-color: {p.sidebar_active};
        border-color: {p.accent};
    }}
    QFrame#Card, QFrame#AuthCard {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}
    QFrame#StatCard {{
        background-color: {p.bg_card};
        border: 1px solid {p.border};
        border-radius: 12px;
    }}
    QLabel#PageTitle {{
        font-size: 22px;
        font-weight: 700;
        color: {p.text_primary};
    }}
    QLabel#PageSubtitle {{
        font-size: 13px;
        color: {p.text_muted};
    }}
    QLabel#SectionTitle {{
        font-size: 15px;
        font-weight: 600;
        color: {p.text_primary};
    }}
    QLabel#MutedText {{
        color: {p.text_muted};
        font-size: 12px;
    }}
    QLabel#StatValue {{
        font-size: 26px;
        font-weight: 700;
        color: {p.text_primary};
    }}
    QLabel#BadgeSuccess {{
        background-color: rgba(16, 185, 129, 0.16);
        color: {p.success};
        border: 1px solid rgba(16, 185, 129, 0.35);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeWarning {{
        background-color: rgba(245, 158, 11, 0.16);
        color: {p.warning};
        border: 1px solid rgba(245, 158, 11, 0.35);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeDanger {{
        background-color: rgba(239, 68, 68, 0.16);
        color: {p.danger};
        border: 1px solid rgba(239, 68, 68, 0.35);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
        background-color: {p.bg_input};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 8px 12px;
        selection-background-color: {p.accent};
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1px solid {p.accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_card};
        color: {p.text_primary};
        border: 1px solid {p.border};
        selection-background-color: {p.accent_soft};
    }}
    QPushButton {{
        background-color: {p.bg_hover};
        color: {p.text_primary};
        border: 1px solid {p.border};
        border-radius: 8px;
        padding: 8px 14px;
        font-weight: 600;
    }}
    QPushButton:hover {{
        border-color: {p.accent};
    }}
    QPushButton:disabled {{
        opacity: 0.5;
    }}
    QPushButton#PrimaryButton {{
        background-color: {p.accent};
        color: #06121F;
        border: none;
        border-radius: 8px;
        padding: 9px 18px;
        font-weight: 700;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {p.accent_hover};
    }}
    QPushButton#DangerButton {{
        background-color: rgba(239, 68, 68, 0.14);
        color: {p.danger};
        border: 1px solid rgba(239, 68, 68, 0.45);
        border-radius: 8px;
        padding: 8px 14px;
        font-weight: 600;
    }}
    QPushButton#DangerButton:hover {{
        background-color: {p.danger};
        color: #FFFFFF;
    }}
    QPushButton#IconButton {{
        background-color: transparent;
        border: 1px solid {p.border};
        border-radius: 6px;
        padding: 5px 8px;
    }}
    QPushButton#IconButton:hover {{
        background-color: {p.bg_hover};
        border-color: {p.accent};
    }}
    QTableWidget, QListWidget {{
        background-color: {p.bg_card};
        alternate-background-color: {p.bg_secondary};
        border: 1px solid {p.border};
        border-radius: 10px;
        gridline-color: {p.border};
        outline: none;
    }}
    QTableWidget::item, QListWidget::item {{
        padding: 6px 8px;
    }}
    QTableWidget::item:selected, QListWidget::item:selected {{
        background-color: {p.accent_soft};
        color: {p.text_primary};
    }}
    QHeaderView::section {{
        background-color: {p.bg_secondary};
        color: {p.text_muted};
        border: none;
        border-bottom: 1px solid {p.border};
        padding: 8px 10px;
        font-weight: 600;
        font-size: 12px;
    }}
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
        height: 6px;
        background: {p.bg_input};
        border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {p.accent};
        width: 16px;
        height: 16px;
        margin: -5px 0;
        border-radius: 8px;
    }}
    QStatusBar {{
        background-color: {p.bg_secondary};
        color: {p.text_muted};
        border-top: 1px solid {p.border};
    }}
    QScrollArea {{
        border: none;
        background-color: transparent;
    }}
    """
