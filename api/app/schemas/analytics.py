"""Схемы аналитики и дашборда."""

from __future__ import annotations

from datetime import date

from pydantic import BaseModel, ConfigDict, Field


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class ValueSlice(_CamelModel):
    """Простой срез «подпись — число»."""

    label: str
    value: float
    percent: float | None = Field(default=None, description="Доля от общего, %")


class NamedSlice(_CamelModel):
    """Срез с идентификатором (цех, статус и т.п.)."""

    id: int | None = None
    label: str
    value: float
    percent: float | None = None


class TrendPoint(_CamelModel):
    """Точка тренда по дате."""

    period: str = Field(description="ISO-дата начала интервала (YYYY-MM-DD)")
    created: int = Field(description="Создано заявок")
    completed: int = Field(description="Выполнено/закрыто заявок")


class DashboardSummary(_CamelModel):
    """Сводка для дашборда."""

    period_from: date = Field(alias="periodFrom")
    period_to: date = Field(alias="periodTo")
    total_equipment: int = Field(alias="totalEquipment")
    in_repair: int = Field(alias="inRepair")
    in_idle: int = Field(alias="inIdle")
    active_orders: int = Field(alias="activeOrders")
    orders_today: int = Field(alias="ordersToday")
    completed_last_30d: int = Field(alias="completedLast30d")
    average_completion_hours: float = Field(alias="averageCompletionHours")
    downtime_hours_30d: float = Field(alias="downtimeHours30d")
    maintenance_plan_percent: float = Field(alias="maintenancePlanPercent")
    emergency_share: float = Field(alias="emergencyShare")
    total_material_cost: float = Field(alias="totalMaterialCost")
    by_status: list[NamedSlice] = Field(default_factory=list, alias="byStatus")
    by_workshop: list[NamedSlice] = Field(default_factory=list, alias="byWorkshop")
    by_priority: list[NamedSlice] = Field(default_factory=list, alias="byPriority")
    by_order_type: list[NamedSlice] = Field(default_factory=list, alias="byOrderType")


class AnalyticsReport(_CamelModel):
    """Аналитический отчёт."""

    period_from: date = Field(alias="periodFrom")
    period_to: date = Field(alias="periodTo")
    granularity: str = Field(description="day | week | month")
    equipment_by_status: list[NamedSlice] = Field(
        default_factory=list, alias="equipmentByStatus"
    )
    orders_by_workshop: list[NamedSlice] = Field(
        default_factory=list, alias="ordersByWorkshop"
    )
    orders_by_type: list[NamedSlice] = Field(default_factory=list, alias="ordersByType")
    orders_by_priority: list[NamedSlice] = Field(
        default_factory=list, alias="ordersByPriority"
    )
    trend: list[TrendPoint] = Field(default_factory=list)


class DowntimePoint(_CamelModel):
    """Точка временного ряда простоев."""

    period: str
    downtime_hours: float = Field(alias="downtimeHours")
    orders: int


class EquipmentDowntimeSlice(_CamelModel):
    """Топ оборудования по простоям."""

    equipment_id: int = Field(alias="equipmentId")
    inventory_number: str = Field(alias="inventoryNumber")
    name: str
    workshop_name: str | None = Field(default=None, alias="workshopName")
    orders_count: int = Field(alias="ordersCount")
    total_downtime_hours: float = Field(alias="totalDowntimeHours")
    share_percent: float = Field(alias="sharePercent")


class DowntimeReport(_CamelModel):
    """Динамика простоев и топ-5 оборудования."""

    period_from: date = Field(alias="periodFrom")
    period_to: date = Field(alias="periodTo")
    granularity: str
    timeline: list[DowntimePoint] = Field(default_factory=list)
    top_equipment: list[EquipmentDowntimeSlice] = Field(
        default_factory=list, alias="topEquipment"
    )


class CrewEfficiency(_CamelModel):
    """Строка рейтинга бригад."""

    crew_id: int = Field(alias="crewId")
    code: str
    name: str
    assigned: int
    completed: int
    in_time: int = Field(alias="inTime")
    average_completion_hours: float = Field(alias="averageCompletionHours")
    total_downtime_hours: float = Field(alias="totalDowntimeHours")
    total_material_cost: float = Field(alias="totalMaterialCost")
    rating: float


class CrewRatingReport(_CamelModel):
    """Рейтинг бригад за период."""

    period_from: date = Field(alias="periodFrom")
    period_to: date = Field(alias="periodTo")
    crews: list[CrewEfficiency] = Field(default_factory=list)
