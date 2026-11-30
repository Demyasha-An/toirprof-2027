"""Схема проверки работоспособности сервиса."""

from __future__ import annotations

from pydantic import BaseModel, Field


class HealthStatus(BaseModel):
    """Ответ GET /api/health."""

    status: str = Field(default="ok", description="Всегда «ok» — иначе сервис не ответил бы")
    service: str = Field(description="Имя службы для мониторинга")
    version: str
    database: str = Field(description="Состояние подключения к БД: ok/error")
