"""Оборудование и история его статусов."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    SmallInteger,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.reference import Workshop

if TYPE_CHECKING:
    from app.models.work_order import WorkOrder


class Equipment(Base):
    """Единица оборудования."""

    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    inventory_number: Mapped[str] = mapped_column(
        String(30), nullable=False, unique=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    model: Mapped[str | None] = mapped_column(String(100))
    serial_number: Mapped[str | None] = mapped_column(String(60))
    manufacturer: Mapped[str | None] = mapped_column(String(120))
    workshop_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("workshops.id"), nullable=False
    )
    commission_date: Mapped[date] = mapped_column(Date, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    decommission_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="В работе")
    criticality: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=3)
    warranty_until: Mapped[date | None] = mapped_column(Date)
    passport_url: Mapped[str | None] = mapped_column(String(300))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )

    workshop: Mapped[Workshop] = relationship(lazy="joined")
    history: Mapped[list["EquipmentStatusHistory"]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan"
    )
    work_orders: Mapped[list["WorkOrder"]] = relationship(back_populates="equipment")

    @property
    def is_decommissioned(self) -> bool:
        """Признак вывода из эксплуатации."""
        return self.status == "Выведено из эксплуатации"


class EquipmentStatusHistory(Base):
    """История смены статусов. Заполняется триггером БД."""

    __tablename__ = "equipment_status_history"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    equipment_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("equipment.id", ondelete="CASCADE"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    changed_by: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="SET NULL")
    )
    reason: Mapped[str | None] = mapped_column(Text)

    equipment: Mapped[Equipment] = relationship(back_populates="history")
