"""Общий контекст приложения: API, фоновые задачи, уведомления, очередь.

Экраны не создают HTTP-клиент сами: они получают :class:`AppContext` и
вызывают ``ctx.run(...)``. Так все запросы идут через один пул потоков,
ошибки обрабатываются единообразно, а логирование не дублируется.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QWidget

from app.api_client import ApiClient, ApiError
from app.config import Settings
from app.core.logging import log_error
from app.core.offline import OfflineQueue
from app.core.session import Session
from app.core.workers import TaskRunner
from app.ui.widgets.error_dialog import show_error
from app.ui.widgets.toast import ToastManager

NETWORK_KINDS = {"network", "timeout"}


class AppContext(QObject):
    """Связующее звено между экранами и инфраструктурой."""

    queue_changed = Signal(int)
    connectivity_changed = Signal(bool)
    unauthorized = Signal(object)

    def __init__(
        self,
        settings: Settings,
        api: ApiClient,
        runner: TaskRunner,
        offline: OfflineQueue,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self.settings = settings
        self.api = api
        self.runner = runner
        self.offline = offline
        self.toasts: ToastManager | None = None
        self.main_window: QWidget | None = None
        self.session: Session | None = None
        self._online = True

    # ------------------------------------------------------------------ инфраструктура
    @property
    def is_online(self) -> bool:
        """Последнее известное состояние связи (по результатам запросов)."""
        return self._online

    def _set_online(self, online: bool) -> None:
        if online != self._online:
            self._online = online
            self.connectivity_changed.emit(online)

    def attach_toasts(self, manager: ToastManager) -> None:
        """Привязать менеджер уведомлений главного окна."""
        self.toasts = manager

    def notify(self, message: str, level: str = "info") -> None:
        """Показать toast (если окно уже создано)."""
        if self.toasts is not None and message:
            self.toasts.show(message, level)

    # ------------------------------------------------------------------ ошибки
    def report_error(
        self,
        parent: QWidget | None,
        error: Exception,
        *,
        retry: Callable[[], None] | None = None,
        component: str = "ui",
    ) -> None:
        """Залогировать ошибку, показать диалог и предложить повтор."""
        kind = getattr(error, "kind", "unknown") if isinstance(error, ApiError) else "exception"
        if kind in NETWORK_KINDS:
            self._set_online(False)
        log_error(
            component,
            kind,
            str(error),
            context={
                "status": getattr(error, "status", None),
                "code": getattr(error, "error_code", None),
            },
        )
        if isinstance(error, ApiError) and error.kind in NETWORK_KINDS:
            self.notify("Нет связи с API. Проверьте, что сервер запущен.", "error")
        retryable = retry if (isinstance(error, ApiError) and error.retryable) else None
        if show_error(parent or self.main_window, error, retryable=bool(retryable)) and retryable:
            retryable()

    # ------------------------------------------------------------------ запросы
    def run(
        self,
        key: str,
        fn: Callable[..., Any],
        *args: Any,
        on_success: Callable[[Any], None] | None = None,
        on_done: Callable[[], None] | None = None,
        parent: QWidget | None = None,
        component: str = "ui",
        retry_on_error: bool = True,
        **kwargs: Any,
    ) -> bool:
        """Выполнить запрос в фоне с единой обработкой ошибок.

        Returns:
            ``True``, если запрос запущен (``False`` — уже выполняется).
        """

        def handle_success(result: Any) -> None:
            self._set_online(True)
            if on_success is not None:
                on_success(result)

        def handle_error(error: Exception) -> None:
            retry = None
            if retry_on_error:
                retry = lambda: self.run(  # noqa: E731 - короткий колбэк
                    key,
                    fn,
                    *args,
                    on_success=on_success,
                    on_done=on_done,
                    parent=parent,
                    component=component,
                    retry_on_error=retry_on_error,
                    **kwargs,
                )
            self.report_error(parent, error, retry=retry, component=component)

        return self.runner.run(
            key,
            fn,
            *args,
            on_success=handle_success,
            on_error=handle_error,
            on_done=on_done,
            **kwargs,
        )

    # ------------------------------------------------------------------ офлайн
    def submit_mutation(
        self,
        parent: QWidget | None,
        *,
        method: str,
        path: str,
        payload: dict[str, Any],
        label: str,
        on_success: Callable[[Any], None] | None = None,
        on_done: Callable[[], None] | None = None,
    ) -> bool:
        """Изменить данные; при обрыве связи сохранить операцию в очередь."""
        key = f"mutation:{method}:{path}"

        def call() -> Any:
            return self.api.request(method, path, payload)

        def success(result: Any) -> None:
            self._set_online(True)
            self.notify(label + " — выполнено", "success")
            if on_success is not None:
                on_success(result)

        def error(exc: Exception) -> None:
            if isinstance(exc, ApiError) and exc.kind in NETWORK_KINDS:
                self._set_online(False)
                self.offline.enqueue(method, path, payload, label=label)
                self.queue_changed.emit(self.offline.count())
                self.notify(
                    f"Нет связи. «{label}» сохранено и будет отправлено автоматически.",
                    "warning",
                )
                log_error("offline", "network", f"Операция отложена: {label}")
                return
            self.report_error(parent, exc, component="mutation")

        return self.runner.run(key, call, on_success=success, on_error=error, on_done=on_done)

    def flush_offline(self, parent: QWidget | None = None) -> None:
        """Отправить накопленные операции (в фоне)."""
        if self.offline.is_empty() or self.runner.is_running("offline:flush"):
            return

        def success(result: Any) -> None:
            self._set_online(True)
            sent = getattr(result, "sent", 0)
            remaining = getattr(result, "remaining", 0)
            self.queue_changed.emit(remaining)
            if sent:
                self.notify(f"Отправлено отложенных операций: {sent}", "success")
            for message in getattr(result, "errors", [])[:2]:
                self.notify(f"Отложенная операция отклонена: {message}", "error")
            if getattr(result, "failed", 0) and remaining:
                self.notify("Связь нестабильна: часть операций осталась в очереди.", "warning")

        self.runner.run(
            "offline:flush",
            self.offline.flush,
            self.api.request,
            on_success=success,
            on_error=lambda exc: log_error("offline", "flush", str(exc)),
        )
