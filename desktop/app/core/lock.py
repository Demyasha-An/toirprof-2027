"""Автоблокировка при бездействии.

Приложение отслеживает мышь/клавиатуру через фильтр событий ``QApplication``.
Если пользователь ничего не делал ``idle_seconds`` секунд (по умолчанию 15),
испускается сигнал :attr:`IdleLocker.locked` — главное окно показывает запрос
пароля. Пока открыто модальное окно, блокировка откладывается, чтобы не
перекрывать собственный диалог ошибки.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QTimer, Signal
from PySide6.QtWidgets import QApplication

_ACTIVITY_EVENTS = {
    QEvent.Type.MouseButtonPress,
    QEvent.Type.MouseButtonDblClick,
    QEvent.Type.KeyPress,
    QEvent.Type.Wheel,
    QEvent.Type.TouchBegin,
}


class IdleLocker(QObject):
    """Таймер бездействия с сигналом блокировки.

    Args:
        idle_seconds: порог бездействия в секундах.
        parent: родительский объект Qt.
    """

    locked = Signal()

    def __init__(self, idle_seconds: int = 15, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._idle_seconds = max(int(idle_seconds), 1)
        self._enabled = False
        self._is_locked = False
        self._last_activity_ms = 0

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.setTimerType(self._timer.timerType())
        self._timer.timeout.connect(self._tick)

    # ------------------------------------------------------------------ состояние
    @property
    def idle_seconds(self) -> int:
        return self._idle_seconds

    @property
    def is_locked(self) -> bool:
        return self._is_locked

    def start(self) -> None:
        """Включить слежение (после успешного входа)."""
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        self._enabled = True
        self.reset()
        self._timer.start()

    def stop(self) -> None:
        """Выключить слежение (при выходе из системы)."""
        self._enabled = False
        self._is_locked = False
        self._timer.stop()
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)

    def reset(self) -> None:
        """Сбросить таймер бездействия (действие пользователя)."""
        from time import monotonic

        self._last_activity_ms = int(monotonic() * 1000)

    def unlock(self) -> None:
        """Снять блокировку после успешной проверки пароля."""
        self._is_locked = False
        self.reset()

    def mark_idle(self, seconds: float) -> None:
        """Сдвинуть отметку активности в прошлое.

        Нужно для диагностики и тестов автоблокировки без реального ожидания.
        """
        from time import monotonic

        self._last_activity_ms = int((monotonic() - max(float(seconds), 0.0)) * 1000)

    def force_lock(self) -> None:
        """Заблокировать немедленно (кнопка «Заблокировать»)."""
        if self._enabled and not self._is_locked:
            self._is_locked = True
            self.locked.emit()

    # ------------------------------------------------------------------ события
    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        """Считать действия пользователя активностью."""
        if self._enabled and event.type() in _ACTIVITY_EVENTS:
            self.reset()
        return super().eventFilter(watched, event)

    def _tick(self) -> None:
        """Проверить, не истекло ли время бездействия."""
        if not self._enabled or self._is_locked:
            return
        app = QApplication.instance()
        if app is not None and app.activeModalWidget() is not None:
            # Не блокируем поверх собственного модального диалога.
            self.reset()
            return
        from time import monotonic

        idle_ms = int(monotonic() * 1000) - self._last_activity_ms
        if idle_ms >= self._idle_seconds * 1000:
            self._is_locked = True
            self.locked.emit()
