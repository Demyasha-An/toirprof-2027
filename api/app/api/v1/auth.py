"""Роутер аутентификации: вход и профиль."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import ApiError
from app.core.security import CurrentUser, create_access_token, verify_password
from app.models import User
from app.schemas.auth import LoginRequest, TokenResponse, UserMe
from app.schemas.common import Envelope
from app.services.users import serialize_me

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/login",
    response_model=Envelope[TokenResponse],
    summary="Вход в систему",
    description="Проверяет email и пароль, возвращает JWT и профиль пользователя.",
)
def login(
    payload: LoginRequest,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[TokenResponse]:
    """Аутентификация по email и паролю."""
    email = payload.email.strip().lower()
    user = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()

    # Одинаковый ответ для «нет пользователя» и «неверный пароль»:
    # не подсказываем, какие email зарегистрированы.
    if user is None or not verify_password(payload.password, user.password_hash):
        raise ApiError(401, "Неверный email или пароль", "INVALID_CREDENTIALS")

    if not user.is_active:
        raise ApiError(403, "Учётная запись деактивирована", "USER_DISABLED")

    token, expires_in = create_access_token(user)
    return Envelope(
        success=True,
        data=TokenResponse(
            accessToken=token,
            tokenType="bearer",
            expiresIn=expires_in,
            user=serialize_me(db, user),
        ),
        message="Вход выполнен",
    )


@router.get(
    "/me",
    response_model=Envelope[UserMe],
    summary="Профиль текущего пользователя",
    description="Требует заголовок Authorization: Bearer <token>.",
)
def me(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[UserMe]:
    """Профиль пользователя из токена."""
    return Envelope(success=True, data=serialize_me(db, user), message="OK")
