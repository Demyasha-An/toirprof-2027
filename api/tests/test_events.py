"""Тесты SSE: брокер, HTTP-поток, heartbeat, авторизация и публикация
события из сервиса при создании заявки.
"""

from __future__ import annotations

import asyncio
import threading

import pytest

from app.core.config import settings
from app.core.events import broker, format_sse, publish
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


def test_format_sse_shape():
    """Кадр SSE: event, одна строка data, пустая строка-разделитель."""
    frame = format_sse("ping", {"ok": True})
    assert frame == 'event: ping\ndata: {"ok":true}\n\n'


def test_sse_stream_requires_token(client):
    """Без токена поток не открывается."""
    response = client.get("/api/dashboard/events")
    assert response.status_code == 401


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
