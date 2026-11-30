"""Приёмочная группа: ровно пять обязательных изолированных unit-тестов.

Группа покрывает требования к чистым функциям клиента (без Qt, сети, БД и
файловой системы):

1. аварийная заявка без причины отказа;
2. окончание плана раньше или равно началу;
3. расчёт простоя;
4. суммарная стоимость материалов;
5. отрицательные количества и цены.

Тесты изолированы: каждый формирует собственные входные данные и не зависит
от порядка выполнения. Запуск только этой группы::

    python -m pytest -m acceptance -q

Остальные unit-тесты клиента лежат в отдельных файлах и остаются регрессией.
"""

from __future__ import annotations

from datetime import datetime

import pytest

from app.utils.calculations import (
    calculate_downtime_hours,
    calculate_total_material_cost,
    validate_material_items,
    validate_work_order,
)

pytestmark = pytest.mark.acceptance


def test_emergency_work_order_without_failure_reason_is_rejected():
    """AA: аварийная заявка без причины отказа не проходит проверку.

    Arrange: минимально корректная аварийная заявка, поле failureReason пустое.
    Act: validate_work_order(payload).
    Assert: ошибка относится именно к failureReason, остальные поля валидны.
    """
    # Arrange
    payload = {
        "title": "Остановка насоса",
        "equipmentId": 7,
        "orderType": "Аварийная",
        "priority": "Критический",
        "failureReason": "   ",
    }

    # Act
    errors = validate_work_order(payload)

    # Assert
    assert [error["field"] for error in errors] == ["failureReason"]
    assert "причину" in errors[0]["message"].lower()


def test_work_order_rejects_equal_and_reversed_planned_dates():
    """AA: плановое окончание должно быть строго позже начала.

    Arrange: две заявки — с обратными датами и с одинаковыми датами.
    Act: validate_work_order для каждой.
    Assert: в обоих случаях ровно одна ошибка на поле plannedEnd.
    """
    # Arrange
    base = {
        "title": "Замена подшипника",
        "equipmentId": 2,
        "orderType": "Плановая",
        "priority": "Средний",
    }
    reversed_dates = {**base, "plannedStart": "2027-04-10", "plannedEnd": "2027-04-09"}
    equal_dates = {**base, "plannedStart": "2027-04-10", "plannedEnd": "2027-04-10"}

    # Act
    reversed_errors = validate_work_order(reversed_dates)
    equal_errors = validate_work_order(equal_dates)

    # Assert
    assert [error["field"] for error in reversed_errors] == ["plannedEnd"]
    assert [error["field"] for error in equal_errors] == ["plannedEnd"]


def test_downtime_hours_counts_full_interval():
    """AA: простой с 08:00 до 14:30 — ровно 6,5 часа.

    Arrange: начало и конец ремонта внутри одних суток.
    Act: calculate_downtime_hours(start, end).
    Assert: длительность в часах с точностью до 0,01.
    """
    # Arrange
    start = datetime(2027, 3, 1, 8, 0)
    end = datetime(2027, 3, 1, 14, 30)

    # Act
    hours = calculate_downtime_hours(start, end)

    # Assert
    assert hours == pytest.approx(6.5)


def test_total_material_cost_sums_quantity_times_price():
    """AA: стоимость материалов — сумма quantity × unitPrice по позициям.

    Arrange: две позиции — 2 × 1500 и 3 × 250,50.
    Act: calculate_total_material_cost(items).
    Assert: 3751,50 — итог округлён до копеек.
    """
    # Arrange
    items = [
        {"materialId": 1, "quantity": 2, "unitPrice": 1500},
        {"materialId": 2, "quantity": 3, "unitPrice": 250.5},
    ]

    # Act
    total = calculate_total_material_cost(items)

    # Assert
    assert total == pytest.approx(3751.5)


def test_negative_quantities_and_prices_are_not_counted():
    """AA: отрицательные значения не уменьшают стоимость и ловятся валидацией.

    Arrange: строка с корректными числами, строка с отрицательным количеством
    и строка с отрицательной ценой.
    Act: calculate_total_material_cost(items) и validate_material_items(items).
    Assert: в сумме только корректная строка, валидация сообщает об
    отрицательном количестве и отрицательной цене.
    """
    # Arrange
    items = [
        {"materialId": 1, "quantity": 2, "unitPrice": 100},
        {"materialId": 2, "quantity": -5, "unitPrice": 100},
        {"materialId": 3, "quantity": 1, "unitPrice": -50},
    ]

    # Act
    total = calculate_total_material_cost(items)
    errors = validate_material_items(items)

    # Assert
    assert total == pytest.approx(200.0)
    quantity_errors = [error for error in errors if "quantity" in error["field"]]
    assert len(quantity_errors) == 1
    assert "больше нуля" in quantity_errors[0]["message"]
    price_errors = [error for error in errors if "unitPrice" in error["field"]]
    assert len(price_errors) == 1
    assert "отрицательной" in price_errors[0]["message"]
