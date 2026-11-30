"""Тесты справочников Milestone 2: цеха/роли, материалы, бригады, пользователи."""

from __future__ import annotations

from sqlalchemy import select

from app.models import Material, User
from tests.conftest import auth_headers, login


def _first_material(db_session) -> Material:
    return db_session.execute(select(Material).order_by(Material.sku)).scalars().first()


# ---------------------------------------------------------------------------
# Цеха и роли
# ---------------------------------------------------------------------------


def test_workshops_list(client, admin_headers):
    """Справочник цехов — 3 цеха из seed."""
    response = client.get("/api/workshops", headers=admin_headers)

    assert response.status_code == 200
    items = response.json()["data"]
    assert len(items) == 3
    assert {item["code"] for item in items} == {"МСЦ", "СТЦ", "ЭТЦ"}


def test_roles_list(client, admin_headers):
    """Справочник ролей — 5 ролей."""
    response = client.get("/api/roles", headers=admin_headers)

    assert response.status_code == 200
    assert len(response.json()["data"]) == 5


def test_workshops_requires_auth(client):
    """Без токена — 401."""
    assert client.get("/api/workshops").status_code == 401


# ---------------------------------------------------------------------------
# Материалы
# ---------------------------------------------------------------------------


def test_materials_list_and_search(client, admin_headers):
    """Список материалов + поиск по SKU."""
    response = client.get("/api/materials", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["data"]["total"] == 10

    found = client.get("/api/materials", params={"search": "М-001"}, headers=admin_headers)
    items = found.json()["data"]["items"]
    assert [item["sku"] for item in items] == ["М-001"]


def test_material_detail(client, admin_headers, db_session):
    """Карточка материала содержит остаток и признак дефицита."""
    material = _first_material(db_session)
    response = client.get(f"/api/materials/{material.id}", headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sku"] == material.sku
    assert "isShortage" in data


def test_material_detail_not_found(client, admin_headers):
    """Несуществующий материал — 404."""
    assert client.get("/api/materials/999999", headers=admin_headers).status_code == 404


def test_material_crud(client, admin_headers):
    """Полный CRUD материала."""
    created = client.post(
        "/api/materials",
        json={"sku": "М-TEST", "name": "Тестовый материал", "unit": "шт",
              "stock": 10, "minStock": 2, "price": 100},
        headers=admin_headers,
    )
    assert created.status_code == 201
    mid = created.json()["data"]["id"]

    updated = client.put(
        f"/api/materials/{mid}", json={"name": "Изменённый", "price": 150},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "Изменённый"

    deleted = client.delete(f"/api/materials/{mid}", headers=admin_headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/materials/{mid}", headers=admin_headers).status_code == 404


def test_material_duplicate_sku_returns_409(client, admin_headers):
    """Дубликат SKU — 409."""
    response = client.post(
        "/api/materials",
        json={"sku": "М-001", "name": "Дубликат", "unit": "л"},
        headers=admin_headers,
    )
    assert response.status_code == 409


def test_material_write_forbidden_for_master(client, master_headers):
    """Мастер не может создавать материалы — 403."""
    response = client.post(
        "/api/materials",
        json={"sku": "М-X", "name": "Нельзя", "unit": "шт"},
        headers=master_headers,
    )
    assert response.status_code == 403


def test_material_receipt_increases_stock(client, admin_headers, db_session):
    """Поступление увеличивает остаток."""
    material = _first_material(db_session)
    before = float(material.stock)

    response = client.post(
        f"/api/materials/{material.id}/receipt", json={"quantity": 7},
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["data"]["stock"] == before + 7


def test_material_receipt_zero_returns_400(client, admin_headers, db_session):
    """Поступление с количеством ≤ 0 — 400."""
    material = _first_material(db_session)
    response = client.post(
        f"/api/materials/{material.id}/receipt", json={"quantity": 0},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert "quantity" in response.json()["message"]


def test_materials_shortages(client, admin_headers, db_session):
    """shortages: создаём позицию ниже минимума и находим её."""
    created = client.post(
        "/api/materials",
        json={"sku": "М-LOW", "name": "Дефицит", "unit": "шт",
              "stock": 1, "minStock": 10},
        headers=admin_headers,
    )
    low_id = created.json()["data"]["id"]

    response = client.get("/api/materials/shortages", headers=admin_headers)
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["data"]]
    assert low_id in ids


def test_materials_select(client, admin_headers):
    """Лёгкий список {id, label}."""
    response = client.get("/api/materials/select", headers=admin_headers)
    assert response.status_code == 200
    items = response.json()["data"]
    assert items and {"id", "label"} <= set(items[0])


# ---------------------------------------------------------------------------
# Бригады
# ---------------------------------------------------------------------------


def test_crews_list_and_detail(client, admin_headers):
    """Список и карточка бригады (состав + загруженность)."""
    listing = client.get("/api/crews", headers=admin_headers)
    assert listing.status_code == 200
    assert listing.json()["data"]["total"] == 3

    detail = client.get("/api/crews/1", headers=admin_headers)
    assert detail.status_code == 200
    data = detail.json()["data"]
    assert data["members"]
    assert "activeOrders" in data
    assert "workloadPercent" in data


def test_crews_select(client, admin_headers):
    """Лёгкий список бригад."""
    response = client.get("/api/crews/select", headers=admin_headers)
    assert response.status_code == 200
    assert len(response.json()["data"]) == 3


def test_crew_crud(client, admin_headers):
    """Создание, изменение, удаление бригады."""
    created = client.post(
        "/api/crews",
        json={"code": "BR-TEST", "name": "Тестовая бригада", "specialty": "Тест"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    cid = created.json()["data"]["id"]

    updated = client.put(f"/api/crews/{cid}", json={"name": "Изменена"}, headers=admin_headers)
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "Изменена"

    deleted = client.delete(f"/api/crews/{cid}", headers=admin_headers)
    assert deleted.status_code == 200
    assert client.get(f"/api/crews/{cid}", headers=admin_headers).status_code == 404


def test_crew_write_forbidden_for_engineer(client, engineer_headers):
    """Бригады ведёт только admin — инженеру 403."""
    response = client.post(
        "/api/crews", json={"code": "BR-X", "name": "Нельзя"}, headers=engineer_headers
    )
    assert response.status_code == 403


def test_crew_delete_with_orders_returns_409(client, admin_headers):
    """Бригаду с заявками удалить нельзя — 409."""
    response = client.delete("/api/crews/1", headers=admin_headers)
    assert response.status_code == 409


def test_crew_add_and_remove_member(client, admin_headers, db_session):
    """Добавление и удаление пользователя из бригады."""
    crew = client.post(
        "/api/crews", json={"code": "BR-MEM", "name": "Бригада состава"}, headers=admin_headers
    ).json()["data"]
    cid = crew["id"]
    user_id = db_session.execute(
        select(User.id).where(User.email == "orlov@pmz.ru")
    ).scalar_one()

    added = client.post(f"/api/crews/{cid}/members/{user_id}", headers=admin_headers)
    assert added.status_code == 200
    assert any(m["userId"] == user_id for m in added.json()["data"])

    again = client.post(f"/api/crews/{cid}/members/{user_id}", headers=admin_headers)
    assert again.status_code == 409

    removed = client.delete(f"/api/crews/{cid}/members/{user_id}", headers=admin_headers)
    assert removed.status_code == 200
    assert all(m["userId"] != user_id for m in removed.json()["data"])


# ---------------------------------------------------------------------------
# Пользователи
# ---------------------------------------------------------------------------


def test_users_list_admin_only(client, admin_headers, engineer_headers):
    """Список пользователей — только admin."""
    assert client.get("/api/users", headers=admin_headers).status_code == 200
    assert client.get("/api/users", headers=engineer_headers).status_code == 403


def test_users_search(client, admin_headers):
    """Поиск по фамилии."""
    response = client.get("/api/users", params={"search": "Белов"}, headers=admin_headers)
    items = response.json()["data"]["items"]
    assert any(u["lastName"] == "Белов" for u in items)


def test_user_create_update(client, admin_headers):
    """Создание и изменение пользователя."""
    created = client.post(
        "/api/users",
        json={
            "email": "test.user@pmz.ru", "phone": "+79009999999",
            "lastName": "Тестов", "firstName": "Тест", "password": "pass1234",
            "role": "crew_member",
        },
        headers=admin_headers,
    )
    assert created.status_code == 201
    uid = created.json()["data"]["id"]
    assert created.json()["data"]["role"] == "crew_member"

    updated = client.put(f"/api/users/{uid}", json={"firstName": "Новый"}, headers=admin_headers)
    assert updated.status_code == 200
    assert updated.json()["data"]["firstName"] == "Новый"


def test_user_create_bad_role_returns_400(client, admin_headers):
    """Неизвестная роль — 400 с полем."""
    response = client.post(
        "/api/users",
        json={"email": "x@pmz.ru", "phone": "+79000000000", "lastName": "X",
              "firstName": "Y", "password": "validpass", "role": "superuser"},
        headers=admin_headers,
    )
    assert response.status_code == 400
    assert "role" in response.json()["message"]


def test_user_deactivate_via_patch(client, admin_headers, db_session):
    """Деактивация вместо удаления: isActive=false, затем вход 403."""
    user = db_session.execute(
        select(User).where(User.email == "morozov@pmz.ru")
    ).scalar_one()

    response = client.patch(
        f"/api/users/{user.id}/active", json={"isActive": False}, headers=admin_headers
    )
    assert response.status_code == 200
    assert response.json()["data"]["isActive"] is False

    login_attempt = client.post(
        "/api/auth/login", json={"email": "morozov@pmz.ru", "password": "toirprof"}
    )
    assert login_attempt.status_code == 403


def test_user_delete_forbidden_returns_409(client, admin_headers, db_session):
    """DELETE пользователя запрещён — 409 с объяснением."""
    user = db_session.execute(
        select(User).where(User.email == "kuznetsov@pmz.ru")
    ).scalar_one()

    response = client.delete(f"/api/users/{user.id}", headers=admin_headers)
    assert response.status_code == 409
    assert "деактиваци" in response.json()["message"].lower()
