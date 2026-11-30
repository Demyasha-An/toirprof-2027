"""График планового ТО."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.equipment import Equipment
from app.models.maintenance_type import MaintenanceType

if TYPE_CHECKING:
    from app.models.crew import Crew


class MaintenanceSchedule(Base):
    """Запись графика планового обслуживания."""

    __tablename__ = "maintenance_schedule"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False
    )
    maintenance_type_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("maintenance_types.id"), nullable=False
    )
    planned_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(30), nullable=False, default="Запланировано"
    )
    crew_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("crews.id", ondelete="SET NULL")
    )
    completed_date: Mapped[date | None] = mapped_column(Date)
    work_order_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("work_orders.id", ondelete="SET NULL")
    )
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    equipment: Mapped[Equipment] = relationship()
    maintenance_type: Mapped[MaintenanceType] = relationship()
    crew: Mapped["Crew | None"] = relationship(lazy="joined")
