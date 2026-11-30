"""Роутер оборудования: список, карточка, CRUD, смена статуса."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.rbac import (
    EQUIPMENT_WRITE_ROLES,
    CurrentUser,
    ensure_workshop_access,
    require_roles,
)
from app.models import User
from app.schemas.common import Envelope, Page
from app.schemas.equipment import (
    EQUIPMENT_STATUSES,
    EquipmentCreate,
    EquipmentDetail,
    EquipmentShort,
    EquipmentStatusUpdate,
    EquipmentUpdate,
)
from app.schemas.references import SelectItem
from app.services import equipment as equipment_service

router = APIRouter(prefix="/equipment", tags=["Equipment"])

WriteUser = Annotated[User, Depends(require_roles(*EQUIPMENT_WRITE_ROLES))]


@router.get(
    "",
    response_model=Envelope[Page[EquipmentShort]],
    summary="Список оборудования",
    description=(
        "Фильтры по цеху, статусу, критичности и поиск по инвентарному номеру/названию. "
        "Мастер видит только свой цех; списанное скрыто, если includeRetired=false."
    ),
)
def list_equipment(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
    equipment_status: Annotated[str | None, Query(alias="status")] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    criticality: Annotated[int | None, Query(ge=1, le=5)] = None,
    include_retired: Annotated[bool, Query(alias="includeRetired")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=100)] = 25,
) -> Envelope[Page[EquipmentShort]]:
    """Постраничный список оборудования с фильтрами."""
    if equipment_status is not None and equipment_status not in EQUIPMENT_STATUSES:
        raise ApiError(
            400,
            "Поле 'status': недопустимый статус; допустимые: "
            + ", ".join(f"«{item}»" for item in EQUIPMENT_STATUSES),
            "VALIDATION_ERROR",
        )

    if user.role_code == "master":
        if user.workshop_id is None:
            raise ApiError(
                403, "Мастеру не назначен цех — обратитесь к администратору", "FORBIDDEN"
            )
        if workshop_id is not None and workshop_id != user.workshop_id:
            raise ApiError(403, "Доступ к оборудованию другого цеха запрещён", "FORBIDDEN")
        workshop_id = user.workshop_id

    items, total = equipment_service.list_equipment(
        db,
        workshop_id=workshop_id,
        status=equipment_status,
        search=search,
        criticality=criticality,
        include_retired=include_retired,
        page=page,
        page_size=page_size,
    )
    return Envelope(
        success=True,
        data=Page(
            items=items,
            total=total,
            page=page,
            pageSize=page_size,
        ),
        message="OK",
    )


@router.get(
    "/select",
    response_model=Envelope[list[SelectItem]],
    summary="Оборудование для выпадающего списка",
    description="Лёгкий список {id, label} без списанного; мастер — только свой цех.",
)
def equipment_select(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> Envelope[list[SelectItem]]:
    """Лёгкий список оборудования."""
    workshop_id = user.workshop_id if user.role_code == "master" else None
    items = equipment_service.equipment_select(db, workshop_id=workshop_id, search=search)
    return Envelope(success=True, data=items, message="OK")


@router.get(
    "/{equipment_id}",
    response_model=Envelope[EquipmentDetail],
    summary="Карточка оборудования",
    description="Полные паспортные данные, история статусов и связанные заявки.",
    responses={404: {"description": "Оборудование не найдено"}},
)
def get_equipment(
    equipment_id: int,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[EquipmentDetail]:
    """Полная карточка оборудования."""
    equipment = equipment_service.get_equipment(db, equipment_id)
    ensure_workshop_access(user, equipment.workshop_id)
    return Envelope(
        success=True,
        data=equipment_service.serialize_detail(db, equipment),
        message="OK",
    )


@router.post(
    "",
    response_model=Envelope[EquipmentDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Добавить оборудование",
    description="Роли admin/engineer/master; мастер — только в свой цех.",
    responses={409: {"description": "Дубликат инвентарного номера"}},
)
def create_equipment(
    payload: EquipmentCreate,
    user: WriteUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[EquipmentDetail]:
    """Создание единицы оборудования."""
    equipment = equipment_service.create_equipment(db, user, payload)
    return Envelope(
        success=True,
        data=equipment_service.serialize_detail(db, equipment),
        message="Оборудование добавлено",
    )


@router.put(
    "/{equipment_id}",
    response_model=Envelope[EquipmentDetail],
    summary="Изменить оборудование",
    description="Меняются только переданные поля. Статус меняется через PATCH /status.",
    responses={404: {"description": "Оборудование не найдено"}},
)
def update_equipment(
    equipment_id: int,
    payload: EquipmentUpdate,
    user: WriteUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[EquipmentDetail]:
    """Изменение паспортных данных оборудования."""
    equipment = equipment_service.get_equipment(db, equipment_id)
    equipment = equipment_service.update_equipment(db, user, equipment, payload)
    return Envelope(
        success=True,
        data=equipment_service.serialize_detail(db, equipment),
        message="Оборудование изменено",
    )


@router.delete(
    "/{equipment_id}",
    response_model=Envelope[None],
    summary="Удалить оборудование",
    description="Запрещено, если есть заявки или записи графика ТО (409).",
    responses={409: {"description": "Есть связанные заявки или график"}},
)
def delete_equipment(
    equipment_id: int,
    user: WriteUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[None]:
    """Удаление оборудования без связанных записей."""
    equipment = equipment_service.get_equipment(db, equipment_id)
    equipment_service.delete_equipment(db, user, equipment)
    return Envelope(success=True, data=None, message="Оборудование удалено")


@router.patch(
    "/{equipment_id}/status",
    response_model=Envelope[EquipmentDetail],
    summary="Сменить статус оборудования",
    description="История статусов пишется триггером БД.",
    responses={409: {"description": "Списанное оборудование нельзя вернуть в работу"}},
)
def change_status(
    equipment_id: int,
    payload: EquipmentStatusUpdate,
    user: WriteUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[EquipmentDetail]:
    """Смена статуса оборудования."""
    equipment = equipment_service.get_equipment(db, equipment_id)
    equipment = equipment_service.change_status(db, user, equipment, payload)
    return Envelope(
        success=True,
        data=equipment_service.serialize_detail(db, equipment),
        message="Статус изменён",
    )


__all__ = ["router"]
