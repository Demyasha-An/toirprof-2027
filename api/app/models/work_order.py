"""Заявки на ремонт, списание материалов, журнал и счётчик номеров."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Computed,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.crew import Crew
from app.models.equipment import Equipment
from app.models.maintenance_type import MaintenanceType
from app.models.user import User


class WorkOrder(Base):
    """Заявка на ремонт или техническое обслуживание."""

    __tablename__ = "work_orders"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    number: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    order_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="Текущая"
    )
    equipment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("equipment.id"), nullable=False
    )
    maintenance_type_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("maintenance_types.id")
    )
    schedule_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("maintenance_schedule.id", ondelete="SET NULL")
    )
    crew_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crews.id", ondelete="SET NULL")
    )
    created_by: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"), nullable=False)
    assigned_to: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    priority: Mapped[str] = mapped_column(String(20), nullable=False, default="Средний")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="Создана")
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    failure_reason: Mapped[str | None] = mapped_column(Text)
    planned_start: Mapped[date | None] = mapped_column(Date)
    planned_end: Mapped[date | None] = mapped_column(Date)
    actual_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    actual_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    downtime_hours: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    completion_report: Mapped[str | None] = mapped_column(Text)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    equipment: Mapped[Equipment] = relationship(back_populates="work_orders", lazy="joined")
    maintenance_type: Mapped[MaintenanceType | None] = relationship(lazy="joined")
    crew: Mapped[Crew | None] = relationship(lazy="joined")
    assigned_user: Mapped[User | None] = relationship(foreign_keys=[assigned_to], lazy="joined")
    materials: Mapped[list["WorkOrderMaterial"]] = relationship(
        back_populates="work_order",
        cascade="all, delete-orphan",
        order_by="WorkOrderMaterial.id",
    )


class WorkOrderMaterial(Base):
    """Строка списания материала по заявке. ``cost`` — вычисляемая колонка."""

    __tablename__ = "work_order_materials"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    work_order_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("work_orders.id", ondelete="CASCADE"), nullable=False
    )
    material_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("materials.id"), nullable=False
    )
    quantity: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    cost: Mapped[Decimal] = mapped_column(
        Numeric(14, 2), Computed("quantity * unit_price", persisted=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    work_order: Mapped["WorkOrder"] = relationship(back_populates="materials")
    material: Mapped["Material"] = relationship(lazy="joined")


class OperationLog(Base):
    """Журнал операций. Пишется триггерами, приложение только читает."""

    __tablename__ = "operation_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    table_name: Mapped[str] = mapped_column(String(60), nullable=False)
    record_id: Mapped[int | None] = mapped_column(BigInteger)
    operation: Mapped[str] = mapped_column(String(10), nullable=False)
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class WorkOrderCounter(Base):
    """Счётчик номеров заявок по годам."""

    __tablename__ = "work_order_counters"

    year: Mapped[int] = mapped_column(SmallInteger, primary_key=True)
    last_value: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
