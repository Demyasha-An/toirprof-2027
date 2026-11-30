"""In-process брокер событий для SSE (Server-Sent Events).

Устройство:

* каждый подписчик — собственная ``asyncio.Queue`` в том event loop, где
  открыт SSE-поток;
* ``publish(...)`` вызывается из синхронного кода сервисов (в том числе из
  потоков ``TestClient``/Uvicorn), поэтому сообщение кладётся в очередь через
  ``loop.call_soon_threadsafe`` — это потокобезопасно;
* подписчики хранятся в множестве под блокировкой; закрытые/упавшие циклы
  автоматически отписываются;
* очередь ограничена, при переполнении самое старое сообщение отбрасывается —
  медленный клиент не тормозит сервис.

Публикация никогда не выбрасывает исключение: события — побочный эффект,
ошибка доставки не должна ломать бизнес-операцию.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

logger = logging.getLogger("toirprof.api.events")

# Допустимые типы событий (используются клиентами для инвалидации кэша).
EVENT_TYPES = (
    "work_order.created",
    "work_order.status_changed",
    "equipment.status_changed",
    "schedule.updated",
    "material.low_stock",
)


def format_sse(event: str, data: dict[str, Any]) -> str:
    """Собирает кадр SSE: ``event:`` + одна строка ``data:`` + пустая строка."""
    payload = json.dumps(data, ensure_ascii=False, default=str, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


@dataclass(eq=False)
class Subscriber:
    """Одна подписка: очередь сообщений и цикл, в котором она живёт."""

    loop: asyncio.AbstractEventLoop
    queue: asyncio.Queue[str] = field(default_factory=lambda: asyncio.Queue(maxsize=200))


class EventBroker:
    """Потокобезопасный брокер «издатель → подписчики» внутри процесса."""

    def __init__(self) -> None:
        self._subscribers: set[Subscriber] = set()
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ подписка
    def subscribe(self) -> Subscriber:
        """Создаёт подписчика в текущем event loop."""
        loop = asyncio.get_running_loop()
        subscriber = Subscriber(loop=loop)
        with self._lock:
            self._subscribers.add(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: Subscriber) -> None:
        """Удаляет подписку (идемпотентно)."""
        with self._lock:
            self._subscribers.discard(subscriber)

    @property
    def subscriber_count(self) -> int:
        """Сколько клиентов сейчас слушают поток."""
        with self._lock:
            return len(self._subscribers)

    # ------------------------------------------------------------------ публикация
    def publish(self, event: str, data: dict[str, Any] | None = None) -> None:
        """Публикует событие всем подписчикам. Никогда не бросает исключение."""
        if not self._subscribers:
            return

        message = format_sse(
            event,
            {
                "event": event,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "data": data or {},
            },
        )
        with self._lock:
            subscribers = list(self._subscribers)

        for subscriber in subscribers:
            try:
                subscriber.loop.call_soon_threadsafe(
                    self._offer, subscriber, message
                )
            except RuntimeError:
                # Цикл уже закрыт — клиент отключился, чистим подписку.
                self.unsubscribe(subscriber)
            except Exception:  # noqa: BLE001 — доставка не должна ломать операцию
                logger.exception("Не удалось доставить событие %s", event)

    @staticmethod
    def _offer(subscriber: Subscriber, message: str) -> None:
        """Кладёт сообщение в очередь (в потоке event loop подписчика)."""
        queue = subscriber.queue
        try:
            queue.put_nowait(message)
        except asyncio.QueueFull:
            # Медленный клиент: выкидываем самое старое, кладём свежее.
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                pass
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                pass


# Единственный брокер на процесс.
broker = EventBroker()


def publish(event: str, data: dict[str, Any] | None = None) -> None:
    """Удобная обёртка для сервисов: ``publish("work_order.created", {...})``."""
    broker.publish(event, data)


__all__ = ["EVENT_TYPES", "EventBroker", "Subscriber", "broker", "format_sse", "publish"]
