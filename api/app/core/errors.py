"""Единый формат ответа и обработчики ошибок.

Все ответы API — строго конверт ``{success, data, message, error_code}``.
Пользовательские ошибки никогда не превращаются в 500 со стектрейсом.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger("toirprof.api")


def envelope(
    *,
    success: bool,
    data: Any = None,
    message: str | None = None,
    error_code: str | None = None,
) -> dict[str, Any]:
    """Собирает тело ответа в едином формате."""
    return {
        "success": success,
        "data": data,
        "message": message,
        "error_code": error_code,
    }


def ok(data: Any = None, message: str = "OK") -> dict[str, Any]:
    """Успешный конверт."""
    return envelope(success=True, data=data, message=message)


class ApiError(Exception):
    """Прикладная ошибка с HTTP-кодом и русским сообщением."""

    def __init__(
        self,
        status_code: int,
        message: str,
        error_code: str = "ERROR",
        data: Any = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message
        self.error_code = error_code
        self.data = data


# Человекочитаемые расшифровки ограничений БД, которые может нарушить клиент.
CONSTRAINT_MESSAGES: dict[str, str] = {
    "uq_equipment_inventory_number": "Оборудование с таким инвентарным номером уже существует",
    "uq_maintenance_types_code": "Вид ТО с таким кодом уже существует",
    "uq_users_email": "Пользователь с таким email уже существует",
    "uq_users_phone": "Пользователь с таким телефоном уже существует",
    "uq_work_orders_number": "Заявка с таким номером уже существует",
    "uq_schedule_slot": "На эту дату у оборудования уже запланирован этот вид ТО",
    "ck_equipment_status": "Недопустимый статус оборудования",
    "ck_equipment_criticality": "Критичность должна быть от 1 до 5",
    "ck_equipment_dates_order": "Дата ввода в эксплуатацию не может быть позже даты начала работы",
    "ck_equipment_decommission_status": (
        "Статус «Выведено из эксплуатации» требует даты списания, и наоборот"
    ),
    "ck_maintenance_types_interval": "Периодичность в днях должна быть больше нуля",
    "ck_maintenance_types_interval_hours": "Периодичность в часах должна быть больше нуля",
    # FK с ON DELETE RESTRICT: удаление объекта с зависимыми записями.
    "fk_wo_equipment": "Невозможно удалить: у оборудования есть заявки",
    "fk_schedule_equipment": "Невозможно удалить: у оборудования есть записи графика ТО",
    "fk_schedule_type": "Невозможно удалить: вид ТО используется в графике",
    "fk_wo_type": "Невозможно удалить: вид ТО используется в заявках",
    "fk_equipment_workshop": "Цех не найден",
    "fk_users_role": "Роль не найдена",
    "fk_users_workshop": "Цех не найден",
    "fk_wo_schedule": "Запись графика для заявки не найдена",
    "fk_wo_crew": "Бригада не найдена",
    "fk_wo_created_by": "Пользователь-автор не найден",
    "fk_wo_assigned_to": "Исполнитель не найден",
    "fk_schedule_crew": "Бригада не найдена",
    "fk_schedule_work_order": "Связанная заявка не найдена",
    "fk_crews_workshop": "Цех не найден",
    "fk_crew_members_crew": "Бригада не найдена",
    "fk_crew_members_user": "Пользователь не найден",
    "fk_wom_work_order": "Заявка не найдена",
    "fk_wom_material": "Невозможно удалить материал: он использован в заявках",
    "fk_materials": "Материал не найден",
    # Уникальность справочников Milestone 2.
    "uq_materials_sku": "Материал с таким артикулом (SKU) уже существует",
    "uq_crews_code": "Бригада с таким кодом уже существует",
    "uq_crew_members": "Пользователь уже входит в эту бригаду",
    "uq_wom_order_material": "Этот материал уже списан по заявке — измените количество в существующей строке",
    "uq_work_orders_number": "Заявка с таким номером уже существует",
    "uq_schedule_slot": "На эту дату у оборудования уже запланирован этот вид ТО",
    # CHECK нарушения Milestone 2.
    "ck_schedule_status": "Недопустимый статус записи графика",
    "ck_schedule_completed": "Статус «Выполнено» требует дату выполнения",
    "ck_work_orders_type": "Недопустимый тип заявки; допустимы: Плановая, Аварийная, Текущая",
    "ck_work_orders_priority": "Недопустимый приоритет; допустимы: Низкий, Средний, Высокий, Критический",
    "ck_work_orders_status": "Недопустимый статус заявки",
    "ck_work_orders_planned_dates": "Плановое окончание должно быть позже планового начала",
    "ck_work_orders_actual_dates": "Фактическое окончание должно быть позже фактического начала",
    "ck_work_orders_emergency_reason": "Для аварийной заявки обязательно указывается причина отказа",
    "ck_wom_quantity": "Количество материала должно быть больше нуля",
    "ck_wom_unit_price": "Цена материала не может быть отрицательной",
    "ck_materials_stock": "Остаток не может быть отрицательным",
    "ck_materials_min_stock": "Минимальный остаток не может быть отрицательным",
    "ck_materials_price": "Цена не может быть отрицательной",
    "ck_users_email_format": "Некорректный формат email",
    "ck_users_phone_format": "Некорректный формат телефона (ожидается +7XXXXXXXXXX)",
    "ck_work_orders_number_format": "Неверный формат номера заявки (Z-ГГГГ-NNNN)",
}

# Ограничения, при нарушении которых уместен код 409 (все UNIQUE/FK из схемы).


def _translate_pydantic_error(error: dict[str, Any]) -> str:
    """Переводит типовые сообщения Pydantic на русский."""
    err_type = error.get("type", "")
    ctx = error.get("ctx") or {}
    message = error.get("msg", "")

    if err_type == "missing":
        return "обязательное поле"
    if err_type == "int_parsing":
        return "должно быть целым числом"
    if err_type == "float_parsing":
        return "должно быть числом"
    if err_type == "date_parsing" or err_type == "date_from_datetime_parsing":
        return "должно быть датой в формате YYYY-MM-DD"
    if err_type in {"datetime_parsing", "datetime_from_date_parsing"}:
        return "должно быть датой-временем в формате ISO 8601"
    if err_type == "bool_parsing":
        return "должно быть true или false"
    if err_type == "string_too_short":
        return f"слишком короткое значение (минимум {ctx.get('min_length')} символов)"
    if err_type == "string_too_long":
        return f"слишком длинное значение (максимум {ctx.get('max_length')} символов)"
    if err_type in {"literal_error", "enum"}:
        expected = str(ctx.get("expected", "")).replace(" or ", ", ")
        return f"недопустимое значение; допустимые: {expected}"
    if err_type == "greater_than_equal":
        return f"должно быть не меньше {ctx.get('ge')}"
    if err_type == "less_than_equal":
        return f"должно быть не больше {ctx.get('le')}"
    if err_type == "greater_than":
        return f"должно быть больше {ctx.get('gt')}"
    if err_type == "string_type":
        return "должно быть строкой"
    if err_type == "value_error":
        # model_validator выбрасывает ValueError с русским текстом.
        return message.removeprefix("Value error, ")
    return message


def _format_validation_errors(exc: RequestValidationError) -> tuple[str, dict[str, Any]]:
    """Возвращает русское сообщение и поле, на котором споткнулась валидация."""
    errors = exc.errors()
    if not errors:
        return "Некорректный запрос", {}

    first = errors[0]
    loc = [part for part in first.get("loc", ()) if part not in ("body", "query", "path")]
    field = ".".join(str(part) for part in loc) or "запрос"
    detail = _translate_pydantic_error(first)
    if detail.startswith("Поле '"):
        # model_validator уже сформулировал сообщение с именем поля.
        message = detail
    else:
        message = f"Поле '{field}': {detail}"
    details = {
        "field": field,
        "errors": [
            {
                "field": ".".join(
                    str(part)
                    for part in err.get("loc", ())
                    if part not in ("body", "query", "path")
                )
                or "запрос",
                "message": _translate_pydantic_error(err),
            }
            for err in errors
        ],
    }
    return message, details


def _integrity_error_message(exc: IntegrityError) -> tuple[int, str, str]:
    """Разбирает IntegrityError и подбирает код/сообщение для клиента.

    Приоритет: явное соответствие имени ограничения → текст БД (для триггеров
    он уже содержит номер заявки, остаток склада, занятость бригады и т.п.).
    """
    orig = getattr(exc, "orig", None)
    diag = getattr(orig, "diag", None)
    constraint = getattr(diag, "constraint_name", None)
    db_message = getattr(diag, "message_primary", None)
    db_hint = getattr(diag, "message_hint", None)
    sqlstate = getattr(orig, "sqlstate", None)

    if not db_message:
        db_message = str(orig or exc).strip()

    message = CONSTRAINT_MESSAGES.get(constraint) if constraint else None
    if message is None:
        if sqlstate == "23505":
            message = "Запись с такими данными уже существует"
        elif sqlstate == "23503":
            message = "Операция нарушает ссылочную целостность: объект используется"
        else:
            message = db_message

    # Подсказки триггеров БД («выберите другую бригаду», «оформите поступление»)
    # дополняют сообщение, а не заменяют его.
    if db_hint and message == db_message:
        message = f"{db_message}. {db_hint}"

    # Нарушение UNIQUE/FK/CHECK — конфликт с текущим состоянием данных.
    return 409, message, "CONFLICT"


def register_exception_handlers(app: FastAPI) -> None:
    """Подключает обработчики ошибок к приложению."""

    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(
                success=False,
                data=exc.data,
                message=exc.message,
                error_code=exc.error_code,
            ),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _: Request, exc: RequestValidationError
    ) -> JSONResponse:
        message, details = _format_validation_errors(exc)
        return JSONResponse(
            status_code=400,
            content=envelope(
                success=False,
                data=details,
                message=message,
                error_code="VALIDATION_ERROR",
            ),
        )

    @app.exception_handler(IntegrityError)
    async def handle_integrity_error(_: Request, exc: IntegrityError) -> JSONResponse:
        _, message, error_code = _integrity_error_message(exc)
        return JSONResponse(
            status_code=409,
            content=envelope(
                success=False,
                message=message,
                error_code=error_code,
            ),
        )

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        messages = {
            401: "Требуется авторизация",
            403: "Недостаточно прав",
            404: "Объект не найден",
            405: "Метод не поддерживается",
        }
        detail = exc.detail
        if isinstance(detail, str) and detail and detail != "Not Found":
            message = detail
        else:
            message = messages.get(exc.status_code, "Ошибка запроса")
        return JSONResponse(
            status_code=exc.status_code,
            content=envelope(
                success=False,
                message=message,
                error_code=f"HTTP_{exc.status_code}",
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Необработанная ошибка API", exc_info=exc)
        return JSONResponse(
            status_code=500,
            content=envelope(
                success=False,
                message="Внутренняя ошибка сервера",
                error_code="INTERNAL_ERROR",
            ),
        )
