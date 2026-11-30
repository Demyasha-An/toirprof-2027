"""Форматирование значений для отображения (чистые функции без Qt).

Модуль используется только для представления данных, полученных от API.
Никаких расчётов предметной области здесь нет.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

DASH = "—"


def parse_iso_date(value: Any) -> date | None:
    """Разобрать ISO-дату ``YYYY-MM-DD`` (``datetime`` тоже принимается)."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def parse_iso_datetime(value: Any) -> datetime | None:
    """Разобрать ISO-datetime (поддерживает суффикс ``Z`` и смещения)."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def format_date(value: Any, *, empty: str = DASH) -> str:
    """Дата в формате ``ДД.ММ.ГГГГ``."""
    parsed = parse_iso_date(value)
    return parsed.strftime("%d.%m.%Y") if parsed else empty


def format_datetime(value: Any, *, empty: str = DASH) -> str:
    """Дата и время в формате ``ДД.ММ.ГГГГ ЧЧ:ММ``."""
    parsed = parse_iso_datetime(value)
    return parsed.strftime("%d.%m.%Y %H:%M") if parsed else empty


def format_time(value: Any, *, empty: str = DASH) -> str:
    """Только время ``ЧЧ:ММ``."""
    parsed = parse_iso_datetime(value)
    return parsed.strftime("%H:%M") if parsed else empty


def format_number(value: Any, *, digits: int = 0, empty: str = DASH) -> str:
    """Число с разделителями разрядов и пробелом вместо запятой."""
    if value is None or value == "":
        return empty
    try:
        number = float(value)
    except (TypeError, ValueError):
        return empty
    if digits <= 0:
        return f"{number:,.0f}".replace(",", " ")
    return f"{number:,.{digits}f}".replace(",", " ").replace(".", ",")


def format_money(value: Any, *, empty: str = DASH) -> str:
    """Денежная сумма в рублях."""
    if value is None or value == "":
        return empty
    text = format_number(value, digits=2, empty=empty)
    return f"{text} ₽" if text != empty else empty


def format_hours(value: Any, *, empty: str = DASH) -> str:
    """Длительность в часах с одним знаком после запятой."""
    if value is None or value == "":
        return empty
    try:
        number = float(value)
    except (TypeError, ValueError):
        return empty
    return f"{number:.1f}".replace(".", ",") + " ч"


def format_percent(value: Any, *, digits: int = 1, empty: str = DASH) -> str:
    """Процент с указанным числом знаков."""
    if value is None or value == "":
        return empty
    try:
        number = float(value)
    except (TypeError, ValueError):
        return empty
    return f"{number:.{digits}f}".replace(".", ",") + " %"


def format_bool(value: Any, *, yes: str = "Да", no: str = "Нет") -> str:
    """Булево значение по-русски."""
    return yes if value else no


def fallback(value: Any, *, empty: str = DASH) -> str:
    """Строка или прочерк, если значения нет."""
    if value is None:
        return empty
    text = str(value).strip()
    return text if text else empty


def initials(full_name: str | None, *, limit: int = 2) -> str:
    """Инициалы для аватара: «Иванов Пётр» → «ИП»."""
    if not full_name:
        return "?"
    parts = [part for part in full_name.replace(".", " ").split() if part]
    letters = "".join(part[0].upper() for part in parts[:limit])
    return letters or "?"


def short_name(full_name: str | None) -> str:
    """Компактное имя: «Иванов Пётр Сергеевич» → «Иванов П. С.»."""
    if not full_name:
        return DASH
    parts = [part for part in full_name.split() if part]
    if len(parts) <= 2:
        return " ".join(parts) if parts else DASH
    return f"{parts[0]} {parts[1][0]}. {parts[2][0]}."


def humanize_days_left(days: int | None, *, empty: str = DASH) -> str:
    """Подпись к серверному ``daysLeft`` (сколько дней до плановой даты).

    Функция не вычисляет срок — только склоняет уже полученное число.
    """
    if days is None:
        return empty
    if days < 0:
        return f"просрочено на {abs(days)} дн."
    if days == 0:
        return "сегодня"
    if days == 1:
        return "завтра"
    if 2 <= days <= 4:
        return f"через {days} дня"
    return f"через {days} дн."


def truncate(text: Any, length: int = 60, *, empty: str = DASH) -> str:
    """Обрезать длинную строку многоточием."""
    value = fallback(text, empty=empty)
    if value == empty or len(value) <= length:
        return value
    return value[: length - 1].rstrip() + "…"
