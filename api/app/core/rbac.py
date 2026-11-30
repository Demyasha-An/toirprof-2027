"""RBAC: проверка ролей и ограничение мастера своим цехом."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends

from app.core.errors import ApiError
from app.core.security import CurrentUser
from app.models import Equipment, User

# Наборы ролей по операциям.
EQUIPMENT_WRITE_ROLES = ("admin", "engineer", "master")
REFERENCE_WRITE_ROLES = ("admin", "engineer")
READ_ROLES = ("admin", "manager", "engineer", "master", "crew_member")

# Заявки: создавать может мастер/инженер/админ, назначать и закрывать — мастер
# своего цеха и админ. завершать со списанием — мастер, инженер, админ.
WORK_ORDER_WRITE_ROLES = ("admin", "engineer", "master")
WORK_ORDER_CREW_ROLES = ("admin", "engineer", "master")
WORK_ORDER_CLOSE_ROLES = ("admin", "master")
# Справочник бригад ведёт админ; материалы — инженер/админ.
CREW_WRITE_ROLES = ("admin",)
MATERIAL_WRITE_ROLES = ("admin", "engineer")
USER_ADMIN_ROLES = ("admin",)


def require_roles(*role_codes: str) -> Callable[..., User]:
    """Фабрика зависимостей: пропускает только перечисленные роли (иначе 403)."""

    allowed = frozenset(role_codes)

    def dependency(user: CurrentUser) -> User:
        if user.role_code not in allowed:
            raise ApiError(
                403,
                f"Недостаточно прав: требуется роль {'/'.join(sorted(allowed))}",
                "FORBIDDEN",
            )
        return user

    return dependency


def ensure_workshop_access(user: User, workshop_id: int | None) -> None:
    """Мастер работает только со своим цехом; остальные роли — без ограничения."""
    if user.role_code != "master":
        return
    if user.workshop_id is None:
        raise ApiError(
            403,
            "Мастеру не назначен цех — обратитесь к администратору",
            "FORBIDDEN",
        )
    if workshop_id is not None and workshop_id != user.workshop_id:
        raise ApiError(403, "Доступ к оборудованию другого цеха запрещён", "FORBIDDEN")


def ensure_equipment_access(user: User, equipment: Equipment) -> None:
    """Проверка доступа мастера к конкретной единице оборудования."""
    ensure_workshop_access(user, equipment.workshop_id)


def scope_workshop_id(user: User, requested_workshop_id: int | None) -> int | None:
    """Возвращает эффективный фильтр по цеху с учётом роли.

    Мастер видит только свой цех: запрос чужого цеха → 403, без фильтра —
    подставляется свой. Остальные роли — без ограничения.
    """
    if user.role_code != "master":
        return requested_workshop_id
    if user.workshop_id is None:
        raise ApiError(
            403, "Мастеру не назначен цех — обратитесь к администратору", "FORBIDDEN"
        )
    if requested_workshop_id is not None and requested_workshop_id != user.workshop_id:
        raise ApiError(403, "Доступ к данным другого цеха запрещён", "FORBIDDEN")
    return user.workshop_id


__all__ = [
    "CREW_WRITE_ROLES",
    "EQUIPMENT_WRITE_ROLES",
    "MATERIAL_WRITE_ROLES",
    "READ_ROLES",
    "REFERENCE_WRITE_ROLES",
    "USER_ADMIN_ROLES",
    "WORK_ORDER_CLOSE_ROLES",
    "WORK_ORDER_CREW_ROLES",
    "WORK_ORDER_WRITE_ROLES",
    "CurrentUser",
    "Depends",
    "ensure_equipment_access",
    "ensure_workshop_access",
    "require_roles",
    "scope_workshop_id",
]
