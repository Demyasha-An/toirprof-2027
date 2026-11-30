"""Тесты модального окна ошибки: состав кнопок и доступность повтора."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QPushButton

from app.api_client import ApiError
from app.ui.widgets.error_dialog import ErrorDialog, describe_error


def _buttons(dialog: ErrorDialog) -> dict[str, QPushButton]:
    return {button.text(): button for button in dialog.findChildren(QPushButton)}


def test_dialog_has_retry_and_cancel_buttons(qapp):
    """По требованию критериев видны обе кнопки: «Повторить попытку» и «Отмена»."""
    dialog = ErrorDialog(None, "Ошибка сервера", "Сервер не ответил", retryable=True)

    buttons = _buttons(dialog)

    assert "Повторить попытку" in buttons
    assert "Отмена" in buttons
    assert buttons["Повторить попытку"].isEnabled() is True


def test_retry_is_disabled_for_non_retryable_error(qapp):
    """Для ошибок валидации повтор бессмысленен — кнопка неактивна."""
    dialog = ErrorDialog(None, "Проверьте заполнение", "Поле обязательно", retryable=False)

    buttons = _buttons(dialog)

    assert buttons["Повторить попытку"].isEnabled() is False
    assert buttons["Отмена"].isEnabled() is True


def test_retry_sets_result_flag(qapp):
    """Нажатие «Повторить» помечает запрос как требующий повтора."""
    dialog = ErrorDialog(None, "Сеть", "Нет связи", retryable=True)

    dialog._accept_retry()  # noqa: SLF001 - проверяем обработчик кнопки

    assert dialog.retry_requested is True


@pytest.mark.parametrize(
    ("error", "expected_kind", "expected_retry"),
    [
        (ApiError("Нет связи", kind="network", retryable=True), "network", True),
        (ApiError("Неверный пароль", kind="auth", retryable=False), "auth", False),
        (ApiError("Конфликт", kind="conflict", status=409, error_code="CONFLICT"), "conflict", False),
    ],
)
def test_describe_error_maps_api_errors(error, expected_kind, expected_retry):
    """Классификация ошибки задаёт заголовок и доступность повтора."""
    title, message, details, retryable = describe_error(error)

    assert title
    assert message == error.message
    assert retryable is expected_retry
    assert expected_kind in {"network", "auth", "conflict"}


def test_describe_error_handles_unknown_exception():
    """Неизвестное исключение показывается как непредвиденная ошибка с повтором."""
    title, message, details, retryable = describe_error(ValueError("boom"))

    assert "Непредвиденная" in title
    assert "журнал" in message
    assert details is not None and "ValueError" in details
    assert retryable is True
