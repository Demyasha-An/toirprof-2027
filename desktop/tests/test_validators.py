"""Тесты проверки формата ввода (без бизнес-правил)."""

from __future__ import annotations

import pytest

from app.utils.validators import (
    join_errors,
    require_text,
    validate_date_order,
    validate_email,
    validate_login,
    validate_password,
)


@pytest.mark.parametrize(
    "email",
    ["master@pmz.ru", "a.b+tag@sub.domain.org", "ENGINEER@PMZ.RU"],
)
def test_validate_email_accepts_correct_addresses(email):
    """Корректные адреса проходят проверку формата."""
    assert validate_email(email) is None


@pytest.mark.parametrize(
    "email",
    ["", "master", "master@", "@pmz.ru", "master@pmz", "master pmz.ru", "master@@pmz.ru"],
)
def test_validate_email_rejects_broken_addresses(email):
    """Некорректный формат даёт текст ошибки."""
    assert validate_email(email)


def test_validate_email_strips_whitespace():
    """Пробелы по краям не мешают."""
    assert validate_email("  master@pmz.ru  ") is None


def test_validate_password_requires_value():
    """Пустой пароль не проходит, любой непустой — проходит."""
    assert validate_password("   ")
    assert validate_password("toirprof") is None


def test_validate_login_returns_errors_by_field():
    """Ошибки возвращаются словарём по именам полей формы."""
    errors = validate_login("неверный", "")

    assert set(errors) == {"email", "password"}


def test_validate_login_ok_for_complete_credentials():
    """Полностью заполненная форма не даёт ошибок."""
    assert validate_login("admin@pmz.ru", "toirprof") == {}


def test_require_text_checks_length():
    """Обязательное поле: пусто и слишком длинно — ошибки."""
    assert require_text("", field="name", label="Название", max_length=10)
    assert require_text("x" * 11, field="name", label="Название", max_length=10)
    assert require_text("Станок", field="name", label="Название", max_length=10) is None


def test_validate_date_order_detects_reversed_dates():
    """Окончание раньше начала — ошибка."""
    assert validate_date_order("2027-05-10", "2027-05-01")
    assert validate_date_order("2027-05-01", "2027-05-10") is None


def test_validate_date_order_ignores_missing_values():
    """Если одна из дат не заполнена, порядок не проверяется."""
    assert validate_date_order(None, "2027-05-10") is None


def test_join_errors_skips_empty_messages():
    """Пустые значения не попадают в итоговую строку."""
    assert join_errors(["Ошибка 1", None, "", "Ошибка 2"]) == "Ошибка 1; Ошибка 2"
