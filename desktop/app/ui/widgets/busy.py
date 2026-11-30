"""Индикаторы занятости: полоса прогресса и «занятая» кнопка.

Используются, чтобы пользователь видел, что запрос выполняется: интерфейс
не блокируется (запросы идут в фоновом потоке), поэтому нужен визуальный
признак работы.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QProgressBar, QPushButton, QWidget

from app.ui.theme import COLORS


class BusyIndicator(QWidget):
    """Неопределённый прогресс + подпись (по умолчанию скрыт)."""

    def __init__(self, text: str = "Загрузка данных…", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._bar = QProgressBar()
        self._bar.setRange(0, 0)
        self._bar.setTextVisible(False)
        self._bar.setFixedHeight(4)
        self._bar.setFixedWidth(140)
        layout.addWidget(self._bar)

        self._label = QLabel(text)
        self._label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt; background: transparent;")
        layout.addWidget(self._label)
        layout.addStretch(1)
        self.hide()

    def start(self, text: str | None = None) -> None:
        """Показать индикатор."""
        if text:
            self._label.setText(text)
        self._bar.setRange(0, 0)
        self.show()

    def stop(self) -> None:
        """Скрыть индикатор."""
        self._bar.setRange(0, 1)
        self._bar.setValue(1)
        self.hide()


class LoadingButton(QPushButton):
    """Кнопка, блокирующаяся на время выполнения запроса.

    Пока ``busy`` включён, кнопка недоступна для повторного клика — это
    часть защиты от дублирующих запросов.
    """

    def __init__(self, text: str = "Сохранить", *, busy_text: str = "Отправка…", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("PrimaryButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._idle_text = text
        self._busy_text = busy_text
        self._busy = False

    def set_busy(self, busy: bool) -> None:
        """Переключить состояние «выполняется»."""
        self._busy = busy
        self.setEnabled(not busy)
        self.setText(self._busy_text if busy else self._idle_text)

    @property
    def is_busy(self) -> bool:
        return self._busy


class StatusPill(QLabel):
    """Небольшая цветная плашка (статус, приоритет)."""

    def __init__(self, text: str = "", colors: tuple[str, str] | None = None, parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_colors(colors or (COLORS["neutral"], COLORS["neutral_soft"]))

    def set_colors(self, colors: tuple[str, str]) -> None:
        """Применить пару (текст, фон)."""
        foreground, background = colors
        self.setStyleSheet(
            f"color: {foreground}; background: {background}; border-radius: 9px;"
            "padding: 2px 10px; font-size: 8pt; font-weight: 600;"
        )
