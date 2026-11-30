"""Тесты аналитики: dashboard, analytics, downtime, crews — осмысленные числа."""

from __future__ import annotations

from datetime import date

from app.services import analytics as analytics_service


def test_analytics_downtime_clips_interval_to_period(db_session):
    """Топ оборудования считает простой в границах периода, а не целиком."""
    report = analytics_service.downtime(
        db_session, date(2026, 2, 3), date(2026, 2, 3), None, "day"
    )
    item = next(
        row for row in report.top_equipment if row.inventory_number == "EQ-006"
    )
    # Z-2026-0004: 03.02 07:00 → 04.02 00:00 = 17 часов, а не 23.
    assert item.total_downtime_hours == 17.0


def test_dashboard_summary(client, admin_headers):
    """Сводка дашборда: парк оборудования и срезы непусты."""
    response = client.get(
        "/api/dashboard/summary",
        params={"dateFrom": "2026-01-01", "dateTo": "2026-12-31"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    # 15 единиц в работе/ремонте/простое (списанная исключена).
    assert data["totalEquipment"] == 15
    assert data["inRepair"] >= 1
    assert data["byStatus"]
    assert data["byWorkshop"]
    assert data["byPriority"]
    assert "downtimeHours30d" in data


def test_dashboard_summary_workshop_scope(client, admin_headers):
    """Сводка фильтруется по цеху."""
    response = client.get(
        "/api/dashboard/summary", params={"workshopId": 1}, headers=admin_headers
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["totalEquipment"] < 15


def test_analytics_report(client, admin_headers):
    """Аналитика: распределения и тренд."""
    response = client.get(
        "/api/analytics", params={"period": "month",
                                  "dateFrom": "2026-01-01", "dateTo": "2026-12-31"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["granularity"] == "month"
    assert data["equipmentByStatus"]
    assert sum(x["value"] for x in data["equipmentByStatus"]) > 0
    assert data["ordersByWorkshop"]
    assert data["ordersByType"]
    assert data["trend"]


def test_analytics_invalid_period_returns_400(client, admin_headers):
    """Окончание периода раньше начала — 400."""
    response = client.get(
        "/api/analytics", params={"dateFrom": "2026-06-01", "dateTo": "2026-01-01"},
        headers=admin_headers,
    )
    assert response.status_code == 400


def test_analytics_downtime(client, admin_headers):
    """Динамика простоев: топ оборудования по простоям в 2026 году."""
    response = client.get(
        "/api/analytics/downtime",
        params={"dateFrom": "2026-01-01", "dateTo": "2026-12-31", "period": "month"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["timeline"]
    assert data["topEquipment"]
    assert all(item["totalDowntimeHours"] >= 0 for item in data["topEquipment"])
    assert len(data["topEquipment"]) <= 5


def test_analytics_crews(client, admin_headers):
    """Рейтинг бригад: 3 бригады, рейтинг определён."""
    response = client.get(
        "/api/analytics/crews",
        params={"dateFrom": "2026-01-01", "dateTo": "2026-12-31"},
        headers=admin_headers,
    )

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["crews"]) == 3
    crew = data["crews"][0]
    assert crew["assigned"] >= 0
    assert 0.0 <= crew["rating"] <= 5.0
    # Отсортировано по убыванию рейтинга.
    ratings = [c["rating"] for c in data["crews"]]
    assert ratings == sorted(ratings, reverse=True)


def test_analytics_requires_auth(client):
    """Без токена — 401."""
    assert client.get("/api/dashboard/summary").status_code == 401
