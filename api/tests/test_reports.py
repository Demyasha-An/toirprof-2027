"""Тесты отчётов: каталог, экспорт PDF/XLSX, скачивание, TTL 15 с → 410,
неверный токен → 404, ошибки периода и типа, ограничение мастера цехом.
"""

from __future__ import annotations

import os
import time
import uuid
from datetime import date, datetime, timezone

import pytest
from sqlalchemy import text

from app.core.config import settings
from app.services import reports as reports_service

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


def test_all_workshops_uses_period_end_not_today(db_session):
    """Сводка по всем цехам считает «просрочено»/«открыто» на конец периода."""
    feb = reports_service._sections_all_workshops(
        db_session, date(2026, 1, 1), date(2026, 2, 28)
    )
    orders = next(item for item in feb if item["section"] == "Заявки")
    assert next(row for row in orders["rows"] if row["item"] == "Просрочено")["value"] == 0

    march = reports_service._sections_all_workshops(
        db_session, date(2026, 3, 1), date(2026, 3, 3)
    )
    orders = next(item for item in march if item["section"] == "Заявки")
    assert (
        next(row for row in orders["rows"] if row["item"] == "Открыто на конец периода")[
            "value"
        ]
        == 1
    )


def test_downtime_report_clips_interval_to_period(db_session):
    """Простой заявки, пересекающей границу периода, обрезается периодом."""
    rows = reports_service._downtime_rows(
        db_session, date(2026, 2, 3), date(2026, 2, 3), None
    )
    row = next(item for item in rows if item["number"] == "Z-2026-0004")
    # 03.02 07:00 → 04.02 00:00 = 17 часов, а не полные 23 часа.
    assert row["hours"] == 17.0


def test_workshop_report_function_is_historical(db_session):
    """Функция БД считает период на dateTo, а не на CURRENT_DATE/статус сейчас.

    Тест не зависит от seed: создаёт отдельный цех и две закрытые заявки с
    фиксированными датами 2020 года. Первая закрыта уже после конца периода,
    поэтому на 29.02.2020 была открыта и просрочена; вторая закрыта до конца
    периода и в счётчики не попадает.
    """
    suffix = uuid.uuid4().hex[:8].upper()
    workshop_id = db_session.execute(
        text(
            "INSERT INTO workshops (code, name) VALUES (:code, :name) RETURNING id"
        ),
        {"code": f"HIST-{suffix}", "name": f"Исторический тест {suffix}"},
    ).scalar_one()
    equipment_id = db_session.execute(
        text(
            "INSERT INTO equipment (inventory_number, name, workshop_id, "
            "commission_date, start_date, status, criticality, created_by) "
            "VALUES (:inv, :name, :wid, DATE '2020-01-01', DATE '2020-01-01', "
            "'В работе', 3, (SELECT id FROM users WHERE email = 'admin@pmz.ru')) "
            "RETURNING id"
        ),
        {"inv": f"HIST-EQ-{suffix}", "name": "Исторический станок", "wid": workshop_id},
    ).scalar_one()

    def insert_closed_order(
        title: str,
        planned_end: date,
        actual_start: datetime,
        actual_end: datetime,
    ) -> None:
        db_session.execute(
            text(
                "INSERT INTO work_orders (number, order_type, equipment_id, "
                "created_by, priority, status, title, description, planned_start, "
                "planned_end, actual_start, actual_end, completion_report, "
                "closed_at, created_at) "
                "VALUES ('', 'Плановая', :eid, "
                "(SELECT id FROM users WHERE email = 'admin@pmz.ru'), 'Средний', "
                "'Закрыта', :title, 'Исторический тест', DATE '2020-01-02', :pe, "
                ":as, :ae, 'Работы выполнены', :ae, :created)"
            ),
            {
                "eid": equipment_id,
                "title": title,
                "pe": planned_end,
                "as": actual_start,
                "ae": actual_end,
                "created": datetime(2020, 1, 1, 8, 0, tzinfo=timezone.utc),
            },
        )

    # Была открыта на конец февраля и просрочена, закрыта только в марте.
    insert_closed_order(
        "Закрыта после периода",
        planned_end=date(2020, 2, 10),
        actual_start=datetime(2020, 2, 20, tzinfo=timezone.utc),
        actual_end=datetime(2020, 3, 10, tzinfo=timezone.utc),
    )
    # Закрыта до конца периода — в исторические счётчики не входит.
    insert_closed_order(
        "Закрыта до периода",
        planned_end=date(2020, 1, 10),
        actual_start=datetime(2020, 1, 10, tzinfo=timezone.utc),
        actual_end=datetime(2020, 1, 20, tzinfo=timezone.utc),
    )

    values = dict(
        db_session.execute(
            text(
                "SELECT item, value_num FROM generate_workshop_report("
                ":wid, DATE '2020-01-01', DATE '2020-02-29') "
                "WHERE item IN ('Просрочено', 'Открыто на конец периода')"
            ),
            {"wid": workshop_id},
        ).all()
    )

    assert values["Просрочено"] == 1
    assert values["Открыто на конец периода"] == 1


def test_ttl_starts_after_report_file_created(client, admin_headers, report_dir, monkeypatch):
    """TTL отсчитывается от создания файла, а не от начала рендера."""
    monkeypatch.setattr(settings, "report_ttl_seconds", 1)
    original = reports_service._render_materials

    def slow_render(*args, **kwargs):
        time.sleep(0.25)
        return original(*args, **kwargs)

    monkeypatch.setattr(reports_service, "_render_materials", slow_render)
    before = datetime.now(timezone.utc)

    data = _export(client, admin_headers, "materials")
    record = reports_service._STORE[data["token"]]

    assert (record.created_at - before).total_seconds() >= 0.2
    assert (record.expires_at - record.created_at).total_seconds() == 1.0


def test_expired_known_token_returns_410_after_cleanup(
    client, admin_headers, report_dir, monkeypatch
):
    """После уборки известный просроченный токен остаётся 410, а не 404."""
    monkeypatch.setattr(settings, "report_ttl_seconds", 1)
    data = _export(client, admin_headers, "downtime")
    time.sleep(1.1)

    assert reports_service.cleanup_expired() >= 1
    assert data["token"] in reports_service._EXPIRED

    response = client.get(data["url"])
    assert response.status_code == 410
    assert response.json()["error_code"] == "REPORT_EXPIRED"


def test_cleanup_deletes_only_own_report_files(
    client, admin_headers, report_dir, monkeypatch
):
    """Уборка не трогает чужие файлы и .gitkeep, удаляет только UUID-отчёты."""
    monkeypatch.setattr(settings, "report_ttl_seconds", 1)
    old = time.time() - 700

    foreign = report_dir / "notes.txt"
    foreign.write_text("не отчёт", encoding="utf-8")
    os.utime(foreign, (old, old))

    keep = report_dir / ".gitkeep"
    keep.write_text("", encoding="utf-8")
    os.utime(keep, (old, old))

    stale_report = report_dir / f"{'a' * 32}.pdf"
    stale_report.write_bytes(b"%PDF old")
    os.utime(stale_report, (old, old))

    _export(client, admin_headers, "downtime")

    assert not stale_report.exists()
    assert foreign.exists()
    assert keep.exists()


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
