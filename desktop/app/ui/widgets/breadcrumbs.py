"""Хлебные крошки для внутренних экранов."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from app.ui.theme import COLORS


class Breadcrumbs(QWidget):
    """Строка вида «Главная › Оборудование › EQ-001».

    Крошки кликабельны: клик по промежуточному элементу испускает
    :attr:`navigated` с путём до этого элемента.
    """

    navigated = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self._items: list[str] = []
        self._layout.addStretch(1)

    def set_path(self, items: list[str]) -> None:
        """Построить крошки по списку подписей."""
        self._items = [str(item) for item in items if str(item)]
        self._clear()
        for index, label in enumerate(self._items):
            is_last = index == len(self._items) - 1
            if is_last:
                crumb = QLabel(label)
                crumb.setStyleSheet(f"color: {COLORS['text']}; font-weight: 600; background: transparent;")
            else:
                crumb = QPushButton(label)
                crumb.setObjectName("LinkButton")
                crumb.setCursor(Qt.CursorShape.PointingHandCursor)
                crumb.clicked.connect(lambda _=False, i=index: self.navigated.emit(self._items[: i + 1]))
                crumb.setStyleSheet(
                    f"QPushButton {{ color: {COLORS['text_muted']}; background: transparent;"
                    " border: none; padding: 0; }}"
                    f"QPushButton:hover {{ color: {COLORS['primary']}; text-decoration: underline; }}"
                )
            self._layout.addWidget(crumb)
            if not is_last:
                separator = QLabel("›")
                separator.setStyleSheet(f"color: {COLORS['text_soft']}; background: transparent;")
                self._layout.addWidget(separator)
        self._layout.addStretch(1)

    def path(self) -> list[str]:
        """Текущий путь крошек."""
        return list(self._items)

    def _clear(self) -> None:
        while self._layout.count():
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.hide()
                widget.setParent(None)
                widget.deleteLater()
