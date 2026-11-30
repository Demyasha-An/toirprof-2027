"""Схемы заявок: список, карточка, создание, правка, переходы, материалы, стоимость."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

OrderType = Literal["Плановая", "Аварийная", "Текущая"]
Priority = Literal["Низкий", "Средний", "Высокий", "Критический"]
WorkOrderStatus = Literal[
    "Создана",
    "Назначена",
    "В работе",
    "Ожидает материалов",
    "Выполнена",
    "Закрыта",
    "Отменена",
]

ORDER_TYPES: tuple[str, ...] = ("Плановая", "Аварийная", "Текущая")
PRIORITIES: tuple[str, ...] = ("Низкий", "Средний", "Высокий", "Критический")
WORK_ORDER_STATUSES: tuple[str, ...] = (
    "Создана",
    "Назначена",
    "В работе",
    "Ожидает материалов",
    "Выполнена",
    "Закрыта",
    "Отменена",
)

ACTIVE_STATUSES: tuple[str, ...] = (
    "Создана",
    "Назначена",
    "В работе",
    "Ожидает материалов",
)


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class WorkOrderListOut(_CamelModel):
    """Элемент списка заявок."""

    id: int
    number: str
    order_type: str = Field(alias="orderType")
    title: str
    status: str
    priority: str
    equipment_id: int = Field(alias="equipmentId")
    equipment_name: str | None = Field(default=None, alias="equipmentName")
    inventory_number: str | None = Field(default=None, alias="inventoryNumber")
    workshop_id: int | None = Field(default=None, alias="workshopId")
    workshop_name: str | None = Field(default=None, alias="workshopName")
    crew_id: int | None = Field(default=None, alias="crewId")
    crew_name: str | None = Field(default=None, alias="crewName")
    maintenance_type_id: int | None = Field(default=None, alias="maintenanceTypeId")
    maintenance_type_name: str | None = Field(default=None, alias="maintenanceTypeName")
    planned_start: date | None = Field(default=None, alias="plannedStart")
    planned_end: date | None = Field(default=None, alias="plannedEnd")
    actual_start: datetime | None = Field(default=None, alias="actualStart")
    actual_end: datetime | None = Field(default=None, alias="actualEnd")
    downtime_hours: float | None = Field(default=None, alias="downtimeHours")
    created_at: datetime = Field(alias="createdAt")


class WorkOrderMaterialOut(_CamelModel):
    """Строка списания материала по заявке."""

    id: int
    material_id: int = Field(alias="materialId")
    sku: str | None = None
    material_name: str | None = Field(default=None, alias="materialName")
    unit: str | None = None
    quantity: float
    unit_price: float = Field(alias="unitPrice")
    cost: float
    created_at: datetime = Field(alias="createdAt")


class WorkOrderTimelineItem(_CamelModel):
    """Событие таймлайна заявки из operation_log."""

    id: int
    operation: str
    created_at: datetime = Field(alias="createdAt")
    user_id: int | None = Field(default=None, alias="userId")
    user_name: str | None = Field(default=None, alias="userName")
    from_status: str | None = Field(default=None, alias="fromStatus")
    to_status: str | None = Field(default=None, alias="toStatus")
    summary: str | None = None


class WorkOrderDetail(WorkOrderListOut):
    """Карточка заявки: заявка, оборудование, бригада, материалы, таймлайн."""

    equipment_model: str | None = Field(default=None, alias="equipmentModel")
    description: str | None = None
    failure_reason: str | None = Field(default=None, alias="failureReason")
    completion_report: str | None = Field(default=None, alias="completionReport")
    schedule_id: int | None = Field(default=None, alias="scheduleId")
    created_by: int = Field(alias="createdBy")
    created_by_name: str | None = Field(default=None, alias="createdByName")
    assigned_to: int | None = Field(default=None, alias="assignedTo")
    assigned_to_name: str | None = Field(default=None, alias="assignedToName")
    closed_at: datetime | None = Field(default=None, alias="closedAt")
    updated_at: datetime = Field(alias="updatedAt")
    materials: list[WorkOrderMaterialOut] = Field(default_factory=list)
    timeline: list[WorkOrderTimelineItem] = Field(default_factory=list)
    material_cost: float = Field(default=0.0, alias="materialCost")


class WorkOrderCreate(_CamelModel):
    """Создание заявки."""

    order_type: OrderType = Field(default="Текущая", alias="orderType")
    priority: Priority = "Средний"
    equipment_id: int = Field(alias="equipmentId", gt=0)
    maintenance_type_id: int | None = Field(default=None, alias="maintenanceTypeId")
    schedule_id: int | None = Field(default=None, alias="scheduleId")
    crew_id: int | None = Field(default=None, alias="crewId")
    assigned_to: int | None = Field(default=None, alias="assignedTo")
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    failure_reason: str | None = Field(default=None, alias="failureReason", max_length=2000)
    planned_start: date | None = Field(default=None, alias="plannedStart")
    planned_end: date | None = Field(default=None, alias="plannedEnd")

    @model_validator(mode="after")
    def _check(self) -> "WorkOrderCreate":
        if self.order_type == "Аварийная" and not (self.failure_reason or "").strip():
            raise ValueError(
                "Поле 'failureReason': для аварийной заявки обязательно указывается "
                "причина отказа"
            )
        if (
            self.planned_start is not None
            and self.planned_end is not None
            and self.planned_end <= self.planned_start
        ):
            raise ValueError(
                "Поле 'plannedEnd': плановое окончание должно быть позже планового начала"
            )
        return self


class WorkOrderUpdate(_CamelModel):
    """Изменение заявки (только переданные поля)."""

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    priority: Priority | None = None
    order_type: OrderType | None = Field(default=None, alias="orderType")
    maintenance_type_id: int | None = Field(default=None, alias="maintenanceTypeId")
    assigned_to: int | None = Field(default=None, alias="assignedTo")
    failure_reason: str | None = Field(default=None, alias="failureReason", max_length=2000)
    planned_start: date | None = Field(default=None, alias="plannedStart")
    planned_end: date | None = Field(default=None, alias="plannedEnd")


class WorkOrderStatusUpdate(_CamelModel):
    """Перевод заявки в статус по матрице переходов."""

    status: WorkOrderStatus
    reason: str | None = Field(default=None, max_length=500)


class AssignCrewRequest(_CamelModel):
    """Назначение бригады на заявку."""

    crew_id: int = Field(alias="crewId", gt=0)
    assigned_to: int | None = Field(default=None, alias="assignedTo")


class MaterialUsageItem(_CamelModel):
    """Позиция списания материала при завершении заявки."""

    material_id: int = Field(alias="materialId", gt=0)
    quantity: Decimal = Field(gt=0)


class WorkOrderComplete(_CamelModel):
    """Завершение заявки: факт-окончание, отчёт, список списаний."""

    actual_end: datetime | None = Field(default=None, alias="actualEnd")
    completion_report: str = Field(alias="completionReport", min_length=1, max_length=2000)
    materials: list[MaterialUsageItem] = Field(default_factory=list)


class WorkOrderClose(_CamelModel):
    """Закрытие заявки."""

    comment: str | None = Field(default=None, max_length=500)


class WorkOrderCost(_CamelModel):
    """Стоимость материалов по заявке."""

    work_order_id: int = Field(alias="workOrderId")
    number: str
    total_cost: float = Field(alias="totalCost")
    items_count: int = Field(alias="itemsCount")
    breakdown: list[WorkOrderMaterialOut] = Field(default_factory=list)
