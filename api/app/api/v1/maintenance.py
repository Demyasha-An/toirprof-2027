"""Роутер справочника видов технического обслуживания."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.rbac import REFERENCE_WRITE_ROLES, CurrentUser, require_roles
from app.models import User
from app.schemas.common import Envelope
from app.schemas.maintenance import (
    MaintenanceTypeCreate,
    MaintenanceTypeOut,
    MaintenanceTypeUpdate,
)
from app.services import maintenance as maintenance_service

router = APIRouter(prefix="/maintenance-types", tags=["Maintenance types"])

WriteUser = Annotated[User, Depends(require_roles(*REFERENCE_WRITE_ROLES))]


@router.get(
    "",
    response_model=Envelope[list[MaintenanceTypeOut]],
    summary="Список видов ТО",
    description="По умолчанию только активные; includeInactive=true — все.",
)
def list_types(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
) -> Envelope[list[MaintenanceTypeOut]]:
    """Справочник видов ТОиР."""
    return Envelope(
        success=True,
        data=maintenance_service.list_types(db, include_inactive=include_inactive),
        message="OK",
    )


@router.post(
    "",
    response_model=Envelope[MaintenanceTypeOut],
    status_code=status.HTTP_201_CREATED,
    summary="Создать вид ТО",
    description="Роли admin/engineer. Код вида ТО уникален.",
    responses={409: {"description": "Дубликат кода"}},
)
def create_type(
    payload: MaintenanceTypeCreate,
    user: WriteUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[MaintenanceTypeOut]:
    """Создание вида ТО."""
    item = maintenance_service.create_type(db, payload)
    return Envelope(
        success=True,
        data=maintenance_service.serialize(db, item),
        message="Вид ТО создан",
    )


@router.put(
    "/{type_id}",
    response_model=Envelope[MaintenanceTypeOut],
    summary="Изменить вид ТО",
    description=(
        "Роли admin/engineer. Деактивация (isActive=false) при активных записях "
        "графика возвращает 409."
    ),
    responses={404: {"description": "Вид ТО не найден"}, 409: {"description": "Есть активный график"}},
)
def update_type(
    type_id: int,
    payload: MaintenanceTypeUpdate,
    user: WriteUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[MaintenanceTypeOut]:
    """Изменение вида ТО."""
    item = maintenance_service.get_type(db, type_id)
    item = maintenance_service.update_type(db, item, payload)
    return Envelope(
        success=True,
        data=maintenance_service.serialize(db, item),
        message="Вид ТО изменён",
    )


@router.delete(
    "/{type_id}",
    response_model=Envelope[None],
    summary="Удалить вид ТО",
    description="Роли admin/engineer. Используемый вид ТО удалить нельзя (409).",
    responses={409: {"description": "Вид ТО используется"}},
)
def delete_type(
    type_id: int,
    user: WriteUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[None]:
    """Удаление неиспользуемого вида ТО."""
    item = maintenance_service.get_type(db, type_id)
    maintenance_service.delete_type(db, item)
    return Envelope(success=True, data=None, message="Вид ТО удалён")
