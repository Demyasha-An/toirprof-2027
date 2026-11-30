"""Тесты SSE: брокер, HTTP-поток, heartbeat, авторизация и публикация
события из сервиса при создании заявки.
"""

from __future__ import annotations

import asyncio
import threading

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.events import broker, format_sse, publish
from app.core.rbac import event_workshop_scope
from app.models import User
from tests.conftest import auth_headers, login


def test_broker_delivers_from_thread():
    """publish из другого потока доходит до подписчика в event loop."""

    async def scenario():
        subscriber = broker.subscribe()

        def producer():
            publish("work_order.created", {"id": 42, "number": "Z-2026-0042"})

        threading.Thread(target=producer).start()
        try:
            return await asyncio.wait_for(subscriber.queue.get(), timeout=2)
        finally:
            broker.unsubscribe(subscriber)

    message = asyncio.run(scenario())

    assert message.startswith("event: work_order.created\n")
    assert '"number":"Z-2026-0042"' in message
    assert message.endswith("\n\n")


def test_broker_unsubscribe_stops_delivery():
    """После отписки сообщения не накапливаются."""

    async def scenario():
        subscriber = broker.subscribe()
        broker.unsubscribe(subscriber)
        publish("material.low_stock", {"materialId": 1})
        await asyncio.sleep(0.05)
        return subscriber.queue.empty()

    assert asyncio.run(scenario()) is True


def test_broker_scope_does_not_leak_other_workshops():
    """Подписчик цеха №1 не получает события цеха №2."""

    async def scenario():
        subscriber = broker.subscribe(frozenset({1}))
        try:
            publish("work_order.created", {"id": 2, "workshopId": 2})
            await asyncio.sleep(0.05)
            foreign_blocked = subscriber.queue.empty()

            publish("work_order.created", {"id": 1, "workshopId": 1})
            message = await asyncio.wait_for(subscriber.queue.get(), timeout=2)
            return foreign_blocked, message
        finally:
            broker.unsubscribe(subscriber)

    foreign_blocked, message = asyncio.run(scenario())

    assert foreign_blocked is True
    assert '"id":1' in message
    assert '"workshopId":1' in message


def test_broker_delivers_unscoped_events():
    """События без workshopId (например, остаток склада) остаются общими."""

    async def scenario():
        subscriber = broker.subscribe(frozenset())
        try:
            publish("material.low_stock", {"materialId": 7})
            return await asyncio.wait_for(subscriber.queue.get(), timeout=2)
        finally:
            broker.unsubscribe(subscriber)

    message = asyncio.run(scenario())

    assert "event: material.low_stock" in message


def test_event_workshop_scope_by_role(db_session):
    """Мастер и член бригады ограничены своим цехом, глобальные роли — нет."""
    admin = db_session.execute(
        select(User).where(User.email == "admin@pmz.ru")
    ).scalar_one()
    master = db_session.execute(
        select(User).where(User.email == "ivanov@pmz.ru")
    ).scalar_one()
    crew = db_session.execute(
        select(User).where(User.email == "kuznetsov@pmz.ru")
    ).scalar_one()

    assert event_workshop_scope(db_session, admin) is None
    assert event_workshop_scope(db_session, master) == frozenset({1})
    assert event_workshop_scope(db_session, crew) == frozenset({1})


def test_format_sse_shape():
    """Кадр SSE: event, одна строка data, пустая строка-разделитель."""
    frame = format_sse("ping", {"ok": True})
    assert frame == 'event: ping\ndata: {"ok":true}\n\n'


def test_sse_stream_requires_token(client):
    """Без токена поток не открывается."""
    response = client.get("/api/dashboard/events")
    assert response.status_code == 401


def test_sse_query_token_is_validated(client):
    """Мусор в ?token= не считается доверенным — 401, а не поток."""
    response = client.get("/api/dashboard/events?token=not-a-jwt")
    assert response.status_code == 401
    assert response.json()["error_code"] in ("INVALID_TOKEN", "UNAUTHORIZED")


def test_sse_stream_ping(client, monkeypatch):
    """Поток открывается, отдаёт text/event-stream и heartbeat ping."""
    monkeypatch.setattr(settings, "sse_heartbeat_seconds", 0.05)
    token = login(client, "admin@pmz.ru")

    lines: list[str] = []
    with client.stream("GET", f"/api/dashboard/events?token={token}") as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        for line in response.iter_lines():
            lines.append(line)
            if len(lines) >= 4:
                break

    assert lines[0] == ": connected"
    assert "event: ping" in lines
    assert any(line.startswith("data: ") for line in lines)


def test_sse_receives_work_order_created(client, admin_headers):
    """Создание заявки публикует work_order.created, событие приходит в поток."""
    token = login(client, "admin@pmz.ru")
    payload = {
        "orderType": "Плановая",
        "priority": "Средний",
        "equipmentId": 2,
        "title": "Заявка для SSE",
        "plannedStart": "2027-03-01",
        "plannedEnd": "2027-03-02",
    }

    async def scenario():
        subscriber = broker.subscribe()

        def create() -> int:
            response = client.post(
                "/api/work-orders", json=payload, headers=auth_headers(token)
            )
            return response.status_code

        try:
            status = await asyncio.to_thread(create)
            assert status == 201
            return await asyncio.wait_for(subscriber.queue.get(), timeout=5)
        finally:
            broker.unsubscribe(subscriber)

    message = asyncio.run(scenario())

    assert "event: work_order.created" in message
    assert "Заявка для SSE" not in message  # в событии только идентификаторы


def test_sse_scoped_subscriber_skips_foreign_workshop(client):
    """Событие создания заявки другого цеха не доходит до подписчика цеха №1."""
    token = login(client, "admin@pmz.ru")

    def payload(equipment_id: int, title: str) -> dict:
        return {
            "orderType": "Плановая",
            "priority": "Средний",
            "equipmentId": equipment_id,
            "title": title,
            "plannedStart": "2027-06-01",
            "plannedEnd": "2027-06-02",
        }

    async def scenario():
        subscriber = broker.subscribe(frozenset({1}))
        try:
            foreign = await asyncio.to_thread(
                lambda: client.post(
                    "/api/work-orders",
                    json=payload(6, "Чужой цех"),
                    headers=auth_headers(token),
                ).status_code
            )
            assert foreign == 201
            await asyncio.sleep(0.1)
            foreign_blocked = subscriber.queue.empty()

            own = await asyncio.to_thread(
                lambda: client.post(
                    "/api/work-orders",
                    json=payload(2, "Свой цех"),
                    headers=auth_headers(token),
                ).status_code
            )
            assert own == 201
            message = await asyncio.wait_for(subscriber.queue.get(), timeout=5)
            return foreign_blocked, message
        finally:
            broker.unsubscribe(subscriber)

    foreign_blocked, message = asyncio.run(scenario())

    assert foreign_blocked is True
    assert '"workshopId":1' in message
