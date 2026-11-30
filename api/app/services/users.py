"""Сборка профиля пользователя для ответов API."""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.security import load_user_crews
from app.models import User
from app.schemas.auth import UserMe


def serialize_me(db: Session, user: User) -> UserMe:
    """Профиль текущего пользователя с ролью, цехом и бригадами."""
    return UserMe(
        id=user.id,
        email=user.email,
        phone=user.phone,
        lastName=user.last_name,
        firstName=user.first_name,
        middleName=user.middle_name,
        fullName=user.full_name,
        role=user.role_code,
        roleName=user.role.name,
        workshopId=user.workshop_id,
        workshopName=user.workshop.name if user.workshop else None,
        isActive=user.is_active,
        crews=load_user_crews(db, user.id),
    )
