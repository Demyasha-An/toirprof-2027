"""RBAC: проверка ролей и ограничение мастера своим цехом."""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import CurrentUser
from app.models import Crew, CrewMember, Equipment, User, WorkOrder

# Наборы ролей по операциям.
EQUIPMENT_WRITE_ROLES = ("admin", "engineer", "master")
REFERENCE_WRITE_ROLES = ("admin", "engineer")
READ_ROLES = ("admin", "manager", "engineer", "master", "crew_member")

# Заявки: создавать может мастер/инженер/админ, назначать и закрывать — мастер
# своего цеха и админ. завершать со списанием — мастер, инженер, админ.
WORK_ORDER_WRITE_ROLES = ("admin", "engineer", "master")
WORK_ORDER_CREW_ROLES = ("admin", "engineer", "master")
WORK_ORDER_CLOSE_ROLES = ("admin", "master")
# Начать/завершить работы может член бригады, но только на назначенной ему
# заявке (assignedTo) или на заявке своей бригады — см. ensure_work_order_executor.
WORK_ORDER_EXECUTE_ROLES = ("admin", "engineer", "master", "crew_member")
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


def ensure_work_order_executor(
    db: Session, user: User, order: WorkOrder
) -> None:
    """Член бригады выполняет работы только на назначенной ему заявке.

    Роли admin/engineer/master проходят без дополнительной проверки (мастер
    ограничен цехом в роутере). ``crew_member`` допускается, если заявка
    назначена лично ему (``assignedTo``) или он входит в назначенную бригаду.
    Иначе — 403 с понятным сообщением, а не молчаливое расширение прав.
    """
    if user.role_code != "crew_member":
        return

    if order.assigned_to is not None and order.assigned_to == user.id:
        return

    if order.crew_id is not None:
        member = db.execute(
            select(CrewMember.id).where(
                CrewMember.crew_id == order.crew_id,
                CrewMember.user_id == user.id,
            )
        ).first()
        if member is not None:
            return

    raise ApiError(
        403,
        "Заявка не назначена вам или вашей бригаде: начать и завершить работы "
        "может только назначенный исполнитель",
        "FORBIDDEN",
    )


def event_workshop_scope(db: Session, user: User) -> frozenset[int] | None:
    """Цеха, события которых разрешено получать пользователю в SSE.

    ``None`` — без ограничения (admin/manager/engineer). Мастер видит только
    свой цех. Член бригады — цеха своих бригад и свой цех, если он задан.
    Пустое множество означает: только события без привязки к цеху.
    """
    if user.role_code in ("admin", "manager", "engineer"):
        return None

    if user.role_code == "master":
        if user.workshop_id is None:
            raise ApiError(
                403, "Мастеру не назначен цех — обратитесь к администратору", "FORBIDDEN"
            )
        return frozenset({user.workshop_id})

    workshop_ids: set[int] = set()
    if user.workshop_id is not None:
        workshop_ids.add(user.workshop_id)

    rows = db.execute(
        select(Crew.workshop_id)
        .join(CrewMember, CrewMember.crew_id == Crew.id)
        .where(
            CrewMember.user_id == user.id,
            Crew.workshop_id.is_not(None),
        )
    ).scalars()
    workshop_ids.update(item for item in rows if item is not None)
    return frozenset(workshop_ids)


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
    "WORK_ORDER_EXECUTE_ROLES",
    "WORK_ORDER_WRITE_ROLES",
    "CurrentUser",
    "Depends",
    "ensure_equipment_access",
    "ensure_work_order_executor",
    "ensure_workshop_access",
    "event_workshop_scope",
    "require_roles",
    "scope_workshop_id",
]
