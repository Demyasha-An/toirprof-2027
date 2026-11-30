"""Схемы оборудования: список, карточка, создание, изменение, статус."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

EquipmentStatus = Literal[
    "В работе",
    "В ремонте",
    "В простое",
    "Выведено из эксплуатации",
]

EQUIPMENT_STATUSES: tuple[str, ...] = (
    "В работе",
    "В ремонте",
    "В простое",
    "Выведено из эксплуатации",
)


class _CamelModel(BaseModel):
    """Базовая модель с camelCase-алиасами и чтением из ORM."""

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class EquipmentShort(_CamelModel):
    """Краткая карточка для таблицы списка."""

    id: int
    inventory_number: str = Field(alias="inventoryNumber")
    name: str
    model: str | None = None
    workshop_id: int = Field(alias="workshopId")
    workshop_name: str | None = Field(default=None, alias="workshopName")
    status: str
    criticality: int
    commission_date: date = Field(alias="commissionDate")


class StatusHistoryItem(_CamelModel):
    """Запись истории статусов."""

    id: int
    status: str
    changed_at: datetime = Field(alias="changedAt")
    changed_by: int | None = Field(default=None, alias="changedBy")
    reason: str | None = None


class WorkOrderShort(_CamelModel):
    """Связанная заявка в карточке оборудования."""

    id: int
    number: str
    title: str
    status: str
    priority: str
    order_type: str = Field(alias="orderType")
    planned_start: date | None = Field(default=None, alias="plannedStart")
    planned_end: date | None = Field(default=None, alias="plannedEnd")
    actual_start: datetime | None = Field(default=None, alias="actualStart")
    actual_end: datetime | None = Field(default=None, alias="actualEnd")
    created_at: datetime = Field(alias="createdAt")


class EquipmentDetail(EquipmentShort):
    """Полная карточка: паспортные данные, история статусов и заявки."""

    serial_number: str | None = Field(default=None, alias="serialNumber")
    manufacturer: str | None = None
    start_date: date = Field(alias="startDate")
    decommission_date: date | None = Field(default=None, alias="decommissionDate")
    warranty_until: date | None = Field(default=None, alias="warrantyUntil")
    passport_url: str | None = Field(default=None, alias="passportUrl")
    notes: str | None = None
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")
    is_decommissioned: bool = Field(alias="isDecommissioned")
    status_history: list[StatusHistoryItem] = Field(
        default_factory=list, alias="statusHistory"
    )
    work_orders: list[WorkOrderShort] = Field(default_factory=list, alias="workOrders")


class EquipmentCreate(_CamelModel):
    """Тело создания оборудования."""

    inventory_number: str = Field(alias="inventoryNumber", min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    model: str | None = Field(default=None, max_length=100)
    serial_number: str | None = Field(default=None, alias="serialNumber", max_length=60)
    manufacturer: str | None = Field(default=None, max_length=120)
    workshop_id: int = Field(alias="workshopId", gt=0)
    commission_date: date = Field(alias="commissionDate")
    start_date: date = Field(alias="startDate")
    status: EquipmentStatus = "В работе"
    criticality: int = Field(default=3, ge=1, le=5)
    warranty_until: date | None = Field(default=None, alias="warrantyUntil")
    passport_url: str | None = Field(default=None, alias="passportUrl", max_length=300)
    notes: str | None = None

    @model_validator(mode="after")
    def _check_dates(self) -> "EquipmentCreate":
        if self.commission_date > self.start_date:
            raise ValueError(
                "Поле 'commissionDate': дата ввода в эксплуатацию "
                "не может быть позже даты начала работы"
            )
        if self.start_date > date.today():
            raise ValueError(
                "Поле 'startDate': дата начала работы не может быть в будущем"
            )
        if self.status == "Выведено из эксплуатации":
            raise ValueError(
                "Поле 'status': для статуса «Выведено из эксплуатации» укажите "
                "дату списания через PATCH /api/equipment/{id}/status"
            )
        return self


class EquipmentUpdate(_CamelModel):
    """Тело изменения оборудования; меняются только переданные поля."""

    inventory_number: str | None = Field(
        default=None, alias="inventoryNumber", min_length=1, max_length=30
    )
    name: str | None = Field(default=None, min_length=1, max_length=150)
    model: str | None = Field(default=None, max_length=100)
    serial_number: str | None = Field(default=None, alias="serialNumber", max_length=60)
    manufacturer: str | None = Field(default=None, max_length=120)
    workshop_id: int | None = Field(default=None, alias="workshopId", gt=0)
    commission_date: date | None = Field(default=None, alias="commissionDate")
    start_date: date | None = Field(default=None, alias="startDate")
    criticality: int | None = Field(default=None, ge=1, le=5)
    warranty_until: date | None = Field(default=None, alias="warrantyUntil")
    passport_url: str | None = Field(default=None, alias="passportUrl", max_length=300)
    notes: str | None = None


class EquipmentStatusUpdate(_CamelModel):
    """Тело смены статуса."""

    status: EquipmentStatus
    reason: str | None = Field(default=None, max_length=500)
    decommission_date: date | None = Field(default=None, alias="decommissionDate")
