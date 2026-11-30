"""Тесты справочника видов ТО: CRUD, 409 при деактивации/удалении, RBAC."""

from __future__ import annotations


def _find(items: list[dict], code: str) -> dict:
    return next(item for item in items if item["code"] == code)


def test_list_returns_active_types(client, admin_headers):
    """Справочник содержит 6 видов ТО из seed."""
    response = client.get("/api/maintenance-types", headers=admin_headers)

    assert response.status_code == 200
    body = response.json()
    assert body["success"] is True
    items = body["data"]
    assert len(items) == 6
    assert all(item["isActive"] for item in items)
    assert _find(items, "TO-1")["usageCount"] > 0


def test_list_requires_auth(client):
    """Без токена — 401."""
    assert client.get("/api/maintenance-types").status_code == 401


def test_create_update_delete_type(client, engineer_headers):
    """Полный CRUD нового вида ТО."""
    created = client.post(
        "/api/maintenance-types",
        json={
            "code": "TO-TEST",
            "name": "Тестовое ТО",
            "intervalDays": 14,
            "plannedDurationHours": 2.5,
        },
        headers=engineer_headers,
    )
    assert created.status_code == 201
    type_id = created.json()["data"]["id"]
    assert created.json()["data"]["usageCount"] == 0

    updated = client.put(
        f"/api/maintenance-types/{type_id}",
        json={"name": "Тестовое ТО (изм.)", "isActive": False},
        headers=engineer_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["name"] == "Тестовое ТО (изм.)"
    assert updated.json()["data"]["isActive"] is False

    deleted = client.delete(f"/api/maintenance-types/{type_id}", headers=engineer_headers)
    assert deleted.status_code == 200
    assert client.put(
        f"/api/maintenance-types/{type_id}", json={"name": "x"}, headers=engineer_headers
    ).status_code == 404


def test_create_duplicate_code_returns_409(client, engineer_headers):
    """Код вида ТО уникален."""
    response = client.post(
        "/api/maintenance-types",
        json={"code": "TO-1", "name": "Дубликат"},
        headers=engineer_headers,
    )

    assert response.status_code == 409
    assert "кодом" in response.json()["message"]


def test_create_without_name_returns_400(client, engineer_headers):
    """Отсутствие обязательного поля — 400 с указанием поля."""
    response = client.post(
        "/api/maintenance-types", json={"code": "TO-X"}, headers=engineer_headers
    )

    assert response.status_code == 400
    assert "name" in response.json()["message"]


def test_deactivate_type_with_active_schedule_returns_409(client, engineer_headers):
    """Деактивация ТО-1 с активными записями графика — 409."""
    response = client.put(
        "/api/maintenance-types/1",
        json={"isActive": False},
        headers=engineer_headers,
    )

    assert response.status_code == 409
    body = response.json()
    assert body["success"] is False
    assert "активных записей" in body["message"]


def test_delete_used_type_returns_409(client, engineer_headers):
    """Удаление используемого вида ТО — 409."""
    response = client.delete("/api/maintenance-types/1", headers=engineer_headers)

    assert response.status_code == 409
    assert "используется" in response.json()["message"]


def test_write_forbidden_for_master(client, master_headers):
    """Мастер не может менять справочник — 403."""
    response = client.post(
        "/api/maintenance-types",
        json={"code": "TO-M", "name": "Мастеру нельзя"},
        headers=master_headers,
    )

    assert response.status_code == 403
    assert response.json()["error_code"] == "FORBIDDEN"
