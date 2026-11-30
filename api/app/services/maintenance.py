"""Бизнес-логика справочника видов ТО."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import MaintenanceSchedule, MaintenanceType, WorkOrder
from app.schemas.maintenance import (
    MaintenanceTypeCreate,
    MaintenanceTypeOut,
    MaintenanceTypeUpdate,
)

# Статусы графика, при которых запись ещё «в работе».
ACTIVE_SCHEDULE_STATUSES = ("Запланировано", "Назначено", "Выполняется", "Просрочено")


def _usage_count(db: Session, type_id: int) -> int:
    return db.execute(
        select(func.count())
        .select_from(MaintenanceSchedule)
        .where(MaintenanceSchedule.maintenance_type_id == type_id)
    ).scalar_one()


def serialize(db: Session, item: MaintenanceType) -> MaintenanceTypeOut:
    """Схема вида ТО с числом использований в графике."""
    return MaintenanceTypeOut(
        id=item.id,
        code=item.code,
        name=item.name,
        description=item.description,
        intervalDays=item.interval_days,
        intervalHours=item.interval_hours,
        plannedDurationHours=float(item.planned_duration_hours),
        requiresShutdown=item.requires_shutdown,
        isActive=item.is_active,
        usageCount=_usage_count(db, item.id),
    )


def list_types(db: Session, *, include_inactive: bool) -> list[MaintenanceTypeOut]:
    """Список видов ТО."""
    stmt = select(MaintenanceType).order_by(MaintenanceType.code)
    if not include_inactive:
        stmt = stmt.where(MaintenanceType.is_active.is_(True))
    return [serialize(db, item) for item in db.execute(stmt).scalars().all()]


def get_type(db: Session, type_id: int) -> MaintenanceType:
    """Вид ТО по id или 404."""
    item = db.get(MaintenanceType, type_id)
    if item is None:
        raise ApiError(404, "Вид ТО не найден", "NOT_FOUND")
    return item


def create_type(db: Session, payload: MaintenanceTypeCreate) -> MaintenanceType:
    """Создаёт вид ТО."""
    item = MaintenanceType(
        code=payload.code.strip(),
        name=payload.name.strip(),
        description=payload.description,
        interval_days=payload.interval_days,
        interval_hours=payload.interval_hours,
        planned_duration_hours=payload.planned_duration_hours,
        requires_shutdown=payload.requires_shutdown,
        is_active=payload.is_active,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _active_schedule_count(db: Session, type_id: int) -> int:
    return db.execute(
        select(func.count())
        .select_from(MaintenanceSchedule)
        .where(
            MaintenanceSchedule.maintenance_type_id == type_id,
            MaintenanceSchedule.status.in_(ACTIVE_SCHEDULE_STATUSES),
        )
    ).scalar_one()


def update_type(
    db: Session, item: MaintenanceType, payload: MaintenanceTypeUpdate
) -> MaintenanceType:
    """Обновляет вид ТО. Деактивация при активных записях графика запрещена."""
    data = payload.model_dump(exclude_unset=True)

    if data.get("is_active") is False and item.is_active:
        active = _active_schedule_count(db, item.id)
        if active:
            raise ApiError(
                409,
                f"Нельзя деактивировать вид ТО: в графике {active} активных записей",
                "CONFLICT",
            )

    for field, value in data.items():
        if field in {"code", "name"} and isinstance(value, str):
            value = value.strip()
        setattr(item, field, value)

    db.commit()
    db.refresh(item)
    return item


def delete_type(db: Session, item: MaintenanceType) -> None:
    """Удаляет вид ТО, если он не используется."""
    schedule = db.execute(
        select(func.count())
        .select_from(MaintenanceSchedule)
        .where(MaintenanceSchedule.maintenance_type_id == item.id)
    ).scalar_one()
    orders = db.execute(
        select(func.count())
        .select_from(WorkOrder)
        .where(WorkOrder.maintenance_type_id == item.id)
    ).scalar_one()

    if schedule or orders:
        raise ApiError(
            409,
            "Невозможно удалить вид ТО: он используется в графике или заявках. "
            "Деактивируйте его вместо удаления",
            "CONFLICT",
        )

    db.delete(item)
    db.commit()
