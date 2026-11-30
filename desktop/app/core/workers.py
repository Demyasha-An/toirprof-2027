"""Асинхронное выполнение запросов к API через пул потоков Qt.

Все сетевые вызовы уходят в :class:`QRunnable` и выполняются вне GUI-потока,
поэтому интерфейс не замирает. :class:`TaskRunner` дополнительно защищает от
повторных кликов: задача с тем же ключом не запускается второй раз, пока
первая не завершилась.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from app.core.logging import get_logger

logger = get_logger("workers")


class TaskSignals(QObject):
    """Сигналы фоновой задачи (пробрасываются в GUI-поток через очередь)."""

    finished = Signal(object)
    failed = Signal(object)
    progress = Signal(int)
    done = Signal()


class _ApiTask(QRunnable):
    """Обёртка над вызываемым объектом для :class:`QThreadPool`."""

    def __init__(self, fn: Callable[..., Any], args: tuple[Any, ...], kwargs: dict[str, Any]) -> None:
        super().__init__()
        self._fn = fn
        self._args = args
        self._kwargs = kwargs
        self._cancelled = False
        self.signals = TaskSignals()
        # Задачу удаляет Python после обработки сигналов в GUI-потоке: так
        # queued-сигналы не теряются из-за autoDelete.
        self.setAutoDelete(False)

    def cancel(self) -> None:
        """Пометить задачу отменённой: результат будет проигнорирован."""
        self._cancelled = True

    @Slot()
    def run(self) -> None:  # pragma: no cover - выполняется в фоновом потоке
        if self._cancelled:
            self.signals.done.emit()
            return
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as exc:  # noqa: BLE001 - ошибка уходит в интерфейс
            if self._cancelled:
                self.signals.done.emit()
                return
            logger.warning("Фоновая задача завершилась ошибкой: %s", exc)
            self.signals.failed.emit(exc)
        else:
            if self._cancelled:
                self.signals.done.emit()
                return
            self.signals.finished.emit(result)
        finally:
            if not self._cancelled:
                self.signals.done.emit()


class TaskRunner(QObject):
    """Запуск фоновых задач с защитой от повторного запуска.

    Example:
        >>> runner = TaskRunner(window)
        >>> runner.run("equipment", api.equipment_list, on_success=show_rows,
        ...            on_error=show_error, on_done=stop_spinner)
    """

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool.globalInstance()
        self._active: dict[str, _ApiTask] = {}

    def is_running(self, key: str) -> bool:
        """Выполняется ли задача с указанным ключом."""
        return key in self._active

    def active_keys(self) -> list[str]:
        """Список ключей выполняющихся задач."""
        return list(self._active)

    def run(
        self,
        key: str,
        fn: Callable[..., Any],
        *args: Any,
        on_success: Callable[[Any], None] | None = None,
        on_error: Callable[[Exception], None] | None = None,
        on_done: Callable[[], None] | None = None,
        **kwargs: Any,
    ) -> bool:
        """Запустить задачу.

        Args:
            key: уникальный ключ (экран + операция). Повторный вызов с тем же
                ключом игнорируется — это защита от двойного клика.
            fn: вызываемый объект (обычно метод :class:`ApiClient`).
            on_success: обработчик результата в GUI-потоке.
            on_error: обработчик исключения в GUI-потоке.
            on_done: вызывается всегда после завершения (снять спиннер).

        Returns:
            ``True``, если задача поставлена в очередь; ``False``, если такая
            задача уже выполняется.
        """
        if key in self._active:
            logger.debug("Задача '%s' уже выполняется — повторный запуск пропущен", key)
            return False

        task = _ApiTask(fn, args, kwargs)
        self._active[key] = task

        def _cleanup() -> None:
            self._active.pop(key, None)
            if on_done is not None:
                on_done()

        task.signals.finished.connect(on_success) if on_success else None
        if on_error is not None:
            task.signals.failed.connect(on_error)
        else:
            task.signals.failed.connect(lambda exc: logger.error("Необработанная ошибка задачи %s: %s", key, exc))
        task.signals.done.connect(_cleanup)

        self._pool.start(task)
        return True

    def cancel(self, key: str) -> None:
        """Отменить задачу по ключу (результат будет проигнорирован)."""
        task = self._active.get(key)
        if task is not None:
            task.cancel()

    def cancel_all(self) -> None:
        """Отменить все активные задачи (например, при выходе из системы)."""
        for task in list(self._active.values()):
            task.cancel()
        self._active.clear()

    def wait(self, timeout_ms: int = 3000) -> bool:
        """Дождаться завершения активных задач (используется при закрытии)."""
        return self._pool.waitForDone(timeout_ms)
