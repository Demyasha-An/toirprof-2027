"""Текущая сессия пользователя: токен, профиль, роль, цех.

Данные приходят из ответа ``POST /api/auth/login`` / ``GET /api/auth/me``.
Модуль ничего не проверяет по правам — RBAC выполняет сервер; клиент только
отображает роль и скрывает недоступные действия для удобства.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

ROLE_LABELS = {
    "admin": "Администратор",
    "manager": "Руководитель",
    "engineer": "Инженер",
    "master": "Мастер",
    "crew_member": "Член бригады",
}

#: Роли, которым сервер разрешает запись по оборудованию (для подсказок UI).
EQUIPMENT_WRITE_ROLES = {"admin", "engineer", "master"}

#: Роли из RBAC API (подсказки интерфейса, окончательно решает сервер).
ORDER_WRITE_ROLES = {"admin", "engineer", "master"}
ORDER_CLOSE_ROLES = {"admin", "master"}
CREW_WRITE_ROLES = {"admin"}
MATERIAL_WRITE_ROLES = {"admin", "engineer"}


@dataclass
class SessionUser:
    """Профиль пользователя из API (``UserMe``)."""

    id: int
    email: str
    full_name: str
    role: str
    role_name: str
    workshop_id: int | None = None
    workshop_name: str | None = None
    phone: str | None = None
    crews: list[str] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_api(cls, data: dict[str, Any]) -> SessionUser:
        """Собрать профиль из JSON API, устойчиво к отсутствующим полям."""
        role = str(data.get("role") or "")
        return cls(
            id=int(data.get("id") or 0),
            email=str(data.get("email") or ""),
            full_name=str(data.get("fullName") or data.get("email") or "Пользователь"),
            role=role,
            role_name=str(data.get("roleName") or ROLE_LABELS.get(role, role or "Роль")),
            workshop_id=data.get("workshopId"),
            workshop_name=data.get("workshopName"),
            phone=data.get("phone"),
            crews=list(data.get("crews") or []),
            raw=dict(data),
        )

    @property
    def workshop_label(self) -> str:
        """Название цеха для верхней панели."""
        return self.workshop_name or "Все цеха"

    @property
    def can_write_equipment(self) -> bool:
        """Подсказка для интерфейса: роли с правом записи по оборудованию."""
        return self.role in EQUIPMENT_WRITE_ROLES

    @property
    def can_write_orders(self) -> bool:
        """Роли, которым сервер разрешает создание и ведение заявок."""
        return self.role in ORDER_WRITE_ROLES

    @property
    def can_close_orders(self) -> bool:
        """Закрытие заявки — только admin/master (проверяет сервер)."""
        return self.role in ORDER_CLOSE_ROLES

    @property
    def can_manage_crews(self) -> bool:
        """Состав бригад меняет только admin."""
        return self.role in CREW_WRITE_ROLES

    @property
    def can_manage_materials(self) -> bool:
        """Приход на склад оформляют admin/engineer."""
        return self.role in MATERIAL_WRITE_ROLES

    @property
    def is_admin(self) -> bool:
        return self.role == "admin"


@dataclass
class Session:
    """Активная сессия: токен + профиль + срок действия."""

    access_token: str
    user: SessionUser
    expires_at: datetime
    remember: bool = False

    @classmethod
    def from_login(cls, data: dict[str, Any], *, remember: bool = False) -> Session:
        """Создать сессию из ответа логина (``TokenResponse``)."""
        expires_in = int(data.get("expiresIn") or 0)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=max(expires_in, 0))
        return cls(
            access_token=str(data.get("accessToken") or ""),
            user=SessionUser.from_api(dict(data.get("user") or {})),
            expires_at=expires_at,
            remember=remember,
        )

    @property
    def seconds_left(self) -> int:
        """Сколько секунд осталось до истечения токена."""
        return max(int((self.expires_at - datetime.now(timezone.utc)).total_seconds()), 0)

    def is_expired(self, *, skew_seconds: int = 30) -> bool:
        """Истёк ли токен (с запасом на задержку сети)."""
        return self.seconds_left <= skew_seconds
