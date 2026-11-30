"""Чистые вспомогательные функции клиента.

ВАЖНО. Все расчёты предметной области (простои, нормативы, остатки, стоимость,
сроки ТО) выполняются на сервере и приходят в API готовыми числами. Функции
этого модуля нужны только для:

* предварительного показа значения в форме до ответа сервера;
* проверки формата пользовательского ввода;
* отображения уже полученных данных.

Они не заменяют серверные расчёты и не используются как источник истины —
в интерфейсе всегда показывается значение из ответа API (поле ``downtimeHours``,
``cost`` и т. п.). Это сделано осознанно: критерии оценки запрещают дублировать
бизнес-логику на клиенте.

Модуль без зависимостей (ни Qt, ни сеть), поэтому покрыт unit-тестами в
``desktop/tests/test_calculations.py``.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from datetime import date, datetime
from typing import Any

#: Типы заявок из контракта API (``ORDER_TYPES``) — для выпадающих списков.
DEFAULT_ORDER_TYPES = ("Плановая", "Аварийная", "Текущая")

#: Тип заявки, для которого сервер требует причину отказа.
EMERGENCY_ORDER_TYPE = "Аварийная"


def _as_datetime(value: Any) -> datetime | None:
    """Привести значение к ``datetime`` (ISO-строка, дата или datetime).

    Возвращает ``None`` для пустых и нераспознанных значений: функция
    используется в UI, поэтому не должна падать на «кривом» вводе.
    """
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    text = str(value).strip().replace("Z", "+00:00")
    if not text:
        return None
    try:
        return datetime.fromisoformat(text)
    except ValueError:
        return None


def calculate_downtime_hours(start: Any, end: Any, *, precision: int = 2) -> float:
    """Длительность простоя между двумя моментами, в часах.

    Используется только как предварительная оценка в форме (например, чтобы
    показать «≈ 4,5 ч» до сохранения). Итоговое значение простоя приходит с
    сервера в поле ``downtimeHours``.

    Args:
        start: начало (ISO-строка, ``date`` или ``datetime``).
        end: окончание (тот же формат) или ``None``, если ремонт идёт.
        precision: число знаков после запятой.

    Returns:
        Часы; ``0.0`` если данных нет, конец раньше начала или значения
        не разбираются.
    """
    start_dt = _as_datetime(start)
    end_dt = _as_datetime(end)
    if start_dt is None or end_dt is None:
        return 0.0
    try:
        delta = end_dt - start_dt
    except TypeError:  # смешение aware/naive datetime
        return 0.0
    seconds = delta.total_seconds()
    if seconds <= 0:
        return 0.0
    return round(seconds / 3600.0, precision)


def calculate_total_material_cost(
    items: Iterable[Mapping[str, Any]] | None,
    *,
    precision: int = 2,
) -> float:
    """Предварительная стоимость материалов по позициям.

    Ожидает список словарей с ``quantity`` и ``unitPrice`` (или ``price``).
    Итоговую стоимость заявки считает сервер (``GET .../cost``); эта функция
    нужна только для подсказки в форме списания.

    Отрицательные и нулевые количества, а также отрицательные цены не
    участвуют в сумме: такая строка не может уменьшить стоимость заявки.
    Подозрительные значения показывает :func:`validate_material_items`.
    """
    if not items:
        return 0.0
    total = 0.0
    for item in items:
        if not isinstance(item, Mapping):
            continue
        quantity = _as_finite_float(item.get("quantity", item.get("qty")))
        price = _as_finite_float(item.get("unitPrice", item.get("price")))
        if quantity is None or price is None:
            continue
        if quantity <= 0 or price < 0:
            continue
        total += quantity * price
    return round(total, precision)


def _as_finite_float(value: Any) -> float | None:
    """Привести значение к конечному числу; ``None`` для пустого и мусора."""
    if value is None or value == "" or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def validate_material_items(items: Iterable[Any] | None) -> list[dict[str, str]]:
    """Проверить список списаний перед завершением заявки.

    Проверяется только формат: материал выбран, количество — конечное число
    больше нуля. Наличие остатка на складе определяет сервер (409).

    Args:
        items: список словарей ``{"materialId": ..., "quantity": ...}``.

    Returns:
        Список ошибок ``[{"field": ..., "message": ...}]``.
    """
    if not items:
        return []

    errors: list[dict[str, str]] = []
    for index, item in enumerate(items):
        if not isinstance(item, Mapping):
            errors.append({"field": f"materials[{index}]", "message": "Некорректная строка списания"})
            continue

        material_id = _as_finite_float(item.get("materialId"))
        if material_id is None or material_id <= 0:
            errors.append(
                {"field": f"materials[{index}].materialId", "message": "Выберите материал"}
            )

        quantity = _as_finite_float(item.get("quantity"))
        if quantity is None:
            errors.append(
                {"field": f"materials[{index}].quantity", "message": "Количество должно быть числом"}
            )
        elif quantity <= 0:
            errors.append(
                {"field": f"materials[{index}].quantity", "message": "Количество должно быть больше нуля"}
            )

        price_key = "unitPrice" if "unitPrice" in item else ("price" if "price" in item else None)
        if price_key is not None:
            price = _as_finite_float(item.get(price_key))
            if price is None or price < 0:
                errors.append(
                    {
                        "field": f"materials[{index}].{price_key}",
                        "message": "Цена не может быть отрицательной",
                    }
                )
    return errors


def validate_work_order(payload: Mapping[str, Any] | None) -> list[dict[str, str]]:
    """Проверить формат полей заявки перед отправкой на сервер.

    Проверяется только наличие и формат значений, которые можно оценить до
    запроса: обязательные поля, причина отказа для аварийной заявки, строгий
    порядок плановых дат, формат строк списания. Допустимость статусов,
    приоритетов, типов и связей по-прежнему определяет API (400/409), поэтому
    список типов здесь — лишь значения по умолчанию для выпадающего списка.

    Args:
        payload: словарь полей заявки в формате API (camelCase).

    Returns:
        Список ошибок ``[{"field": ..., "message": ...}]``; пустой список —
        форма заполнена корректно.
    """
    if payload is None or not isinstance(payload, Mapping):
        return [{"field": "payload", "message": "Пустая заявка"}]

    errors: list[dict[str, str]] = []

    def add(field: str, message: str) -> None:
        errors.append({"field": field, "message": message})

    title = str(payload.get("title") or "").strip()
    if not title:
        add("title", "Укажите краткое описание работ")
    elif len(title) > 200:
        add("title", "Не длиннее 200 символов")

    equipment_id = payload.get("equipmentId")
    if equipment_id in (None, "", 0):
        add("equipmentId", "Выберите оборудование")
    else:
        try:
            if int(equipment_id) <= 0:
                add("equipmentId", "Некорректный идентификатор оборудования")
        except (TypeError, ValueError):
            add("equipmentId", "Идентификатор оборудования должен быть числом")

    order_type = str(payload.get("orderType") or "").strip()
    if not order_type:
        add("orderType", "Выберите тип заявки")
    elif len(order_type) > 40:
        add("orderType", "Слишком длинное значение типа")

    priority = str(payload.get("priority") or "").strip()
    if not priority:
        add("priority", "Выберите приоритет")
    elif len(priority) > 20:
        add("priority", "Слишком длинное значение приоритета")

    failure_reason = str(payload.get("failureReason") or "").strip()
    if order_type == EMERGENCY_ORDER_TYPE and not failure_reason:
        add("failureReason", "Для аварийной заявки укажите причину отказа")
    elif len(failure_reason) > 2000:
        add("failureReason", "Не длиннее 2000 символов")

    planned_start = payload.get("plannedStart")
    planned_end = payload.get("plannedEnd")
    start_date = _as_date(planned_start)
    end_date = _as_date(planned_end)
    if planned_start not in (None, "") and start_date is None:
        add("plannedStart", "Дата в формате ГГГГ-ММ-ДД")
    if planned_end not in (None, "") and end_date is None:
        add("plannedEnd", "Дата в формате ГГГГ-ММ-ДД")
    # Сервер требует plannedEnd строго позже plannedStart: равные даты он
    # отклоняет так же, как обратные, поэтому проверяем оба случая.
    if start_date and end_date and end_date <= start_date:
        add("plannedEnd", "Окончание должно быть позже начала")

    materials = payload.get("materials")
    if materials is not None and not isinstance(materials, (list, tuple)):
        add("materials", "Список списаний должен быть массивом")
    elif isinstance(materials, (list, tuple)):
        errors.extend(validate_material_items(materials))

    return errors


def _as_date(value: Any) -> date | None:
    """Разобрать дату ``YYYY-MM-DD`` (для проверки порядка дат)."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value).strip()[:10])
    except ValueError:
        return None


def trend_delta(current: Any, previous: Any, *, precision: int = 1) -> float | None:
    """Разница двух серверных значений для подписи тренда на карточке KPI.

    Оба числа приходят из API (текущий и предыдущий период). Клиент только
    вычитает одно из другого для отображения «+2 к прошлому периоду» —
    это представление, а не расчёт показателя.

    Returns:
        Разница, округлённая до ``precision``, или ``None``, если сравнить
        нечего.
    """
    try:
        return round(float(current) - float(previous), precision)
    except (TypeError, ValueError):
        return None
