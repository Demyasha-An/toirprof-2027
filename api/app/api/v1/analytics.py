"""Роутеры дашборда и аналитики."""

from __future__ import annotations

from datetime import date, timedelta

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.rbac import CurrentUser, scope_workshop_id
from app.schemas.analytics import (
    AnalyticsReport,
    CrewRatingReport,
    DashboardSummary,
    DowntimeReport,
)
from app.schemas.common import Envelope
from app.services import analytics as analytics_service

router = APIRouter(tags=["Analytics"])


def _period(
    date_from: date | None, date_to: date | None
) -> tuple[date, date]:
    """Период по умолчанию — последние 30 дней; проверка порядка."""
    today = date.today()
    to = date_to or today
    frm = date_from or (to - timedelta(days=29))
    if to < frm:
        raise ApiError(
            400, "Поле 'dateTo': окончание периода раньше начала", "VALIDATION_ERROR"
        )
    return frm, to


@router.get(
    "/dashboard/summary",
    response_model=Envelope[DashboardSummary],
    summary="Сводка дашборда",
    description=(
        "KPI: парк оборудования, в ремонте/простое, активные и сегодняшние заявки, "
        "выполненные за 30 дней, среднее время выполнения, простой за 30 дней, "
        "% выполнения ТО; срезы по статусам/цехам/приоритетам/типам."
    ),
)
def dashboard_summary(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
) -> Envelope[DashboardSummary]:
    """Сводка для дашборда."""
    frm, to = _period(date_from, date_to)
    workshop_id = scope_workshop_id(user, workshop_id)
    return Envelope(
        success=True,
        data=analytics_service.dashboard_summary(db, frm, to, workshop_id),
        message="OK",
    )


@router.get(
    "/analytics",
    response_model=Envelope[AnalyticsReport],
    summary="Аналитический отчёт",
    description=(
        "Распределение оборудования по статусам, заявки по цехам/типам/приоритетам, "
        "тренд за период (period=day|week|month)."
    ),
)
def analytics(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
    period: Annotated[str, Query(pattern="^(day|week|month)$")] = "day",
) -> Envelope[AnalyticsReport]:
    """Распределения и тренд."""
    frm, to = _period(date_from, date_to)
    workshop_id = scope_workshop_id(user, workshop_id)
    return Envelope(
        success=True,
        data=analytics_service.analytics(db, frm, to, workshop_id, period),
        message="OK",
    )


@router.get(
    "/analytics/downtime",
    response_model=Envelope[DowntimeReport],
    summary="Динамика простоев",
    description="Временной ряд простоев + топ-5 оборудования по простоям.",
)
def downtime(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
    period: Annotated[str, Query(pattern="^(day|week|month)$")] = "week",
) -> Envelope[DowntimeReport]:
    """Простои: временной ряд и топ-5."""
    frm, to = _period(date_from, date_to)
    workshop_id = scope_workshop_id(user, workshop_id)
    return Envelope(
        success=True,
        data=analytics_service.downtime(db, frm, to, workshop_id, period),
        message="OK",
    )


@router.get(
    "/analytics/crews",
    response_model=Envelope[CrewRatingReport],
    summary="Рейтинг бригад",
    description="Количество заявок, выполнено, в срок, среднее время, простой, рейтинг.",
)
def crews_rating(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
) -> Envelope[CrewRatingReport]:
    """Рейтинг бригад за период."""
    frm, to = _period(date_from, date_to)
    return Envelope(success=True, data=analytics_service.crews(db, frm, to), message="OK")


__all__ = ["router"]
