"""Безопасность: bcrypt, JWT, текущий пользователь."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Annotated

import bcrypt
import jwt
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.errors import ApiError
from app.models import Crew, CrewMember, User

bearer_scheme = HTTPBearer(auto_error=False, description="JWT из POST /api/auth/login")

_TOKEN_TYPE = "bearer"


def hash_password(password: str) -> str:
    """Возвращает bcrypt-хеш пароля."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=11)).decode()


def verify_password(password: str, password_hash: str) -> bool:
    """Проверяет пароль; повреждённый хеш считается неверным, а не падением."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except (ValueError, TypeError):
        return False


def create_access_token(user: User) -> tuple[str, int]:
    """Создаёт JWT и возвращает пару (токен, время жизни в секундах)."""
    expires_in = settings.jwt_ttl_minutes * 60
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role_code,
        "workshop_id": user.workshop_id,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=expires_in)).timestamp()),
    }
    token = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return token, expires_in


def decode_token(token: str) -> dict:
    """Декодирует и проверяет подпись/срок токена."""
    try:
        return jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(
            401, "Срок действия токена истёк — войдите заново", "TOKEN_EXPIRED"
        ) from exc
    except jwt.InvalidTokenError as exc:
        raise ApiError(401, "Некорректный токен авторизации", "INVALID_TOKEN") from exc


def _load_user(db: Session, user_id: int) -> User | None:
    return db.execute(select(User).where(User.id == user_id)).scalar_one_or_none()


def load_user_from_token(db: Session, token: str) -> User:
    """Пользователь по «сырому» токену (для SSE через query-параметр).

    EventSource в браузере не умеет заголовок ``Authorization``, поэтому
    поток дополнительно принимает ``?token=...``.
    """
    payload = decode_token(token)
    subject = payload.get("sub")
    if subject is None:
        raise ApiError(401, "В токене отсутствует идентификатор пользователя", "INVALID_TOKEN")
    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise ApiError(401, "Некорректный токен авторизации", "INVALID_TOKEN") from exc
    user = _load_user(db, user_id)
    if user is None:
        raise ApiError(401, "Пользователь из токена не найден", "UNAUTHORIZED")
    if not user.is_active:
        raise ApiError(403, "Учётная запись деактивирована", "USER_DISABLED")
    return user


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[Session, Depends(get_db)],
) -> User:
    """Зависимость: пользователь по Bearer-токену (401 при любой проблеме)."""
    if credentials is None or not credentials.credentials:
        raise ApiError(401, "Требуется авторизация: передайте Bearer-токен", "UNAUTHORIZED")

    payload = decode_token(credentials.credentials)
    subject = payload.get("sub")
    if subject is None:
        raise ApiError(401, "В токене отсутствует идентификатор пользователя", "INVALID_TOKEN")

    try:
        user_id = int(subject)
    except (TypeError, ValueError) as exc:
        raise ApiError(401, "Некорректный токен авторизации", "INVALID_TOKEN") from exc

    user = _load_user(db, user_id)
    if user is None:
        raise ApiError(401, "Пользователь из токена не найден", "UNAUTHORIZED")
    if not user.is_active:
        raise ApiError(403, "Учётная запись деактивирована", "USER_DISABLED")

    # Триггеры аудита читают автора изменения из параметра сессии.
    db.execute(text("SELECT set_config('app.user_id', :uid, true)"), {"uid": str(user.id)})
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def load_user_crews(db: Session, user_id: int) -> list[str]:
    """Названия бригад, в которые входит пользователь."""
    rows = db.execute(
        select(Crew.name)
        .join(CrewMember, CrewMember.crew_id == Crew.id)
        .where(CrewMember.user_id == user_id)
        .order_by(Crew.name)
    ).scalars()
    return list(rows)
