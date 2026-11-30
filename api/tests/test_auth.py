"""Тесты аутентификации: вход, неверный пароль, профиль, 401."""

from __future__ import annotations

from tests.conftest import auth_headers, login


def test_login_returns_token_and_user(client):
    """Успешный вход возвращает JWT, срок жизни и профиль."""
    response = client.post(
        "/api/auth/login", json={"email": "admin@pmz.ru", "password": "toirprof"}
    )

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    data = body["data"]
    assert data["accessToken"]
    assert data["tokenType"] == "bearer"
    assert data["expiresIn"] > 0
    assert data["user"]["email"] == "admin@pmz.ru"
    assert data["user"]["role"] == "admin"


def test_login_with_wrong_password_returns_401(client):
    """Неверный пароль — 401 с понятным сообщением."""
    response = client.post(
        "/api/auth/login", json={"email": "admin@pmz.ru", "password": "wrong-password"}
    )

    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert "Неверный email или пароль" in body["message"]
    assert body["error_code"] == "INVALID_CREDENTIALS"


def test_login_with_unknown_email_returns_401(client):
    """Несуществующий email — тот же 401 без раскрытия списка пользователей."""
    response = client.post(
        "/api/auth/login", json={"email": "nobody@pmz.ru", "password": "toirprof"}
    )

    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_CREDENTIALS"


def test_login_without_password_returns_400_with_field(client):
    """Отсутствие пароля — 400 с указанием поля."""
    response = client.post("/api/auth/login", json={"email": "admin@pmz.ru"})

    assert response.status_code == 400
    body = response.json()
    assert body["success"] is False
    assert "password" in body["message"]
    assert body["error_code"] == "VALIDATION_ERROR"


def test_me_returns_profile_with_token(client):
    """GET /me с токеном возвращает профиль."""
    token = login(client, "belov@pmz.ru")

    response = client.get("/api/auth/me", headers=auth_headers(token))

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["email"] == "belov@pmz.ru"
    assert data["role"] == "engineer"
    assert data["fullName"].startswith("Белов")


def test_me_without_token_returns_401(client):
    """GET /me без токена — 401 в конверте."""
    response = client.get("/api/auth/me")

    assert response.status_code == 401
    body = response.json()
    assert body["success"] is False
    assert body["error_code"] == "UNAUTHORIZED"


def test_me_with_invalid_token_returns_401(client):
    """Испорченный токен — 401."""
    response = client.get(
        "/api/auth/me", headers={"Authorization": "Bearer not-a-jwt"}
    )

    assert response.status_code == 401
    assert response.json()["error_code"] == "INVALID_TOKEN"
