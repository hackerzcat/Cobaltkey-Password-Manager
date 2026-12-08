"""Modern, minimalist Dark and Light theme stylesheets for CobaltKey."""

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
    accent_text: str
    success: str
    warning: str
    danger: str
    sidebar_bg: str
    sidebar_border: str
    sidebar_text: str
    sidebar_muted: str
    sidebar_active: str
    sidebar_action_bg: str


DARK_PALETTE = ThemePalette(
    name="dark",
    bg_primary="#0B0F19",
    bg_secondary="#101624",
    bg_card="#141C2E",
    bg_input="#0D1321",
    bg_hover="#1C2740",
    border="#23304A",
    text_primary="#F8FAFC",
    text_secondary="#CBD5E1",
    text_muted="#8B9BB4",
    accent="#3B82F6",
    accent_hover="#2563EB",
    accent_soft="#172A4D",
    accent_text="#FFFFFF",
    success="#10B981",
    warning="#F59E0B",
    danger="#EF4444",
    sidebar_bg="#080C15",
    sidebar_border="#1B253B",
    sidebar_text="#F1F5F9",
    sidebar_muted="#8B9BB4",
    sidebar_active="#152238",
    sidebar_action_bg="#121A2B",
)

LIGHT_PALETTE = ThemePalette(
    name="light",
    bg_primary="#F5F7FA",
    bg_secondary="#FFFFFF",
    bg_card="#FFFFFF",
    bg_input="#F8FAFC",
    bg_hover="#EFF4FB",
    border="#E2E8F0",
    text_primary="#0F172A",
    text_secondary="#334155",
    text_muted="#64748B",
    accent="#2563EB",
    accent_hover="#1D4ED8",
    accent_soft="#DBEAFE",
    accent_text="#FFFFFF",
    success="#059669",
    warning="#D97706",
    danger="#DC2626",
    sidebar_bg="#FFFFFF",
    sidebar_border="#E2E8F0",
    sidebar_text="#0F172A",
    sidebar_muted="#64748B",
    sidebar_active="#EFF6FF",
    sidebar_action_bg="#F8FAFC",
)


def get_palette(theme_name: str) -> ThemePalette:
    return LIGHT_PALETTE if theme_name == "light" else DARK_PALETTE


def build_stylesheet(theme_name: str = "dark") -> str:
    p = get_palette(theme_name)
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
        border-right: 1px solid {p.sidebar_border};
    }}
    QLabel#SidebarBrand {{
        color: {p.sidebar_text};
        font-size: 16px;
        font-weight: 700;
        letter-spacing: 0.2px;
    }}
    QLabel#SidebarSub {{
        color: {p.sidebar_muted};
        font-size: 11px;
    }}
    QFrame#SidebarUserChip {{
        background-color: {p.sidebar_action_bg};
        border: 1px solid {p.sidebar_border};
        border-radius: 10px;
    }}
    QPushButton#NavButton {{
        background-color: transparent;
        color: {p.sidebar_muted};
        border: none;
        border-radius: 8px;
        padding: 9px 12px;
        text-align: left;
        font-size: 13px;
        font-weight: 500;
    }}
    QPushButton#NavButton:hover {{
        background-color: {p.sidebar_active};
        color: {p.sidebar_text};
    }}
    QPushButton#NavButton[active="true"] {{
        background-color: {p.sidebar_active};
        color: {p.accent};
        font-weight: 600;
        border-left: 3px solid {p.accent};
    }}
    QPushButton#SidebarActionButton {{
        background-color: {p.sidebar_action_bg};
        color: {p.sidebar_text};
        border: 1px solid {p.sidebar_border};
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
    QFrame#BannerInfo {{
        background-color: rgba(59, 130, 246, 0.10);
        border: 1px solid rgba(59, 130, 246, 0.30);
        border-radius: 10px;
    }}
    QFrame#BannerWarning {{
        background-color: rgba(245, 158, 11, 0.10);
        border: 1px solid rgba(245, 158, 11, 0.35);
        border-radius: 10px;
    }}
    QFrame#BannerSuccess {{
        background-color: rgba(16, 185, 129, 0.10);
        border: 1px solid rgba(16, 185, 129, 0.35);
        border-radius: 10px;
    }}
    QFrame#BannerDanger {{
        background-color: rgba(239, 68, 68, 0.10);
        border: 1px solid rgba(239, 68, 68, 0.35);
        border-radius: 10px;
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
    QLabel#FieldLabel {{
        color: {p.text_secondary};
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#StatValue {{
        font-size: 25px;
        font-weight: 700;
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
        background-color: rgba(16, 185, 129, 0.15);
        color: {p.success};
        border: 1px solid rgba(16, 185, 129, 0.35);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeWarning {{
        background-color: rgba(245, 158, 11, 0.15);
        color: {p.warning};
        border: 1px solid rgba(245, 158, 11, 0.35);
        border-radius: 10px;
        padding: 3px 10px;
        font-size: 11px;
        font-weight: 600;
    }}
    QLabel#BadgeDanger {{
        background-color: rgba(239, 68, 68, 0.15);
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
        selection-color: #FFFFFF;
    }}
    QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus {{
        border: 1px solid {p.accent};
    }}
    QComboBox QAbstractItemView {{
        background-color: {p.bg_card};
        color: {p.text_primary};
        border: 1px solid {p.border};
        selection-background-color: {p.accent_soft};
        selection-color: {p.text_primary};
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
        color: {p.text_muted};
        background-color: {p.bg_input};
        border-color: {p.border};
    }}
    QPushButton#PrimaryButton {{
        background-color: {p.accent};
        color: {p.accent_text};
        border: none;
        border-radius: 8px;
        padding: 9px 18px;
        font-weight: 600;
    }}
    QPushButton#PrimaryButton:hover {{
        background-color: {p.accent_hover};
    }}
    QPushButton#PrimaryButton:disabled {{
        background-color: {p.bg_hover};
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
        text-decoration: underline;
    }}
    QPushButton#DangerButton {{
        background-color: rgba(239, 68, 68, 0.12);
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
    QPushButton#DangerButton:disabled {{
        background-color: {p.bg_input};
        color: {p.text_muted};
        border-color: {p.border};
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
        padding: 7px 10px;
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
    QCheckBox, QRadioButton {{
        spacing: 8px;
    }}
    """
