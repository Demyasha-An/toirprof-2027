"""Тесты отчётов: каталог, экспорт PDF/XLSX, скачивание, TTL 15 с → 410,
неверный токен → 404, ошибки периода и типа, ограничение мастера цехом.
"""

from __future__ import annotations

import time
import uuid

import pytest

from app.core.config import settings

REPORT_TYPES = ("workshop-summary", "downtime", "work-orders", "materials")
PERIOD = {"dateFrom": "2026-01-01", "dateTo": "2026-12-31"}


@pytest.fixture
def report_dir(tmp_path, monkeypatch):
    """Изолированный каталог отчётов, чтобы не мусорить в api/var."""
    monkeypatch.setattr(settings, "report_dir", str(tmp_path))
    return tmp_path


def _export(client, headers, report_type: str, **params) -> dict:
    body = {"reportType": report_type, "params": {**PERIOD, **params}}
    response = client.post("/api/reports/export", json=body, headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def test_list_report_types(client, admin_headers):
    """Каталог отчётов: четыре типа, форматы и параметры."""
    response = client.get("/api/reports", headers=admin_headers)

    assert response.status_code == 200
    payload = response.json()
    assert payload["success"] is True
    types = {item["code"]: item for item in payload["data"]}
    assert set(types) == set(REPORT_TYPES)
    assert types["workshop-summary"]["format"] == "pdf"
    assert types["work-orders"]["format"] == "xlsx"
    assert any(param["name"] == "dateFrom" for param in types["downtime"]["params"])


@pytest.mark.parametrize(
    ("report_type", "content_type", "magic"),
    [
        ("workshop-summary", "application/pdf", b"%PDF"),
        ("downtime", "application/pdf", b"%PDF"),
        (
            "work-orders",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            b"PK",
        ),
        (
            "materials",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            b"PK",
        ),
    ],
)
def test_export_and_download(
    client, admin_headers, report_dir, report_type, content_type, magic
):
    """Экспорт создаёт файл с UUID-именем, скачивание отдаёт правильный MIME."""
    data = _export(client, admin_headers, report_type)

    assert data["contentType"] == content_type
    assert data["url"] == f"/api/reports/download/{data['token']}"
    assert data["sizeBytes"] > 0
    assert data["expiresAt"]

    file_path = report_dir / f"{data['token']}.{'pdf' if magic == b'%PDF' else 'xlsx'}"
    assert file_path.exists(), "файл отчёта должен быть записан на диск"
    # Имя файла — UUID, без пользовательских данных.
    assert uuid.UUID(file_path.stem)

    download = client.get(data["url"])
    assert download.status_code == 200
    assert download.headers["content-type"].startswith(content_type)
    assert download.content.startswith(magic)
    assert len(download.content) == data["sizeBytes"]


def test_download_expires_after_ttl(client, admin_headers, report_dir, monkeypatch):
    """После TTL ссылка отдаёт 410 Gone, файл удаляется."""
    monkeypatch.setattr(settings, "report_ttl_seconds", 1)

    data = _export(client, admin_headers, "downtime")
    file_path = report_dir / f"{data['token']}.pdf"
    assert file_path.exists()

    time.sleep(1.1)

    response = client.get(data["url"])
    assert response.status_code == 410
    body = response.json()
    assert body["success"] is False
    assert body["error_code"] == "REPORT_EXPIRED"
    assert "истёк" in body["message"]
    assert not file_path.exists()


def test_download_unknown_token_returns_404(client):
    """Неизвестный токен — 404 в конверте."""
    response = client.get(f"/api/reports/download/{uuid.uuid4().hex}")

    assert response.status_code == 404
    assert response.json()["error_code"] == "NOT_FOUND"


def test_export_unknown_type_returns_400(client, admin_headers, report_dir):
    """Неизвестный тип отчёта — 400 с перечнем допустимых."""
    response = client.post(
        "/api/reports/export",
        json={"reportType": "balance", "params": PERIOD},
        headers=admin_headers,
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert "reportType" in body["message"]


def test_export_reversed_period_returns_400(client, admin_headers, report_dir):
    """Окончание периода раньше начала — 400."""
    response = client.post(
        "/api/reports/export",
        json={
            "reportType": "materials",
            "params": {"dateFrom": "2026-05-01", "dateTo": "2026-01-01"},
        },
        headers=admin_headers,
    )

    assert response.status_code == 400
    assert "dateTo" in response.json()["message"]


def test_export_requires_auth(client, report_dir):
    """Без токена — 401."""
    response = client.post(
        "/api/reports/export",
        json={"reportType": "downtime", "params": PERIOD},
    )
    assert response.status_code == 401


def test_export_unknown_workshop_returns_400(client, admin_headers, report_dir):
    """Несуществующий цех — 400."""
    response = client.post(
        "/api/reports/export",
        json={
            "reportType": "workshop-summary",
            "params": {**PERIOD, "workshopId": 99999},
        },
        headers=admin_headers,
    )
    assert response.status_code == 400


def test_master_limited_to_own_workshop(client, master_headers, report_dir, db_session):
    """Мастер чужого цеха получает 403, свой цех — отчёт формируется."""
    from app.models import User
    from sqlalchemy import select

    master = db_session.execute(
        select(User).where(User.email == "ivanov@pmz.ru")
    ).scalar_one()
    foreign_workshop = 1 if master.workshop_id != 1 else 2

    forbidden = client.post(
        "/api/reports/export",
        json={
            "reportType": "workshop-summary",
            "params": {**PERIOD, "workshopId": foreign_workshop},
        },
        headers=master_headers,
    )
    assert forbidden.status_code == 403

    own = client.post(
        "/api/reports/export",
        json={"reportType": "workshop-summary", "params": PERIOD},
        headers=master_headers,
    )
    assert own.status_code == 200
