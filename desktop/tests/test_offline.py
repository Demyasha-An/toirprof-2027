"""Тесты офлайн-очереди (файл во временном каталоге, без сети)."""

from __future__ import annotations

from pathlib import Path

from app.core.offline import OfflineQueue


class _NetworkError(Exception):
    """Имитация сетевой ошибки клиента API."""

    kind = "network"


class _ConflictError(Exception):
    """Имитация отказа сервера (409)."""

    kind = "conflict"


def _queue(tmp_path: Path) -> OfflineQueue:
    return OfflineQueue(tmp_path / "state" / "offline_queue.json")


def test_enqueue_persists_operation(tmp_path):
    """AAA: операция сохраняется на диск и видна после перезапуска."""
    queue = _queue(tmp_path)

    queue.enqueue("PATCH", "/equipment/2/status", {"status": "В ремонте"}, label="Смена статуса")

    assert queue.count() == 1
    restored = _queue(tmp_path)
    assert restored.count() == 1
    item = restored.items()[0]
    assert item.method == "PATCH"
    assert item.path == "/equipment/2/status"
    assert item.payload["status"] == "В ремонте"
    assert item.label == "Смена статуса"


def test_flush_sends_all_operations_and_clears_queue(tmp_path):
    """При доступном API все операции отправляются и очередь пустеет."""
    queue = _queue(tmp_path)
    queue.enqueue("PATCH", "/equipment/1/status", {"status": "В работе"}, label="Статус 1")
    queue.enqueue("POST", "/materials/1/receipt", {"quantity": 5}, label="Приход")
    sent: list[tuple[str, str]] = []

    result = queue.flush(lambda method, path, payload: sent.append((method, path)))

    assert result.sent == 2
    assert result.remaining == 0
    assert queue.is_empty()
    assert sent == [("PATCH", "/equipment/1/status"), ("POST", "/materials/1/receipt")]


def test_flush_keeps_operations_when_network_is_still_down(tmp_path):
    """Нет связи — операции остаются в очереди для следующей попытки."""
    queue = _queue(tmp_path)
    queue.enqueue("PATCH", "/equipment/1/status", {"status": "В простое"}, label="Статус")

    def sender(method: str, path: str, payload: dict) -> None:
        raise _NetworkError("нет связи")

    result = queue.flush(sender)

    assert result.sent == 0
    assert result.failed == 1
    assert result.remaining == 1
    assert queue.items()[0].attempts == 1
    assert queue.items()[0].last_error == "нет связи"


def test_flush_drops_operation_rejected_by_server(tmp_path):
    """Если сервер ответил отказом, повторять бессмысленно — операция снимается."""
    queue = _queue(tmp_path)
    queue.enqueue("PATCH", "/equipment/1/status", {"status": "Выведено из эксплуатации"}, label="Статус")

    def sender(method: str, path: str, payload: dict) -> None:
        raise _ConflictError("Недопустимый переход статуса")

    result = queue.flush(sender)

    assert result.sent == 0
    assert result.failed == 1
    assert result.remaining == 0
    assert result.errors and "Недопустимый переход" in result.errors[0]
    assert queue.is_empty()


def test_remove_by_id_and_clear(tmp_path):
    """Операцию можно снять по идентификатору или очистить очередь целиком."""
    queue = _queue(tmp_path)
    first = queue.enqueue("PATCH", "/a", {}, label="a")
    queue.enqueue("PATCH", "/b", {}, label="b")

    queue.remove(first.id)
    assert queue.count() == 1

    queue.clear()
    assert queue.count() == 0
    assert _queue(tmp_path).is_empty()


def test_flush_empty_queue_is_noop(tmp_path):
    """Пустая очередь не делает запросов."""
    queue = _queue(tmp_path)
    calls: list[str] = []

    result = queue.flush(lambda method, path, payload: calls.append(path))

    assert result.nothing_to_do
    assert calls == []


def test_broken_queue_file_does_not_crash(tmp_path):
    """Повреждённый JSON не ломает приложение — очередь начинается пустой."""
    path = tmp_path / "state" / "offline_queue.json"
    path.parent.mkdir(parents=True)
    path.write_text("{ broken json", encoding="utf-8")

    queue = OfflineQueue(path)

    assert queue.count() == 0
