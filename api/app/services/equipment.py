"""Бизнес-логика оборудования: выборки, CRUD, смена статуса."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.events import publish
from app.models import (
    Equipment,
    EquipmentStatusHistory,
    MaintenanceSchedule,
    User,
    WorkOrder,
)
from app.schemas.equipment import (
    EquipmentCreate,
    EquipmentDetail,
    EquipmentShort,
    EquipmentStatusUpdate,
    EquipmentUpdate,
    StatusHistoryItem,
    WorkOrderShort,
)


def serialize_short(equipment: Equipment) -> EquipmentShort:
    """Краткая карточка оборудования."""
    return EquipmentShort(
        id=equipment.id,
        inventoryNumber=equipment.inventory_number,
        name=equipment.name,
        model=equipment.model,
        workshopId=equipment.workshop_id,
        workshopName=equipment.workshop.name if equipment.workshop else None,
        status=equipment.status,
        criticality=equipment.criticality,
        commissionDate=equipment.commission_date,
    )


def serialize_detail(db: Session, equipment: Equipment) -> EquipmentDetail:
    """Полная карточка с историей статусов и связанными заявками."""
    history_rows = db.execute(
        select(EquipmentStatusHistory)
        .where(EquipmentStatusHistory.equipment_id == equipment.id)
        .order_by(EquipmentStatusHistory.changed_at.desc(), EquipmentStatusHistory.id.desc())
    ).scalars()

    order_rows = db.execute(
        select(WorkOrder)
        .where(WorkOrder.equipment_id == equipment.id)
        .order_by(WorkOrder.created_at.desc(), WorkOrder.id.desc())
    ).scalars()

    return EquipmentDetail(
        id=equipment.id,
        inventoryNumber=equipment.inventory_number,
        name=equipment.name,
        model=equipment.model,
        serialNumber=equipment.serial_number,
        manufacturer=equipment.manufacturer,
        workshopId=equipment.workshop_id,
        workshopName=equipment.workshop.name if equipment.workshop else None,
        status=equipment.status,
        criticality=equipment.criticality,
        commissionDate=equipment.commission_date,
        startDate=equipment.start_date,
        decommissionDate=equipment.decommission_date,
        warrantyUntil=equipment.warranty_until,
        passportUrl=equipment.passport_url,
        notes=equipment.notes,
        createdAt=equipment.created_at,
        updatedAt=equipment.updated_at,
        isDecommissioned=equipment.is_decommissioned,
        statusHistory=[
            StatusHistoryItem(
                id=row.id,
                status=row.status,
                changedAt=row.changed_at,
                changedBy=row.changed_by,
                reason=row.reason,
            )
            for row in history_rows
        ],
        workOrders=[
            WorkOrderShort(
                id=row.id,
                number=row.number,
                title=row.title,
                status=row.status,
                priority=row.priority,
                orderType=row.order_type,
                plannedStart=row.planned_start,
                plannedEnd=row.planned_end,
                actualStart=row.actual_start,
                actualEnd=row.actual_end,
                createdAt=row.created_at,
            )
            for row in order_rows
        ],
    )


def list_equipment(
    db: Session,
    *,
    workshop_id: int | None,
    status: str | None,
    search: str | None,
    criticality: int | None,
    include_retired: bool,
    page: int,
    page_size: int,
) -> tuple[list[EquipmentShort], int]:
    """Список оборудования с фильтрами, поиском и пагинацией."""
    stmt = select(Equipment)
    count_stmt = select(func.count()).select_from(Equipment)

    conditions = []
    if workshop_id is not None:
        conditions.append(Equipment.workshop_id == workshop_id)
    if status:
        conditions.append(Equipment.status == status)
    if criticality is not None:
        conditions.append(Equipment.criticality == criticality)
    if not include_retired:
        conditions.append(Equipment.status != "Выведено из эксплуатации")
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Equipment.inventory_number.ilike(pattern),
                Equipment.name.ilike(pattern),
            )
        )

    for condition in conditions:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = db.execute(count_stmt).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(Equipment.inventory_number)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [serialize_short(item) for item in rows], total


def get_equipment(db: Session, equipment_id: int) -> Equipment:
    """Оборудование по id или 404."""
    equipment = db.get(Equipment, equipment_id)
    if equipment is None:
        raise ApiError(404, "Оборудование не найдено", "NOT_FOUND")
    return equipment


def equipment_select(
    db: Session, *, workshop_id: int | None, search: str | None
) -> list["SelectItem"]:
    """Лёгкий список оборудования для выпадающих списков."""
    from app.schemas.references import SelectItem

    stmt = select(Equipment).where(Equipment.status != "Выведено из эксплуатации")
    if workshop_id is not None:
        stmt = stmt.where(Equipment.workshop_id == workshop_id)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Equipment.inventory_number.ilike(pattern),
                Equipment.name.ilike(pattern),
            )
        )
    rows = db.execute(stmt.order_by(Equipment.inventory_number).limit(500)).scalars().all()
    return [
        SelectItem(
            id=item.id,
            label=f"{item.inventory_number} — {item.name}",
            extra=item.workshop.name if item.workshop else None,
        )
        for item in rows
    ]


def _validate_dates(commission: date, start: date) -> None:
    if commission > start:
        raise ApiError(
            400,
            "Поле 'commissionDate': дата ввода в эксплуатацию не может быть позже даты начала работы",
            "VALIDATION_ERROR",
        )
    if start > date.today():
        raise ApiError(
            400,
            "Поле 'startDate': дата начала работы не может быть в будущем",
            "VALIDATION_ERROR",
        )


def create_equipment(db: Session, user: User, payload: EquipmentCreate) -> Equipment:
    """Создаёт единицу оборудования."""
    from app.core.rbac import ensure_workshop_access

    ensure_workshop_access(user, payload.workshop_id)
    _validate_dates(payload.commission_date, payload.start_date)

    equipment = Equipment(
        inventory_number=payload.inventory_number.strip(),
        name=payload.name.strip(),
        model=payload.model,
        serial_number=payload.serial_number,
        manufacturer=payload.manufacturer,
        workshop_id=payload.workshop_id,
        commission_date=payload.commission_date,
        start_date=payload.start_date,
        status=payload.status,
        criticality=payload.criticality,
        warranty_until=payload.warranty_until,
        passport_url=payload.passport_url,
        notes=payload.notes,
        created_by=user.id,
        updated_by=user.id,
    )
    db.add(equipment)
    db.commit()
    db.refresh(equipment)
    return equipment


def update_equipment(
    db: Session, user: User, equipment: Equipment, payload: EquipmentUpdate
) -> Equipment:
    """Обновляет переданные поля оборудования."""
    from app.core.rbac import ensure_equipment_access, ensure_workshop_access

    ensure_equipment_access(user, equipment)
    data = payload.model_dump(exclude_unset=True)

    if "workshop_id" in data:
        if data["workshop_id"] is None:
            raise ApiError(
                400, "Поле 'workshopId': цех обязателен", "VALIDATION_ERROR"
            )
        ensure_workshop_access(user, data["workshop_id"])

    commission = data.get("commission_date", equipment.commission_date)
    start = data.get("start_date", equipment.start_date)
    _validate_dates(commission, start)

    for field, value in data.items():
        setattr(equipment, field, value)

    equipment.updated_by = user.id
    db.commit()
    db.refresh(equipment)
    return equipment


def delete_equipment(db: Session, user: User, equipment: Equipment) -> None:
    """Удаляет оборудование, если у него нет заявок и записей графика."""
    from app.core.rbac import ensure_equipment_access

    ensure_equipment_access(user, equipment)

    orders = db.execute(
        select(func.count()).select_from(WorkOrder).where(WorkOrder.equipment_id == equipment.id)
    ).scalar_one()
    schedule = db.execute(
        select(func.count())
        .select_from(MaintenanceSchedule)
        .where(MaintenanceSchedule.equipment_id == equipment.id)
    ).scalar_one()

    if orders or schedule:
        details = []
        if orders:
            details.append(f"заявок: {orders}")
        if schedule:
            details.append(f"записей графика: {schedule}")
        raise ApiError(
            409,
            "Невозможно удалить оборудование: есть связанные записи ("
            + ", ".join(details)
            + "). Выведите оборудование из эксплуатации",
            "CONFLICT",
        )

    db.delete(equipment)
    db.commit()


def change_status(
    db: Session, user: User, equipment: Equipment, payload: EquipmentStatusUpdate
) -> Equipment:
    """Меняет статус; историю статусов пишет триггер БД."""
    from app.core.rbac import ensure_equipment_access

    ensure_equipment_access(user, equipment)

    if equipment.status == "Выведено из эксплуатации" and payload.status != equipment.status:
        raise ApiError(
            409,
            "Оборудование выведено из эксплуатации: смена статуса запрещена",
            "CONFLICT",
        )

    if payload.status == "Выведено из эксплуатации":
        decommission = payload.decommission_date or date.today()
        if decommission <= equipment.commission_date:
            raise ApiError(
                400,
                "Поле 'decommissionDate': дата списания должна быть позже даты ввода в эксплуатацию",
                "VALIDATION_ERROR",
            )
        equipment.decommission_date = decommission
    else:
        # CHECK схемы требует NULL, если статус не «Выведено из эксплуатации».
        equipment.decommission_date = None

    equipment.status = payload.status
    equipment.updated_by = user.id
    db.commit()
    db.refresh(equipment)
    publish(
        "equipment.status_changed",
        {
            "id": equipment.id,
            "inventoryNumber": equipment.inventory_number,
            "name": equipment.name,
            "status": equipment.status,
            "workshopId": equipment.workshop_id,
        },
    )
    return equipment
