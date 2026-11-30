"""Тесты заявок: создание, переходы, бригада, старт, завершение, закрытие,
списание, стоимость, RBAC, by-number, таймлайн."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update

from app.models import Equipment, Material, User, WorkOrder, Workshop
from tests.conftest import auth_headers, login


def _equipment_id(db_session, inv: str) -> int:
    return db_session.execute(
        select(Equipment.id).where(Equipment.inventory_number == inv)
    ).scalar_one()


def _material_id(db_session, sku: str) -> int:
    return db_session.execute(
        select(Material.id).where(Material.sku == sku)
    ).scalar_one()


def _create(client, headers, **overrides) -> dict:
    payload = {
        "orderType": "Плановая",
        "priority": "Средний",
        "equipmentId": 2,
        "title": "Тестовая заявка",
        "description": "Описание",
        "plannedStart": "2027-02-01",
        "plannedEnd": "2027-02-03",
    }
    payload.update(overrides)
    response = client.post("/api/work-orders", json=payload, headers=headers)
    return response


# ---------------------------------------------------------------------------
# Список и карточка
# ---------------------------------------------------------------------------


def test_list_work_orders(client, admin_headers):
    """Список заявок: пагинация, конверт."""
    response = client.get("/api/work-orders", headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 14
    assert len(data["items"]) <= 25


def test_list_filter_by_status_and_type(client, admin_headers):
    """Фильтры по статусу и типу."""
    response = client.get(
        "/api/work-orders", params={"status": "Создана", "orderType": "Плановая"},
        headers=admin_headers,
    )
    items = response.json()["data"]["items"]
    assert items
    assert all(i["status"] == "Создана" and i["orderType"] == "Плановая" for i in items)


def test_list_search_by_number(client, admin_headers):
    """Поиск по номеру."""
    response = client.get(
        "/api/work-orders", params={"search": "Z-2026-0001"}, headers=admin_headers
    )
    items = response.json()["data"]["items"]
    assert [i["number"] for i in items] == ["Z-2026-0001"]


def test_list_invalid_status_returns_400(client, admin_headers):
    """Неизвестный статус — 400."""
    response = client.get(
        "/api/work-orders", params={"status": "Летает"}, headers=admin_headers
    )
    assert response.status_code == 400


def test_detail_has_materials_timeline_cost(client, admin_headers):
    """Карточка содержит материалы, таймлайн и стоимость."""
    response = client.get("/api/work-orders/1", headers=admin_headers)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["number"] == "Z-2026-0001"
    assert data["materials"]
    assert data["materialCost"] > 0
    assert isinstance(data["timeline"], list)
    assert data["timeline"]


def test_detail_not_found_returns_404(client, admin_headers):
    """Несуществующая заявка — 404."""
    assert client.get("/api/work-orders/999999", headers=admin_headers).status_code == 404


def test_by_number_and_404(client, admin_headers):
    """Поиск по номеру и 404 для отсутствующего."""
    ok = client.get("/api/work-orders/by-number/Z-2026-0002", headers=admin_headers)
    assert ok.status_code == 200
    assert ok.json()["data"]["number"] == "Z-2026-0002"

    missing = client.get("/api/work-orders/by-number/Z-2099-9999", headers=admin_headers)
    assert missing.status_code == 404


# ---------------------------------------------------------------------------
# Создание
# ---------------------------------------------------------------------------


def test_create_planned_returns_201_with_generated_number(client, engineer_headers):
    """Создание плановой: 201, номер от БД, статус «Создана»."""
    response = _create(client, engineer_headers)

    assert response.status_code == 201
    data = response.json()["data"]
    assert data["status"] == "Создана"
    assert data["number"].startswith("Z-")
    assert data["orderType"] == "Плановая"


def test_create_emergency_without_reason_returns_400(client, engineer_headers):
    """Аварийная без причины отказа — 400 с указанием поля."""
    response = _create(
        client, engineer_headers, orderType="Аварийная", title="Авария"
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert "failureReason" in body["message"]


def test_create_emergency_with_reason_ok(client, engineer_headers):
    """Аварийная с причиной создаётся."""
    response = _create(
        client, engineer_headers, orderType="Аварийная", title="Авария",
        failureReason="Износ подшипника",
    )
    assert response.status_code == 201


def test_numbers_are_unique_and_increment(client, admin_headers):
    """Два создания подряд получают разные номера."""
    first = _create(client, admin_headers, title="A").json()["data"]["number"]
    second = _create(client, admin_headers, title="B").json()["data"]["number"]

    assert first != second


def test_create_invalid_dates_returns_4xx(client, admin_headers):
    """Плановое окончание раньше начала — 400 (валидация схемы)."""
    response = _create(
        client, admin_headers, plannedStart="2027-03-10", plannedEnd="2027-03-01"
    )
    assert response.status_code == 400


# ---------------------------------------------------------------------------
# Жизненный цикл
# ---------------------------------------------------------------------------


def _new_planned(client, headers, **kw) -> int:
    return _create(client, headers, **kw).json()["data"]["id"]


def test_illegal_transition_returns_409(client, admin_headers):
    """Переход Создана → Закрыта недопустим — 409."""
    wid = _new_planned(client, admin_headers)

    response = client.patch(
        f"/api/work-orders/{wid}/status", json={"status": "Закрыта"}, headers=admin_headers
    )
    assert response.status_code == 409
    assert response.json()["error_code"] == "CONFLICT"


def test_full_lifecycle(client, admin_headers):
    """Полный цикл: назначение → старт → завершение → закрытие."""
    wid = _new_planned(client, admin_headers)

    assigned = client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    assert assigned.status_code == 200
    assert assigned.json()["data"]["status"] == "Назначена"

    started = client.post(f"/api/work-orders/{wid}/start", headers=admin_headers)
    assert started.status_code == 200
    assert started.json()["data"]["status"] == "В работе"

    completed = client.post(
        f"/api/work-orders/{wid}/complete",
        json={"completionReport": "Работы выполнены"},
        headers=admin_headers,
    )
    assert completed.status_code == 200
    assert completed.json()["data"]["status"] == "Выполнена"

    closed = client.post(f"/api/work-orders/{wid}/close", json={}, headers=admin_headers)
    assert closed.status_code == 200
    data = closed.json()["data"]
    assert data["status"] == "Закрыта"
    assert data["closedAt"] is not None


def test_cancel_after_start_returns_409(client, admin_headers):
    """Отмена после начала работ запрещена — 409."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    client.post(f"/api/work-orders/{wid}/start", headers=admin_headers)

    response = client.patch(
        f"/api/work-orders/{wid}/status", json={"status": "Отменена"}, headers=admin_headers
    )
    assert response.status_code == 409


def test_close_before_complete_returns_409(client, admin_headers):
    """Закрыть невыполненную заявку нельзя — 409."""
    wid = _new_planned(client, admin_headers)
    response = client.post(f"/api/work-orders/{wid}/close", json={}, headers=admin_headers)
    assert response.status_code == 409


def test_status_patch_cannot_bypass_complete(client, admin_headers):
    """PATCH /status не переводит в «Выполнена» в обход списания и отчёта."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    client.post(f"/api/work-orders/{wid}/start", headers=admin_headers)

    response = client.patch(
        f"/api/work-orders/{wid}/status",
        json={"status": "Выполнена"},
        headers=admin_headers,
    )
    assert response.status_code == 409
    assert "complete" in response.json()["message"]

    detail = client.get(f"/api/work-orders/{wid}", headers=admin_headers).json()["data"]
    assert detail["status"] == "В работе"
    assert detail["actualEnd"] is None
    assert detail["materials"] == []


def test_status_patch_to_in_work_uses_start_semantics(client, admin_headers):
    """PATCH /status → «В работе» выставляет фактическое начало, как /start."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)

    response = client.patch(
        f"/api/work-orders/{wid}/status",
        json={"status": "В работе"},
        headers=admin_headers,
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "В работе"
    assert data["actualStart"] is not None


def test_status_patch_to_assigned_requires_crew(client, admin_headers):
    """PATCH /status → «Назначена» без выбранной бригады запрещён."""
    wid = _new_planned(client, admin_headers)
    response = client.patch(
        f"/api/work-orders/{wid}/status",
        json={"status": "Назначена"},
        headers=admin_headers,
    )
    assert response.status_code == 409
    assert "/crew" in response.json()["message"]


def test_status_patch_close_uses_close_checks(client, admin_headers, db_session):
    """PATCH /status → «Закрыта» требует отчёт, как специализированный /close."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    started = client.post(f"/api/work-orders/{wid}/start", headers=admin_headers)
    assert started.status_code == 200

    # Имитируем «Выполнена» без отчёта (так мог оставить старый дефект).
    db_session.execute(
        update(WorkOrder)
        .where(WorkOrder.id == wid)
        .values(
            status="Выполнена",
            actual_end=datetime.now(timezone.utc) + timedelta(seconds=1),
        )
    )
    db_session.flush()

    response = client.patch(
        f"/api/work-orders/{wid}/status",
        json={"status": "Закрыта"},
        headers=admin_headers,
    )
    assert response.status_code == 409
    assert "отчёт" in response.json()["message"]


def test_status_patch_close_success_after_complete(client, admin_headers):
    """После /complete общий переход в «Закрыта» проходит и ставит closedAt."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    client.post(f"/api/work-orders/{wid}/start", headers=admin_headers)
    client.post(
        f"/api/work-orders/{wid}/complete",
        json={"completionReport": "Работы выполнены"},
        headers=admin_headers,
    )

    response = client.patch(
        f"/api/work-orders/{wid}/status",
        json={"status": "Закрыта"},
        headers=admin_headers,
    )
    assert response.status_code == 200
    assert response.json()["data"]["closedAt"] is not None


def test_assign_crew_conflict_returns_409(client, admin_headers):
    """Пересечение интервалов одной бригады — 409."""
    first = _new_planned(
        client, admin_headers, plannedStart="2027-04-01", plannedEnd="2027-04-05"
    )
    second = _new_planned(
        client, admin_headers, plannedStart="2027-04-03", plannedEnd="2027-04-07"
    )
    assert client.post(
        f"/api/work-orders/{first}/crew", json={"crewId": 2}, headers=admin_headers
    ).status_code == 200

    response = client.post(
        f"/api/work-orders/{second}/crew", json={"crewId": 2}, headers=admin_headers
    )
    assert response.status_code == 409
    assert "занята" in response.json()["message"]


def test_complete_with_materials_writes_off(client, admin_headers, db_session):
    """Завершение списывает материалы и пересчитывает остаток."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    client.post(f"/api/work-orders/{wid}/start", headers=admin_headers)

    material_id = _material_id(db_session, "М-005")
    before = float(
        db_session.execute(select(Material.stock).where(Material.id == material_id)).scalar_one()
    )

    response = client.post(
        f"/api/work-orders/{wid}/complete",
        json={"completionReport": "Заменён подшипник",
              "materials": [{"materialId": material_id, "quantity": 3}]},
        headers=admin_headers,
    )
    assert response.status_code == 200

    cost = client.get(f"/api/work-orders/{wid}/cost", headers=admin_headers)
    assert cost.status_code == 200
    assert cost.json()["data"]["itemsCount"] == 1
    assert cost.json()["data"]["totalCost"] > 0

    db_session.expire_all()
    after = float(
        db_session.execute(select(Material.stock).where(Material.id == material_id)).scalar_one()
    )
    assert after == before - 3


def test_complete_with_shortage_returns_409(client, admin_headers, db_session):
    """Списание сверх остатка — 409 с указанием материала."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    client.post(f"/api/work-orders/{wid}/start", headers=admin_headers)

    material_id = _material_id(db_session, "М-003")
    response = client.post(
        f"/api/work-orders/{wid}/complete",
        json={"completionReport": "X",
              "materials": [{"materialId": material_id, "quantity": 999999}]},
        headers=admin_headers,
    )
    assert response.status_code == 409
    body = response.json()
    assert body["error_code"] == "CONFLICT"
    assert "недостаточно" in body["message"].lower()


def test_materials_endpoint(client, admin_headers):
    """GET materials отдаёт списания по заявке."""
    response = client.get("/api/work-orders/1/materials", headers=admin_headers)
    assert response.status_code == 200
    assert response.json()["data"]


# ---------------------------------------------------------------------------
# RBAC
# ---------------------------------------------------------------------------


def test_master_cannot_create_for_foreign_workshop(client, master_headers, db_session):
    """Мастер МСЦ не может создать заявку на оборудование ЭТЦ — 403."""
    foreign_id = _equipment_id(db_session, "EQ-011")  # ЭТЦ

    response = _create(client, master_headers, equipmentId=foreign_id, plannedStart=None, plannedEnd=None)

    assert response.status_code == 403
    assert response.json()["error_code"] == "FORBIDDEN"


def test_master_sees_only_own_workshop(client, master_headers, db_session):
    """Мастер видит только заявки своего цеха."""
    own = db_session.execute(
        select(Workshop.id).where(Workshop.code == "МСЦ")
    ).scalar_one()

    response = client.get("/api/work-orders", params={"pageSize": 100}, headers=master_headers)
    assert response.status_code == 200
    items = response.json()["data"]["items"]
    assert items
    assert all(item["workshopId"] == own for item in items)


def test_crew_member_can_start_and_complete_assigned_crew_order(client, admin_headers):
    """Член назначенной бригады начинает и завершает заявку."""
    wid = _new_planned(
        client, admin_headers, plannedStart="2027-05-01", plannedEnd="2027-05-03"
    )
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    crew_headers = auth_headers(login(client, "kuznetsov@pmz.ru"))

    started = client.post(f"/api/work-orders/{wid}/start", headers=crew_headers)
    assert started.status_code == 200
    assert started.json()["data"]["status"] == "В работе"

    completed = client.post(
        f"/api/work-orders/{wid}/complete",
        json={"completionReport": "Работы выполнены бригадой"},
        headers=crew_headers,
    )
    assert completed.status_code == 200
    assert completed.json()["data"]["status"] == "Выполнена"


def test_crew_member_of_other_crew_gets_403(client, admin_headers):
    """Член чужой бригады не может начать/завершить назначенную заявку."""
    wid = _new_planned(
        client, admin_headers, plannedStart="2027-05-10", plannedEnd="2027-05-12"
    )
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)
    foreign_headers = auth_headers(login(client, "sokolov@pmz.ru"))  # бригада №2

    started = client.post(f"/api/work-orders/{wid}/start", headers=foreign_headers)
    assert started.status_code == 403
    assert "не назначена" in started.json()["message"]

    completed = client.post(
        f"/api/work-orders/{wid}/complete",
        json={"completionReport": "Попытка"},
        headers=foreign_headers,
    )
    assert completed.status_code == 403


def test_crew_member_assigned_personally_can_start(client, admin_headers, db_session):
    """Явно назначенный пользователь (assignedTo) может работать вне своей бригады."""
    kuznetsov = db_session.execute(
        select(User).where(User.email == "kuznetsov@pmz.ru")
    ).scalar_one()
    wid = _new_planned(
        client, admin_headers, plannedStart="2027-05-15", plannedEnd="2027-05-17"
    )
    client.post(
        f"/api/work-orders/{wid}/crew",
        json={"crewId": 2, "assignedTo": kuznetsov.id},
        headers=admin_headers,
    )
    crew_headers = auth_headers(login(client, "kuznetsov@pmz.ru"))

    response = client.post(f"/api/work-orders/{wid}/start", headers=crew_headers)
    assert response.status_code == 200


def test_create_without_token_returns_401(client):
    """Создание без токена — 401."""
    response = client.post(
        "/api/work-orders", json={"orderType": "Текущая", "priority": "Низкий",
                                  "equipmentId": 1, "title": "Без токена"}
    )
    assert response.status_code == 401


def test_timeline_reflects_status_changes(client, admin_headers):
    """Таймлайн пополняется при переходах статуса."""
    wid = _new_planned(client, admin_headers)
    client.post(f"/api/work-orders/{wid}/crew", json={"crewId": 1}, headers=admin_headers)

    detail = client.get(f"/api/work-orders/{wid}", headers=admin_headers)
    timeline = detail.json()["data"]["timeline"]
    statuses = {item["toStatus"] for item in timeline}
    assert "Создана" in statuses
    assert "Назначена" in statuses
