"""Схемы отчётов: каталог типов, запрос экспорта, временная ссылка."""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field


class _CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


class ReportParamOut(_CamelModel):
    """Описание параметра отчёта."""

    name: str
    type: str = Field(description="string | date | integer")
    required: bool = False
    description: str | None = None


class ReportTypeOut(_CamelModel):
    """Доступный тип отчёта."""

    code: str
    title: str
    description: str
    file_format: str = Field(alias="format", description="pdf | xlsx")
    content_type: str = Field(alias="contentType")
    params: list[ReportParamOut] = Field(default_factory=list)


class ReportExportParams(_CamelModel):
    """Параметры отчёта: период и, при необходимости, цех."""

    date_from: date = Field(alias="dateFrom", description="Начало периода (включительно)")
    date_to: date = Field(alias="dateTo", description="Окончание периода (включительно)")
    workshop_id: int | None = Field(
        default=None, alias="workshopId", gt=0, description="Цех; пусто — все цеха"
    )

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "example": {
                "dateFrom": "2026-01-01",
                "dateTo": "2026-12-31",
                "workshopId": 1,
            }
        },
    )


class ReportExportRequest(_CamelModel):
    """Запрос экспорта отчёта."""

    report_type: str = Field(
        alias="reportType",
        description="Код типа: workshop-summary | downtime | work-orders | materials",
    )
    params: ReportExportParams

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "example": {
                "reportType": "workshop-summary",
                "params": {"dateFrom": "2026-01-01", "dateTo": "2026-12-31", "workshopId": 1},
            }
        },
    )


class ReportLinkOut(_CamelModel):
    """Результат экспорта: временная ссылка и метаданные файла."""

    url: str = Field(description="Ссылка на скачивание (живёт TTL секунд)")
    token: str = Field(description="Токен скачивания")
    expires_at: datetime = Field(alias="expiresAt")
    file_name: str = Field(alias="fileName")
    content_type: str = Field(alias="contentType")
    size_bytes: int = Field(default=0, alias="sizeBytes")
    ttl_seconds: int = Field(alias="ttlSeconds", description="Время жизни ссылки, с")


__all__ = [
    "ReportExportParams",
    "ReportExportRequest",
    "ReportLinkOut",
    "ReportParamOut",
    "ReportTypeOut",
]
