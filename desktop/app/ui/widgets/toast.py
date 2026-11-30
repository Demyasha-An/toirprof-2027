"""Toast-уведомления: всплывают в правом верхнем углу и исчезают через 2–3 с."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import QFrame, QGraphicsOpacityEffect, QHBoxLayout, QLabel, QWidget

DEFAULT_DURATION_MS = 2600

_LEVEL_ICONS = {
    "info": "ⓘ",
    "success": "✓",
    "warning": "!",
    "error": "✕",
}


class Toast(QFrame):
    """Одно всплывающее уведомление."""

    def __init__(self, message: str, level: str, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("Toast")
        self.setProperty("level", level)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.setFixedWidth(340)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)

        icon = QLabel(_LEVEL_ICONS.get(level, "ℹ"))
        icon.setFixedWidth(18)
        icon.setStyleSheet("color: #ffffff; font-size: 12pt; font-weight: 700; background: transparent;")
        layout.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)

        label = QLabel(message)
        label.setWordWrap(True)
        label.setStyleSheet("color: #ffffff; background: transparent; font-size: 9pt;")
        layout.addWidget(label, 1)

        self._effect = QGraphicsOpacityEffect(self)
        self._effect.setOpacity(0.0)
        self.setGraphicsEffect(self._effect)

    def fade_in(self) -> None:
        """Плавно показать уведомление."""
        animation = QPropertyAnimation(self._effect, b"opacity", self)
        animation.setDuration(160)
        animation.setStartValue(0.0)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._in_animation = animation

    def fade_out(self, on_finished) -> None:
        """Плавно скрыть и удалить уведомление."""
        animation = QPropertyAnimation(self._effect, b"opacity", self)
        animation.setDuration(220)
        animation.setStartValue(self._effect.opacity())
        animation.setEndValue(0.0)
        animation.setEasingCurve(QEasingCurve.Type.InCubic)
        animation.finished.connect(on_finished)
        animation.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)
        self._out_animation = animation


class ToastManager(QObject):
    """Стек уведомлений с автоматическим исчезновением.

    Args:
        host: окно/виджет, в правом верхнем углу которого показываются тосты.
    """

    MAX_VISIBLE = 4
    MARGIN = 20
    SPACING = 10

    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self._host = host
        self._toasts: list[Toast] = []
        host.installEventFilter(self)

    # ------------------------------------------------------------------ API
    def show(self, message: str, level: str = "info", duration_ms: int = DEFAULT_DURATION_MS) -> None:
        """Показать уведомление.

        Args:
            message: текст (на русском).
            level: ``info`` | ``success`` | ``warning`` | ``error``.
            duration_ms: время жизни, по умолчанию 2,6 с (требование 2–3 с).
        """
        if not message:
            return
        while len(self._toasts) >= self.MAX_VISIBLE:
            self._dismiss(self._toasts[0])

        toast = Toast(message, level, self._host)
        toast.adjustSize()
        self._toasts.append(toast)
        self._relayout()
        toast.show()
        toast.raise_()
        toast.fade_in()
        QTimer.singleShot(max(int(duration_ms), 1500), lambda: self._dismiss(toast))

    def success(self, message: str) -> None:
        """Короткий успех."""
        self.show(message, "success")

    def info(self, message: str) -> None:
        """Информационное сообщение."""
        self.show(message, "info")

    def warning(self, message: str) -> None:
        """Предупреждение (показывается дольше)."""
        self.show(message, "warning", 3000)

    def error(self, message: str) -> None:
        """Ошибка (показывается дольше)."""
        self.show(message, "error", 3000)

    def clear(self) -> None:
        """Убрать все уведомления (например, при выходе из системы)."""
        for toast in list(self._toasts):
            self._dismiss(toast, animate=False)

    # ------------------------------------------------------------------ внутреннее
    def _dismiss(self, toast: Toast, *, animate: bool = True) -> None:
        if toast not in self._toasts:
            return
        self._toasts.remove(toast)
        if animate:
            toast.fade_out(toast.deleteLater)
        else:
            toast.deleteLater()
        self._relayout()

    def _relayout(self) -> None:
        """Пересчитать позиции тостов в правом верхнем углу."""
        offset = self.MARGIN
        for toast in self._toasts:
            toast.adjustSize()
            width = toast.width()
            x = max(self._host.width() - width - self.MARGIN, 10)
            toast.move(x, offset)
            offset += toast.height() + self.SPACING

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802 - Qt API
        """Держать тосты в углу при изменении размера окна."""
        if watched is self._host and event.type() == QEvent.Type.Resize:
            self._relayout()
        return super().eventFilter(watched, event)
