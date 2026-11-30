"""Схемы видов технического обслуживания."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class MaintenanceTypeOut(_CamelModel):
    """Вид ТО в выдаче API."""

    id: int
    code: str
    name: str
    description: str | None = None
    interval_days: int | None = Field(default=None, alias="intervalDays")
    interval_hours: int | None = Field(default=None, alias="intervalHours")
    planned_duration_hours: float = Field(alias="plannedDurationHours")
    requires_shutdown: bool = Field(alias="requiresShutdown")
    is_active: bool = Field(alias="isActive")
    usage_count: int = Field(default=0, alias="usageCount")


class MaintenanceTypeCreate(_CamelModel):
    """Создание вида ТО."""

    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=120)
    description: str | None = None
    interval_days: int | None = Field(default=None, alias="intervalDays", gt=0)
    interval_hours: int | None = Field(default=None, alias="intervalHours", gt=0)
    planned_duration_hours: Decimal = Field(
        default=Decimal("0"), alias="plannedDurationHours", ge=0
    )
    requires_shutdown: bool = Field(default=True, alias="requiresShutdown")
    is_active: bool = Field(default=True, alias="isActive")


class MaintenanceTypeUpdate(_CamelModel):
    """Изменение вида ТО; меняются только переданные поля."""

    code: str | None = Field(default=None, min_length=1, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    interval_days: int | None = Field(default=None, alias="intervalDays", gt=0)
    interval_hours: int | None = Field(default=None, alias="intervalHours", gt=0)
    planned_duration_hours: Decimal | None = Field(
        default=None, alias="plannedDurationHours", ge=0
    )
    requires_shutdown: bool | None = Field(default=None, alias="requiresShutdown")
    is_active: bool | None = Field(default=None, alias="isActive")
