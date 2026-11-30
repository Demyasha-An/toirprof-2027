"""Тесты графика ТО: список, upcoming/overdue, CRUD, создание заявки из записи."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select

from app.models import Equipment, MaintenanceSchedule, MaintenanceType


def _planned_2027(db_session) -> MaintenanceSchedule:
    """Запланированная запись 2027 года без связанной заявки."""
    return db_session.execute(
        select(MaintenanceSchedule)
        .where(
            MaintenanceSchedule.status == "Запланировано",
            MaintenanceSchedule.planned_date >= date(2027, 1, 1),
            MaintenanceSchedule.work_order_id.is_(None),
        )
        .order_by(MaintenanceSchedule.planned_date)
    ).scalars().first()


def test_schedule_list(client, admin_headers):
    """Список записей графика с пагинацией."""
    response = client.get("/api/maintenance-schedule", headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 22
    assert all("isOverdue" in item for item in data["items"])


def test_schedule_list_filter_by_status(client, admin_headers):
    """Фильтр по статусу."""
    response = client.get(
        "/api/maintenance-schedule", params={"status": "Запланировано"}, headers=admin_headers
    )
    items = response.json()["data"]["items"]
    assert items
    assert all(item["status"] == "Запланировано" for item in items)


def test_schedule_invalid_status_returns_400(client, admin_headers):
    """Неизвестный статус — 400."""
    response = client.get(
        "/api/maintenance-schedule", params={"status": "Неизвестно"}, headers=admin_headers
    )
    assert response.status_code == 400


def test_schedule_upcoming(client, admin_headers):
    """upcoming с большим окном возвращает записи 2027 без просрочки."""
    response = client.get(
        "/api/maintenance-schedule/upcoming", params={"days": 365}, headers=admin_headers
    )
    assert response.status_code == 200
    items = response.json()["data"]
    assert items
    assert all(item["plannedDate"] >= date.today().isoformat() for item in items)


def test_schedule_overdue(client, admin_headers, db_session):
    """overdue: делаем запись в прошлом и находим её."""
    equipment = db_session.execute(select(Equipment).limit(1)).scalars().first()
    mtype = db_session.execute(select(MaintenanceType).limit(1)).scalars().first()
    past = date.today() - timedelta(days=10)
    created = client.post(
        "/api/maintenance-schedule",
        json={"equipmentId": equipment.id, "maintenanceTypeId": mtype.id,
              "plannedDate": past.isoformat()},
        headers=admin_headers,
    )
    assert created.status_code == 201
    rid = created.json()["data"]["id"]

    response = client.get("/api/maintenance-schedule/overdue", headers=admin_headers)
    assert response.status_code == 200
    ids = [item["id"] for item in response.json()["data"]]
    assert rid in ids
    overdue_item = next(item for item in response.json()["data"] if item["id"] == rid)
    assert overdue_item["isOverdue"] is True


def test_schedule_crud(client, admin_headers, db_session):
    """Создание, изменение, смена статуса, удаление."""
    equipment = db_session.execute(select(Equipment).limit(1)).scalars().first()
    mtype = db_session.execute(select(MaintenanceType).limit(1)).scalars().first()

    created = client.post(
        "/api/maintenance-schedule",
        json={"equipmentId": equipment.id, "maintenanceTypeId": mtype.id,
              "plannedDate": "2027-08-01", "notes": "Тест"},
        headers=admin_headers,
    )
    assert created.status_code == 201
    rid = created.json()["data"]["id"]

    updated = client.put(
        f"/api/maintenance-schedule/{rid}", json={"notes": "Изменено"}, headers=admin_headers
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["notes"] == "Изменено"

    status = client.patch(
        f"/api/maintenance-schedule/{rid}/status", json={"status": "Назначено"},
        headers=admin_headers,
    )
    assert status.status_code == 200
    assert status.json()["data"]["status"] == "Назначено"

    deleted = client.delete(f"/api/maintenance-schedule/{rid}", headers=admin_headers)
    assert deleted.status_code == 200


def test_schedule_duplicate_slot_returns_409(client, admin_headers, db_session):
    """Дубль слота (оборудование+тип+дата) — 409."""
    row = db_session.execute(
        select(MaintenanceSchedule).where(MaintenanceSchedule.status == "Запланировано")
    ).scalars().first()

    response = client.post(
        "/api/maintenance-schedule",
        json={"equipmentId": row.equipment_id, "maintenanceTypeId": row.maintenance_type_id,
              "plannedDate": row.planned_date.isoformat()},
        headers=admin_headers,
    )
    assert response.status_code == 409


def test_plan_from_schedule_creates_order(client, admin_headers, db_session):
    """Создание заявки из записи: статус заявки «Создана», запись → «Назначено»."""
    record = _planned_2027(db_session)

    response = client.post(f"/api/maintenance-schedule/{record.id}/plan", headers=admin_headers)

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["orderType"] == "Плановая"
    assert data["equipmentId"] == record.equipment_id
    assert data["number"].startswith("Z-")

    refreshed = client.get(f"/api/maintenance-schedule/{record.id}", headers=admin_headers)
    refreshed_data = refreshed.json()["data"]
    assert refreshed_data["status"] == "Назначено"
    assert refreshed_data["workOrderId"] == data["id"]


def test_plan_from_schedule_twice_returns_409(client, admin_headers, db_session):
    """Повторное создание заявки из записи — 409."""
    record = _planned_2027(db_session)
    first = client.post(f"/api/maintenance-schedule/{record.id}/plan", headers=admin_headers)
    assert first.status_code == 201

    second = client.post(f"/api/maintenance-schedule/{record.id}/plan", headers=admin_headers)
    assert second.status_code == 409
    assert second.json()["error_code"] == "CONFLICT"
