"""Тема оформления: палитра, цвета статусов и глобальная таблица стилей QSS.

Нативный Qt Widgets: интерфейс отрисовывается виджетами, без WebView и
встроенного браузера. Все размеры и цвета собраны в одном месте, чтобы
тему можно было менять без правки экранов.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtGui import QColor, QFont, QFontDatabase
from PySide6.QtWidgets import QApplication

COLORS: dict[str, str] = {
    "bg": "#f1f5f9",
    "surface": "#ffffff",
    "surface_alt": "#f8fafc",
    "border": "#e2e8f0",
    "border_strong": "#cbd5e1",
    "text": "#0f172a",
    "text_muted": "#64748b",
    "text_soft": "#94a3b8",
    "primary": "#2563eb",
    "primary_hover": "#1d4ed8",
    "primary_pressed": "#1e40af",
    "primary_soft": "#dbeafe",
    "sidebar": "#0f172a",
    "sidebar_hover": "#1e293b",
    "success": "#15803d",
    "success_soft": "#dcfce7",
    "warning": "#b45309",
    "warning_soft": "#fef3c7",
    "danger": "#b91c1c",
    "danger_soft": "#fee2e2",
    "info": "#0e7490",
    "info_soft": "#cffafe",
    "neutral": "#475569",
    "neutral_soft": "#e2e8f0",
}

_NEUTRAL = ("#475569", "#e2e8f0")
_SUCCESS = ("#15803d", "#dcfce7")
_WARNING = ("#b45309", "#fef3c7")
_DANGER = ("#b91c1c", "#fee2e2")
_INFO = ("#0e7490", "#cffafe")
_MUTED = ("#64748b", "#f1f5f9")

_STATUS_COLORS: dict[str, tuple[str, str]] = {
    "В работе": _SUCCESS,
    "В ремонте": _WARNING,
    "В простое": _DANGER,
    "Выведено из эксплуатации": _MUTED,
    "Создана": _MUTED,
    "Назначена": _INFO,
    "Ожидает материалов": _WARNING,
    "Выполнена": _SUCCESS,
    "Закрыта": _NEUTRAL,
    "Отменена": _DANGER,
    "Запланировано": _INFO,
    "Выполняется": _WARNING,
    "Просрочено": _DANGER,
    "Выполнено": _SUCCESS,
}

_PRIORITY_COLORS: dict[str, tuple[str, str]] = {
    "Критический": _DANGER,
    "Высокий": _WARNING,
    "Средний": _INFO,
    "Низкий": _MUTED,
}


def status_colors(value: str | None) -> tuple[str, str]:
    """Пара (текст, фон) для бейджа статуса."""
    return _STATUS_COLORS.get((value or "").strip(), _NEUTRAL)


def priority_colors(value: str | None) -> tuple[str, str]:
    """Пара (текст, фон) для бейджа приоритета."""
    return _PRIORITY_COLORS.get((value or "").strip(), _NEUTRAL)


def criticality_colors(value: int | None) -> tuple[str, str]:
    """Цвет бейджа критичности 1..5."""
    return {
        5: _DANGER,
        4: _WARNING,
        3: _INFO,
        2: _SUCCESS,
        1: _MUTED,
    }.get(int(value or 0), _NEUTRAL)


def qcolor(hex_value: str) -> QColor:
    """``QColor`` из HEX-строки палитры."""
    return QColor(hex_value)


def base_font() -> QFont:
    """Базовый шрифт приложения с кириллицей."""
    font = QFont("Segoe UI", 10)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    return font


_FONT_FILES = (
    "segoeui.ttf",
    "segoeuib.ttf",
    "segoeuisl.ttf",
    "seguisym.ttf",
    "tahoma.ttf",
)


def ensure_fonts() -> None:
    """Подгрузить системные шрифты, если платформа их не видит.

    Нужно для offscreen-рендеринга (сборка скриншотов, CI), где Qt не всегда
    находит системный каталог шрифтов; без этого кириллица отображается
    квадратами.
    """
    if "Segoe UI" in QFontDatabase.families():
        return
    fonts_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
    for file_name in _FONT_FILES:
        path = fonts_dir / file_name
        if path.exists():
            QFontDatabase.addApplicationFont(str(path))


STYLESHEET = f"""
QWidget {{
    font-family: "Segoe UI", "Tahoma", sans-serif;
    font-size: 10pt;
    color: {COLORS['text']};
}}

QMainWindow, QDialog, #ContentRoot {{
    background: {COLORS['bg']};
}}

/* ---------------------------- боковое меню ---------------------------- */
#Sidebar {{
    background: {COLORS['sidebar']};
}}
#Sidebar QLabel {{
    color: {COLORS['text_soft']};
    background: transparent;
}}
#BrandTitle {{
    color: #ffffff;
    font-size: 15pt;
    font-weight: 700;
}}
#BrandSubtitle {{
    color: {COLORS['text_soft']};
    font-size: 8pt;
}}
#NavSection {{
    color: #64748b;
    font-size: 8pt;
    font-weight: 700;
    padding: 16px 18px 4px 18px;
}}
QPushButton#NavButton {{
    text-align: left;
    padding: 9px 16px;
    border: none;
    border-radius: 8px;
    color: #cbd5e1;
    background: transparent;
    font-size: 10pt;
}}
QPushButton#NavButton:hover {{
    background: {COLORS['sidebar_hover']};
    color: #ffffff;
}}
QPushButton#NavButton:pressed {{
    background: {COLORS['primary_pressed']};
}}
QPushButton#NavButton[active="true"] {{
    background: {COLORS['primary']};
    color: #ffffff;
    font-weight: 600;
}}
#SidebarFooter {{
    color: #64748b;
    font-size: 8pt;
}}

/* ---------------------------- верхняя панель -------------------------- */
#TopBar {{
    background: {COLORS['surface']};
    border-bottom: 1px solid {COLORS['border']};
}}
#TopBar QLabel {{
    background: transparent;
}}
#UserName {{
    font-weight: 600;
    font-size: 10pt;
}}
#UserMeta {{
    color: {COLORS['text_muted']};
    font-size: 8pt;
}}
#Avatar {{
    background: {COLORS['primary']};
    color: #ffffff;
    font-weight: 700;
    font-size: 11pt;
    border-radius: 18px;
}}

/* ---------------------------- контент --------------------------------- */
#PageTitle {{
    font-size: 18pt;
    font-weight: 700;
}}
#PageSubtitle {{
    color: {COLORS['text_muted']};
    font-size: 9pt;
}}
#SectionTitle {{
    font-size: 11pt;
    font-weight: 600;
}}
#Muted {{
    color: {COLORS['text_muted']};
}}
#Card {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['border']};
    border-radius: 12px;
}}
#CardHeader {{
    background: transparent;
}}
#CardTitle {{
    color: {COLORS['text_muted']};
    font-size: 9pt;
    font-weight: 600;
}}
#CardValue {{
    font-size: 20pt;
    font-weight: 700;
}}
#CardHint {{
    color: {COLORS['text_muted']};
    font-size: 8pt;
}}
#CardTrendUp {{
    color: {COLORS['success']};
    font-size: 9pt;
    font-weight: 600;
}}
#CardTrendDown {{
    color: {COLORS['danger']};
    font-size: 9pt;
    font-weight: 600;
}}
#CardTrendFlat {{
    color: {COLORS['text_muted']};
    font-size: 9pt;
    font-weight: 600;
}}

/* ---------------------------- элементы управления --------------------- */
QLineEdit, QComboBox, QDateEdit, QSpinBox {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['border_strong']};
    border-radius: 8px;
    padding: 7px 10px;
    min-height: 18px;
    selection-background-color: {COLORS['primary_soft']};
}}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover {{
    border-color: #94a3b8;
}}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus {{
    border-color: {COLORS['primary']};
}}
QLineEdit[invalid="true"] {{
    border-color: {COLORS['danger']};
    background: #fef2f2;
}}
QComboBox::drop-down {{
    border: none;
    width: 22px;
}}
QComboBox QAbstractItemView {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['border']};
    selection-background-color: {COLORS['primary_soft']};
    selection-color: {COLORS['text']};
    outline: none;
    padding: 4px;
}}
QCheckBox {{
    spacing: 8px;
}}
QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border: 1px solid {COLORS['border_strong']};
    border-radius: 4px;
    background: {COLORS['surface']};
}}
QCheckBox::indicator:hover {{
    border-color: {COLORS['primary']};
}}
QCheckBox::indicator:checked {{
    background: {COLORS['primary']};
    border-color: {COLORS['primary']};
    image: none;
}}

QPushButton#PrimaryButton {{
    background: {COLORS['primary']};
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 9px 18px;
    font-weight: 600;
}}
QPushButton#PrimaryButton:hover {{ background: {COLORS['primary_hover']}; }}
QPushButton#PrimaryButton:pressed {{ background: {COLORS['primary_pressed']}; }}
QPushButton#PrimaryButton:disabled {{ background: #93c5fd; color: #eff6ff; }}

QPushButton#SecondaryButton {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['border_strong']};
    border-radius: 8px;
    padding: 8px 16px;
    color: {COLORS['text']};
}}
QPushButton#SecondaryButton:hover {{
    background: {COLORS['surface_alt']};
    border-color: #94a3b8;
}}
QPushButton#SecondaryButton:pressed {{ background: {COLORS['border']}; }}
QPushButton#SecondaryButton:disabled {{ color: #94a3b8; border-color: {COLORS['border']}; }}

QPushButton#DangerButton {{
    background: {COLORS['danger']};
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 9px 18px;
    font-weight: 600;
}}
QPushButton#DangerButton:hover {{ background: #991b1b; }}
QPushButton#DangerButton:disabled {{ background: #fca5a5; }}

QPushButton#GhostButton {{
    background: transparent;
    border: none;
    color: {COLORS['primary']};
    padding: 6px 8px;
    text-align: left;
}}
QPushButton#GhostButton:hover {{ color: {COLORS['primary_hover']}; text-decoration: underline; }}

QPushButton#LinkButton {{
    background: transparent;
    border: none;
    color: {COLORS['primary']};
    text-align: left;
    padding: 0;
}}
QPushButton#LinkButton:hover {{ color: {COLORS['primary_hover']}; }}

/* ---------------------------- таблицы --------------------------------- */
QTableView {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['border']};
    border-radius: 10px;
    gridline-color: #eef2f7;
    selection-background-color: {COLORS['primary_soft']};
    selection-color: {COLORS['text']};
    alternate-background-color: #fbfdff;
}}
QTableView::item {{
    padding: 6px 8px;
    border: none;
}}
QTableView::item:selected {{
    background: {COLORS['primary_soft']};
    color: {COLORS['text']};
}}
QHeaderView::section {{
    background: {COLORS['surface_alt']};
    color: #475569;
    padding: 9px 8px;
    border: none;
    border-bottom: 1px solid {COLORS['border']};
    font-weight: 600;
}}
QHeaderView::section:hover {{
    background: #eef2f7;
}}
QTableCornerButton::section {{
    background: {COLORS['surface_alt']};
    border: none;
}}

/* ---------------------------- вкладки и прочее ------------------------ */
QTabWidget::pane {{
    border: 1px solid {COLORS['border']};
    border-radius: 10px;
    background: {COLORS['surface']};
    top: -1px;
}}
QTabBar::tab {{
    background: transparent;
    color: {COLORS['text_muted']};
    padding: 8px 16px;
    margin-right: 4px;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:hover {{ color: {COLORS['primary']}; }}
QTabBar::tab:selected {{
    color: {COLORS['primary']};
    border-bottom: 2px solid {COLORS['primary']};
    font-weight: 600;
}}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    margin: 2px;
}}
QScrollBar::handle:vertical {{
    background: #cbd5e1;
    border-radius: 5px;
    min-height: 30px;
}}
QScrollBar::handle:vertical:hover {{ background: #94a3b8; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: #cbd5e1;
    border-radius: 5px;
    min-width: 30px;
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}

QProgressBar {{
    border: none;
    background: {COLORS['border']};
    border-radius: 3px;
    height: 6px;
    text-align: center;
}}
QProgressBar::chunk {{
    background: {COLORS['primary']};
    border-radius: 3px;
}}

QToolTip {{
    background: {COLORS['sidebar']};
    color: #f8fafc;
    border: none;
    padding: 6px 8px;
    border-radius: 6px;
}}

#Toast {{
    background: {COLORS['sidebar']};
    border-radius: 10px;
}}
#Toast[level="success"] {{ background: #14532d; }}
#Toast[level="error"] {{ background: #7f1d1d; }}
#Toast[level="warning"] {{ background: #78350f; }}
#Toast QLabel {{ color: #ffffff; background: transparent; }}

#Banner {{
    background: {COLORS['warning_soft']};
    border: 1px solid #fcd34d;
    border-radius: 8px;
}}
#BannerError {{
    background: {COLORS['danger_soft']};
    border: 1px solid #fca5a5;
    border-radius: 8px;
}}

#FilterBar {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['border']};
    border-radius: 12px;
}}
#EmptyState {{
    color: {COLORS['text_muted']};
    font-size: 10pt;
}}
QMenu {{
    background: {COLORS['surface']};
    border: 1px solid {COLORS['border']};
    border-radius: 8px;
    padding: 6px;
}}
QMenu::item {{
    padding: 7px 18px;
    border-radius: 6px;
}}
QMenu::item:selected {{
    background: {COLORS['primary_soft']};
    color: {COLORS['text']};
}}
"""


def apply_theme(app: QApplication) -> None:
    """Применить шрифт и таблицу стилей ко всему приложению."""
    ensure_fonts()
    app.setFont(base_font())
    app.setStyle("Fusion")
    app.setStyleSheet(STYLESHEET)
