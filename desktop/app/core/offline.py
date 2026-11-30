"""Офлайн-очередь изменений: сохранить при обрыве связи и отправить позже.

Правило работы: если изменяющий запрос (``POST``/``PUT``/``PATCH``) не дошёл
до сервера из-за сетевой ошибки, данные не теряются — операция попадает в
локальный JSON-файл и автоматически отправляется при восстановлении связи
(а также вручную кнопкой «Отправить»).

Очередь хранит только то, что пользователь уже подтвердил в интерфейсе.
Бизнес-проверки выполняет сервер: при повторной отправке он может ответить
``400``/``409`` — такая операция снимается с очереди и показывается ошибкой.
"""

from __future__ import annotations

import json
import uuid
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.core.logging import get_logger

logger = get_logger("offline")

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class PendingMutation:
    """Одна отложенная операция."""

    method: str
    path: str
    payload: dict[str, Any] = field(default_factory=dict)
    label: str = ""
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    created_at: str = field(default_factory=_now_iso)
    attempts: int = 0
    last_error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> PendingMutation:
        return cls(
            method=str(raw.get("method") or "POST").upper(),
            path=str(raw.get("path") or ""),
            payload=dict(raw.get("payload") or {}),
            label=str(raw.get("label") or ""),
            id=str(raw.get("id") or uuid.uuid4().hex[:12]),
            created_at=str(raw.get("created_at") or _now_iso()),
            attempts=int(raw.get("attempts") or 0),
            last_error=raw.get("last_error"),
        )


@dataclass
class FlushResult:
    """Итог отправки очереди."""

    sent: int = 0
    failed: int = 0
    remaining: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def nothing_to_do(self) -> bool:
        return self.sent == 0 and self.failed == 0


class OfflineQueue:
    """Файловая очередь отложенных изменений.

    Args:
        file_path: путь к JSON-файлу очереди.
    """

    def __init__(self, file_path: Path) -> None:
        self._file = Path(file_path)
        self._items: list[PendingMutation] = []
        self._load()

    # ------------------------------------------------------------------ состояние
    def _load(self) -> None:
        if not self._file.exists():
            self._items = []
            return
        try:
            raw = json.loads(self._file.read_text(encoding="utf-8"))
            items = raw.get("items") if isinstance(raw, dict) else raw
            self._items = [PendingMutation.from_dict(item) for item in (items or [])]
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("Не удалось прочитать очередь %s: %s", self._file, exc)
            self._items = []

    def _save(self) -> None:
        """Атомарно записать очередь на диск."""
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._file.with_suffix(".tmp")
            payload = {
                "savedAt": _now_iso(),
                "items": [item.to_dict() for item in self._items],
            }
            tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            tmp.replace(self._file)
        except OSError as exc:  # pragma: no cover - защита от прав доступа
            logger.error("Не удалось сохранить очередь %s: %s", self._file, exc)

    # ------------------------------------------------------------------ API
    def enqueue(
        self,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        *,
        label: str = "",
    ) -> PendingMutation:
        """Добавить операцию в очередь и сохранить файл."""
        mutation = PendingMutation(
            method=method.upper(),
            path=path,
            payload=dict(payload or {}),
            label=label,
        )
        self._items.append(mutation)
        self._save()
        logger.info("Операция отложена: %s %s (%s)", mutation.method, mutation.path, mutation.label)
        return mutation

    def items(self) -> list[PendingMutation]:
        """Копия списка отложенных операций."""
        return list(self._items)

    def count(self) -> int:
        """Количество операций в очереди."""
        return len(self._items)

    def is_empty(self) -> bool:
        return not self._items

    def clear(self) -> None:
        """Очистить очередь."""
        self._items.clear()
        self._save()

    def remove(self, mutation_id: str) -> None:
        """Убрать операцию из очереди по идентификатору."""
        before = len(self._items)
        self._items = [item for item in self._items if item.id != mutation_id]
        if len(self._items) != before:
            self._save()

    def flush(self, sender: Callable[[str, str, dict[str, Any]], Any]) -> FlushResult:
        """Отправить все операции по порядку.

        Args:
            sender: функция ``(method, path, payload) -> data``, обычно
                обёртка над :class:`ApiClient`.

        Returns:
            :class:`FlushResult` с количеством отправленных и оставшихся.
        """
        result = FlushResult()
        if not self._items:
            return result

        remaining: list[PendingMutation] = []
        for mutation in self._items:
            mutation.attempts += 1
            try:
                sender(mutation.method, mutation.path, mutation.payload)
            except Exception as exc:  # noqa: BLE001 - классификация ниже
                kind = getattr(exc, "kind", "unknown")
                mutation.last_error = str(exc)
                if kind in {"network", "timeout"}:
                    # Связи всё ещё нет — операция остаётся в очереди.
                    remaining.append(mutation)
                    result.failed += 1
                    continue
                # Сервер ответил отказом: повторять бессмысленно, операция
                # снимается с очереди, а причина остаётся в журнале.
                logger.error(
                    "Отложенная операция отклонена сервером: %s %s -> %s",
                    mutation.method,
                    mutation.path,
                    mutation.last_error,
                )
                result.errors.append(f"{mutation.label or mutation.path}: {mutation.last_error}")
                result.failed += 1
                continue
            else:
                result.sent += 1
                logger.info("Отложенная операция отправлена: %s %s", mutation.method, mutation.path)

        self._items = remaining
        self._save()
        result.remaining = len(self._items)
        return result
