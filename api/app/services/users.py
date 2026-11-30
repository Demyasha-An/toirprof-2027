"""Сборка профиля пользователя и регистрация."""

from __future__ import annotations

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import hash_password, load_user_crews
from app.models import Role, User, Workshop
from app.schemas.auth import RegisterRequest, UserMe

DEFAULT_REGISTER_ROLE = "crew_member"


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


def register_user(db: Session, payload: RegisterRequest) -> User:
    """Самостоятельная регистрация: роль ``crew_member``, счёт активен.

    Дубли email/телефона проверяются заранее (409 с понятным сообщением);
    уникальные индексы БД остаются последней линией защиты.
    """
    email = payload.email.strip().lower()
    phone = payload.phone.strip()

    existing = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()
    if existing is not None:
        raise ApiError(409, "Пользователь с таким email уже существует", "CONFLICT")

    existing_phone = db.execute(
        select(User).where(User.phone == phone)
    ).scalar_one_or_none()
    if existing_phone is not None:
        raise ApiError(409, "Пользователь с таким телефоном уже существует", "CONFLICT")

    if payload.workshop_id is not None and db.get(Workshop, payload.workshop_id) is None:
        raise ApiError(400, "Поле 'workshopId': цех не найден", "VALIDATION_ERROR")

    role = db.execute(
        select(Role).where(Role.code == DEFAULT_REGISTER_ROLE)
    ).scalar_one_or_none()
    if role is None:
        raise ApiError(
            500,
            "Роль crew_member не найдена в справочнике — обратитесь к администратору",
            "CONFIGURATION_ERROR",
        )

    user = User(
        email=email,
        phone=phone,
        last_name=payload.last_name.strip(),
        first_name=payload.first_name.strip(),
        middle_name=payload.middle_name.strip() if payload.middle_name else None,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        workshop_id=payload.workshop_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


__all__ = ["DEFAULT_REGISTER_ROLE", "register_user", "serialize_me"]
