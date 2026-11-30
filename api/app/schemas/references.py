"""Схемы справочников Milestone 2: цеха, роли, бригады, пользователи,
материалы и лёгкие списки ``{id, label}`` для выпадающих списков клиентов.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _CamelModel(BaseModel):
    """Базовая модель: camelCase-алиасы, чтение из ORM."""

    model_config = ConfigDict(populate_by_name=True, from_attributes=True)


# ---------------------------------------------------------------------------
# Лёгкие списки для выпадающих списков
# ---------------------------------------------------------------------------


class SelectItem(_CamelModel):
    """Элемент лёгкого списка: идентификатор и подпись."""

    id: int
    label: str
    extra: str | None = Field(default=None, description="Доп. подпись (код/номер)")


# ---------------------------------------------------------------------------
# Цеха и роли (простые списки)
# ---------------------------------------------------------------------------


class WorkshopOut(_CamelModel):
    """Цех."""

    id: int
    code: str
    name: str


class RoleOut(_CamelModel):
    """Роль пользователя."""

    id: int
    code: str
    name: str
    description: str | None = None


# ---------------------------------------------------------------------------
# Материалы
# ---------------------------------------------------------------------------


class MaterialOut(_CamelModel):
    """Складская позиция."""

    id: int
    sku: str
    name: str
    unit: str
    stock: float
    min_stock: float = Field(alias="minStock")
    location: str | None = None
    price: float
    supplier: str | None = None
    is_active: bool = Field(alias="isActive")
    is_shortage: bool = Field(default=False, alias="isShortage")
    total_written_off: float = Field(default=0.0, alias="totalWrittenOff")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class MaterialShortageOut(_CamelModel):
    """Позиция с остатком не выше минимума."""

    id: int
    sku: str
    name: str
    unit: str
    stock: float
    min_stock: float = Field(alias="minStock")
    deficit: float = Field(description="minStock − stock (положительное число)")
    location: str | None = None


class MaterialCreate(_CamelModel):
    """Создание материала."""

    sku: str = Field(min_length=1, max_length=30)
    name: str = Field(min_length=1, max_length=150)
    unit: str = Field(min_length=1, max_length=20)
    stock: Decimal = Field(default=Decimal("0"), ge=0)
    min_stock: Decimal = Field(default=Decimal("0"), alias="minStock", ge=0)
    location: str | None = Field(default=None, max_length=120)
    price: Decimal = Field(default=Decimal("0"), ge=0)
    supplier: str | None = Field(default=None, max_length=150)
    is_active: bool = Field(default=True, alias="isActive")


class MaterialUpdate(_CamelModel):
    """Изменение материала; меняются только переданные поля.

    ``stock`` меняется только через ``POST /receipt`` — прямой правкой
    остатка складская история теряет смысл.
    """

    sku: str | None = Field(default=None, min_length=1, max_length=30)
    name: str | None = Field(default=None, min_length=1, max_length=150)
    unit: str | None = Field(default=None, min_length=1, max_length=20)
    min_stock: Decimal | None = Field(default=None, alias="minStock", ge=0)
    location: str | None = Field(default=None, max_length=120)
    price: Decimal | None = Field(default=None, ge=0)
    supplier: str | None = Field(default=None, max_length=150)
    is_active: bool | None = Field(default=None, alias="isActive")


class MaterialReceipt(_CamelModel):
    """Поступление материала на склад."""

    quantity: Decimal = Field(..., description="Количество к поступлению (должно быть > 0)")
    comment: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _positive_quantity(self) -> "MaterialReceipt":
        if self.quantity <= 0:
            raise ValueError("Поле 'quantity': количество поступления должно быть больше нуля")
        return self


# ---------------------------------------------------------------------------
# Бригады
# ---------------------------------------------------------------------------


class CrewMemberOut(_CamelModel):
    """Член бригады."""

    user_id: int = Field(alias="userId")
    full_name: str = Field(alias="fullName")
    email: str
    role: str
    joined_at: date = Field(alias="joinedAt")


class CrewShortOut(_CamelModel):
    """Краткая карточка бригады для списка."""

    id: int
    code: str
    name: str
    specialty: str | None = None
    workshop_id: int | None = Field(default=None, alias="workshopId")
    workshop_name: str | None = Field(default=None, alias="workshopName")
    is_active: bool = Field(alias="isActive")
    member_count: int = Field(default=0, alias="memberCount")


class CrewDetail(CrewShortOut):
    """Карточка бригады: состав, активные заявки, загруженность."""

    members: list[CrewMemberOut] = Field(default_factory=list)
    active_orders: int = Field(default=0, alias="activeOrders")
    in_progress_orders: int = Field(default=0, alias="inProgressOrders")
    completed_orders: int = Field(default=0, alias="completedOrders")
    total_downtime_hours: float = Field(default=0.0, alias="totalDowntimeHours")
    workload_percent: float = Field(
        default=0.0,
        alias="workloadPercent",
        description="Доля активных заявок бригады от общего числа активных заявок всех бригад, %",
    )
    rating: float | None = Field(default=None, description="Рейтинг бригады от 0 до 5")


class CrewCreate(_CamelModel):
    """Создание бригады."""

    code: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=100)
    specialty: str | None = Field(default=None, max_length=80)
    workshop_id: int | None = Field(default=None, alias="workshopId")
    is_active: bool = Field(default=True, alias="isActive")


class CrewUpdate(_CamelModel):
    """Изменение бригады."""

    code: str | None = Field(default=None, min_length=1, max_length=20)
    name: str | None = Field(default=None, min_length=1, max_length=100)
    specialty: str | None = Field(default=None, max_length=80)
    workshop_id: int | None = Field(default=None, alias="workshopId")
    is_active: bool | None = Field(default=None, alias="isActive")


class CrewMemberAdd(_CamelModel):
    """Добавление пользователя в бригаду."""

    user_id: int | None = Field(default=None, alias="userId")


# ---------------------------------------------------------------------------
# Пользователи
# ---------------------------------------------------------------------------


class UserOut(_CamelModel):
    """Пользователь в выдаче API (без хеша пароля)."""

    id: int
    email: str
    phone: str
    last_name: str = Field(alias="lastName")
    first_name: str = Field(alias="firstName")
    middle_name: str | None = Field(default=None, alias="middleName")
    full_name: str = Field(alias="fullName")
    role: str
    role_name: str = Field(alias="roleName")
    workshop_id: int | None = Field(default=None, alias="workshopId")
    workshop_name: str | None = Field(default=None, alias="workshopName")
    birth_date: date | None = Field(default=None, alias="birthDate")
    is_active: bool = Field(alias="isActive")
    crews: list[str] = Field(default_factory=list)
    registered_at: datetime = Field(alias="registeredAt")


class UserCreate(_CamelModel):
    """Создание пользователя."""

    email: str = Field(min_length=3, max_length=120)
    phone: str = Field(min_length=10, max_length=20)
    last_name: str = Field(alias="lastName", min_length=1, max_length=60)
    first_name: str = Field(alias="firstName", min_length=1, max_length=60)
    middle_name: str | None = Field(default=None, alias="middleName", max_length=60)
    password: str = Field(min_length=4, max_length=200)
    role: str = Field(description="Код роли: admin/manager/engineer/master/crew_member")
    workshop_id: int | None = Field(default=None, alias="workshopId")
    birth_date: date | None = Field(default=None, alias="birthDate")
    is_active: bool = Field(default=True, alias="isActive")


class UserUpdate(_CamelModel):
    """Изменение пользователя."""

    email: str | None = Field(default=None, min_length=3, max_length=120)
    phone: str | None = Field(default=None, min_length=10, max_length=20)
    last_name: str | None = Field(default=None, alias="lastName", min_length=1, max_length=60)
    first_name: str | None = Field(default=None, alias="firstName", min_length=1, max_length=60)
    middle_name: str | None = Field(default=None, alias="middleName", max_length=60)
    password: str | None = Field(default=None, min_length=4, max_length=200)
    role: str | None = Field(default=None)
    workshop_id: int | None = Field(default=None, alias="workshopId")
    birth_date: date | None = Field(default=None, alias="birthDate")


class UserActiveUpdate(_CamelModel):
    """Деактивация или реактивация учётной записи."""

    is_active: bool = Field(alias="isActive")
    reason: str | None = Field(default=None, max_length=300)
