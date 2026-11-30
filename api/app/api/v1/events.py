"""SSE-поток для Web-клиента.

Подписка на изменения: заявки, оборудование, график ТО, материалы.

* ``text/event-stream``, heartbeat ``event: ping`` раз в
  ``SSE_HEARTBEAT_SECONDS`` секунд (по умолчанию 15 с);
* авторизация — ``Authorization: Bearer`` или ``?token=`` (EventSource в
  браузере не умеет заголовки);
* поток не расходует rate limit (исключён из middleware).
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.core.events import EVENT_TYPES, broker, format_sse
from app.core.security import load_user_from_token
from app.models import User

logger = logging.getLogger("toirprof.api.events")

router = APIRouter(tags=["Events"])


def _sse_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[str | None, Query(description="JWT для EventSource")] = None,
) -> User:
    """Пользователь потока: токен из query-параметра или заголовка."""
    raw = (token or "").strip()
    if not raw:
        authorization = request.headers.get("authorization", "")
        if authorization.lower().startswith("bearer "):
            raw = authorization[7:].strip()
    if not raw:
        raise ApiError(
            401,
            "Требуется авторизация: передайте ?token=<JWT> или Authorization: Bearer",
            "UNAUTHORIZED",
        )
    return load_user_from_token(db, raw)


def _event_stream(request: Request):
    """Асинхронный генератор кадров SSE."""

    async def generator():
        subscriber = broker.subscribe()
        heartbeat = max(0.05, float(settings.sse_heartbeat_seconds))
        try:
            yield ": connected\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    message = await asyncio.wait_for(
                        subscriber.queue.get(), timeout=heartbeat
                    )
                except asyncio.TimeoutError:
                    yield format_sse(
                        "ping", {"timestamp": datetime.now(timezone.utc).isoformat()}
                    )
                    continue
                yield message
        except asyncio.CancelledError:  # клиент закрыл соединение
            raise
        finally:
            broker.unsubscribe(subscriber)

    return generator()


@router.get(
    "/dashboard/events",
    summary="Поток событий (SSE)",
    description=(
        "Server-Sent Events: `work_order.created`, `work_order.status_changed`, "
        "`equipment.status_changed`, `schedule.updated`, `material.low_stock`. "
        "Heartbeat — `event: ping` каждые 15 секунд. Авторизация: "
        "`?token=<JWT>` или `Authorization: Bearer`."
    ),
    response_class=StreamingResponse,
    responses={
        200: {
            "description": "Поток событий",
            "content": {"text/event-stream": {"schema": {"type": "string"}}},
        }
    },
)
async def dashboard_events(
    request: Request,
    user: Annotated[User, Depends(_sse_user)],
) -> StreamingResponse:
    """Открывает SSE-поток; закрывается при отключении клиента."""
    logger.info("SSE-подписка открыта: пользователь %s", user.email)
    return StreamingResponse(
        _event_stream(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


__all__ = ["EVENT_TYPES", "router"]
