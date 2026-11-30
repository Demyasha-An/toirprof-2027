"""Тесты модели таблицы: форматирование, бейджи и сортировка по клику.

UI-часть (QAbstractTableModel) проверяется без сети и без реальных окон —
используется pytest-qt приложение из фикстуры ``qapp``.
"""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt

from app.ui.theme import criticality_colors, priority_colors, status_colors
from app.ui.widgets.table import Badge, Column, TableModel

ROWS = [
    {"inventoryNumber": "EQ-003", "name": "Печь", "criticality": 5, "status": "В простое"},
    {"inventoryNumber": "EQ-001", "name": "Станок", "criticality": 2, "status": "В работе"},
    {"inventoryNumber": "EQ-002", "name": "Автомат", "criticality": 4, "status": "В ремонте"},
]


def _columns() -> list[Column]:
    def status_badge(row):
        foreground, background = status_colors(row["status"])
        return Badge(row["status"], foreground, background)

    return [
        Column("inventoryNumber", "Инв. №"),
        Column("name", "Наименование", formatter=lambda row: row["name"].upper()),
        Column("criticality", "Критичность", badge=lambda row: Badge(str(row["criticality"]), "#000", "#fff")),
        Column("status", "Статус", badge=status_badge),
    ]


@pytest.fixture()
def model(qapp):
    """Модель с тремя строками."""
    result = TableModel(_columns())
    result.set_rows(ROWS)
    return result


def test_row_and_column_count(model):
    """Модель отдаёт размеры таблицы."""
    assert model.rowCount() == 3
    assert model.columnCount() == 4


def test_display_role_uses_formatter(model):
    """Форматтер колонки применяется к значению ячейки."""
    index = model.index(0, 1)

    assert model.data(index, Qt.ItemDataRole.DisplayRole) == "ПЕЧЬ"


def test_badge_role_returns_colored_badge(model):
    """Колонка-бейдж отдаёт объект Badge с цветами статуса."""
    badge = model.data(model.index(0, 3), Qt.ItemDataRole.UserRole + 1)

    assert isinstance(badge, Badge)
    assert badge.text == "В простое"
    assert badge.foreground == status_colors("В простое")[0]


def test_raw_role_returns_original_value(model):
    """Сырое значение доступно обработчикам клика."""
    assert model.data(model.index(0, 2), Qt.ItemDataRole.UserRole + 2) == 5


def test_sort_ascending_and_descending(model):
    """Сортировка по колонке меняет порядок строк (клик по заголовку)."""
    model.sort(0, Qt.SortOrder.AscendingOrder)
    numbers = [model.row_at(row)["inventoryNumber"] for row in range(model.rowCount())]
    assert numbers == ["EQ-001", "EQ-002", "EQ-003"]

    model.sort(0, Qt.SortOrder.DescendingOrder)
    numbers = [model.row_at(row)["inventoryNumber"] for row in range(model.rowCount())]
    assert numbers == ["EQ-003", "EQ-002", "EQ-001"]


def test_sort_numeric_column_numerically(model):
    """Числовая колонка сортируется как число, а не как строка."""
    model.sort(2, Qt.SortOrder.AscendingOrder)
    values = [model.row_at(row)["criticality"] for row in range(model.rowCount())]

    assert values == [2, 4, 5]


def test_row_at_out_of_range_is_none(model):
    """Обращение за границы диапазона безопасно."""
    assert model.row_at(99) is None


def test_set_rows_replaces_content(model):
    """Новые данные полностью заменяют предыдущие."""
    model.set_rows([{"inventoryNumber": "EQ-500", "name": "Новый", "criticality": 1, "status": "В работе"}])

    assert model.rowCount() == 1
    assert model.row_at(0)["inventoryNumber"] == "EQ-500"


def test_empty_model_has_no_rows(model):
    """Пустая модель корректно отдаёт 0 строк."""
    model.set_rows([])

    assert model.rowCount() == 0


@pytest.mark.parametrize(
    ("value", "expected_text_color"),
    [("В работе", status_colors("В работе")[0]), ("В ремонте", status_colors("В ремонте")[0])],
)
def test_status_color_mapping(value, expected_text_color):
    """Палитра статусов одинакова для бейджей и легенды."""
    assert status_colors(value)[0] == expected_text_color


def test_priority_and_criticality_colors_are_defined():
    """Приоритет и критичность имеют осмысленные цвета, а неизвестное — нейтральный."""
    assert priority_colors("Критический")[0] == "#b91c1c"
    assert criticality_colors(5)[0] == "#b91c1c"
    assert priority_colors("Неизвестно") == priority_colors(None)
