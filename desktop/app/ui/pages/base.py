"""Базовый каркас экрана: заголовок, подзаголовок, кнопки действий."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from app.ui.context import AppContext


class BasePage(QWidget):
    """Общий каркас страницы.

    Наследники переопределяют :meth:`on_show`, чтобы загрузить данные при
    открытии, и добавляют содержимое в :attr:`content_layout`.
    """

    title: str = ""
    subtitle: str = ""

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self._loaded = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(16)

        header = QHBoxLayout()
        header.setSpacing(16)

        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title_label = QLabel(self.title)
        self._title_label.setObjectName("PageTitle")
        titles.addWidget(self._title_label)
        self._subtitle_label = QLabel(self.subtitle)
        self._subtitle_label.setObjectName("PageSubtitle")
        self._subtitle_label.setWordWrap(True)
        titles.addWidget(self._subtitle_label)
        header.addLayout(titles, 1)

        self.actions_layout = QHBoxLayout()
        self.actions_layout.setSpacing(8)
        header.addLayout(self.actions_layout)
        outer.addLayout(header)

        self.content_layout = QVBoxLayout()
        self.content_layout.setSpacing(14)
        outer.addLayout(self.content_layout, 1)

    # ------------------------------------------------------------------ API
    def add_action(self, text: str, slot, *, primary: bool = False) -> QPushButton:
        """Добавить кнопку в правую часть заголовка."""
        button = QPushButton(text)
        button.setObjectName("PrimaryButton" if primary else "SecondaryButton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        self.actions_layout.addWidget(button)
        return button

    def set_subtitle(self, text: str) -> None:
        """Обновить подзаголовок (например, счётчиком записей)."""
        self._subtitle_label.setText(text)

    def on_show(self) -> None:  # pragma: no cover - переопределяется
        """Вызывается при каждом открытии экрана."""

    def activate(self) -> None:
        """Открыть экран: при первом показе загрузить данные."""
        if not self._loaded:
            self._loaded = True
        self.on_show()
