"""Карточки KPI для дашборда."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app.ui.theme import COLORS


class KpiCard(QFrame):
    """Карточка ключевого показателя.

    Args:
        title: подпись показателя.
        accent: цвет акцента (HEX) — маркер и полоса карточки.
        hint: пояснение под значением.
    """

    def __init__(
        self,
        title: str,
        accent: str = COLORS["primary"],
        *,
        hint: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(132)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(8)
        title_label = QLabel(title)
        title_label.setObjectName("CardTitle")
        header.addWidget(title_label)
        header.addStretch(1)

        dot = QLabel("")
        dot.setFixedSize(10, 10)
        dot.setStyleSheet(f"background: {accent}; border-radius: 5px;")
        header.addWidget(dot)
        outer.addLayout(header)

        self._value = QLabel("—")
        self._value.setObjectName("CardValue")
        outer.addWidget(self._value)

        self._trend = QLabel("")
        self._trend.setObjectName("CardTrendFlat")
        outer.addWidget(self._trend)

        self._hint = QLabel(hint)
        self._hint.setObjectName("CardHint")
        self._hint.setWordWrap(True)
        outer.addWidget(self._hint)

    # ------------------------------------------------------------------ API
    def set_value(self, text: str) -> None:
        """Показать значение показателя."""
        self._value.setText(text or "—")

    def set_hint(self, text: str) -> None:
        """Показать пояснение под значением."""
        self._hint.setText(text or "")

    def set_trend(self, text: str, tone: str = "flat") -> None:
        """Подпись тренда: ``up`` (зелёный), ``down`` (красный), ``flat``."""
        self._trend.setText(text or "")
        names = {"up": "CardTrendUp", "down": "CardTrendDown", "flat": "CardTrendFlat"}
        self._trend.setObjectName(names.get(tone, "CardTrendFlat"))
        self._trend.style().unpolish(self._trend)
        self._trend.style().polish(self._trend)

    def set_loading(self, loading: bool) -> None:
        """Показать состояние загрузки вместо значения."""
        self._value.setText("…" if loading else self._value.text())
