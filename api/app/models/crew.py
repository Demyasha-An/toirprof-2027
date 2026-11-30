"""Ремонтные бригады и их состав."""

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import BigInteger, Boolean, Date, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base
from app.models.reference import Workshop

if TYPE_CHECKING:
    from app.models.user import User


class Crew(Base):
    """Ремонтная бригада."""

    __tablename__ = "crews"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    specialty: Mapped[str | None] = mapped_column(String(80))
    workshop_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("workshops.id", ondelete="SET NULL")
    )
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    workshop: Mapped[Workshop | None] = relationship(lazy="joined")
    members: Mapped[list["CrewMember"]] = relationship(
        back_populates="crew", cascade="all, delete-orphan"
    )


class CrewMember(Base):
    """Состав бригады."""

    __tablename__ = "crew_members"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    crew_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("crews.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    joined_at: Mapped[date] = mapped_column(
        Date, nullable=False, server_default=func.current_date()
    )

    crew: Mapped[Crew] = relationship(back_populates="members")
    user: Mapped["User"] = relationship(lazy="joined")
