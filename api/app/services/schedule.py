"""Бизнес-логика графика планового ТО и создание заявки из записи."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.events import publish
from app.models import (
    Crew,
    Equipment,
    MaintenanceSchedule,
    MaintenanceType,
    User,
    WorkOrder,
)
from app.schemas.schedule import (
    ACTIVE_SCHEDULE_STATUSES,
    ScheduleCreate,
    ScheduleOut,
    ScheduleStatusUpdate,
    ScheduleUpdate,
)

# Тип заявки, создаваемой из записи графика.
PLANNED_ORDER_TYPE = "Плановая"


def _overdue(schedule: MaintenanceSchedule, today: date) -> bool:
    """Просрочена ли запись: плановая дата в прошлом и она ещё не выполнена."""
    return (
        schedule.planned_date < today
        and schedule.status in ("Запланировано", "Назначено", "Выполняется", "Просрочено")
    )


def serialize(db: Session, item: MaintenanceSchedule, today: date | None = None) -> ScheduleOut:
    """Схема записи графика со статусом просрочки и связанной заявкой."""
    today = today or date.today()
    work_order_number = None
    if item.work_order_id is not None:
        work_order_number = db.execute(
            select(WorkOrder.number).where(WorkOrder.id == item.work_order_id)
        ).scalar_one_or_none()

    return ScheduleOut(
        id=item.id,
        equipmentId=item.equipment_id,
        equipmentName=item.equipment.name if item.equipment else None,
        inventoryNumber=item.equipment.inventory_number if item.equipment else None,
        workshopId=item.equipment.workshop_id if item.equipment else None,
        workshopName=(
            item.equipment.workshop.name if item.equipment and item.equipment.workshop else None
        ),
        maintenanceTypeId=item.maintenance_type_id,
        maintenanceTypeName=item.maintenance_type.name if item.maintenance_type else None,
        intervalDays=item.maintenance_type.interval_days if item.maintenance_type else None,
        plannedDate=item.planned_date,
        status=item.status,
        crewId=item.crew_id,
        crewName=item.crew.name if item.crew_id else None,
        completedDate=item.completed_date,
        workOrderId=item.work_order_id,
        workOrderNumber=work_order_number,
        notes=item.notes,
        isOverdue=_overdue(item, today),
        daysLeft=(item.planned_date - today).days,
        createdAt=item.created_at,
        updatedAt=item.updated_at,
    )


def list_schedule(
    db: Session,
    *,
    workshop_id: int | None,
    equipment_id: int | None,
    maintenance_type_id: int | None,
    status: str | None,
    date_from: date | None,
    date_to: date | None,
    page: int,
    page_size: int,
) -> tuple[list[ScheduleOut], int]:
    """Список записей графика с фильтрами."""
    today = date.today()
    stmt = select(MaintenanceSchedule).join(
        Equipment, Equipment.id == MaintenanceSchedule.equipment_id
    )
    count_stmt = select(func.count()).select_from(MaintenanceSchedule).join(
        Equipment, Equipment.id == MaintenanceSchedule.equipment_id
    )
    conditions = []
    if workshop_id is not None:
        conditions.append(Equipment.workshop_id == workshop_id)
    if equipment_id is not None:
        conditions.append(MaintenanceSchedule.equipment_id == equipment_id)
    if maintenance_type_id is not None:
        conditions.append(MaintenanceSchedule.maintenance_type_id == maintenance_type_id)
    if status:
        conditions.append(MaintenanceSchedule.status == status)
    if date_from is not None:
        conditions.append(MaintenanceSchedule.planned_date >= date_from)
    if date_to is not None:
        conditions.append(MaintenanceSchedule.planned_date <= date_to)
    for condition in conditions:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = db.execute(count_stmt).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(MaintenanceSchedule.planned_date, MaintenanceSchedule.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [serialize(db, item, today) for item in rows], total


def upcoming(db: Session, days: int, workshop_id: int | None) -> list[ScheduleOut]:
    """Записи на ближайшие ``days`` дней (включая сегодня), ещё не выполненные."""
    today = date.today()
    limit = today + timedelta(days=days)
    stmt = (
        select(MaintenanceSchedule)
        .join(Equipment, Equipment.id == MaintenanceSchedule.equipment_id)
        .where(
            MaintenanceSchedule.status.in_(ACTIVE_SCHEDULE_STATUSES),
            MaintenanceSchedule.planned_date >= today,
            MaintenanceSchedule.planned_date <= limit,
        )
    )
    if workshop_id is not None:
        stmt = stmt.where(Equipment.workshop_id == workshop_id)
    stmt = stmt.order_by(MaintenanceSchedule.planned_date, MaintenanceSchedule.id)
    rows = db.execute(stmt).scalars().all()
    return [serialize(db, item, today) for item in rows]


def overdue(db: Session, workshop_id: int | None) -> list[ScheduleOut]:
    """Просроченные записи: плановая дата в прошлом, ещё не выполнены."""
    today = date.today()
    stmt = (
        select(MaintenanceSchedule)
        .join(Equipment, Equipment.id == MaintenanceSchedule.equipment_id)
        .where(
            MaintenanceSchedule.status.in_(ACTIVE_SCHEDULE_STATUSES),
            MaintenanceSchedule.planned_date < today,
        )
    )
    if workshop_id is not None:
        stmt = stmt.where(Equipment.workshop_id == workshop_id)
    stmt = stmt.order_by(MaintenanceSchedule.planned_date, MaintenanceSchedule.id)
    rows = db.execute(stmt).scalars().all()
    return [serialize(db, item, today) for item in rows]


def get_schedule(db: Session, schedule_id: int) -> MaintenanceSchedule:
    """Запись графика по id или 404."""
    item = db.get(MaintenanceSchedule, schedule_id)
    if item is None:
        raise ApiError(404, "Запись графика не найдена", "NOT_FOUND")
    return item


def _ensure_equipment(db: Session, equipment_id: int) -> Equipment:
    equipment = db.get(Equipment, equipment_id)
    if equipment is None:
        raise ApiError(400, "Поле 'equipmentId': оборудование не найдено", "VALIDATION_ERROR")
    return equipment


def _ensure_type(db: Session, type_id: int) -> MaintenanceType:
    item = db.get(MaintenanceType, type_id)
    if item is None:
        raise ApiError(
            400, "Поле 'maintenanceTypeId': вид ТО не найден", "VALIDATION_ERROR"
        )
    return item


def _ensure_crew(db: Session, crew_id: int | None) -> None:
    if crew_id is None:
        return
    if db.get(Crew, crew_id) is None:
        raise ApiError(400, "Поле 'crewId': бригада не найдена", "VALIDATION_ERROR")


def _publish_schedule(item: MaintenanceSchedule, action: str) -> None:
    """Событие изменения графика ТО для Web-клиента."""
    publish(
        "schedule.updated",
        {
            "id": item.id,
            "action": action,
            "equipmentId": item.equipment_id,
            "workshopId": (
                item.equipment.workshop_id if item.equipment is not None else None
            ),
            "maintenanceTypeId": item.maintenance_type_id,
            "plannedDate": item.planned_date,
            "status": item.status,
        },
    )


def create_schedule(db: Session, payload: ScheduleCreate) -> MaintenanceSchedule:
    """Создаёт запись графика."""
    _ensure_equipment(db, payload.equipment_id)
    _ensure_type(db, payload.maintenance_type_id)
    _ensure_crew(db, payload.crew_id)
    item = MaintenanceSchedule(
        equipment_id=payload.equipment_id,
        maintenance_type_id=payload.maintenance_type_id,
        planned_date=payload.planned_date,
        status=payload.status,
        crew_id=payload.crew_id,
        notes=payload.notes,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    _publish_schedule(item, "created")
    return item


def update_schedule(
    db: Session, item: MaintenanceSchedule, payload: ScheduleUpdate
) -> MaintenanceSchedule:
    """Обновляет запись графика."""
    data = payload.model_dump(exclude_unset=True)
    if "equipment_id" in data and data["equipment_id"] is not None:
        _ensure_equipment(db, data["equipment_id"])
    if "maintenance_type_id" in data and data["maintenance_type_id"] is not None:
        _ensure_type(db, data["maintenance_type_id"])
    if "crew_id" in data:
        _ensure_crew(db, data["crew_id"])
    if item.status == "Выполнено" and {"equipment_id", "maintenance_type_id", "planned_date"} & set(data):
        raise ApiError(
            409, "Выполненную запись графика нельзя перепланировать", "CONFLICT"
        )
    for field, value in data.items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    _publish_schedule(item, "updated")
    return item


def delete_schedule(db: Session, item: MaintenanceSchedule) -> None:
    """Удаляет запись графика, если из неё не создана заявка."""
    if item.work_order_id is not None:
        raise ApiError(
            409,
            "Невозможно удалить запись: из неё уже создана заявка. "
            "Отмените заявку или измените запись",
            "CONFLICT",
        )
    db.delete(item)
    db.commit()


def change_status(
    db: Session, item: MaintenanceSchedule, payload: ScheduleStatusUpdate
) -> MaintenanceSchedule:
    """Смена статуса записи графика."""
    if payload.status == "Выполнено" and payload.completed_date is None:
        raise ApiError(
            400,
            "Поле 'completedDate': для статуса «Выполнено» укажите дату выполнения",
            "VALIDATION_ERROR",
        )
    item.status = payload.status
    if item.status == "Выполнено":
        item.completed_date = payload.completed_date
    db.commit()
    db.refresh(item)
    _publish_schedule(item, "status_changed")
    return item


def plan_from_schedule(
    db: Session, item: MaintenanceSchedule, user: User
) -> WorkOrder:
    """Создаёт плановую заявку из записи графика и связывает их."""
    if item.work_order_id is not None:
        raise ApiError(
            409,
            "Из этой записи уже создана заявка — повторное создание запрещено",
            "CONFLICT",
        )
    if item.status in ("Выполнено", "Отменено"):
        raise ApiError(
            409,
            f"Запись в статусе «{item.status}» — заявку из неё создать нельзя",
            "CONFLICT",
        )

    type_name = item.maintenance_type.name if item.maintenance_type else "ТО"
    equipment = item.equipment
    order = WorkOrder(
        order_type=PLANNED_ORDER_TYPE,
        equipment_id=item.equipment_id,
        maintenance_type_id=item.maintenance_type_id,
        schedule_id=item.id,
        crew_id=item.crew_id,
        created_by=user.id,
        priority="Средний",
        status="Создана",
        title=f"{type_name}: {equipment.name if equipment else 'оборудование'}",
        description=f"Плановое ТО из графика на {item.planned_date.isoformat()}",
        planned_start=item.planned_date,
        planned_end=item.planned_date + timedelta(days=1),
    )
    db.add(order)
    db.flush()  # нужен id заявки для обратной связи

    item.work_order_id = order.id
    item.status = "Назначено"
    db.commit()
    db.refresh(order)
    _publish_schedule(item, "planned")
    publish(
        "work_order.created",
        {
            "id": order.id,
            "number": order.number,
            "status": order.status,
            "orderType": order.order_type,
            "priority": order.priority,
            "equipmentId": order.equipment_id,
            "workshopId": equipment.workshop_id if equipment else None,
        },
    )
    return order
