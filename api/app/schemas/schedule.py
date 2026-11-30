"""Схемы графика планового ТО."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

SCHEDULE_STATUSES: tuple[str, ...] = (
    "Запланировано",
    "Назначено",
    "Выполняется",
    "Выполнено",
    "Отменено",
    "Просрочено",
)

# Статусы, при которых запись ещё считается «активной» (и не выполнена/отменена).
ACTIVE_SCHEDULE_STATUSES: tuple[str, ...] = (
    "Запланировано",
    "Назначено",
    "Выполняется",
    "Просрочено",
)


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class ScheduleOut(_CamelModel):
    """Запись графика ТО."""

    id: int
    equipment_id: int = Field(alias="equipmentId")
    equipment_name: str | None = Field(default=None, alias="equipmentName")
    inventory_number: str | None = Field(default=None, alias="inventoryNumber")
    workshop_id: int | None = Field(default=None, alias="workshopId")
    workshop_name: str | None = Field(default=None, alias="workshopName")
    maintenance_type_id: int = Field(alias="maintenanceTypeId")
    maintenance_type_name: str | None = Field(default=None, alias="maintenanceTypeName")
    interval_days: int | None = Field(default=None, alias="intervalDays")
    planned_date: date = Field(alias="plannedDate")
    status: str
    crew_id: int | None = Field(default=None, alias="crewId")
    crew_name: str | None = Field(default=None, alias="crewName")
    completed_date: date | None = Field(default=None, alias="completedDate")
    work_order_id: int | None = Field(default=None, alias="workOrderId")
    work_order_number: str | None = Field(default=None, alias="workOrderNumber")
    notes: str | None = None
    is_overdue: bool = Field(default=False, alias="isOverdue")
    days_left: int | None = Field(
        default=None,
        alias="daysLeft",
        description="Дней до плановой даты; отрицательное — просрочено",
    )
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class ScheduleCreate(_CamelModel):
    """Создание записи графика."""

    equipment_id: int = Field(alias="equipmentId", gt=0)
    maintenance_type_id: int = Field(alias="maintenanceTypeId", gt=0)
    planned_date: date = Field(alias="plannedDate")
    status: str = "Запланировано"
    crew_id: int | None = Field(default=None, alias="crewId")
    notes: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def _check_status(self) -> "ScheduleCreate":
        if self.status not in SCHEDULE_STATUSES:
            raise ValueError(
                "Поле 'status': недопустимый статус; допустимые: "
                + ", ".join(SCHEDULE_STATUSES)
            )
        if self.status == "Выполнено":
            raise ValueError(
                "Поле 'status': для статуса «Выполнено» нужна дата выполнения — "
                "используйте POST /api/maintenance-schedule/{id}/complete"
            )
        return self


class ScheduleUpdate(_CamelModel):
    """Изменение записи графика (меняются только переданные поля)."""

    equipment_id: int | None = Field(default=None, alias="equipmentId", gt=0)
    maintenance_type_id: int | None = Field(
        default=None, alias="maintenanceTypeId", gt=0
    )
    planned_date: date | None = Field(default=None, alias="plannedDate")
    crew_id: int | None = Field(default=None, alias="crewId")
    notes: str | None = Field(default=None, max_length=500)


class ScheduleStatusUpdate(_CamelModel):
    """Смена статуса записи графика."""

    status: str
    completed_date: date | None = Field(default=None, alias="completedDate")

    @model_validator(mode="after")
    def _check(self) -> "ScheduleStatusUpdate":
        if self.status not in SCHEDULE_STATUSES:
            raise ValueError(
                "Поле 'status': недопустимый статус; допустимые: "
                + ", ".join(SCHEDULE_STATUSES)
            )
        if self.status == "Выполнено" and self.completed_date is None:
            raise ValueError(
                "Поле 'completedDate': для статуса «Выполнено» укажите дату выполнения"
            )
        return self


class ScheduleComplete(_CamelModel):
    """Отметка о выполнении записи графика."""

    completed_date: date | None = Field(default=None, alias="completedDate")
    notes: str | None = Field(default=None, max_length=500)
