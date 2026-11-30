"""Роутер графика планового ТО + создание заявки из записи."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.rbac import (
    REFERENCE_WRITE_ROLES,
    WORK_ORDER_WRITE_ROLES,
    CurrentUser,
    require_roles,
    scope_workshop_id,
)
from app.models import User
from app.schemas.common import Envelope, Page
from app.schemas.schedule import (
    SCHEDULE_STATUSES,
    ScheduleCreate,
    ScheduleOut,
    ScheduleStatusUpdate,
    ScheduleUpdate,
)
from app.schemas.work_order import WorkOrderDetail
from app.services import schedule as schedule_service
from app.services import work_orders as wo_service

router = APIRouter(prefix="/maintenance-schedule", tags=["Maintenance schedule"])

ScheduleWriter = Annotated[User, Depends(require_roles(*REFERENCE_WRITE_ROLES, "master"))]
OrderWriter = Annotated[User, Depends(require_roles(*WORK_ORDER_WRITE_ROLES))]


@router.get(
    "",
    response_model=Envelope[Page[ScheduleOut]],
    summary="График ТО",
    description=(
        "Фильтры: цех, оборудование, вид ТО, статус, период плановой даты. "
        "Мастер видит только свой цех; просроченные помечены isOverdue."
    ),
)
def list_schedule(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
    equipment_id: Annotated[int | None, Query(alias="equipmentId", gt=0)] = None,
    maintenance_type_id: Annotated[int | None, Query(alias="maintenanceTypeId", gt=0)] = None,
    schedule_status: Annotated[str | None, Query(alias="status")] = None,
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=200)] = 25,
) -> Envelope[Page[ScheduleOut]]:
    """Постраничный график ТО."""
    if schedule_status is not None and schedule_status not in SCHEDULE_STATUSES:
        raise ApiError(
            400,
            "Поле 'status': недопустимый статус; допустимые: "
            + ", ".join(f"«{s}»" for s in SCHEDULE_STATUSES),
            "VALIDATION_ERROR",
        )
    workshop_id = scope_workshop_id(user, workshop_id)
    items, total = schedule_service.list_schedule(
        db,
        workshop_id=workshop_id,
        equipment_id=equipment_id,
        maintenance_type_id=maintenance_type_id,
        status=schedule_status,
        date_from=date_from,
        date_to=date_to,
        page=page,
        page_size=page_size,
    )
    return Envelope(
        success=True,
        data=Page(items=items, total=total, page=page, pageSize=page_size),
        message="OK",
    )


@router.get(
    "/upcoming",
    response_model=Envelope[list[ScheduleOut]],
    summary="Ближайшие ТО",
    description="Записи на ближайшие N дней (по умолчанию 7), ещё не выполненные.",
)
def upcoming(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    days: Annotated[int, Query(ge=1, le=365)] = 7,
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
) -> Envelope[list[ScheduleOut]]:
    """Ближайшие записи графика."""
    workshop_id = scope_workshop_id(user, workshop_id)
    return Envelope(
        success=True, data=schedule_service.upcoming(db, days, workshop_id), message="OK"
    )


@router.get(
    "/overdue",
    response_model=Envelope[list[ScheduleOut]],
    summary="Просроченные ТО",
)
def overdue(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
) -> Envelope[list[ScheduleOut]]:
    """Просроченные записи (planned_date < сегодня, не выполнены)."""
    workshop_id = scope_workshop_id(user, workshop_id)
    return Envelope(
        success=True, data=schedule_service.overdue(db, workshop_id), message="OK"
    )


@router.get(
    "/{schedule_id}",
    response_model=Envelope[ScheduleOut],
    summary="Карточка записи графика",
    responses={404: {"description": "Запись не найдена"}},
)
def get_schedule(
    schedule_id: int,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[ScheduleOut]:
    """Запись графика по id."""
    item = schedule_service.get_schedule(db, schedule_id)
    if item.equipment:
        scope_workshop_id(user, item.equipment.workshop_id)
    return Envelope(success=True, data=schedule_service.serialize(db, item), message="OK")


@router.post(
    "",
    response_model=Envelope[ScheduleOut],
    status_code=status.HTTP_201_CREATED,
    summary="Создать запись графика",
    description="Роли admin/engineer/master (мастер — только свой цех).",
    responses={409: {"description": "Дубль слота на дату"}},
)
def create_schedule(
    payload: ScheduleCreate,
    user: ScheduleWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[ScheduleOut]:
    """Создание записи графика."""
    from app.models import Equipment

    equipment = db.get(Equipment, payload.equipment_id)
    if equipment is not None:
        scope_workshop_id(user, equipment.workshop_id)
    item = schedule_service.create_schedule(db, payload)
    return Envelope(success=True, data=schedule_service.serialize(db, item), message="Запись создана")


@router.put(
    "/{schedule_id}",
    response_model=Envelope[ScheduleOut],
    summary="Изменить запись графика",
)
def update_schedule(
    schedule_id: int,
    payload: ScheduleUpdate,
    user: ScheduleWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[ScheduleOut]:
    """Изменение записи графика."""
    item = schedule_service.get_schedule(db, schedule_id)
    if item.equipment:
        scope_workshop_id(user, item.equipment.workshop_id)
    item = schedule_service.update_schedule(db, item, payload)
    return Envelope(success=True, data=schedule_service.serialize(db, item), message="Запись изменена")


@router.delete(
    "/{schedule_id}",
    response_model=Envelope[None],
    summary="Удалить запись графика",
    description="Запрещено, если из записи уже создана заявка (409).",
)
def delete_schedule(
    schedule_id: int,
    user: ScheduleWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[None]:
    """Удаление записи графика."""
    item = schedule_service.get_schedule(db, schedule_id)
    if item.equipment:
        scope_workshop_id(user, item.equipment.workshop_id)
    schedule_service.delete_schedule(db, item)
    return Envelope(success=True, data=None, message="Запись удалена")


@router.patch(
    "/{schedule_id}/status",
    response_model=Envelope[ScheduleOut],
    summary="Сменить статус записи",
)
def change_schedule_status(
    schedule_id: int,
    payload: ScheduleStatusUpdate,
    user: ScheduleWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[ScheduleOut]:
    """Смена статуса записи графика."""
    item = schedule_service.get_schedule(db, schedule_id)
    if item.equipment:
        scope_workshop_id(user, item.equipment.workshop_id)
    item = schedule_service.change_status(db, item, payload)
    return Envelope(success=True, data=schedule_service.serialize(db, item), message="Статус изменён")


@router.post(
    "/{schedule_id}/plan",
    response_model=Envelope[WorkOrderDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Создать заявку из записи графика",
    description=(
        "Создаёт плановую заявку, связывает её с записью, статус записи → "
        "«Назначено». Повторный вызов → 409."
    ),
    responses={409: {"description": "Заявка уже создана"}},
)
def plan_from_schedule(
    schedule_id: int,
    user: OrderWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Создание заявки из записи графика."""
    item = schedule_service.get_schedule(db, schedule_id)
    if item.equipment:
        scope_workshop_id(user, item.equipment.workshop_id)
    order = schedule_service.plan_from_schedule(db, item, user)
    return Envelope(
        success=True,
        data=wo_service.serialize_detail(db, order),
        message=f"Заявка {order.number} создана из записи графика",
    )


__all__ = ["router"]
