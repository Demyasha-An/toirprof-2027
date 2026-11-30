"""Точка сборки FastAPI-приложения ТОиР-Проф."""

from __future__ import annotations

import logging
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1 import (
    analytics,
    auth,
    equipment,
    events,
    maintenance,
    references,
    reports,
    schedule,
    work_orders,
)
from app.core.config import settings
from app.core.db import get_db
from app.core.errors import register_exception_handlers
from app.core.ratelimit import RateLimitMiddleware
from app.schemas.common import Envelope
from app.schemas.health import HealthStatus

APP_VERSION = "0.1.0"
SERVICE_NAME = "toirprof-api"

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("toirprof.api")

app = FastAPI(
    title="ТОиР-Проф — REST API",
    version=APP_VERSION,
    description=(
        "REST API системы технического обслуживания и ремонта АО «ПМЗ». "
        "Все ответы — в конверте {success, data, message, error_code}."
    ),
    docs_url="/api/docs",
    redoc_url=None,
    openapi_url="/api/openapi.json",
)

# Линейка middleware: rate limit добавляется первым, CORS — последним,
# чтобы CORS-заголовки попадали и на ответы 429.
app.add_middleware(RateLimitMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)

app.include_router(auth.router, prefix="/api")
app.include_router(equipment.router, prefix="/api")
app.include_router(maintenance.router, prefix="/api")
app.include_router(references.router, prefix="/api")
app.include_router(schedule.router, prefix="/api")
app.include_router(work_orders.router, prefix="/api")
app.include_router(analytics.router, prefix="/api")
app.include_router(reports.router, prefix="/api")
app.include_router(events.router, prefix="/api")


@app.get(
    "/api/health",
    response_model=Envelope[HealthStatus],
    tags=["System"],
    summary="Проверка работоспособности",
)
def health(db: Annotated[Session, Depends(get_db)]) -> Envelope[HealthStatus]:
    """Возвращает 200, если сервис отвечает; состояние БД — в поле database."""
    try:
        db.execute(text("SELECT 1"))
        database_state = "ok"
    except Exception:  # noqa: BLE001 — health не должен падать
        logger.exception("Проверка БД в /api/health не удалась")
        database_state = "error"

    return Envelope(
        success=True,
        data=HealthStatus(
            status="ok",
            service=SERVICE_NAME,
            version=APP_VERSION,
            database=database_state,
        ),
        message="OK",
    )
