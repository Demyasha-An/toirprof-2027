"""Rate limit: не более N запросов в минуту с одного клиента.

Клиент определяется по JWT (заголовок ``Authorization``), а если его нет —
по IP-адресу. Лимит и включение берутся из настроек
(``RATE_LIMIT_PER_MINUTE``, ``RATE_LIMIT_ENABLED``) в момент запроса, поэтому
тесты и локальная отладка могут менять их на лету.

При превышении возвращается ``429`` с конвертом и заголовком ``Retry-After``.

Middleware — чистый ASGI (не ``BaseHTTPMiddleware``): тело потоковых ответов
(SSE) не буферизуется и не ломается. SSE-поток исключён из лимита.
"""

from __future__ import annotations

import hashlib
import json
import math
import threading
import time
from collections import deque
from typing import Any

from app.core.config import settings

WINDOW_SECONDS = 60.0

# Потоковые/служебные пути, которые не считаются запросами к API.
EXEMPT_PATHS = frozenset(
    {
        "/api/health",
        "/api/dashboard/events",
        "/api/openapi.json",
        "/api/docs",
        "/favicon.ico",
    }
)


class RateLimiter:
    """Скользящее окно на 60 секунд по ключу клиента."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()
        self._calls = 0

    def reset(self) -> None:
        """Сбрасывает накопленную статистику (используется в тестах)."""
        with self._lock:
            self._hits.clear()
            self._calls = 0

    def hit(self, key: str, limit: int) -> tuple[bool, int]:
        """Регистрирует запрос.

        Возвращает ``(разрешено, retry_after_seconds)``. ``retry_after`` > 0
        только при отказе — сколько секунд ждать до освобождения окна.
        """
        now = time.monotonic()
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            cutoff = now - WINDOW_SECONDS
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(WINDOW_SECONDS - (now - bucket[0])))
                return False, retry_after

            bucket.append(now)

            # Периодическая уборка пустых корзин, чтобы словарь не рос.
            self._calls += 1
            if self._calls % 1000 == 0:
                for stale in [k for k, v in self._hits.items() if not v]:
                    self._hits.pop(stale, None)
            return True, 0


# Единственный лимитер на процесс — состояние переживает отдельные запросы.
limiter = RateLimiter()


def client_key(scope: dict[str, Any]) -> str:
    """Ключ клиента: хеш токена, иначе IP (с учётом X-Forwarded-For)."""
    headers = {
        key.decode("latin-1").lower(): value.decode("latin-1")
        for key, value in scope.get("headers", [])
    }

    authorization = headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token:
            return "token:" + hashlib.sha256(token.encode("utf-8")).hexdigest()[:24]

    forwarded = headers.get("x-forwarded-for", "")
    if forwarded:
        ip = forwarded.split(",")[0].strip()
        if ip:
            return f"ip:{ip}"

    client = scope.get("client")
    ip = client[0] if client else "unknown"
    return f"ip:{ip}"


def rate_limit_response(retry_after: int) -> tuple[bytes, list[tuple[bytes, bytes]]]:
    """Тело и заголовки ответа 429 в едином конверте."""
    body = json.dumps(
        {
            "success": False,
            "data": {"retryAfter": retry_after},
            "message": (
                f"Слишком много запросов: не более "
                f"{max(1, settings.rate_limit_per_minute)} в минуту. "
                f"Повторите через {retry_after} с"
            ),
            "error_code": "RATE_LIMIT_EXCEEDED",
        },
        ensure_ascii=False,
    ).encode("utf-8")
    headers = [
        (b"content-type", b"application/json; charset=utf-8"),
        (b"retry-after", str(retry_after).encode("ascii")),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    return body, headers


class RateLimitMiddleware:
    """ASGI-middleware со скользящим окном запросов."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if (
            scope.get("type") != "http"
            or not settings.rate_limit_enabled
            or scope.get("path") in EXEMPT_PATHS
            or scope.get("method") == "OPTIONS"
        ):
            await self.app(scope, receive, send)
            return

        key = client_key(scope)
        limit = max(1, settings.rate_limit_per_minute)
        allowed, retry_after = limiter.hit(key, limit)
        if not allowed:
            body, headers = rate_limit_response(retry_after)
            await send(
                {
                    "type": "http.response.start",
                    "status": 429,
                    "headers": headers,
                }
            )
            await send({"type": "http.response.body", "body": body, "more_body": False})
            return

        await self.app(scope, receive, send)


__all__ = [
    "EXEMPT_PATHS",
    "RateLimitMiddleware",
    "RateLimiter",
    "client_key",
    "limiter",
    "rate_limit_response",
]
