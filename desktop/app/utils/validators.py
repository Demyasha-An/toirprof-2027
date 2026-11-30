"""Проверка формата ввода на клиенте (без бизнес-правил).

Здесь только то, что можно проверить до отправки запроса: формат e-mail,
заполненность обязательных полей, порядок дат. Все предметные правила
(статусы, роли, остатки, нормативы) проверяет сервер — он остаётся
единственным источником истины.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from datetime import date
from typing import Any

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def validate_email(value: str | None) -> str | None:
    """Вернуть текст ошибки для e-mail или ``None``, если формат верный."""
    text = (value or "").strip()
    if not text:
        return "Укажите e-mail"
    if len(text) > 120:
        return "E-mail длиннее 120 символов"
    if not EMAIL_PATTERN.match(text):
        return "Некорректный формат e-mail (например, master@pmz.ru)"
    return None


def validate_password(value: str | None) -> str | None:
    """Пароль не должен быть пустым (сложность проверяет сервер)."""
    if not (value or "").strip():
        return "Введите пароль"
    if len(value or "") > 200:
        return "Пароль длиннее 200 символов"
    return None


def validate_login(email: str | None, password: str | None) -> dict[str, str]:
    """Проверить форму входа; вернуть словарь ``{поле: сообщение}``."""
    errors: dict[str, str] = {}
    email_error = validate_email(email)
    if email_error:
        errors["email"] = email_error
    password_error = validate_password(password)
    if password_error:
        errors["password"] = password_error
    return errors


def require_text(value: Any, *, field: str, label: str, max_length: int) -> str | None:
    """Проверить обязательное текстовое поле фиксированной длины."""
    text = "" if value is None else str(value).strip()
    if not text:
        return f"{label}: обязательное поле"
    if len(text) > max_length:
        return f"{label}: не длиннее {max_length} символов"
    return None


def validate_date_order(start: Any, end: Any, *, label: str = "Дата окончания") -> str | None:
    """Проверить, что конечная дата не раньше начальной (формат ввода)."""
    if start is None or end is None:
        return None
    try:
        start_date = start if isinstance(start, date) else date.fromisoformat(str(start)[:10])
        end_date = end if isinstance(end, date) else date.fromisoformat(str(end)[:10])
    except ValueError:
        return "Дата должна быть в формате ГГГГ-ММ-ДД"
    if end_date < start_date:
        return f"{label} не может быть раньше начальной"
    return None


def join_errors(errors: Iterable[str | None]) -> str:
    """Собрать непустые сообщения в одну строку."""
    return "; ".join(error for error in errors if error)
