"""Тесты регистрации: успех, роль crew_member, дубли email/телефона → 409,
некорректный payload → 400, вход новым пользователем.
"""

from __future__ import annotations

from sqlalchemy import select

from app.models import User

VALID = {
    "email": "newuser@pmz.ru",
    "phone": "+79009998877",
    "lastName": "Новиков",
    "firstName": "Артём",
    "middleName": "Сергеевич",
    "password": "secret123",
    "workshopId": 1,
}


def test_register_success(client, db_session):
    """Регистрация: 201, роль crew_member, активный счёт, email в нижнем регистре."""
    payload = {**VALID, "email": "NewUser@PMZ.ru"}
    response = client.post("/api/auth/register", json=payload)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["email"] == "newuser@pmz.ru"
    assert data["role"] == "crew_member"
    assert data["isActive"] is True
    assert data["fullName"] == "Новиков Артём Сергеевич"
    assert data["crews"] == []

    created = db_session.execute(
        select(User).where(User.email == "newuser@pmz.ru")
    ).scalar_one()
    assert created.password_hash.startswith("$2b$")

    login = client.post(
        "/api/auth/login",
        json={"email": "newuser@pmz.ru", "password": "secret123"},
    )
    assert login.status_code == 200
    assert login.json()["data"]["user"]["role"] == "crew_member"


def test_register_ignores_escalated_role(client):
    """Попытка передать role=admin не повышает роль: всегда crew_member."""
    response = client.post(
        "/api/auth/register", json={**VALID, "role": "admin", "isActive": False}
    )

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["role"] == "crew_member"
    assert data["isActive"] is True


def test_register_duplicate_email_returns_409(client):
    """Существующий email — 409."""
    response = client.post(
        "/api/auth/register", json={**VALID, "email": "admin@pmz.ru"}
    )

    assert response.status_code == 409
    body = response.json()
    assert body["error_code"] == "CONFLICT"
    assert "email" in body["message"].lower()


def test_register_duplicate_phone_returns_409(client, db_session):
    """Существующий телефон — 409 (телефон берём у админа из seed)."""
    admin = db_session.execute(
        select(User).where(User.email == "admin@pmz.ru")
    ).scalar_one()

    response = client.post(
        "/api/auth/register", json={**VALID, "phone": admin.phone}
    )

    assert response.status_code == 409
    assert "телефон" in response.json()["message"].lower()


def test_register_invalid_payload_returns_400(client):
    """Кривой payload: телефон, email, короткий пароль, нет фамилии."""
    bad_phone = client.post(
        "/api/auth/register", json={**VALID, "phone": "89005553344"}
    )
    assert bad_phone.status_code == 400
    assert bad_phone.json()["error_code"] == "VALIDATION_ERROR"

    bad_email = client.post(
        "/api/auth/register", json={**VALID, "email": "not-an-email"}
    )
    assert bad_email.status_code == 400

    short_password = client.post(
        "/api/auth/register", json={**VALID, "password": "123"}
    )
    assert short_password.status_code == 400

    payload = dict(VALID)
    payload.pop("lastName")
    missing = client.post("/api/auth/register", json=payload)
    assert missing.status_code == 400
    assert "lastName" in missing.json()["message"]


def test_register_unknown_workshop_returns_400(client):
    """Несуществующий цех — 400."""
    response = client.post("/api/auth/register", json={**VALID, "workshopId": 99999})

    assert response.status_code == 400
    assert "workshopId" in response.json()["message"]
