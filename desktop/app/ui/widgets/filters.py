"""Панель фильтров и поиска для списков.

Две строки: сверху поиск и действия, снизу выпадающие фильтры. Такой каркас
не «ломается» на узких экранах (минимальная ширина окна — 1180 px) и не
перекрывает подписи полей.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.ui.theme import COLORS

SEARCH_DEBOUNCE_MS = 300


class FilterBar(QFrame):
    """Строка «поиск + фильтры + сброс».

    Поиск отправляется с задержкой 300 мс, чтобы не делать запрос на каждую
    нажатую клавишу. Сигнал :attr:`changed` означает «параметры изменились,
    перезагрузите первую страницу».
    """

    changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("FilterBar")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 10, 12, 10)
        outer.setSpacing(8)

        self._top_widget = QWidget()
        self._top = QHBoxLayout(self._top_widget)
        self._top.setContentsMargins(0, 0, 0, 0)
        self._top.setSpacing(10)
        self._top.addStretch(1)
        outer.addWidget(self._top_widget)

        self._bottom_widget = QWidget()
        self._bottom = QHBoxLayout(self._bottom_widget)
        self._bottom.setContentsMargins(0, 0, 0, 0)
        self._bottom.setSpacing(10)
        self._bottom.addStretch(1)
        outer.addWidget(self._bottom_widget)
        self._bottom_widget.setVisible(False)

        self._combos: dict[str, QComboBox] = {}
        self._checks: dict[str, QCheckBox] = {}
        self._search: QLineEdit | None = None
        self._defaults: dict[str, Any] = {}

        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(SEARCH_DEBOUNCE_MS)
        self._debounce.timeout.connect(self.changed.emit)

    # ------------------------------------------------------------------ построение
    def add_search(self, placeholder: str = "Поиск…") -> QLineEdit:
        """Добавить поле поиска (первым в верхней строке)."""
        label = QLabel("Поиск:")
        label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt; background: transparent;")
        self._top.insertWidget(0, label)

        self._search = QLineEdit()
        self._search.setPlaceholderText(placeholder)
        self._search.setClearButtonEnabled(True)
        self._search.setMinimumWidth(260)
        self._search.setMaximumWidth(420)
        self._search.textChanged.connect(lambda _text: self._debounce.start())
        self._top.insertWidget(1, self._search)
        return self._search

    def add_combo(
        self,
        key: str,
        label: str,
        options: list[tuple[str, Any]],
        *,
        width: int = 180,
    ) -> QComboBox:
        """Добавить выпадающий фильтр в нижнюю строку.

        Args:
            key: ключ значения в :meth:`values`.
            label: подпись перед списком.
            options: пары ``(подпись, значение)``; первая — «все».
        """
        caption = QLabel(label)
        caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt; background: transparent;")
        self._bottom.insertWidget(self._bottom.count() - 1, caption)

        combo = QComboBox()
        combo.setMinimumWidth(width)
        for text, value in options:
            combo.addItem(text, value)
        combo.currentIndexChanged.connect(self._on_control_changed)
        self._combos[key] = combo
        self._defaults[key] = options[0][1] if options else None
        self._bottom.insertWidget(self._bottom.count() - 1, combo)
        self._bottom_widget.setVisible(True)
        return combo

    def add_checkbox(self, key: str, label: str, *, checked: bool = False) -> QCheckBox:
        """Добавить флажок-фильтр (правая часть верхней строки)."""
        checkbox = QCheckBox(label)
        checkbox.setChecked(checked)
        checkbox.setStyleSheet("background: transparent;")
        checkbox.toggled.connect(self._on_control_changed)
        self._checks[key] = checkbox
        self._defaults[key] = checked
        self._top.addWidget(checkbox)
        return checkbox

    def add_stretch(self) -> None:
        """Совместимость: растяжка уже встроена в верхнюю строку."""

    def add_button(
        self,
        text: str,
        on_click: Callable[[], None],
        *,
        primary: bool = False,
        small: bool = True,
    ) -> QPushButton:
        """Добавить кнопку действия (правая часть верхней строки)."""
        button = QPushButton(text)
        button.setObjectName("PrimaryButton" if primary else "SecondaryButton")
        if small:
            button.setStyleSheet("padding: 7px 14px;")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(on_click)
        self._top.addWidget(button)
        return button

    # ------------------------------------------------------------------ значения
    def values(self) -> dict[str, Any]:
        """Текущие значения фильтров (пустые строки → ``None``)."""
        result: dict[str, Any] = {}
        if self._search is not None:
            text = self._search.text().strip()
            result["search"] = text or None
        for key, combo in self._combos.items():
            value = combo.currentData()
            result[key] = value if value not in ("", None) else None
        for key, checkbox in self._checks.items():
            result[key] = checkbox.isChecked()
        return result

    def search_text(self) -> str | None:
        """Только текст поиска."""
        if self._search is None:
            return None
        text = self._search.text().strip()
        return text or None

    def reset(self) -> None:
        """Сбросить все фильтры к значениям по умолчанию."""
        if self._search is not None:
            self._search.blockSignals(True)
            self._search.clear()
            self._search.blockSignals(False)
        for key, combo in self._combos.items():
            combo.blockSignals(True)
            index = combo.findData(self._defaults.get(key))
            combo.setCurrentIndex(index if index >= 0 else 0)
            combo.blockSignals(False)
        for key, checkbox in self._checks.items():
            checkbox.blockSignals(True)
            checkbox.setChecked(bool(self._defaults.get(key)))
            checkbox.blockSignals(False)
        self.changed.emit()

    def set_combo_items(self, key: str, options: list[tuple[str, Any]]) -> None:
        """Заменить варианты фильтра, сохранив выбранное значение."""
        combo = self._combos.get(key)
        if combo is None:
            return
        previous = combo.currentData()
        combo.blockSignals(True)
        combo.clear()
        for text, value in options:
            combo.addItem(text, value)
        index = combo.findData(previous)
        combo.setCurrentIndex(max(index, 0))
        combo.blockSignals(False)
        self._defaults[key] = options[0][1] if options else None

    def _on_control_changed(self, *_args: Any) -> None:
        self.changed.emit()
