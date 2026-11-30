"""Тесты форматирования значений для интерфейса."""

from __future__ import annotations

import pytest

from app.utils.formatting import (
    fallback,
    format_date,
    format_datetime,
    format_hours,
    format_money,
    format_number,
    format_percent,
    humanize_days_left,
    initials,
    parse_iso_date,
    short_name,
    truncate,
)


def test_format_date_converts_iso_to_russian_style():
    """ISO-дата показывается как ДД.ММ.ГГГГ."""
    assert format_date("2027-03-05") == "05.03.2027"


def test_format_date_returns_dash_for_empty_or_broken_values():
    """Нет данных — прочерк, мусор не ломает отображение."""
    assert format_date(None) == "—"
    assert format_date("") == "—"
    assert format_date("не дата") == "—"


def test_format_datetime_keeps_time_part():
    """Дата-время показывается с часами и минутами."""
    assert format_datetime("2026-11-30T13:12:09.109362Z") == "30.11.2026 13:12"


def test_parse_iso_date_accepts_datetime_objects():
    """``datetime`` и ``date`` обрабатываются без ошибок."""
    from datetime import date, datetime

    assert parse_iso_date(datetime(2027, 1, 1, 10, 0)) == date(2027, 1, 1)
    assert parse_iso_date(date(2027, 1, 2)) == date(2027, 1, 2)


def test_format_number_uses_spaces_and_comma():
    """Разделитель разрядов — пробел, дробная часть — запятая."""
    assert format_number(1234567) == "1 234 567"
    assert format_number(1234.5, digits=1) == "1 234,5"


def test_format_number_handles_empty_values():
    """Пустые значения заменяются прочерком."""
    assert format_number(None) == "—"
    assert format_number("abc") == "—"


def test_format_money_appends_currency():
    """Сумма показывается с рублём."""
    assert format_money(1500) == "1 500,00 ₽"


def test_format_hours_uses_one_decimal():
    """Часы — один знак после запятой."""
    assert format_hours(4.25) == "4,2 ч"
    assert format_hours(None) == "—"


def test_format_percent_appends_sign():
    """Проценты отделяются пробелом."""
    assert format_percent(12.345, digits=1) == "12,3 %"


def test_initials_built_from_full_name():
    """Инициалы для аватара берутся из первых букв ФИО."""
    assert initials("Иванов Пётр Сергеевич") == "ИП"
    assert initials("Администратор") == "А"
    assert initials(None) == "?"


def test_short_name_abbreviates_patronymic():
    """Короткое имя — фамилия и инициалы."""
    assert short_name("Иванов Пётр Сергеевич") == "Иванов П. С."
    assert short_name("Иванов Пётр") == "Иванов Пётр"


@pytest.mark.parametrize(
    ("days", "expected"),
    [(-3, "просрочено на 3 дн."), (0, "сегодня"), (1, "завтра"), (3, "через 3 дня"), (7, "через 7 дн.")],
)
def test_humanize_days_left_pluralizes(days, expected):
    """Подпись срока склоняется по-русски (число приходит с сервера)."""
    assert humanize_days_left(days) == expected


def test_humanize_days_left_handles_none():
    """Без серверного значения — прочерк."""
    assert humanize_days_left(None) == "—"


def test_fallback_and_truncate():
    """Пустые значения — прочерк, длинные строки обрезаются."""
    assert fallback("  ") == "—"
    assert fallback("Станок") == "Станок"
    assert truncate("а" * 40, length=10) == "а" * 9 + "…"
