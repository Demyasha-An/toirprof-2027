"""Роутер заявок: список, карточка, создание, переходы, бригада, старт,
завершение, закрытие, материалы, стоимость."""

from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.rbac import (
    WORK_ORDER_CLOSE_ROLES,
    WORK_ORDER_CREW_ROLES,
    WORK_ORDER_EXECUTE_ROLES,
    WORK_ORDER_WRITE_ROLES,
    CurrentUser,
    ensure_work_order_executor,
    require_roles,
    scope_workshop_id,
)
from app.models import User
from app.schemas.common import Envelope, Page
from app.schemas.references import SelectItem
from app.schemas.work_order import (
    ORDER_TYPES,
    PRIORITIES,
    WORK_ORDER_STATUSES,
    AssignCrewRequest,
    WorkOrderClose,
    WorkOrderComplete,
    WorkOrderCost,
    WorkOrderCreate,
    WorkOrderDetail,
    WorkOrderListOut,
    WorkOrderMaterialOut,
    WorkOrderStatusUpdate,
    WorkOrderUpdate,
)
from app.services import work_orders as wo_service

router = APIRouter(prefix="/work-orders", tags=["Work orders"])

OrderWriter = Annotated[User, Depends(require_roles(*WORK_ORDER_WRITE_ROLES))]
CrewAssigner = Annotated[User, Depends(require_roles(*WORK_ORDER_CREW_ROLES))]
Closer = Annotated[User, Depends(require_roles(*WORK_ORDER_CLOSE_ROLES))]
Executor = Annotated[User, Depends(require_roles(*WORK_ORDER_EXECUTE_ROLES))]


@router.get(
    "",
    response_model=Envelope[Page[WorkOrderListOut]],
    summary="Список заявок",
    description=(
        "Фильтры: цех, статус, приоритет, тип, бригада, оборудование, период "
        "создания, поиск по номеру/описанию; сортировка и пагинация. Мастер — только свой цех."
    ),
)
def list_work_orders(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
    order_status: Annotated[str | None, Query(alias="status")] = None,
    priority: Annotated[str | None, Query()] = None,
    order_type: Annotated[str | None, Query(alias="orderType")] = None,
    assigned_crew_id: Annotated[int | None, Query(alias="assignedCrewId", gt=0)] = None,
    equipment_id: Annotated[int | None, Query(alias="equipmentId", gt=0)] = None,
    date_from: Annotated[date | None, Query(alias="dateFrom")] = None,
    date_to: Annotated[date | None, Query(alias="dateTo")] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    sort: Annotated[str, Query()] = "createdAt",
    order: Annotated[str, Query(pattern="^(asc|desc)$")] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=200)] = 25,
) -> Envelope[Page[WorkOrderListOut]]:
    """Постраничный список заявок."""
    if order_status is not None and order_status not in WORK_ORDER_STATUSES:
        raise ApiError(
            400, "Поле 'status': недопустимый статус заявки", "VALIDATION_ERROR"
        )
    if priority is not None and priority not in PRIORITIES:
        raise ApiError(400, "Поле 'priority': недопустимый приоритет", "VALIDATION_ERROR")
    if order_type is not None and order_type not in ORDER_TYPES:
        raise ApiError(400, "Поле 'orderType': недопустимый тип заявки", "VALIDATION_ERROR")

    workshop_id = scope_workshop_id(user, workshop_id)
    items, total = wo_service.list_work_orders(
        db,
        workshop_id=workshop_id,
        status=order_status,
        priority=priority,
        order_type=order_type,
        assigned_crew_id=assigned_crew_id,
        equipment_id=equipment_id,
        date_from=date_from,
        date_to=date_to,
        search=search,
        sort=sort,
        order=order,
        page=page,
        page_size=page_size,
    )
    return Envelope(
        success=True,
        data=Page(items=items, total=total, page=page, pageSize=page_size),
        message="OK",
    )


@router.get(
    "/select",
    response_model=Envelope[list[SelectItem]],
    summary="Заявки для выпадающего списка",
)
def work_orders_select(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> Envelope[list[SelectItem]]:
    """Лёгкий список заявок."""
    from app.schemas.references import SelectItem as _S

    rows = wo_service.work_orders_select(db, search)
    return Envelope(
        success=True,
        data=[_S(**row) for row in rows],
        message="OK",
    )


@router.get(
    "/by-number/{number}",
    response_model=Envelope[WorkOrderDetail],
    summary="Заявка по номеру",
    description="Номер в формате Z-ГГГГ-NNNN.",
    responses={404: {"description": "Заявка не найдена"}},
)
def get_by_number(
    number: str,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Заявка по номеру."""
    order = wo_service.get_by_number(db, number)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    return Envelope(success=True, data=wo_service.serialize_detail(db, order), message="OK")


@router.get(
    "/{order_id}",
    response_model=Envelope[WorkOrderDetail],
    summary="Карточка заявки",
    description="Заявка, оборудование, бригада, материалы (списания), таймлайн статусов.",
    responses={404: {"description": "Заявка не найдена"}},
)
def get_work_order(
    order_id: int,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Карточка заявки."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    return Envelope(success=True, data=wo_service.serialize_detail(db, order), message="OK")


@router.post(
    "",
    response_model=Envelope[WorkOrderDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Создать заявку",
    description=(
        "Роли admin/engineer/master. Номер генерирует БД (Z-ГГГГ-NNNN), статус — "
        "«Создана». Для «Аварийная» обязательна причина отказа (400 с полем)."
    ),
    responses={400: {"description": "Валидация / даты"}, 409: {"description": "Конфликт БД"}},
)
def create_work_order(
    payload: WorkOrderCreate,
    user: OrderWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Создание заявки."""
    from app.models import Equipment

    equipment = db.get(Equipment, payload.equipment_id)
    if equipment is not None:
        scope_workshop_id(user, equipment.workshop_id)
    order = wo_service.create_work_order(db, user, payload)
    return Envelope(
        success=True,
        data=wo_service.serialize_detail(db, order),
        message=f"Заявка {order.number} создана",
    )


@router.put(
    "/{order_id}",
    response_model=Envelope[WorkOrderDetail],
    summary="Изменить заявку",
    description="Меняются только переданные поля. Терминальные заявки не редактируются.",
)
def update_work_order(
    order_id: int,
    payload: WorkOrderUpdate,
    user: OrderWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Изменение заявки."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    order = wo_service.update_work_order(db, order, payload)
    return Envelope(success=True, data=wo_service.serialize_detail(db, order), message="Заявка изменена")


@router.patch(
    "/{order_id}/status",
    response_model=Envelope[WorkOrderDetail],
    summary="Сменить статус заявки",
    description=(
        "Перевод по матрице переходов; недопустимый переход → 409. Переходы "
        "«В работе»/«Назначена»/«Закрыта» выполняют те же действия, что /start, "
        "/crew и /close; «Выполнена» — только через /complete (отчёт и списание)."
    ),
    responses={
        409: {
            "description": (
                "Недопустимый переход / отмена после начала / нет бригады / "
                "закрытие без отчёта / попытка обойти complete"
            )
        }
    },
)
def change_status(
    order_id: int,
    payload: WorkOrderStatusUpdate,
    user: OrderWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Перевод статуса."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    order = wo_service.change_status(db, order, payload)
    return Envelope(
        success=True, data=wo_service.serialize_detail(db, order), message=f"Статус: «{order.status}»"
    )


@router.post(
    "/{order_id}/crew",
    response_model=Envelope[WorkOrderDetail],
    summary="Назначить бригаду",
    description="Статус → «Назначена». Пересечение интервалов бригады → 409.",
    responses={409: {"description": "Бригада занята в этот период"}},
)
def assign_crew(
    order_id: int,
    payload: AssignCrewRequest,
    user: CrewAssigner,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Назначение бригады."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    order = wo_service.assign_crew(db, order, payload.crew_id, payload.assigned_to)
    return Envelope(
        success=True,
        data=wo_service.serialize_detail(db, order),
        message=f"Назначена {order.crew.name if order.crew else 'бригада'}",
    )


@router.post(
    "/{order_id}/start",
    response_model=Envelope[WorkOrderDetail],
    summary="Начать работы",
    description=(
        "Фактическое начало, статус → «В работе». Member — только назначенный "
        "исполнитель или участник назначенной бригады."
    ),
)
def start_work(
    order_id: int,
    user: Executor,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Старт работ."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    ensure_work_order_executor(db, user, order)
    order = wo_service.start_work(db, order)
    return Envelope(success=True, data=wo_service.serialize_detail(db, order), message="Работы начаты")


@router.post(
    "/{order_id}/complete",
    response_model=Envelope[WorkOrderDetail],
    summary="Завершить работы",
    description=(
        "Факт-окончание, отчёт, списание материалов [{materialId, quantity}]. "
        "Недостаток остатка → 409 с указанием материала. Member — только "
        "назначенный исполнитель или участник назначенной бригады."
    ),
    responses={
        403: {"description": "Заявка не назначена пользователю или его бригаде"},
        409: {"description": "Недостаточно материала на складе"},
    },
)
def complete_work(
    order_id: int,
    payload: WorkOrderComplete,
    user: Executor,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Завершение заявки со списанием."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    ensure_work_order_executor(db, user, order)
    order = wo_service.complete_work(db, order, payload)
    return Envelope(
        success=True, data=wo_service.serialize_detail(db, order), message="Заявка выполнена"
    )


@router.post(
    "/{order_id}/close",
    response_model=Envelope[WorkOrderDetail],
    summary="Закрыть заявку",
    description="Только admin/master. Статус → «Закрыта», пересчёт простоя.",
)
def close_work(
    order_id: int,
    payload: WorkOrderClose | None,
    user: Closer,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderDetail]:
    """Закрытие заявки."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    order = wo_service.close_work(db, order, payload)
    return Envelope(success=True, data=wo_service.serialize_detail(db, order), message="Заявка закрыта")


@router.get(
    "/{order_id}/materials",
    response_model=Envelope[list[WorkOrderMaterialOut]],
    summary="Материалы заявки",
)
def get_materials(
    order_id: int,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[list[WorkOrderMaterialOut]]:
    """Списания материалов по заявке."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    return Envelope(success=True, data=wo_service.list_materials(db, order), message="OK")


@router.get(
    "/{order_id}/cost",
    response_model=Envelope[WorkOrderCost],
    summary="Стоимость материалов заявки",
)
def get_cost(
    order_id: int,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[WorkOrderCost]:
    """Стоимость материалов по заявке."""
    order = wo_service.get_work_order(db, order_id)
    if order.equipment:
        scope_workshop_id(user, order.equipment.workshop_id)
    return Envelope(success=True, data=wo_service.cost(db, order), message="OK")


__all__ = ["router"]
