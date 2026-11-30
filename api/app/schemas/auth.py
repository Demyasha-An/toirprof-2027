"""Схемы пользователя и аутентификации."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """Учётные данные для входа."""

    email: str = Field(min_length=3, max_length=120, description="Email пользователя")
    password: str = Field(min_length=1, max_length=200, description="Пароль")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {"email": "admin@pmz.ru", "password": "toirprof"}
        }
    )


class UserMe(BaseModel):
    """Профиль текущего пользователя."""

    id: int
    email: str
    phone: str | None = None
    last_name: str = Field(alias="lastName")
    first_name: str = Field(alias="firstName")
    middle_name: str | None = Field(default=None, alias="middleName")
    full_name: str = Field(alias="fullName")
    role: str = Field(description="Код роли")
    role_name: str = Field(alias="roleName")
    workshop_id: int | None = Field(default=None, alias="workshopId")
    workshop_name: str | None = Field(default=None, alias="workshopName")
    is_active: bool = Field(alias="isActive")
    crews: list[str] = Field(default_factory=list, description="Названия бригад")

    model_config = ConfigDict(populate_by_name=True)


class TokenResponse(BaseModel):
    """Ответ на успешный вход."""

    access_token: str = Field(alias="accessToken")
    token_type: str = Field(default="bearer", alias="tokenType")
    expires_in: int = Field(alias="expiresIn", description="Время жизни в секундах")
    user: UserMe

    model_config = ConfigDict(populate_by_name=True)


EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
PHONE_PATTERN = r"^\+7\d{10}$"


class RegisterRequest(BaseModel):
    """Самостоятельная регистрация.

    Роль всегда ``crew_member``, счёт active; руководитель/инженер/админ
    назначаются только администратором через ``POST /api/users``.
    """

    email: str = Field(min_length=5, max_length=120, pattern=EMAIL_PATTERN)
    phone: str = Field(
        pattern=PHONE_PATTERN, description="Телефон в формате +7XXXXXXXXXX"
    )
    last_name: str = Field(alias="lastName", min_length=1, max_length=60)
    first_name: str = Field(alias="firstName", min_length=1, max_length=60)
    middle_name: str | None = Field(default=None, alias="middleName", max_length=60)
    password: str = Field(min_length=6, max_length=200)
    workshop_id: int | None = Field(
        default=None, alias="workshopId", gt=0, description="Цех (необязательно)"
    )

    model_config = ConfigDict(
        populate_by_name=True,
        json_schema_extra={
            "example": {
                "email": "petrov@pmz.ru",
                "phone": "+79001234567",
                "lastName": "Петров",
                "firstName": "Пётр",
                "middleName": "Петрович",
                "password": "secret123",
                "workshopId": 1,
            }
        },
    )
