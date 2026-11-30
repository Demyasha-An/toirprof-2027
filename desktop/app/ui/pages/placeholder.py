"""Каркас экрана-заглушки для разделов, которые дорабатываются в Milestone D2.

Заглушка не пустая: она показывает состав будущего экрана и проверяет, что
соответствующий раздел API уже отвечает — то есть структура клиента целая,
а данные берутся из реального REST.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui.pages.base import BasePage
from app.ui.theme import COLORS
from app.ui.widgets.busy import BusyIndicator
from app.ui.widgets.table import Column, DataTable


class PlaceholderPage(BasePage):
    """Страница с описанием будущего модуля и проверкой API."""

    title = "Раздел"
    subtitle = "Будет реализован в следующем этапе"
    planned: tuple[str, ...] = ()
    api_hint: str = ""

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self.add_action("Проверить API", self.refresh)

        card = QFrame()
        card.setObjectName("Card")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(20, 18, 20, 18)
        card_layout.setSpacing(10)

        badge = QLabel("Milestone D2")
        badge.setFixedHeight(24)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setMaximumWidth(130)
        badge.setStyleSheet(
            f"color: {COLORS['warning']}; background: {COLORS['warning_soft']};"
            "border-radius: 12px; font-size: 8pt; font-weight: 700;"
        )
        card_layout.addWidget(badge, 0, Qt.AlignmentFlag.AlignLeft)

        heading = QLabel("Раздел в разработке")
        heading.setStyleSheet("font-size: 14pt; font-weight: 700;")
        card_layout.addWidget(heading)

        description = QLabel(
            "Каркас экрана, навигация, крошки, уведомления и обработка ошибок уже работают. "
            "Ниже — состав модуля и результаты проверки доступности REST API."
        )
        description.setWordWrap(True)
        description.setStyleSheet(f"color: {COLORS['text_muted']};")
        card_layout.addWidget(description)

        if self.planned:
            caption = QLabel("Планируется на экране:")
            caption.setStyleSheet("font-weight: 600; font-size: 10pt;")
            card_layout.addWidget(caption)
            for item in self.planned:
                row = QLabel(f"•  {item}")
                row.setWordWrap(True)
                row.setStyleSheet(f"color: {COLORS['text']}; padding-left: 4px;")
                card_layout.addWidget(row)

        if self.api_hint:
            hint = QLabel(f"Использует: {self.api_hint}")
            hint.setWordWrap(True)
            hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
            card_layout.addWidget(hint)

        self.content_layout.addWidget(card)

        probe_row = QHBoxLayout()
        probe_caption = QLabel("Состояние данных в API")
        probe_caption.setStyleSheet("font-size: 11pt; font-weight: 600;")
        probe_row.addWidget(probe_caption)
        probe_row.addStretch(1)
        self._busy = BusyIndicator("Проверка API…")
        probe_row.addWidget(self._busy)
        self.content_layout.addLayout(probe_row)

        self.probe_table = DataTable(
            [
                Column("label", "Показатель"),
                Column("value", "Значение", width=220, align="right"),
            ],
            paginated=False,
            empty_text="Нажмите «Проверить API», чтобы запросить данные",
        )
        self.content_layout.addWidget(self.probe_table, 1)

    # ------------------------------------------------------------------ API
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        """Запросить сводку по разделу из API."""
        self._busy.start("Проверка API…")
        self.ctx.run(
            f"probe:{self.__class__.__name__}",
            self.probe,
            on_success=self._on_probe,
            on_done=self._busy.stop,
            parent=self,
            component="placeholder",
        )

    def probe(self) -> list[dict[str, Any]]:  # pragma: no cover - переопределяется
        """Вернуть пары «показатель — значение» из API."""
        return [{"label": "Эндпоинт", "value": "не задан"}]

    def _on_probe(self, rows: list[dict[str, Any]]) -> None:
        self.probe_table.set_rows(rows or [])
