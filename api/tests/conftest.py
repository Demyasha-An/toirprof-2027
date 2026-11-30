"""Общие фикстуры: транзакция с откатом и тестовый клиент.

Каждый тест работает в отдельной транзакции, которая в конце откатывается.
Seed-данные остаются нетронутыми, а тесты не зависят друг от друга.
"""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.core.db import get_db
from app.main import app

DEMO_PASSWORD = "toirprof"


@pytest.fixture(scope="session")
def engine():
    """Engine к реальной БД (схема и seed уже применены)."""
    eng = create_engine(settings.database_uri, pool_pre_ping=True)
    yield eng
    eng.dispose()


@pytest.fixture
def db_session(engine) -> Iterator[Session]:
    """Сессия, привязанная к транзакции с откатом в конце теста."""
    connection = engine.connect()
    transaction = connection.begin()
    testing_session = sessionmaker(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = testing_session()
    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """TestClient с подменой зависимости get_db на тестовую сессию.

    Rate limit по умолчанию выключен, чтобы прогон сотни тестов не упирался
    в общий лимит; тест лимита включает его сам.
    """

    def override_get_db() -> Iterator[Session]:
        try:
            yield db_session
        except Exception:
            db_session.rollback()
            raise

    app.dependency_overrides[get_db] = override_get_db
    previous_enabled = settings.rate_limit_enabled
    settings.rate_limit_enabled = False
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        settings.rate_limit_enabled = previous_enabled


def login(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> str:
    """Вспомогательная функция: логин и возврат accessToken."""
    response = client.post(
        "/api/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()["data"]["accessToken"]


def auth_headers(token: str) -> dict[str, str]:
    """Заголовок Authorization."""
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def admin_headers(client: TestClient) -> dict[str, str]:
    return auth_headers(login(client, "admin@pmz.ru"))


@pytest.fixture
def engineer_headers(client: TestClient) -> dict[str, str]:
    return auth_headers(login(client, "belov@pmz.ru"))


@pytest.fixture
def master_headers(client: TestClient) -> dict[str, str]:
    return auth_headers(login(client, "ivanov@pmz.ru"))
