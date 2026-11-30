"""Бизнес-логика справочников: цеха, роли, материалы, бригады, пользователи."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.core.security import hash_password, load_user_crews
from app.models import (
    Crew,
    CrewMember,
    Material,
    Role,
    User,
    WorkOrder,
    WorkOrderMaterial,
    Workshop,
)
from app.schemas.references import (
    CrewCreate,
    CrewDetail,
    CrewMemberOut,
    CrewShortOut,
    CrewUpdate,
    MaterialCreate,
    MaterialOut,
    MaterialShortageOut,
    MaterialUpdate,
    RoleOut,
    SelectItem,
    UserCreate,
    UserOut,
    UserUpdate,
    WorkshopOut,
)

ACTIVE_ORDER_STATUSES = ("Создана", "Назначена", "В работе", "Ожидает материалов")


# ---------------------------------------------------------------------------
# Цеха и роли
# ---------------------------------------------------------------------------


def list_workshops(db: Session) -> list[WorkshopOut]:
    """Список цехов по коду."""
    rows = db.execute(select(Workshop).order_by(Workshop.code)).scalars().all()
    return [WorkshopOut.model_validate(item) for item in rows]


def list_roles(db: Session) -> list[RoleOut]:
    """Список ролей."""
    rows = db.execute(select(Role).order_by(Role.id)).scalars().all()
    return [RoleOut.model_validate(item) for item in rows]


# ---------------------------------------------------------------------------
# Материалы
# ---------------------------------------------------------------------------


def _written_off(db: Session, material_id: int) -> Decimal:
    """Суммарное списание материала по всем заявкам."""
    total = db.execute(
        select(func.coalesce(func.sum(WorkOrderMaterial.quantity), 0)).where(
            WorkOrderMaterial.material_id == material_id
        )
    ).scalar_one()
    return Decimal(total or 0)


def serialize_material(db: Session, item: Material) -> MaterialOut:
    """Схема материала с признаком дефицита и суммой списаний."""
    return MaterialOut(
        id=item.id,
        sku=item.sku,
        name=item.name,
        unit=item.unit,
        stock=float(item.stock),
        minStock=float(item.min_stock),
        location=item.location,
        price=float(item.price),
        supplier=item.supplier,
        isActive=item.is_active,
        isShortage=item.stock <= item.min_stock,
        totalWrittenOff=float(_written_off(db, item.id)),
        createdAt=item.created_at,
        updatedAt=item.updated_at,
    )


def list_materials(
    db: Session,
    *,
    search: str | None,
    include_inactive: bool,
    only_shortage: bool,
    page: int,
    page_size: int,
) -> tuple[list[MaterialOut], int]:
    """Список материалов с поиском, пагинацией и фильтрами."""
    stmt = select(Material)
    count_stmt = select(func.count()).select_from(Material)
    conditions = []
    if not include_inactive:
        conditions.append(Material.is_active.is_(True))
    if only_shortage:
        conditions.append(Material.stock <= Material.min_stock)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                Material.sku.ilike(pattern),
                Material.name.ilike(pattern),
                Material.supplier.ilike(pattern),
            )
        )
    for condition in conditions:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = db.execute(count_stmt).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(Material.sku)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [serialize_material(db, item) for item in rows], total


def get_material(db: Session, material_id: int) -> Material:
    """Материал по id или 404."""
    item = db.get(Material, material_id)
    if item is None:
        raise ApiError(404, "Материал не найден", "NOT_FOUND")
    return item


def create_material(db: Session, payload: MaterialCreate) -> Material:
    """Создаёт складскую позицию."""
    item = Material(
        sku=payload.sku.strip(),
        name=payload.name.strip(),
        unit=payload.unit.strip(),
        stock=payload.stock,
        min_stock=payload.min_stock,
        location=payload.location,
        price=payload.price,
        supplier=payload.supplier,
        is_active=payload.is_active,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_material(db: Session, item: Material, payload: MaterialUpdate) -> Material:
    """Обновляет материал; остаток правится только через поступление."""
    data = payload.model_dump(exclude_unset=True)
    for field, value in data.items():
        if field in {"sku", "name", "unit"} and isinstance(value, str):
            value = value.strip()
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


def delete_material(db: Session, item: Material) -> None:
    """Удаляет материал, если он не списывался по заявкам."""
    used = db.execute(
        select(func.count())
        .select_from(WorkOrderMaterial)
        .where(WorkOrderMaterial.material_id == item.id)
    ).scalar_one()
    if used:
        raise ApiError(
            409,
            "Невозможно удалить материал: он использован в заявках "
            f"({used} списаний). Деактивируйте его вместо удаления",
            "CONFLICT",
        )
    db.delete(item)
    db.commit()


def receive_material(db: Session, item: Material, quantity: Decimal) -> Material:
    """Поступление на склад: увеличивает остаток."""
    if quantity <= 0:
        raise ApiError(
            400,
            "Поле 'quantity': количество поступления должно быть больше нуля",
            "VALIDATION_ERROR",
        )
    item.stock = item.stock + quantity
    db.commit()
    db.refresh(item)
    return item


def list_shortages(db: Session) -> list[MaterialShortageOut]:
    """Позиции с остатком не выше минимального."""
    rows = (
        db.execute(
            select(Material)
            .where(Material.is_active.is_(True), Material.stock <= Material.min_stock)
            .order_by((Material.min_stock - Material.stock).desc())
        )
        .scalars()
        .all()
    )
    return [
        MaterialShortageOut(
            id=item.id,
            sku=item.sku,
            name=item.name,
            unit=item.unit,
            stock=float(item.stock),
            minStock=float(item.min_stock),
            deficit=float(item.min_stock - item.stock),
            location=item.location,
        )
        for item in rows
    ]


def materials_select(db: Session, search: str | None) -> list[SelectItem]:
    """Лёгкий список материалов для выпадающего списка."""
    stmt = select(Material).where(Material.is_active.is_(True))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(Material.sku.ilike(pattern), Material.name.ilike(pattern))
        )
    rows = db.execute(stmt.order_by(Material.sku).limit(500)).scalars().all()
    return [
        SelectItem(id=item.id, label=f"{item.sku} — {item.name}", extra=item.unit)
        for item in rows
    ]


# ---------------------------------------------------------------------------
# Бригады
# ---------------------------------------------------------------------------


def _crew_members(db: Session, crew_id: int) -> list[CrewMemberOut]:
    rows = (
        db.execute(
            select(CrewMember)
            .where(CrewMember.crew_id == crew_id)
            .order_by(CrewMember.joined_at, CrewMember.id)
        )
        .scalars()
        .all()
    )
    return [
        CrewMemberOut(
            userId=row.user.id,
            fullName=row.user.full_name,
            email=row.user.email,
            role=row.user.role_code,
            joinedAt=row.joined_at,
        )
        for row in rows
    ]


def _crew_short(db: Session, crew: Crew) -> CrewShortOut:
    member_count = db.execute(
        select(func.count()).select_from(CrewMember).where(CrewMember.crew_id == crew.id)
    ).scalar_one()
    return CrewShortOut(
        id=crew.id,
        code=crew.code,
        name=crew.name,
        specialty=crew.specialty,
        workshopId=crew.workshop_id,
        workshopName=crew.workshop.name if crew.workshop else None,
        isActive=crew.is_active,
        memberCount=member_count,
    )


def crew_detail(db: Session, crew: Crew) -> CrewDetail:
    """Карточка бригады: состав, активные заявки, загруженность, рейтинг."""
    base = _crew_short(db, crew)

    active = db.execute(
        select(func.count())
        .select_from(WorkOrder)
        .where(WorkOrder.crew_id == crew.id, WorkOrder.status.in_(ACTIVE_ORDER_STATUSES))
    ).scalar_one()
    in_progress = db.execute(
        select(func.count())
        .select_from(WorkOrder)
        .where(WorkOrder.crew_id == crew.id, WorkOrder.status == "В работе")
    ).scalar_one()
    completed = db.execute(
        select(func.count())
        .select_from(WorkOrder)
        .where(
            WorkOrder.crew_id == crew.id,
            WorkOrder.status.in_(("Выполнена", "Закрыта")),
        )
    ).scalar_one()
    downtime = db.execute(
        select(func.coalesce(func.sum(WorkOrder.downtime_hours), 0)).where(
            WorkOrder.crew_id == crew.id
        )
    ).scalar_one()
    total_active = db.execute(
        select(func.count())
        .select_from(WorkOrder)
        .where(WorkOrder.status.in_(ACTIVE_ORDER_STATUSES))
    ).scalar_one()

    workload = (active / total_active * 100.0) if total_active else 0.0
    # Простой на завершённую заявку — чем меньше, тем выше рейтинг (0..5).
    avg_downtime = float(downtime) / completed if completed else 0.0
    rating = max(0.0, min(5.0, 5.0 - avg_downtime / 24.0))

    return CrewDetail(
        **base.model_dump(),
        members=_crew_members(db, crew.id),
        activeOrders=active,
        inProgressOrders=in_progress,
        completedOrders=completed,
        totalDowntimeHours=round(float(downtime), 2),
        workloadPercent=round(workload, 2),
        rating=round(rating, 2) if completed else None,
    )


def list_crews(
    db: Session,
    *,
    workshop_id: int | None,
    search: str | None,
    include_inactive: bool,
    page: int,
    page_size: int,
) -> tuple[list[CrewShortOut], int]:
    """Список бригад с фильтрами и пагинацией."""
    stmt = select(Crew)
    count_stmt = select(func.count()).select_from(Crew)
    conditions = []
    if workshop_id is not None:
        conditions.append(Crew.workshop_id == workshop_id)
    if not include_inactive:
        conditions.append(Crew.is_active.is_(True))
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(or_(Crew.code.ilike(pattern), Crew.name.ilike(pattern)))
    for condition in conditions:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = db.execute(count_stmt).scalar_one()
    rows = (
        db.execute(stmt.order_by(Crew.code).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )
    return [_crew_short(db, item) for item in rows], total


def get_crew(db: Session, crew_id: int) -> Crew:
    """Бригада по id или 404."""
    item = db.get(Crew, crew_id)
    if item is None:
        raise ApiError(404, "Бригада не найдена", "NOT_FOUND")
    return item


def create_crew(db: Session, payload: CrewCreate) -> Crew:
    """Создаёт бригаду."""
    _ensure_workshop_exists(db, payload.workshop_id)
    item = Crew(
        code=payload.code.strip(),
        name=payload.name.strip(),
        specialty=payload.specialty.strip() if payload.specialty else None,
        workshop_id=payload.workshop_id,
        is_active=payload.is_active,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_crew(db: Session, item: Crew, payload: CrewUpdate) -> Crew:
    """Обновляет бригаду."""
    data = payload.model_dump(exclude_unset=True)
    if "workshop_id" in data:
        _ensure_workshop_exists(db, data["workshop_id"])
    for field, value in data.items():
        if field in {"code", "name", "specialty"} and isinstance(value, str):
            value = value.strip()
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


def delete_crew(db: Session, item: Crew) -> None:
    """Удаляет бригаду, если на ней нет заявок."""
    orders = db.execute(
        select(func.count()).select_from(WorkOrder).where(WorkOrder.crew_id == item.id)
    ).scalar_one()
    if orders:
        raise ApiError(
            409,
            f"Невозможно удалить бригаду: на ней {orders} заявок. "
            "Деактивируйте её вместо удаления",
            "CONFLICT",
        )
    db.delete(item)
    db.commit()


def add_crew_member(db: Session, crew: Crew, user_id: int) -> CrewMember:
    """Добавляет пользователя в бригаду."""
    user = db.get(User, user_id)
    if user is None:
        raise ApiError(404, "Пользователь не найден", "NOT_FOUND")
    existing = db.execute(
        select(CrewMember).where(
            CrewMember.crew_id == crew.id, CrewMember.user_id == user_id
        )
    ).scalar_one_or_none()
    if existing is not None:
        raise ApiError(409, "Пользователь уже входит в эту бригаду", "CONFLICT")
    member = CrewMember(crew_id=crew.id, user_id=user_id, joined_at=date.today())
    db.add(member)
    db.commit()
    db.refresh(member)
    return member


def remove_crew_member(db: Session, crew: Crew, user_id: int) -> None:
    """Удаляет пользователя из бригады."""
    member = db.execute(
        select(CrewMember).where(
            CrewMember.crew_id == crew.id, CrewMember.user_id == user_id
        )
    ).scalar_one_or_none()
    if member is None:
        raise ApiError(404, "Пользователь не состоит в этой бригаде", "NOT_FOUND")
    db.delete(member)
    db.commit()


def crews_select(db: Session, workshop_id: int | None) -> list[SelectItem]:
    """Лёгкий список бригад."""
    stmt = select(Crew).where(Crew.is_active.is_(True))
    if workshop_id is not None:
        stmt = stmt.where(Crew.workshop_id == workshop_id)
    rows = db.execute(stmt.order_by(Crew.code)).scalars().all()
    return [SelectItem(id=item.id, label=f"{item.code} — {item.name}", extra=None) for item in rows]


# ---------------------------------------------------------------------------
# Пользователи
# ---------------------------------------------------------------------------


def _role_by_code(db: Session, code: str) -> Role:
    role = db.execute(select(Role).where(Role.code == code)).scalar_one_or_none()
    if role is None:
        raise ApiError(
            400, f"Поле 'role': роль '{code}' не найдена", "VALIDATION_ERROR"
        )
    return role


def _ensure_workshop_exists(db: Session, workshop_id: int | None) -> None:
    if workshop_id is None:
        return
    if db.get(Workshop, workshop_id) is None:
        raise ApiError(400, "Поле 'workshopId': цех не найден", "VALIDATION_ERROR")


def serialize_user(db: Session, user: User) -> UserOut:
    """Схема пользователя."""
    return UserOut(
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
        birthDate=user.birth_date,
        isActive=user.is_active,
        crews=load_user_crews(db, user.id),
        registeredAt=user.registered_at,
    )


def list_users(
    db: Session,
    *,
    search: str | None,
    role: str | None,
    workshop_id: int | None,
    include_inactive: bool,
    page: int,
    page_size: int,
) -> tuple[list[UserOut], int]:
    """Список пользователей с фильтрами, поиском, пагинацией."""
    stmt = select(User)
    count_stmt = select(func.count()).select_from(User)
    conditions = []
    if not include_inactive:
        conditions.append(User.is_active.is_(True))
    if role:
        conditions.append(User.role.has(Role.code == role))
    if workshop_id is not None:
        conditions.append(User.workshop_id == workshop_id)
    if search:
        pattern = f"%{search.strip()}%"
        conditions.append(
            or_(
                User.email.ilike(pattern),
                User.last_name.ilike(pattern),
                User.first_name.ilike(pattern),
                User.phone.ilike(pattern),
            )
        )
    for condition in conditions:
        stmt = stmt.where(condition)
        count_stmt = count_stmt.where(condition)

    total = db.execute(count_stmt).scalar_one()
    rows = (
        db.execute(
            stmt.order_by(User.last_name, User.first_name)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return [serialize_user(db, item) for item in rows], total


def get_user(db: Session, user_id: int) -> User:
    """Пользователь по id или 404."""
    item = db.get(User, user_id)
    if item is None:
        raise ApiError(404, "Пользователь не найден", "NOT_FOUND")
    return item


def create_user(db: Session, payload: UserCreate) -> User:
    """Создаёт учётную запись."""
    role = _role_by_code(db, payload.role)
    _ensure_workshop_exists(db, payload.workshop_id)
    item = User(
        email=payload.email.strip().lower(),
        phone=payload.phone.strip(),
        last_name=payload.last_name.strip(),
        first_name=payload.first_name.strip(),
        middle_name=payload.middle_name,
        password_hash=hash_password(payload.password),
        role_id=role.id,
        workshop_id=payload.workshop_id,
        birth_date=payload.birth_date,
        is_active=payload.is_active,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_user(db: Session, item: User, payload: UserUpdate) -> User:
    """Обновляет пользователя."""
    data = payload.model_dump(exclude_unset=True)
    if "role" in data and data["role"] is not None:
        item.role_id = _role_by_code(db, data.pop("role")).id
    if "password" in data and data["password"] is not None:
        item.password_hash = hash_password(data.pop("password"))
    if "workshop_id" in data:
        _ensure_workshop_exists(db, data["workshop_id"])
    for field, value in data.items():
        if field in {"email", "phone"} and isinstance(value, str):
            value = value.strip().lower() if field == "email" else value.strip()
        elif field in {"last_name", "first_name"} and isinstance(value, str):
            value = value.strip()
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


def set_user_active(db: Session, item: User, is_active: bool) -> User:
    """Деактивация/реактивация вместо физического удаления."""
    item.is_active = is_active
    db.commit()
    db.refresh(item)
    return item


def users_select(db: Session, search: str | None, role: str | None) -> list[SelectItem]:
    """Лёгкий список пользователей."""
    stmt = select(User).where(User.is_active.is_(True))
    if role:
        stmt = stmt.where(User.role.has(Role.code == role))
    if search:
        pattern = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(User.last_name.ilike(pattern), User.email.ilike(pattern))
        )
    rows = db.execute(stmt.order_by(User.last_name).limit(500)).scalars().all()
    return [
        SelectItem(id=item.id, label=item.full_name, extra=item.role_code)
        for item in rows
    ]
