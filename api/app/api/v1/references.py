"""Роутеры справочников: цеха, роли, материалы, бригады, пользователи."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.rbac import (
    CREW_WRITE_ROLES,
    MATERIAL_WRITE_ROLES,
    USER_ADMIN_ROLES,
    CurrentUser,
    require_roles,
    scope_workshop_id,
)
from app.models import User
from app.schemas.common import Envelope, Page
from app.schemas.references import (
    CrewCreate,
    CrewDetail,
    CrewMemberAdd,
    CrewMemberOut,
    CrewShortOut,
    CrewUpdate,
    MaterialCreate,
    MaterialOut,
    MaterialReceipt,
    MaterialShortageOut,
    MaterialUpdate,
    RoleOut,
    SelectItem,
    UserActiveUpdate,
    UserCreate,
    UserOut,
    UserUpdate,
    WorkshopOut,
)
from app.services import references as refs

router = APIRouter(tags=["Reference data"])

MaterialWriter = Annotated[User, Depends(require_roles(*MATERIAL_WRITE_ROLES))]
CrewWriter = Annotated[User, Depends(require_roles(*CREW_WRITE_ROLES))]
UserAdmin = Annotated[User, Depends(require_roles(*USER_ADMIN_ROLES))]


# ---------------------------------------------------------------------------
# Цеха и роли
# ---------------------------------------------------------------------------


@router.get(
    "/workshops",
    response_model=Envelope[list[WorkshopOut]],
    summary="Список цехов",
)
def list_workshops(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[list[WorkshopOut]]:
    """Справочник цехов."""
    return Envelope(success=True, data=refs.list_workshops(db), message="OK")


@router.get(
    "/roles",
    response_model=Envelope[list[RoleOut]],
    summary="Список ролей",
)
def list_roles(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[list[RoleOut]]:
    """Справочник ролей."""
    return Envelope(success=True, data=refs.list_roles(db), message="OK")


# ---------------------------------------------------------------------------
# Материалы
# ---------------------------------------------------------------------------


@router.get(
    "/materials",
    response_model=Envelope[Page[MaterialOut]],
    summary="Список материалов",
    description=(
        "Поиск по артикулу/названию/поставщику, пагинация. По умолчанию только "
        "активные; onlyShortage=true — остаток ≤ минимума."
    ),
)
def list_materials(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
    only_shortage: Annotated[bool, Query(alias="onlyShortage")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=200)] = 25,
) -> Envelope[Page[MaterialOut]]:
    """Постраничный список материалов."""
    items, total = refs.list_materials(
        db,
        search=search,
        include_inactive=include_inactive,
        only_shortage=only_shortage,
        page=page,
        page_size=page_size,
    )
    return Envelope(
        success=True,
        data=Page(items=items, total=total, page=page, pageSize=page_size),
        message="OK",
    )


@router.get(
    "/materials/select",
    response_model=Envelope[list[SelectItem]],
    summary="Материалы для выпадающего списка",
)
def materials_select(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=100)] = None,
) -> Envelope[list[SelectItem]]:
    """Лёгкий список {id, label}."""
    return Envelope(success=True, data=refs.materials_select(db, search), message="OK")


@router.get(
    "/materials/shortages",
    response_model=Envelope[list[MaterialShortageOut]],
    summary="Материалы с остатком не выше минимума",
)
def list_shortages(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[list[MaterialShortageOut]]:
    """Дефицит: остаток ≤ минимального."""
    return Envelope(success=True, data=refs.list_shortages(db), message="OK")


@router.get(
    "/materials/{material_id}",
    response_model=Envelope[MaterialOut],
    summary="Карточка материала",
    responses={404: {"description": "Материал не найден"}},
)
def get_material(
    material_id: int,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[MaterialOut]:
    """Материал по id."""
    item = refs.get_material(db, material_id)
    return Envelope(success=True, data=refs.serialize_material(db, item), message="OK")


@router.post(
    "/materials",
    response_model=Envelope[MaterialOut],
    status_code=status.HTTP_201_CREATED,
    summary="Создать материал",
    description="Роли admin/engineer. Артикул SKU уникален.",
    responses={409: {"description": "Дубликат SKU"}},
)
def create_material(
    payload: MaterialCreate,
    user: MaterialWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[MaterialOut]:
    """Создание складской позиции."""
    item = refs.create_material(db, payload)
    return Envelope(
        success=True, data=refs.serialize_material(db, item), message="Материал создан"
    )


@router.put(
    "/materials/{material_id}",
    response_model=Envelope[MaterialOut],
    summary="Изменить материал",
    description="Остаток меняется только через POST /materials/{id}/receipt.",
)
def update_material(
    material_id: int,
    payload: MaterialUpdate,
    user: MaterialWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[MaterialOut]:
    """Изменение материала."""
    item = refs.get_material(db, material_id)
    item = refs.update_material(db, item, payload)
    return Envelope(
        success=True, data=refs.serialize_material(db, item), message="Материал изменён"
    )


@router.delete(
    "/materials/{material_id}",
    response_model=Envelope[None],
    summary="Удалить материал",
    description="Запрещено, если материал списывался по заявкам (409).",
    responses={409: {"description": "Материал использован"}},
)
def delete_material(
    material_id: int,
    user: MaterialWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[None]:
    """Удаление неиспользуемого материала."""
    item = refs.get_material(db, material_id)
    refs.delete_material(db, item)
    return Envelope(success=True, data=None, message="Материал удалён")


@router.post(
    "/materials/{material_id}/receipt",
    response_model=Envelope[MaterialOut],
    summary="Поступление материала",
    description="Увеличивает остаток. quantity ≤ 0 → 400.",
)
def receive_material(
    material_id: int,
    payload: MaterialReceipt,
    user: MaterialWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[MaterialOut]:
    """Поступление на склад."""
    item = refs.get_material(db, material_id)
    item = refs.receive_material(db, item, payload.quantity)
    return Envelope(
        success=True,
        data=refs.serialize_material(db, item),
        message="Поступление оформлено",
    )


# ---------------------------------------------------------------------------
# Бригады
# ---------------------------------------------------------------------------


@router.get(
    "/crews",
    response_model=Envelope[Page[CrewShortOut]],
    summary="Список бригад",
)
def list_crews(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=200)] = 25,
) -> Envelope[Page[CrewShortOut]]:
    """Постраничный список бригад."""
    workshop_id = scope_workshop_id(user, workshop_id)
    items, total = refs.list_crews(
        db,
        workshop_id=workshop_id,
        search=search,
        include_inactive=include_inactive,
        page=page,
        page_size=page_size,
    )
    return Envelope(
        success=True,
        data=Page(items=items, total=total, page=page, pageSize=page_size),
        message="OK",
    )


@router.get(
    "/crews/select",
    response_model=Envelope[list[SelectItem]],
    summary="Бригады для выпадающего списка",
)
def crews_select(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
) -> Envelope[list[SelectItem]]:
    """Лёгкий список бригад."""
    workshop_id = scope_workshop_id(user, workshop_id)
    return Envelope(success=True, data=refs.crews_select(db, workshop_id), message="OK")


@router.get(
    "/crews/{crew_id}",
    response_model=Envelope[CrewDetail],
    summary="Карточка бригады",
    description="Состав, активные заявки, загруженность, рейтинг.",
    responses={404: {"description": "Бригада не найдена"}},
)
def get_crew(
    crew_id: int,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[CrewDetail]:
    """Бригада по id."""
    crew = refs.get_crew(db, crew_id)
    scope_workshop_id(user, crew.workshop_id)
    return Envelope(success=True, data=refs.crew_detail(db, crew), message="OK")


@router.post(
    "/crews",
    response_model=Envelope[CrewDetail],
    status_code=status.HTTP_201_CREATED,
    summary="Создать бригаду",
    description="Роль admin. Код уникален.",
    responses={409: {"description": "Дубликат кода"}},
)
def create_crew(
    payload: CrewCreate,
    user: CrewWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[CrewDetail]:
    """Создание бригады."""
    crew = refs.create_crew(db, payload)
    return Envelope(
        success=True, data=refs.crew_detail(db, crew), message="Бригада создана"
    )


@router.put(
    "/crews/{crew_id}",
    response_model=Envelope[CrewDetail],
    summary="Изменить бригаду",
)
def update_crew(
    crew_id: int,
    payload: CrewUpdate,
    user: CrewWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[CrewDetail]:
    """Изменение бригады (деактивация при назначенных заявках → 409)."""
    crew = refs.get_crew(db, crew_id)
    crew = refs.update_crew(db, crew, payload)
    return Envelope(
        success=True, data=refs.crew_detail(db, crew), message="Бригада изменена"
    )


@router.delete(
    "/crews/{crew_id}",
    response_model=Envelope[None],
    summary="Удалить бригаду",
    description="Запрещено, если на бригаде есть заявки (409).",
)
def delete_crew(
    crew_id: int,
    user: CrewWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[None]:
    """Удаление бригады без заявок."""
    crew = refs.get_crew(db, crew_id)
    refs.delete_crew(db, crew)
    return Envelope(success=True, data=None, message="Бригада удалена")


@router.post(
    "/crews/{crew_id}/members",
    response_model=Envelope[list[CrewMemberOut]],
    summary="Добавить в бригаду",
    description="Роль admin. userId обязателен. Повторное добавление → 409.",
)
def add_crew_member(
    crew_id: int,
    payload: CrewMemberAdd,
    user: CrewWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[list[CrewMemberOut]]:
    """Добавление пользователя в бригаду (тело: {userId})."""
    crew = refs.get_crew(db, crew_id)
    if payload.user_id is None:
        from app.core.errors import ApiError

        raise ApiError(400, "Поле 'userId': обязательное поле", "VALIDATION_ERROR")
    refs.add_crew_member(db, crew, payload.user_id)
    return Envelope(
        success=True,
        data=refs.crew_detail(db, crew).members,
        message="Пользователь добавлен в бригаду",
    )


@router.post(
    "/crews/{crew_id}/members/{user_id}",
    response_model=Envelope[list[CrewMemberOut]],
    summary="Добавить в бригаду (в пути)",
)
def add_crew_member_path(
    crew_id: int,
    user_id: int,
    user: CrewWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[list[CrewMemberOut]]:
    """Добавление пользователя в бригаду через путь."""
    crew = refs.get_crew(db, crew_id)
    refs.add_crew_member(db, crew, user_id)
    return Envelope(
        success=True,
        data=refs.crew_detail(db, crew).members,
        message="Пользователь добавлен в бригаду",
    )


@router.delete(
    "/crews/{crew_id}/members/{user_id}",
    response_model=Envelope[list[CrewMemberOut]],
    summary="Удалить из бригады",
)
def remove_crew_member(
    crew_id: int,
    user_id: int,
    user: CrewWriter,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[list[CrewMemberOut]]:
    """Удаление пользователя из бригады."""
    crew = refs.get_crew(db, crew_id)
    refs.remove_crew_member(db, crew, user_id)
    return Envelope(
        success=True,
        data=refs.crew_detail(db, crew).members,
        message="Пользователь удалён из бригады",
    )


# ---------------------------------------------------------------------------
# Пользователи
# ---------------------------------------------------------------------------


@router.get(
    "/users",
    response_model=Envelope[Page[UserOut]],
    summary="Список пользователей",
    description="Только admin. Поиск по ФИО/email/телефону, фильтры role/workshopId.",
)
def list_users(
    user: UserAdmin,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: Annotated[str | None, Query(max_length=30)] = None,
    workshop_id: Annotated[int | None, Query(alias="workshopId", gt=0)] = None,
    include_inactive: Annotated[bool, Query(alias="includeInactive")] = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(alias="pageSize", ge=1, le=200)] = 25,
) -> Envelope[Page[UserOut]]:
    """Постраничный список пользователей (admin)."""
    items, total = refs.list_users(
        db,
        search=search,
        role=role,
        workshop_id=workshop_id,
        include_inactive=include_inactive,
        page=page,
        page_size=page_size,
    )
    return Envelope(
        success=True,
        data=Page(items=items, total=total, page=page, pageSize=page_size),
        message="OK",
    )


@router.get(
    "/users/select",
    response_model=Envelope[list[SelectItem]],
    summary="Пользователи для выпадающего списка",
)
def users_select(
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
    search: Annotated[str | None, Query(max_length=100)] = None,
    role: Annotated[str | None, Query(max_length=30)] = None,
) -> Envelope[list[SelectItem]]:
    """Лёгкий список пользователей."""
    return Envelope(success=True, data=refs.users_select(db, search, role), message="OK")


@router.get(
    "/users/{user_id}",
    response_model=Envelope[UserOut],
    summary="Карточка пользователя",
    description="Только admin.",
    responses={404: {"description": "Пользователь не найден"}},
)
def get_user(
    user_id: int,
    user: UserAdmin,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[UserOut]:
    """Пользователь по id."""
    item = refs.get_user(db, user_id)
    return Envelope(success=True, data=refs.serialize_user(db, item), message="OK")


@router.post(
    "/users",
    response_model=Envelope[UserOut],
    status_code=status.HTTP_201_CREATED,
    summary="Создать пользователя",
    description="Только admin. Пароль хешируется bcrypt.",
    responses={409: {"description": "Дубликат email/телефона"}},
)
def create_user(
    payload: UserCreate,
    user: UserAdmin,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[UserOut]:
    """Создание учётной записи."""
    item = refs.create_user(db, payload)
    return Envelope(
        success=True, data=refs.serialize_user(db, item), message="Пользователь создан"
    )


@router.put(
    "/users/{user_id}",
    response_model=Envelope[UserOut],
    summary="Изменить пользователя",
    description="Только admin. password — необязателен.",
)
def update_user(
    user_id: int,
    payload: UserUpdate,
    user: UserAdmin,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[UserOut]:
    """Изменение пользователя."""
    item = refs.get_user(db, user_id)
    item = refs.update_user(db, item, payload)
    return Envelope(
        success=True, data=refs.serialize_user(db, item), message="Пользователь изменён"
    )


@router.patch(
    "/users/{user_id}/active",
    response_model=Envelope[UserOut],
    summary="Деактивировать / активировать пользователя",
    description="Только admin. Физическое удаление запрещено — вместо него деактивация.",
)
def set_user_active(
    user_id: int,
    payload: UserActiveUpdate,
    user: UserAdmin,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[UserOut]:
    """Деактивация/реактивация учётной записи."""
    if user_id == user.id and not payload.is_active:
        from app.core.errors import ApiError

        raise ApiError(409, "Нельзя деактивировать собственную учётную запись", "CONFLICT")
    item = refs.get_user(db, user_id)
    item = refs.set_user_active(db, item, payload.is_active)
    return Envelope(
        success=True,
        data=refs.serialize_user(db, item),
        message="Учётная запись активирована" if payload.is_active else "Учётная запись деактивирована",
    )


@router.delete(
    "/users/{user_id}",
    response_model=Envelope[None],
    summary="Удалить пользователя — запрещено",
    description="Физическое удаление запрещено. Используйте PATCH /users/{id}/active.",
    responses={409: {"description": "Удаление запрещено"}},
    status_code=status.HTTP_409_CONFLICT,
)
def delete_user(
    user_id: int,
    user: UserAdmin,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[None]:
    """DELETE запрещён: пользователь деактивируется, а не удаляется."""
    from app.core.errors import ApiError

    raise ApiError(
        409,
        "Физическое удаление пользователя запрещено: история заявок и журнал должны "
        "сохраняться. Используйте деактивацию PATCH /api/users/{id}/active",
        "CONFLICT",
    )


__all__ = ["router"]
