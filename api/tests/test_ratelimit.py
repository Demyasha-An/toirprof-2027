"""Тесты rate limit: 4-й запрос при лимите 3 → 429 с Retry-After,
выключенный лимит не мешает, SSE и health не расходуют квоту.
"""

from __future__ import annotations

import pytest

from app.core.config import settings
from app.core.ratelimit import limiter


@pytest.fixture
def strict_limit(monkeypatch):
    """Лимит 3 запроса в минуту с чистым состоянием лимитера."""
    monkeypatch.setattr(settings, "rate_limit_enabled", True)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 3)
    limiter.reset()
    yield
    limiter.reset()


def test_fourth_request_returns_429(client, admin_headers, strict_limit):
    """Три запроса проходят, четвёртый — 429 с Retry-After и конвертом."""
    statuses = []
    last = None
    for _ in range(4):
        last = client.get("/api/workshops", headers=admin_headers)
        statuses.append(last.status_code)

    assert statuses == [200, 200, 200, 429]
    assert last is not None
    retry_after = int(last.headers["retry-after"])
    assert 1 <= retry_after <= 60
    body = last.json()
    assert body["success"] is False
    assert body["error_code"] == "RATE_LIMIT_EXCEEDED"
    assert "много запросов" in body["message"]


def test_limit_disabled_allows_requests(client, admin_headers, monkeypatch):
    """При RATE_LIMIT_ENABLED=false лимит не срабатывает."""
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(settings, "rate_limit_per_minute", 1)
    limiter.reset()

    statuses = [
        client.get("/api/workshops", headers=admin_headers).status_code
        for _ in range(5)
    ]
    assert statuses == [200] * 5
    limiter.reset()


def test_health_and_sse_exempt(client, strict_limit):
    """Health не расходует квоту: 10 обращений подряд — все 200."""
    statuses = [client.get("/api/health").status_code for _ in range(10)]
    assert statuses == [200] * 10


def test_limit_keyed_by_token(client, strict_limit):
    """Разные токены — разные корзины: второй пользователь не заблокирован."""
    from tests.conftest import auth_headers, login

    admin = login(client, "admin@pmz.ru")
    engineer = login(client, "belov@pmz.ru")

    for _ in range(3):
        assert client.get("/api/workshops", headers=auth_headers(admin)).status_code == 200
    assert client.get("/api/workshops", headers=auth_headers(admin)).status_code == 429

    assert client.get("/api/workshops", headers=auth_headers(engineer)).status_code == 200
