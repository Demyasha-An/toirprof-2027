"""Тесты REST-клиента: конверт, коды ошибок, токен (без реальной сети).

Используется ``httpx.MockTransport``: запросы не выходят в сеть, но проходят
весь путь разбора ответа и классификации ошибок.
"""

from __future__ import annotations

import json

import httpx
import pytest

from app.api_client import ApiClient, ApiError
from app.config import Settings


def _settings(tmp_path) -> Settings:
    return Settings(api_base_url="http://api.test", data_dir=tmp_path)


def _client(tmp_path, handler) -> ApiClient:
    transport = httpx.MockTransport(handler)
    return ApiClient(_settings(tmp_path), transport=transport)


def _envelope(data, *, success=True, message="OK", error_code=None) -> httpx.Response:
    return httpx.Response(
        200 if success else 400,
        json={"success": success, "data": data, "message": message, "error_code": error_code},
    )


def test_successful_response_returns_data(tmp_path):
    """Успешный конверт: клиенту возвращается только data."""
    client = _client(tmp_path, lambda request: _envelope({"status": "ok"}))

    assert client.health() == {"status": "ok"}
    client.close()


def test_success_envelope_200_with_success_false_raises(tmp_path):
    """``success=false`` при HTTP 200 — тоже ошибка (конверт важнее кода)."""
    client = _client(
        tmp_path,
        lambda request: httpx.Response(
            200,
            json={"success": False, "data": None, "message": "Нет доступа", "error_code": "FORBIDDEN"},
        ),
    )

    with pytest.raises(ApiError) as info:
        client.me()

    assert info.value.kind == "forbidden"
    client.close()


def test_login_sends_credentials_and_stores_token(tmp_path):
    """Токен из ответа логина подставляется в следующие запросы."""
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth/login"):
            payload = json.loads(request.content.decode())
            assert payload == {"email": "admin@pmz.ru", "password": "toirprof"}
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "accessToken": "token-123",
                        "tokenType": "bearer",
                        "expiresIn": 28800,
                        "user": {"id": 1, "email": "admin@pmz.ru", "fullName": "Егоров А. А."},
                    },
                    "message": "OK",
                    "error_code": None,
                },
            )
        seen["auth"] = request.headers.get("Authorization", "")
        return _envelope({"id": 1})

    client = _client(tmp_path, handler)
    result = client.login("admin@pmz.ru", "toirprof")
    client.set_token(result["accessToken"])
    client.me()

    assert result["accessToken"] == "token-123"
    assert seen["auth"] == "Bearer token-123"
    client.close()


def test_invalid_credentials_maps_to_auth_error(tmp_path):
    """401 INVALID_CREDENTIALS — ошибка авторизации, не retryable."""
    client = _client(
        tmp_path,
        lambda request: httpx.Response(
            401,
            json={
                "success": False,
                "data": None,
                "message": "Неверный email или пароль",
                "error_code": "INVALID_CREDENTIALS",
            },
        ),
    )

    with pytest.raises(ApiError) as info:
        client.login("admin@pmz.ru", "wrong")

    error = info.value
    assert error.kind == "auth"
    assert error.status == 401
    assert error.error_code == "INVALID_CREDENTIALS"
    assert error.retryable is False
    assert "Неверный email" in error.message
    client.close()


def test_validation_error_contains_field_messages(tmp_path):
    """400 VALIDATION_ERROR: поля из data.errors доступны для подсветки формы."""
    client = _client(
        tmp_path,
        lambda request: httpx.Response(
            400,
            json={
                "success": False,
                "data": {
                    "field": "inventoryNumber",
                    "errors": [
                        {"field": "inventoryNumber", "message": "обязательное поле"},
                        {"field": "workshopId", "message": "обязательное поле"},
                    ],
                },
                "message": "Поле 'inventoryNumber': обязательное поле",
                "error_code": "VALIDATION_ERROR",
            },
        ),
    )

    with pytest.raises(ApiError) as info:
        client.equipment_list(page=0)

    error = info.value
    assert error.kind == "validation"
    assert error.fields == {
        "inventoryNumber": "обязательное поле",
        "workshopId": "обязательное поле",
    }
    assert error.retryable is False
    client.close()


def test_conflict_is_not_retryable(tmp_path):
    """409 — конфликт данных, повтор без изменения ввода бесполезен."""
    client = _client(
        tmp_path,
        lambda request: httpx.Response(
            409,
            json={"success": False, "data": None, "message": "Занято", "error_code": "CONFLICT"},
        ),
    )

    with pytest.raises(ApiError) as info:
        client.equipment_change_status(1, status="В ремонте")

    assert info.value.kind == "conflict"
    assert info.value.status == 409
    assert info.value.retryable is False
    client.close()


def test_server_error_is_retryable(tmp_path):
    """500 — можно предложить «Повторить попытку»."""
    client = _client(
        tmp_path,
        lambda request: httpx.Response(
            500,
            json={"success": False, "data": None, "message": "Сбой", "error_code": "INTERNAL_ERROR"},
        ),
    )

    with pytest.raises(ApiError) as info:
        client.health()

    assert info.value.kind == "server"
    assert info.value.retryable is True
    client.close()


def test_network_error_is_classified_and_retryable(tmp_path):
    """Обрыв связи — kind=network, повтор разрешён."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    client = _client(tmp_path, handler)

    with pytest.raises(ApiError) as info:
        client.health()

    assert info.value.kind == "network"
    assert info.value.retryable is True
    assert "Не удалось подключиться" in info.value.message
    client.close()


def test_timeout_is_classified(tmp_path):
    """Таймаут отличается от обрыва связи отдельным типом."""

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout", request=request)

    client = _client(tmp_path, handler)

    with pytest.raises(ApiError) as info:
        client.dashboard_summary()

    assert info.value.kind == "timeout"
    client.close()


def test_non_json_response_gives_readable_error(tmp_path):
    """Ответ не-JSON (например, HTML от прокси) не ломает разбор."""
    client = _client(tmp_path, lambda request: httpx.Response(502, text="<html>Bad Gateway</html>"))

    with pytest.raises(ApiError) as info:
        client.health()

    assert "Некорректный ответ сервера" in info.value.message
    assert info.value.error_code == "HTTP_502"
    client.close()


def test_unauthorized_handler_is_called(tmp_path):
    """Колбэк разлогина вызывается при 401, чтобы вернуть экран входа."""
    called: list[ApiError] = []
    client = _client(
        tmp_path,
        lambda request: httpx.Response(
            401,
            json={"success": False, "data": None, "message": "Токен истёк", "error_code": "TOKEN_EXPIRED"},
        ),
    )
    client.set_unauthorized_handler(called.append)

    with pytest.raises(ApiError):
        client.me()

    assert len(called) == 1
    assert called[0].error_code == "TOKEN_EXPIRED"
    client.close()


def test_empty_query_parameters_are_dropped(tmp_path):
    """Пустые значения фильтров не отправляются в query-строке."""
    captured: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["query"] = request.url.query.decode()
        return _envelope({"items": [], "total": 0, "page": 1, "pageSize": 25, "totalPages": 0})

    client = _client(tmp_path, handler)
    client.equipment_list(search=None, workshop_id=None, status="В работе", page=2, page_size=25)

    assert "status=" in captured["query"]
    assert "page=2" in captured["query"]
    assert "search" not in captured["query"]
    assert "workshopId" not in captured["query"]
    client.close()


def test_login_401_does_not_trigger_unauthorized_handler(tmp_path):
    """Неверный пароль при входе не должен разлогинивать уже открытую сессию."""
    called: list[ApiError] = []
    client = _client(
        tmp_path,
        lambda request: httpx.Response(
            401,
            json={
                "success": False,
                "data": None,
                "message": "Неверный email или пароль",
                "error_code": "INVALID_CREDENTIALS",
            },
        ),
    )
    client.set_unauthorized_handler(called.append)

    with pytest.raises(ApiError):
        client.login("admin@pmz.ru", "wrong")

    assert called == []
    client.close()


def test_retry_after_token_replacement(tmp_path):
    """Повтор запроса после обновления токена проходит с новым заголовком."""
    tokens: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        tokens.append(request.headers.get("Authorization", ""))
        return _envelope({"id": 1})

    client = _client(tmp_path, handler)
    client.set_token("old")
    client.me()
    client.set_token("new")
    client.me()

    assert tokens == ["Bearer old", "Bearer new"]
    client.close()
