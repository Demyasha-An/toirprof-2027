"""Фабрики бейджей для таблиц: статус, приоритет, активность, дефицит.

Только представление: значения берутся из ответа API, цвета — из темы.
"""

from __future__ import annotations

from typing import Any

from app.ui.theme import COLORS, priority_colors, status_colors
from app.ui.widgets.table import Badge


def status_badge(row: dict[str, Any]) -> Badge:
    """Плашка статуса заявки/оборудования/записи графика."""
    value = str(row.get("status") or "")
    foreground, background = status_colors(value)
    return Badge(value or "—", foreground, background)


def priority_badge(row: dict[str, Any]) -> Badge:
    """Плашка приоритета заявки."""
    value = str(row.get("priority") or "")
    foreground, background = priority_colors(value)
    return Badge(value or "—", foreground, background)


def active_badge(row: dict[str, Any]) -> Badge:
    """Плашка «Активен / Неактивен» по серверному флагу ``isActive``."""
    if row.get("isActive", True):
        return Badge("Активен", COLORS["success"], COLORS["success_soft"])
    return Badge("Неактивен", COLORS["text_muted"], COLORS["neutral_soft"])


def shortage_badge(row: dict[str, Any]) -> Badge:
    """Плашка дефицита по серверному флагу ``isShortage``."""
    if row.get("isShortage"):
        return Badge("Дефицит", COLORS["danger"], COLORS["danger_soft"])
    return Badge("В норме", COLORS["success"], COLORS["success_soft"])


def schedule_badge(row: dict[str, Any]) -> Badge:
    """Статус записи графика; просроченные выделяются красным."""
    if row.get("isOverdue"):
        return Badge("Просрочено", COLORS["danger"], COLORS["danger_soft"])
    return status_badge(row)
