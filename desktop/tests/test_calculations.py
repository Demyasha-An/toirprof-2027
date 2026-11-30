"""Unit-тесты чистых функций клиента (без Qt, сети и файловой системы).

Проверяются помощники, которые в интерфейсе служат для отображения и
валидации ввода. Серверные расчёты (простои, стоимость, нормативы) тестами
клиента не подменяются — они приходят из API готовыми.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from app.utils.calculations import (
    calculate_downtime_hours,
    calculate_total_material_cost,
    trend_delta,
    validate_work_order,
)


# --------------------------------------------------------------- calculate_downtime_hours
def test_downtime_hours_between_two_datetimes():
    """AAA: простое с 08:00 до 12:30 — 4,5 часа."""
    start = datetime(2027, 3, 1, 8, 0)
    end = datetime(2027, 3, 1, 12, 30)

    result = calculate_downtime_hours(start, end)

    assert result == pytest.approx(4.5)


def test_downtime_hours_accepts_iso_strings():
    """Строки ISO 8601 из API разбираются без отдельной подготовки."""
    result = calculate_downtime_hours("2027-03-01T08:00:00", "2027-03-02T08:00:00")

    assert result == pytest.approx(24.0)


def test_downtime_hours_returns_zero_when_end_missing():
    """Незавершённый ремонт: конца нет — простой не считается."""
    assert calculate_downtime_hours("2027-03-01T08:00:00", None) == 0.0


def test_downtime_hours_returns_zero_for_reversed_interval():
    """Конец раньше начала — некорректный ввод, возвращаем 0, а не отрицательное."""
    assert calculate_downtime_hours("2027-03-02T08:00:00", "2027-03-01T08:00:00") == 0.0


@pytest.mark.parametrize("bad_value", ["", "не дата", None, 0, [], {}])
def test_downtime_hours_is_resilient_to_bad_input(bad_value):
    """Кривой ввод не должен приводить к исключению в интерфейсе."""
    assert calculate_downtime_hours(bad_value, "2027-03-01T00:00:00") == 0.0


def test_downtime_hours_supports_timezone_aware_values():
    """Смещения часовых поясов учитываются при вычитании."""
    start = datetime(2027, 3, 1, 10, 0, tzinfo=timezone.utc)
    end = datetime(2027, 3, 1, 13, 0, tzinfo=timezone(timedelta(hours=3)))

    assert calculate_downtime_hours(start, end) == pytest.approx(0.0)


# --------------------------------------------------------------- validate_work_order
def test_validate_work_order_accepts_minimal_valid_payload():
    """Корректный минимум для плановой заявки не даёт ошибок."""
    payload = {
        "title": "Замена подшипника шпинделя",
        "equipmentId": 2,
        "orderType": "Плановая",
        "priority": "Средний",
        "plannedStart": "2027-03-01",
        "plannedEnd": "2027-03-03",
    }

    assert validate_work_order(payload) == []


def test_validate_work_order_reports_empty_required_fields():
    """Пустая заявка: перечислены все обязательные поля."""
    errors = validate_work_order({})
    fields = {error["field"] for error in errors}

    assert {"title", "equipmentId", "orderType", "priority"} <= fields
    assert all(error["message"] for error in errors)


def test_validate_work_order_rejects_reversed_dates():
    """Окончание раньше начала — ошибка формата ввода на поле plannedEnd."""
    payload = {
        "title": "Ремонт",
        "equipmentId": 1,
        "orderType": "Аварийная",
        "priority": "Высокий",
        "failureReason": "Обрыв приводного ремня",
        "plannedStart": "2027-05-10",
        "plannedEnd": "2027-05-01",
    }

    errors = validate_work_order(payload)

    assert [error["field"] for error in errors] == ["plannedEnd"]


def test_validate_work_order_rejects_non_numeric_equipment_id():
    """Идентификатор оборудования должен приводиться к целому числу."""
    errors = validate_work_order(
        {"title": "Работы", "equipmentId": "EQ-002", "orderType": "Плановая", "priority": "Низкий"}
    )

    assert any(error["field"] == "equipmentId" for error in errors)


@pytest.mark.parametrize("payload", [None, {}])
def test_validate_work_order_handles_empty_payload(payload):
    """Пустой payload тоже даёт список ошибок, а не исключение."""
    assert validate_work_order(payload)


# --------------------------------------------------------------- calculate_total_material_cost
def test_total_material_cost_sums_positions():
    """Стоимость = сумма quantity * unitPrice по позициям."""
    items = [
        {"quantity": 2, "unitPrice": 1500},
        {"quantity": 3, "unitPrice": 250.5},
    ]

    assert calculate_total_material_cost(items) == pytest.approx(3751.5)


def test_total_material_cost_is_zero_for_empty_list():
    """Нет позиций — нет стоимости."""
    assert calculate_total_material_cost([]) == 0.0
    assert calculate_total_material_cost(None) == 0.0


def test_total_material_cost_supports_price_key_and_rounds():
    """Поддерживается альтернативный ключ price и округление до копеек."""
    items = [{"quantity": 3, "price": 0.335}]

    assert calculate_total_material_cost(items) == pytest.approx(1.01)


def test_total_material_cost_skips_broken_rows():
    """Строки с некорректными числами пропускаются, остальные считаются."""
    items = [
        {"quantity": "два", "unitPrice": 100},
        {"quantity": 1, "unitPrice": 700},
        "мусор",
    ]

    assert calculate_total_material_cost(items) == pytest.approx(700.0)


# --------------------------------------------------------------- trend_delta
def test_trend_delta_subtracts_two_server_values():
    """Тренд — это разница двух значений, полученных от API."""
    assert trend_delta(12, 10) == pytest.approx(2.0)
    assert trend_delta(3.5, 4.0) == pytest.approx(-0.5)


def test_trend_delta_returns_none_for_missing_data():
    """Нечего сравнивать — подпись тренда не строится."""
    assert trend_delta(None, 10) is None
    assert trend_delta("мусор", 10) is None


# --------------------------------------------------------------- даты
def test_downtime_uses_date_objects_too():
    """Даты (без времени) трактуются как начало суток."""
    assert calculate_downtime_hours(date(2027, 3, 1), date(2027, 3, 2)) == pytest.approx(24.0)
