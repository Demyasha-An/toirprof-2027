"""Тесты оборудования: список, фильтры, карточка, CRUD, статус, RBAC."""

from __future__ import annotations

from datetime import date

from sqlalchemy import select

from app.models import Equipment, Workshop
from tests.conftest import auth_headers, login


def _workshop_id(db_session, code: str) -> int:
    return db_session.execute(
        select(Workshop.id).where(Workshop.code == code)
    ).scalar_one()


def _retired_count(db_session) -> int:
    return len(
        db_session.execute(
            select(Equipment.id).where(
                Equipment.status == "Выведено из эксплуатации"
            )
        ).all()
    )


def test_list_returns_page(client, admin_headers, db_session):
    """Список: пагинация, конверт, списанное скрыто по умолчанию."""
    response = client.get("/api/equipment", headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["page"] == 1
    assert data["pageSize"] == 25
    assert data["total"] > 0
    assert len(data["items"]) <= 25
    assert all(item["status"] != "Выведено из эксплуатации" for item in data["items"])
    assert data["total"] == len(
        db_session.execute(select(Equipment.id)).all()
    ) - _retired_count(db_session)


def test_list_filter_by_status(client, admin_headers):
    """Фильтр status возвращает только нужный статус."""
    response = client.get(
        "/api/equipment", params={"status": "В ремонте"}, headers=admin_headers
    )

    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert items
    assert all(item["status"] == "В ремонте" for item in items)


def test_list_invalid_status_returns_400(client, admin_headers):
    """Неизвестный статус — 400, а не пустой список."""
    response = client.get(
        "/api/equipment", params={"status": "Сломалось"}, headers=admin_headers
    )

    assert response.status_code == 400
    assert response.json()["error_code"] == "VALIDATION_ERROR"


def test_list_search_by_inventory_number(client, admin_headers):
    """Поиск по инвентарному номеру."""
    response = client.get(
        "/api/equipment", params={"search": "EQ-001"}, headers=admin_headers
    )

    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert [item["inventoryNumber"] for item in items] == ["EQ-001"]


def test_list_search_by_name(client, admin_headers):
    """Поиск по наименованию (регистронезависимый)."""
    response = client.get(
        "/api/equipment", params={"search": "токарно"}, headers=admin_headers
    )

    assert response.status_code == 200
    assert response.json()["data"]["total"] >= 1


def test_list_pagination(client, admin_headers):
    """Пагинация: размер страницы и общее число страниц."""
    first = client.get(
        "/api/equipment", params={"page": 1, "pageSize": 5}, headers=admin_headers
    )
    second = client.get(
        "/api/equipment", params={"page": 2, "pageSize": 5}, headers=admin_headers
    )

    assert first.status_code == 200 and second.status_code == 200
    first_data = first.json()["data"]
    second_data = second.json()["data"]
    assert len(first_data["items"]) == 5
    assert first_data["total"] == second_data["total"]
    assert first_data["totalPages"] == (first_data["total"] + 4) // 5
    assert first_data["items"][0]["id"] != second_data["items"][0]["id"]


def test_detail_contains_history_and_orders(client, admin_headers):
    """Карточка содержит историю статусов и связанные заявки."""
    response = client.get("/api/equipment/1", headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["inventoryNumber"] == "EQ-001"
    assert isinstance(data["statusHistory"], list)
    assert len(data["statusHistory"]) >= 1
    assert isinstance(data["workOrders"], list)
    assert len(data["workOrders"]) >= 1
    assert data["isDecommissioned"] is False


def test_detail_not_found_returns_404(client, admin_headers):
    """Несуществующий id — 404."""
    response = client.get("/api/equipment/999999", headers=admin_headers)

    assert response.status_code == 404
    assert response.json()["error_code"] == "NOT_FOUND"


def test_create_returns_201(client, engineer_headers, db_session):
    """Создание оборудования — 201 и полная карточка."""
    payload = {
        "inventoryNumber": "EQ-TEST-001",
        "name": "Тестовый станок",
        "workshopId": _workshop_id(db_session, "МСЦ"),
        "commissionDate": "2024-01-10",
        "startDate": "2024-01-20",
        "criticality": 2,
    }

    response = client.post("/api/equipment", json=payload, headers=engineer_headers)

    assert response.status_code == 201
    body = response.json()
    assert body["success"] is True
    assert body["data"]["inventoryNumber"] == "EQ-TEST-001"
    assert body["data"]["status"] == "В работе"
    # Триггер БД пишет первую запись истории.
    assert len(body["data"]["statusHistory"]) == 1


def test_create_duplicate_inventory_number_returns_409(client, engineer_headers, db_session):
    """Дубликат инвентарного номера — 409 от UNIQUE."""
    payload = {
        "inventoryNumber": "EQ-001",
        "name": "Дубликат",
        "workshopId": _workshop_id(db_session, "МСЦ"),
        "commissionDate": "2024-01-10",
        "startDate": "2024-01-20",
    }

    response = client.post("/api/equipment", json=payload, headers=engineer_headers)

    assert response.status_code == 409
    body = response.json()
    assert body["success"] is False
    assert "инвентарным номером" in body["message"]


def test_create_invalid_status_returns_400(client, engineer_headers, db_session):
    """Недопустимый статус — 400 с указанием поля."""
    payload = {
        "inventoryNumber": "EQ-TEST-002",
        "name": "Некорректный статус",
        "workshopId": _workshop_id(db_session, "МСЦ"),
        "commissionDate": "2024-01-10",
        "startDate": "2024-01-20",
        "status": "Ломается",
    }

    response = client.post("/api/equipment", json=payload, headers=engineer_headers)

    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert "status" in body["message"]


def test_create_without_token_returns_401(client, db_session):
    """Создание без токена — 401."""
    payload = {
        "inventoryNumber": "EQ-TEST-003",
        "name": "Без токена",
        "workshopId": _workshop_id(db_session, "МСЦ"),
        "commissionDate": "2024-01-10",
        "startDate": "2024-01-20",
    }

    response = client.post("/api/equipment", json=payload)

    assert response.status_code == 401


def test_master_cannot_create_for_foreign_workshop(client, master_headers, db_session):
    """Мастер МСЦ не может создать оборудование в ЭТЦ — 403."""
    payload = {
        "inventoryNumber": "EQ-TEST-004",
        "name": "Чужой цех",
        "workshopId": _workshop_id(db_session, "ЭТЦ"),
        "commissionDate": "2024-01-10",
        "startDate": "2024-01-20",
    }

    response = client.post("/api/equipment", json=payload, headers=master_headers)

    assert response.status_code == 403
    assert response.json()["error_code"] == "FORBIDDEN"


def test_master_sees_only_own_workshop(client, master_headers, db_session):
    """Мастер видит только оборудование своего цеха."""
    own = _workshop_id(db_session, "МСЦ")

    response = client.get("/api/equipment", params={"pageSize": 100}, headers=master_headers)

    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert items
    assert all(item["workshopId"] == own for item in items)

    forbidden = client.get(
        "/api/equipment",
        params={"workshopId": _workshop_id(db_session, "ЭТЦ")},
        headers=master_headers,
    )
    assert forbidden.status_code == 403


def test_master_cannot_open_foreign_equipment(client, master_headers):
    """Карточка оборудования другого цеха для мастера — 403."""
    response = client.get("/api/equipment/11", headers=master_headers)  # EQ-011, ЭТЦ

    assert response.status_code == 403


def test_change_status_writes_history(client, engineer_headers):
    """PATCH status меняет статус, история пополняется триггером."""
    before = client.get("/api/equipment/1", headers=engineer_headers).json()["data"]

    response = client.patch(
        "/api/equipment/1/status",
        json={"status": "В ремонте", "reason": "Плановый ремонт"},
        headers=engineer_headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "В ремонте"
    assert len(data["statusHistory"]) == len(before["statusHistory"]) + 1
    assert data["statusHistory"][0]["status"] == "В ремонте"


def test_change_status_invalid_value_returns_400(client, engineer_headers):
    """Неизвестный статус в PATCH — 400."""
    response = client.patch(
        "/api/equipment/1/status",
        json={"status": "Улетел"},
        headers=engineer_headers,
    )

    assert response.status_code == 400
    assert "status" in response.json()["message"]


def test_cannot_change_status_of_retired_equipment(client, engineer_headers):
    """Списанное оборудование нельзя вернуть в работу — 409."""
    response = client.patch(
        "/api/equipment/16/status",  # EQ-016, Выведено из эксплуатации
        json={"status": "В работе"},
        headers=engineer_headers,
    )

    assert response.status_code == 409
    assert response.json()["error_code"] == "CONFLICT"


def test_delete_equipment_with_orders_returns_409(client, admin_headers):
    """Удаление оборудования с заявками — 409, не 500."""
    response = client.delete("/api/equipment/1", headers=admin_headers)

    assert response.status_code == 409
    body = response.json()
    assert body["success"] is False
    assert "Невозможно удалить" in body["message"]


def test_delete_created_equipment_returns_200(client, engineer_headers, db_session):
    """Созданное без связей оборудование удаляется."""
    payload = {
        "inventoryNumber": "EQ-TEST-DEL",
        "name": "Временный станок",
        "workshopId": _workshop_id(db_session, "МСЦ"),
        "commissionDate": "2024-01-10",
        "startDate": "2024-01-20",
    }
    created = client.post("/api/equipment", json=payload, headers=engineer_headers)
    assert created.status_code == 201
    equipment_id = created.json()["data"]["id"]

    response = client.delete(f"/api/equipment/{equipment_id}", headers=engineer_headers)

    assert response.status_code == 200
    assert response.json()["success"] is True
    assert client.get(f"/api/equipment/{equipment_id}", headers=engineer_headers).status_code == 404


def test_update_equipment(client, engineer_headers):
    """PUT меняет только переданные поля."""
    response = client.put(
        "/api/equipment/1",
        json={"name": "Токарный станок (обновлён)", "criticality": 2},
        headers=engineer_headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["name"] == "Токарный станок (обновлён)"
    assert data["criticality"] == 2
    assert data["inventoryNumber"] == "EQ-001"


def test_create_with_invalid_dates_returns_400(client, engineer_headers, db_session):
    """Хронология дат проверяется до БД — 400 с полем."""
    payload = {
        "inventoryNumber": "EQ-TEST-DATES",
        "name": "Кривые даты",
        "workshopId": _workshop_id(db_session, "МСЦ"),
        "commissionDate": "2024-05-01",
        "startDate": "2024-01-01",
    }

    response = client.post("/api/equipment", json=payload, headers=engineer_headers)

    assert response.status_code == 400
    assert "commissionDate" in response.json()["message"]
    assert date.today() >= date(2024, 5, 1)
