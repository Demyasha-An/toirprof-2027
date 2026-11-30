"""Небольшие составные поля форм: необязательная дата и подсказка об ошибках.

Виджеты не содержат предметной логики: они только собирают значения для
отправки в API и показывают текст ошибок, который вернула проверка формата
или сервер.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QWidget,
)

from app.ui.theme import COLORS
from app.utils.formatting import parse_iso_date


class OptionalDateEdit(QWidget):
    """Дата с флажком «не задана» → ``value()`` вернёт ISO-строку или ``None``."""

    def __init__(
        self,
        *,
        label: str = "указать дату",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._check = QCheckBox(label)
        self._check.setStyleSheet("background: transparent;")
        layout.addWidget(self._check)

        self._edit = QDateEdit()
        self._edit.setCalendarPopup(True)
        self._edit.setDisplayFormat("dd.MM.yyyy")
        self._edit.setDate(QDate.currentDate())
        self._edit.setEnabled(False)
        layout.addWidget(self._edit, 1)

        self._check.toggled.connect(self._edit.setEnabled)

    # ------------------------------------------------------------------ API
    def value(self) -> str | None:
        """ISO-дата ``YYYY-MM-DD`` или ``None``, если флажок снят."""
        if not self._check.isChecked():
            return None
        return self._edit.date().toString("yyyy-MM-dd")

    def set_value(self, value: Any) -> None:
        """Заполнить дату из ISO-строки (или снять флажок)."""
        parsed = parse_iso_date(value)
        if parsed is None:
            self._check.setChecked(False)
            return
        self._check.setChecked(True)
        self._edit.setDate(QDate(parsed.year, parsed.month, parsed.day))

    def clear(self) -> None:
        """Снять флажок (дата не задана)."""
        self._check.setChecked(False)

    def set_enabled(self, enabled: bool) -> None:
        """Заблокировать всё поле целиком."""
        self.setEnabled(enabled)


def error_text(errors: Iterable[Mapping[str, str]]) -> str:
    """Собрать ошибки проверки в одну многострочную подпись."""
    lines = [
        f"• {error.get('field', '')}: {error.get('message', '')}".strip()
        for error in errors
        if error
    ]
    return "\n".join(lines)


class ErrorLabel(QLabel):
    """Красная многострочная подпись для ошибок формы (скрыта по умолчанию)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWordWrap(True)
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setStyleSheet(f"color: {COLORS['danger']}; font-size: 9pt; background: transparent;")
        self.hide()

    def show_errors(self, errors: Iterable[Mapping[str, str]]) -> bool:
        """Показать ошибки; вернуть ``True``, если они есть."""
        text = error_text(errors)
        if text:
            self.setText(text)
            self.show()
            return True
        self.clear()
        self.hide()
        return False

    def show_message(self, text: str) -> None:
        """Показать произвольный текст ошибки."""
        self.setText(text)
        self.setVisible(bool(text))
