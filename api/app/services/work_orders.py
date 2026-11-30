"""Бизнес-логика заявок: список, карточка, создание, переходы статусов,
назначение бригады, старт, завершение со списанием, закрытие, материалы, стоимость.

Сложные правила (номер, даты, остатки, пересечение бригад, матрица переходов)
реализованы в БД триггерами — сервис вызывает запись и переводит ошибки БД
в понятные ответы (see ``app/core/errors.py``).
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.events import publish
from app.models import (
    Crew,
    Equipment,
    MaintenanceSchedule,
    Material,
    OperationLog,
    User,
    WorkOrder,
    WorkOrderMaterial,
)
from app.schemas.work_order import (
    ACTIVE_STATUSES,
    PRIORITIES,
    WorkOrderClose,
    WorkOrderComplete,
    WorkOrderCost,
    WorkOrderCreate,
    WorkOrderDetail,
    WorkOrderListOut,
    WorkOrderMaterialOut,
    WorkOrderStatusUpdate,
    WorkOrderTimelineItem,
    WorkOrderUpdate,
)

# Допустимые переходы статусов — зеркало матрицы триггера 9 (03_triggers.sql).
# Дублируется здесь только для читаемого 409 до похода в БД.
TRANSITIONS: dict[str, tuple[str, ...]] = {
    "Создана": ("Назначена", "Отменена"),
    "Назначена": ("В работе", "Ожидает материалов", "Отменена"),
    "В работе": ("Ожидает материалов", "Выполнена"),
    "Ожидает материалов": ("В работе", "Выполнена"),
    "Выполнена": ("Закрыта",),
    "Закрыта": (),
    "Отменена": (),
}

TERMINAL_STATUSES = ("Закрыта", "Отменена")


def _publish_status(order: WorkOrder, from_status: str | None = None) -> None:
    """Публикует событие смены статуса заявки (не ломает операцию при сбое)."""
    publish(
        "work_order.status_changed",
        {
            "id": order.id,
            "number": order.number,
            "status": order.status,
            "fromStatus": from_status,
            "equipmentId": order.equipment_id,
            "workshopId": order.equipment.workshop_id if order.equipment else None,
            "crewId": order.crew_id,
        },
    )


def _publish_low_stock(db: Session, material_ids: list[int]) -> None:
    """Событие material.low_stock для позиций, ушедших в дефицит после списания."""
    if not material_ids:
        return
    rows = db.execute(
        select(Material.id, Material.sku, Material.name, Material.stock, Material.min_stock)
        .where(Material.id.in_(material_ids))
    ).all()
    for material_id, sku, name, stock, min_stock in rows:
        if stock <= min_stock:
            publish(
                "material.low_stock",
                {
                    "materialId": material_id,
                    "sku": sku,
                    "name": name,
                    "stock": float(stock),
                    "minStock": float(min_stock),
                },
            )


# ---------------------------------------------------------------------------
# Чтение
# ---------------------------------------------------------------------------


def _base_fields(order: WorkOrder) -> dict:
    equipment = order.equipment
    return dict(
        id=order.id,
        number=order.number,
        orderType=order.order_type,
        title=order.title,
        status=order.status,
        priority=order.priority,
        equipmentId=order.equipment_id,
        equipmentName=equipment.name if equipment else None,
        inventoryNumber=equipment.inventory_number if equipment else None,
        workshopId=equipment.workshop_id if equipment else None,
        workshopName=(
            equipment.workshop.name if equipment and equipment.workshop else None
        ),
        crewId=order.crew_id,
        crewName=order.crew.name if order.crew else None,
        maintenanceTypeId=order.maintenance_type_id,
        maintenanceTypeName=(
            order.maintenance_type.name if order.maintenance_type else None
        ),
        plannedStart=order.planned_start,
        plannedEnd=order.planned_end,
        actualStart=order.actual_start,
        actualEnd=order.actual_end,
        downtimeHours=(
            float(order.downtime_hours) if order.downtime_hours is not None else None
        ),
        createdAt=order.created_at,
    )


def serialize_list(order: WorkOrder) -> WorkOrderListOut:
    """Элемент списка заявок."""
    return WorkOrderListOut(**_base_fields(order))


def _material_out(row: WorkOrderMaterial) -> WorkOrderMaterialOut:
    material = row.material
    return WorkOrderMaterialOut(
        id=row.id,
        materialId=row.material_id,
        sku=material.sku if material else None,
        materialName=material.name if material else None,
        unit=material.unit if material else None,
        quantity=float(row.quantity),
        unitPrice=float(row.unit_price),
        cost=float(row.cost),
        createdAt=row.created_at,
    )


def _timeline(db: Session, order: WorkOrder) -> list[WorkOrderTimelineItem]:
    """Таймлайн изменения статуса по operation_log (пишется триггером аудита)."""
    rows = (
        db.execute(
            select(OperationLog)
            .where(
                OperationLog.table_name == "work_orders",
                OperationLog.record_id == order.id,
            )
            .order_by(OperationLog.created_at, OperationLog.id)
        )
        .scalars()
        .all()
    )
    user_ids = {row.user_id for row in rows if row.user_id is not None}
    names: dict[int, str] = {}
    if user_ids:
        users = db.execute(select(User).where(User.id.in_(user_ids))).scalars().all()
        names = {u.id: u.full_name for u in users}

    items: list[WorkOrderTimelineItem] = []
    for row in rows:
        old = row.old_values or {}
        new = row.new_values or {}
        from_status = old.get("status")
        to_status = new.get("status")
        if row.operation == "INSERT":
            summary = f"Заявка создана в статусе «{to_status}»"
        elif from_status != to_status:
            summary = f"Статус: «{from_status}» → «{to_status}»"
        else:
            summary = "Заявка изменена"
        items.append(
            WorkOrderTimelineItem(
                id=row.id,
                operation=row.operation,
                createdAt=row.created_at,
                userId=row.user_id,
                userName=names.get(row.user_id) if row.user_id else None,
                fromStatus=from_status,
                toStatus=to_status,
                summary=summary,
            )
        )
    return items


def _material_cost(order: WorkOrder) -> float:
    return round(sum(float(row.cost) for row in order.materials), 2)


def serialize_detail(db: Session, order: WorkOrder) -> WorkOrderDetail:
    """Полная карточка заявки."""
    materials = [_material_out(row) for row in order.materials]
    created_by_name = None
    if order.created_by:
        created_by_name = db.execute(
            select(User.last_name).where(User.id == order.created_by)
        ).scalar_one_or_none()
    return WorkOrderDetail(
        **_base_fields(order),
        equipmentModel=order.equipment.model if order.equipment else None,
        description=order.description,
        failureReason=order.failure_reason,
        completionReport=order.completion_report,
        scheduleId=order.schedule_id,
        createdBy=order.created_by,
        createdByName=created_by_name,
        assignedTo=order.assigned_to,
        assignedToName=order.assigned_user.full_name if order.assigned_user else None,
        closedAt=order.closed_at,
        updatedAt=order.updated_at,
        materials=materials,
        timeline=_timeline(db, order),
        materialCost=_material_cost(order),
    )


def list_work_orders(
    db: Session,
    *,
    workshop_id: int | None,
    status: str | None,
    priority: str | None,
    order_type: str | None,
    assigned_crew_id: int | None,
    equipment_id: int | None,
    date_from: date | None,
    date_to: date | None,
    search: str | None,
    sort: str,
    order: str,
    page: int,
    page_size: int,
) -> tuple[list[WorkOrderListOut], int]:
    """Список заявок с фильтрами, поиском, сортировкой, пагинацией."""
    stmt = select(WorkOrder).join(Equipment, Equipment.id == WorkOrder.equipment_id)
    count_stmt = (
        select(func.count())
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
    )
    conditions = []
    if workshop_id is not None:
        conditions.append(Equipment.workshop_id == workshop_id)
    if status:
        conditions.append(WorkOrder.status == status)
    if priority:
        conditions.append(WorkOrder.priority == priority)
    if order_type:
        conditions.append(WorkOrder.order_type == order_type)
    if assigned_crew_id is not None:
        conditions.append(WorkOrder.crew_id == assigned_crew_id)
    if equipment_id is not None:
        conditions.append(WorkOrder.equipment_id == equipment_id)
    if date_from is not None:
        conditions.append(WorkOrder.created_at >= date_from)
    if date_to is not None:
        conditions.append(WorkOrder.created_at < _end_exclusive(date_to))
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(WorkOrder.number.ilike(pattern), WorkOrder.title.ilike(pattern),
                WorkOrder.description.ilike(pattern))
        )
    for condition in conditions:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = db.execute(count_stmt).scalar_one()

    sort_columns = {
        "createdAt": WorkOrder.created_at,
        "number": WorkOrder.number,
        "priority": WorkOrder.priority,
        "status": WorkOrder.status,
        "plannedStart": WorkOrder.planned_start,
    }
    column = sort_columns.get(sort, WorkOrder.created_at)
    ordering = column.desc() if order.lower() != "asc" else column.asc()

    rows = (
        db.execute(
            stmt.order_by(ordering, WorkOrder.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [serialize_list(item) for item in rows], total


def _end_exclusive(d: date) -> datetime:
    """Начало следующего дня — для полуинтервала [from; to+1)."""
    from datetime import timedelta

    return datetime.combine(d + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)


def get_work_order(db: Session, order_id: int) -> WorkOrder:
    """Заявка по id или 404."""
    item = db.get(WorkOrder, order_id)
    if item is None:
        raise ApiError(404, "Заявка не найдена", "NOT_FOUND")
    return item


def get_by_number(db: Session, number: str) -> WorkOrder:
    """Заявка по номеру Z-YYYY-NNNN или 404."""
    item = db.execute(
        select(WorkOrder).where(WorkOrder.number == number.strip().upper())
    ).scalar_one_or_none()
    if item is None:
        raise ApiError(404, f"Заявка с номером {number} не найдена", "NOT_FOUND")
    return item


# ---------------------------------------------------------------------------
# Создание и правка
# ---------------------------------------------------------------------------


def _ensure_equipment(db: Session, equipment_id: int) -> Equipment:
    equipment = db.get(Equipment, equipment_id)
    if equipment is None:
        raise ApiError(400, "Поле 'equipmentId': оборудование не найдено", "VALIDATION_ERROR")
    return equipment


def _ensure_crew_exists(db: Session, crew_id: int | None) -> None:
    if crew_id is None:
        return
    if db.get(Crew, crew_id) is None:
        raise ApiError(400, "Поле 'crewId': бригада не найдена", "VALIDATION_ERROR")


def create_work_order(db: Session, user: User, payload: WorkOrderCreate) -> WorkOrder:
    """Создаёт заявку; номер генерирует триггер БД, статус — «Создана»."""
    equipment = _ensure_equipment(db, payload.equipment_id)
    _ensure_crew_exists(db, payload.crew_id)

    order = WorkOrder(
        number="",  # пустой номер → триггер присвоит Z-ГГГГ-NNNN
        order_type=payload.order_type,
        equipment_id=payload.equipment_id,
        maintenance_type_id=payload.maintenance_type_id,
        schedule_id=payload.schedule_id,
        crew_id=payload.crew_id,
        created_by=user.id,
        assigned_to=payload.assigned_to,
        priority=payload.priority,
        status="Создана",
        title=payload.title.strip(),
        description=payload.description,
        failure_reason=payload.failure_reason,
        planned_start=payload.planned_start,
        planned_end=payload.planned_end,
    )
    db.add(order)
    # Даты и номер проверяются триггерами; нарушение → IntegrityError → 409.
    db.flush()
    db.commit()
    db.refresh(order)
    publish(
        "work_order.created",
        {
            "id": order.id,
            "number": order.number,
            "status": order.status,
            "orderType": order.order_type,
            "priority": order.priority,
            "equipmentId": order.equipment_id,
            "workshopId": equipment.workshop_id,
        },
    )
    return order


def update_work_order(
    db: Session, order: WorkOrder, payload: WorkOrderUpdate
) -> WorkOrder:
    """Обновляет редактируемые поля заявки."""
    if order.status in TERMINAL_STATUSES:
        raise ApiError(
            409,
            f"Заявка в статусе «{order.status}» не редактируется",
            "CONFLICT",
        )
    data = payload.model_dump(exclude_unset=True)
    if "assigned_to" in data and data["assigned_to"] is not None:
        if db.get(User, data["assigned_to"]) is None:
            raise ApiError(400, "Поле 'assignedTo': пользователь не найден", "VALIDATION_ERROR")
    for field, value in data.items():
        if field == "title" and isinstance(value, str):
            value = value.strip()
        setattr(order, field, value)

    # Аварийная заявка обязана иметь причину отказа (CHECK БД перехватит, но
    # лучше вернуть 400 с полем до коммита).
    if order.order_type == "Аварийная" and not (order.failure_reason or "").strip():
        raise ApiError(
            400,
            "Поле 'failureReason': для аварийной заявки обязательно указывается причина отказа",
            "VALIDATION_ERROR",
        )
    db.commit()
    db.refresh(order)
    return order


# ---------------------------------------------------------------------------
# Переходы статусов
# ---------------------------------------------------------------------------


def _check_transition(order: WorkOrder, target: str) -> None:
    allowed = TRANSITIONS.get(order.status, ())
    if target not in allowed:
        raise ApiError(
            409,
            f"Переход «{order.status}» → «{target}» недопустим. "
            f"Допустимые: {', '.join(allowed) if allowed else 'нет (статус терминальный)'}",
            "CONFLICT",
            data={"fromStatus": order.status, "toStatus": target, "allowed": list(allowed)},
        )


def change_status(
    db: Session, order: WorkOrder, payload: WorkOrderStatusUpdate
) -> WorkOrder:
    """Перевод по матрице переходов без обхода специализированных операций.

    PATCH /status не должен быть «чёрным ходом»: переход в «В работе» делает
    то же, что ``start_work`` (выставляет ``actual_start``), в «Выполнена» —
    только через ``complete`` (факт-окончание, отчёт и списание материалов),
    в «Закрыта» — через ``close_work`` (те же проверки дат и отчёта), в
    «Назначена» — только при уже выбранной бригаде с её проверками.
    """
    target = payload.status
    _check_transition(order, target)

    if target == "В работе":
        return start_work(db, order)

    if target == "Выполнена":
        raise ApiError(
            409,
            "Переход в «Выполнена» выполняется через POST /api/work-orders/"
            f"{order.id}/complete: требуются фактическое окончание, отчёт и "
            "списание материалов",
            "CONFLICT",
            data={"fromStatus": order.status, "toStatus": target},
        )

    if target == "Закрыта":
        return close_work(db, order, None)

    if target == "Назначена":
        if order.crew_id is None:
            raise ApiError(
                409,
                "Переход в «Назначена» требует назначенной бригады: используйте "
                f"POST /api/work-orders/{order.id}/crew",
                "CONFLICT",
                data={"fromStatus": order.status, "toStatus": target},
            )
        return assign_crew(db, order, order.crew_id, None)

    if target == "Отменена" and order.actual_start is not None:
        raise ApiError(
            409, "Отмена запрещена: работы фактически начаты", "CONFLICT"
        )

    previous = order.status
    order.status = target
    db.commit()
    db.refresh(order)
    _publish_status(order, previous)
    return order


def assign_crew(
    db: Session, order: WorkOrder, crew_id: int, assigned_to: int | None
) -> WorkOrder:
    """Назначает бригаду: статус → «Назначена», контроль пересечения (триггер)."""
    crew = db.get(Crew, crew_id)
    if crew is None:
        raise ApiError(400, "Поле 'crewId': бригада не найдена", "VALIDATION_ERROR")
    if not crew.is_active:
        raise ApiError(409, "Бригада неактивна — выберите другую", "CONFLICT")
    if order.status not in ("Создана", "Назначена"):
        raise ApiError(
            409,
            f"Назначить бригаду можно только заявке в статусе «Создана» или "
            f"«Назначена» (текущий: «{order.status}»)",
            "CONFLICT",
        )
    if assigned_to is not None and db.get(User, assigned_to) is None:
        raise ApiError(400, "Поле 'assignedTo': пользователь не найден", "VALIDATION_ERROR")

    order.crew_id = crew_id
    if assigned_to is not None:
        order.assigned_to = assigned_to
    previous = order.status
    order.status = "Назначена"
    # Триггер пересечения интервалов бригад вернёт IntegrityError → 409.
    db.commit()
    db.refresh(order)
    _publish_status(order, previous)
    return order


def start_work(db: Session, order: WorkOrder) -> WorkOrder:
    """Фактическое начало работ: статус → «В работе»."""
    if order.status not in ("Назначена", "Ожидает материалов"):
        raise ApiError(
            409,
            f"Начать работу можно из статуса «Назначена» или «Ожидает материалов» "
            f"(текущий: «{order.status}»)",
            "CONFLICT",
        )
    # Повторный старт после «Ожидает материалов» не должен переписывать
    # фактическое начало и искажать простой.
    if order.actual_start is None:
        order.actual_start = datetime.now(timezone.utc)
    previous = order.status
    order.status = "В работе"
    db.commit()
    db.refresh(order)
    _publish_status(order, previous)
    return order


def complete_work(
    db: Session, order: WorkOrder, payload: WorkOrderComplete
) -> WorkOrder:
    """Завершение заявки: списание материалов с проверкой остатка, статус «Выполнена»."""
    if order.status not in ("В работе", "Ожидает материалов"):
        raise ApiError(
            409,
            f"Завершить можно заявку в статусе «В работе» или «Ожидает материалов» "
            f"(текущий: «{order.status}»)",
            "CONFLICT",
        )
    end = payload.actual_end or datetime.now(timezone.utc)
    if order.actual_start is not None and end <= order.actual_start:
        raise ApiError(
            400,
            "Поле 'actualEnd': фактическое окончание должно быть позже фактического начала",
            "VALIDATION_ERROR",
        )

    # Списание материалов. Триггер trg_wom_stock_check проверит остаток и
    # вернёт IntegrityError → 409 с указанием материала и доступного количества.
    for item in payload.materials:
        material = db.get(Material, item.material_id)
        if material is None:
            raise ApiError(
                400, f"Поле 'materials': материал id={item.material_id} не найден",
                "VALIDATION_ERROR",
            )
        # Если строка уже есть — увеличиваем количество, иначе создаём.
        existing = next(
            (row for row in order.materials if row.material_id == item.material_id), None
        )
        if existing is not None:
            existing.quantity = existing.quantity + item.quantity
        else:
            db.add(
                WorkOrderMaterial(
                    work_order_id=order.id,
                    material_id=item.material_id,
                    quantity=item.quantity,
                    unit_price=material.price,
                )
            )

    order.actual_end = end
    order.completion_report = payload.completion_report.strip()
    previous = order.status
    order.status = "Выполнена"
    if order.actual_start is not None:
        hours = (end - order.actual_start).total_seconds() / 3600.0
        order.downtime_hours = Decimal(round(hours, 2))
    db.flush()
    db.commit()
    db.refresh(order)
    _publish_status(order, previous)
    _publish_low_stock(db, [item.material_id for item in payload.materials])
    return order


def close_work(db: Session, order: WorkOrder, payload: WorkOrderClose | None) -> WorkOrder:
    """Закрытие: статус → «Закрыта», пересчёт простоя по фактическим датам."""
    if order.status != "Выполнена":
        raise ApiError(
            409,
            f"Закрыть можно только выполненную заявку (текущий статус: «{order.status}»)",
            "CONFLICT",
        )
    if order.actual_start is None or order.actual_end is None:
        raise ApiError(
            409, "Нельзя закрыть заявку без фактического начала и окончания", "CONFLICT"
        )
    if not (order.completion_report or "").strip():
        raise ApiError(
            409, "Нельзя закрыть заявку без отчёта о выполненных работах", "CONFLICT"
        )
    hours = (order.actual_end - order.actual_start).total_seconds() / 3600.0
    order.downtime_hours = Decimal(round(hours, 2))
    previous = order.status
    order.status = "Закрыта"
    order.closed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(order)
    _publish_status(order, previous)
    return order


# ---------------------------------------------------------------------------
# Материалы и стоимость
# ---------------------------------------------------------------------------


def list_materials(db: Session, order: WorkOrder) -> list[WorkOrderMaterialOut]:
    """Списания материалов по заявке."""
    rows = (
        db.execute(
            select(WorkOrderMaterial)
            .where(WorkOrderMaterial.work_order_id == order.id)
            .order_by(WorkOrderMaterial.id)
        )
        .scalars()
        .all()
    )
    return [_material_out(row) for row in rows]


def cost(db: Session, order: WorkOrder) -> WorkOrderCost:
    """Стоимость материалов по заявке."""
    items = list_materials(db, order)
    total = round(sum(item.cost for item in items), 2)
    return WorkOrderCost(
        workOrderId=order.id,
        number=order.number,
        totalCost=total,
        itemsCount=len(items),
        breakdown=items,
    )


def work_orders_select(db: Session, search: str | None) -> list[dict]:
    """Лёгкий список заявок."""
    stmt = select(WorkOrder).order_by(WorkOrder.created_at.desc()).limit(500)
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(WorkOrder.number.ilike(pattern), WorkOrder.title.ilike(pattern))
        )
    rows = db.execute(stmt).scalars().all()
    return [{"id": item.id, "label": f"{item.number} — {item.title}", "extra": item.status} for item in rows]
