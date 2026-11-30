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
from app.core.rbac import event_workshop_scope
from app.core.security import load_user_from_token
from app.models import User

logger = logging.getLogger("toirprof.api.events")

router = APIRouter(tags=["Events"])


def _sse_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
    token: Annotated[
        str | None,
        Query(max_length=4096, description="JWT для EventSource"),
    ] = None,
) -> User:
    """Пользователь потока: тот же JWT, что и в заголовке, но провалидированный.

    Если передан ``Authorization: Bearer``, он имеет приоритет над
    ``?token=``. Query-токен не считается доверенным до проверки подписи,
    срока действия и активности пользователя (``load_user_from_token``).
    """
    raw = ""
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        raw = authorization[7:].strip()
    if not raw:
        raw = (token or "").strip()
    if not raw:
        raise ApiError(
            401,
            "Требуется авторизация: передайте ?token=<JWT> или Authorization: Bearer",
            "UNAUTHORIZED",
        )
    return load_user_from_token(db, raw)


def _event_stream(request: Request, workshop_ids: frozenset[int] | None):
    """Асинхронный генератор кадров SSE в области видимости пользователя."""

    async def generator():
        subscriber = broker.subscribe(workshop_ids)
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
        "События фильтруются по цеху пользователя: мастер и член бригады не "
        "видят изменения других цехов. Heartbeat — `event: ping` каждые 15 "
        "секунд. Авторизация: `Authorization: Bearer` или `?token=<JWT>`; "
        "query-токен проверяется так же, как заголовок."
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
    db: Annotated[Session, Depends(get_db)],
) -> StreamingResponse:
    """Открывает SSE-поток; закрывается при отключении клиента."""
    workshop_ids = event_workshop_scope(db, user)
    logger.info(
        "SSE-подписка открыта: пользователь %s, цеха %s",
        user.email,
        "все" if workshop_ids is None else sorted(workshop_ids),
    )
    return StreamingResponse(
        _event_stream(request, workshop_ids),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


__all__ = ["EVENT_TYPES", "router"]
