"""HTTP-клиент REST API ТОиР-Проф.

Клиент работает только через REST (``httpx``), не обращается к СУБД и не
содержит строк подключения. Ответы разбираются по единому конверту
``{"success", "data", "message", "error_code"}``; ошибки превращаются в
:class:`ApiError` с классификацией по типу, чтобы интерфейс мог показать
правильное сообщение и решить, можно ли повторить запрос.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from app.config import Settings
from app.core.logging import get_logger

logger = get_logger("api")


@dataclass
class ApiError(Exception):
    """Ошибка обращения к API с классификацией для интерфейса.

    Attributes:
        message: текст для пользователя (на русском).
        kind: ``network`` | ``timeout`` | ``auth`` | ``forbidden`` |
            ``not_found`` | ``conflict`` | ``validation`` | ``rate_limit`` |
            ``server`` | ``unknown``.
        status: HTTP-код, если ответ получен.
        error_code: ``error_code`` из конверта (``VALIDATION_ERROR`` и т. п.).
        fields: ошибки валидации ``{поле: сообщение}`` для подсветки формы.
        retryable: имеет ли смысл повторять запрос.
    """

    message: str
    kind: str = "unknown"
    status: int | None = None
    error_code: str | None = None
    fields: dict[str, str] = field(default_factory=dict)
    retryable: bool = False
    payload: dict[str, Any] | None = None

    def __str__(self) -> str:  # pragma: no cover - тривиально
        return self.message

    @property
    def title(self) -> str:
        """Заголовок для модального окна ошибки."""
        return {
            "network": "Нет связи с сервером",
            "timeout": "Сервер не ответил",
            "auth": "Требуется вход",
            "forbidden": "Недостаточно прав",
            "not_found": "Объект не найден",
            "conflict": "Конфликт данных",
            "validation": "Проверьте заполнение",
            "rate_limit": "Слишком много запросов",
            "server": "Ошибка сервера",
        }.get(self.kind, "Ошибка")


_AUTH_CODES = {"UNAUTHORIZED", "INVALID_TOKEN", "TOKEN_EXPIRED", "INVALID_CREDENTIALS"}
_CODE_KINDS = {
    "FORBIDDEN": "forbidden",
    "USER_DISABLED": "forbidden",
    "NOT_FOUND": "not_found",
    "CONFLICT": "conflict",
    "VALIDATION_ERROR": "validation",
}


def _kind_for(status: int, error_code: str | None) -> str:
    """Классифицировать ошибку по HTTP-коду и коду конверта."""
    if status == 401:
        return "auth"
    if status == 403:
        return "forbidden"
    if status == 404:
        return "not_found"
    if status == 409:
        return "conflict"
    if status == 429:
        return "rate_limit"
    if status == 400:
        return "validation"
    if error_code in _AUTH_CODES:
        return "auth"
    if error_code in _CODE_KINDS:
        # HTTP-код может быть 200 у некорректного конверта — верим error_code.
        return _CODE_KINDS[error_code]
    if 500 <= status < 600:
        return "server"
    return "unknown"


class ApiClient:
    """Тонкая обёртка над ``httpx.Client``.

    Клиент потокобезопасно используется из :class:`QRunnable`-задач: httpx
    поддерживает конкурентные запросы, а токен меняется только из GUI-потока
    при входе/выходе.
    """

    def __init__(self, settings: Settings, *, transport: httpx.BaseTransport | None = None) -> None:
        self._settings = settings
        self._token: str | None = None
        timeout = httpx.Timeout(
            settings.api_timeout_seconds,
            connect=settings.api_connect_timeout_seconds,
        )
        self._client = httpx.Client(
            base_url=settings.api_url,
            timeout=timeout,
            verify=settings.verify_ssl,
            transport=transport,
            headers={
                "Accept": "application/json",
                "User-Agent": "TOiR-Prof-Desktop/0.1 (PySide6)",
            },
            follow_redirects=True,
        )
        self._on_unauthorized = None

    # ------------------------------------------------------------------ служебное
    @property
    def base_url(self) -> str:
        """Базовый адрес API (для отображения в ошибках)."""
        return self._settings.api_base_url

    def set_token(self, token: str | None) -> None:
        """Установить/сбросить Bearer-токен."""
        self._token = token or None

    def set_unauthorized_handler(self, handler) -> None:
        """Зарегистрировать колбэк на 401 (разлогин в интерфейсе)."""
        self._on_unauthorized = handler

    def close(self) -> None:
        """Закрыть пул соединений."""
        self._client.close()

    def _headers(self) -> dict[str, str]:
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Mapping[str, Any] | None = None,
        expect_data: bool = True,
        notify_unauthorized: bool = True,
    ) -> Any:
        """Выполнить запрос и вернуть ``data`` из конверта.

        Raises:
            ApiError: любая ошибка транспорта или ответа ``success=false``.
        """
        clean_params = {key: value for key, value in (params or {}).items() if value not in (None, "")}
        url = path if path.startswith("/") else f"/{path}"
        try:
            response = self._client.request(
                method,
                url,
                params=clean_params or None,
                json=dict(json) if json is not None else None,
                headers=self._headers(),
            )
        except httpx.TimeoutException as exc:
            logger.warning("Таймаут %s %s: %s", method, url, exc)
            raise ApiError(
                f"Сервер не ответил за {self._settings.api_timeout_seconds:.0f} с. "
                "Проверьте соединение и повторите попытку.",
                kind="timeout",
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            logger.warning("Сетевая ошибка %s %s: %s", method, url, exc)
            raise ApiError(
                f"Не удалось подключиться к API ({self._settings.api_base_url}). "
                "Проверьте, что сервер запущен и доступен.",
                kind="network",
                retryable=True,
            ) from exc

        envelope = self._parse_envelope(response)
        if not envelope.get("success", False):
            error = self._build_error(response, envelope)
            if error.kind == "auth" and notify_unauthorized and self._on_unauthorized is not None:
                self._on_unauthorized(error)
            logger.info(
                "API %s %s -> %s %s: %s",
                method,
                url,
                response.status_code,
                error.error_code,
                error.message,
            )
            raise error

        return envelope.get("data") if expect_data else envelope

    @staticmethod
    def _parse_envelope(response: httpx.Response) -> dict[str, Any]:
        """Разобрать тело ответа в конверт, не падая на не-JSON."""
        try:
            body = response.json()
        except ValueError:
            return {
                "success": False,
                "data": None,
                "message": f"Некорректный ответ сервера (HTTP {response.status_code})",
                "error_code": f"HTTP_{response.status_code}",
            }
        if not isinstance(body, dict):
            return {
                "success": False,
                "data": None,
                "message": "Неожиданный формат ответа сервера",
                "error_code": "BAD_RESPONSE",
            }
        return body

    def _build_error(self, response: httpx.Response, envelope: dict[str, Any]) -> ApiError:
        """Собрать :class:`ApiError` из конверта с ошибкой."""
        status = response.status_code
        error_code = envelope.get("error_code")
        message = (envelope.get("message") or "").strip() or f"Ошибка API (HTTP {status})"
        kind = _kind_for(status, error_code)

        fields: dict[str, str] = {}
        data = envelope.get("data")
        if isinstance(data, dict):
            for item in data.get("errors") or []:
                if isinstance(item, dict) and item.get("field"):
                    fields[str(item["field"])] = str(item.get("message") or "неверное значение")

        if kind == "network":  # pragma: no cover - defensive
            retryable = True
        else:
            retryable = kind in {"server", "rate_limit", "timeout", "unknown"} or status >= 500

        return ApiError(
            message=message,
            kind=kind,
            status=status,
            error_code=error_code,
            fields=fields,
            retryable=retryable,
            payload=envelope.get("data") if isinstance(envelope.get("data"), dict) else None,
        )

    def request(
        self,
        method: str,
        path: str,
        payload: Mapping[str, Any] | None = None,
    ) -> Any:
        """Универсальный вызов для офлайн-очереди.

        Args:
            method: HTTP-метод (``POST``/``PUT``/``PATCH``).
            path: путь относительно префикса ``/api``.
            payload: тело запроса.

        Returns:
            ``data`` из конверта ответа.
        """
        return self._request(method.upper(), path, json=payload)

    # ------------------------------------------------------------------ health/auth
    def health(self) -> dict[str, Any]:
        """``GET /api/health`` — статус сервиса и БД."""
        return self._request("GET", "/health")

    def login(self, email: str, password: str) -> dict[str, Any]:
        """``POST /api/auth/login`` — токен и профиль пользователя.

        Неверный пароль приходит как 401, но это не «истёкшая сессия»:
        обработчик разлогина не вызывается, экран входа сам покажет ошибку.
        """
        return self._request(
            "POST",
            "/auth/login",
            json={"email": email, "password": password},
            notify_unauthorized=False,
        )

    def me(self) -> dict[str, Any]:
        """``GET /api/auth/me`` — профиль текущего пользователя."""
        return self._request("GET", "/auth/me")

    # ------------------------------------------------------------------ дашборд
    def dashboard_summary(
        self,
        *,
        date_from: str | None = None,
        date_to: str | None = None,
        workshop_id: int | None = None,
    ) -> dict[str, Any]:
        """``GET /api/dashboard/summary`` — KPI и срезы (считает сервер)."""
        return self._request(
            "GET",
            "/dashboard/summary",
            params={"dateFrom": date_from, "dateTo": date_to, "workshopId": workshop_id},
        )

    def analytics(
        self,
        *,
        date_from: str | None = None,
        date_to: str | None = None,
        workshop_id: int | None = None,
        period: str = "day",
    ) -> dict[str, Any]:
        """``GET /api/analytics`` — распределения и тренд."""
        return self._request(
            "GET",
            "/analytics",
            params={
                "dateFrom": date_from,
                "dateTo": date_to,
                "workshopId": workshop_id,
                "period": period,
            },
        )

    def analytics_downtime(self, *, period: str = "week", workshop_id: int | None = None) -> Any:
        """``GET /api/analytics/downtime`` — динамика простоев и топ-5."""
        return self._request(
            "GET",
            "/analytics/downtime",
            params={"period": period, "workshopId": workshop_id},
        )

    def analytics_crews(
        self,
        *,
        date_from: str | None = None,
        date_to: str | None = None,
        workshop_id: int | None = None,
    ) -> Any:
        """``GET /api/analytics/crews`` — рейтинг бригад."""
        return self._request(
            "GET",
            "/analytics/crews",
            params={"dateFrom": date_from, "dateTo": date_to, "workshopId": workshop_id},
        )

    # ------------------------------------------------------------------ оборудование
    def equipment_list(
        self,
        *,
        search: str | None = None,
        workshop_id: int | None = None,
        status: str | None = None,
        criticality: int | None = None,
        include_retired: bool = False,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        """``GET /api/equipment`` — страница списка с фильтрами."""
        return self._request(
            "GET",
            "/equipment",
            params={
                "search": search,
                "workshopId": workshop_id,
                "status": status,
                "criticality": criticality,
                "includeRetired": "true" if include_retired else None,
                "page": page,
                "pageSize": page_size,
            },
        )

    def equipment_detail(self, equipment_id: int) -> dict[str, Any]:
        """``GET /api/equipment/{id}`` — карточка с историей и заявками."""
        return self._request("GET", f"/equipment/{equipment_id}")

    def equipment_select(self) -> list[dict[str, Any]]:
        """``GET /api/equipment/select`` — лёгкий список для выпадающих."""
        return self._request("GET", "/equipment/select")

    def equipment_change_status(
        self,
        equipment_id: int,
        *,
        status: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """``PATCH /api/equipment/{id}/status`` — смена статуса."""
        return self._request(
            "PATCH",
            f"/equipment/{equipment_id}/status",
            json={"status": status, "reason": reason or None},
        )

    # ------------------------------------------------------------------ справочники
    def workshops(self) -> list[dict[str, Any]]:
        """``GET /api/workshops`` — цеха (для фильтров и форм)."""
        return self._request("GET", "/workshops")

    def roles(self) -> list[dict[str, Any]]:
        """``GET /api/roles`` — роли."""
        return self._request("GET", "/roles")

    def maintenance_types(self, *, include_inactive: bool = False) -> list[dict[str, Any]]:
        """``GET /api/maintenance-types`` — виды ТО."""
        return self._request(
            "GET",
            "/maintenance-types",
            params={"includeInactive": "true" if include_inactive else None},
        )

    def crews(
        self,
        *,
        workshop_id: int | None = None,
        search: str | None = None,
        include_inactive: bool = False,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        """``GET /api/crews`` — страница бригад с фильтрами."""
        return self._request(
            "GET",
            "/crews",
            params={
                "workshopId": workshop_id,
                "search": search,
                "includeInactive": "true" if include_inactive else None,
                "page": page,
                "pageSize": page_size,
            },
        )

    def crews_select(self, *, workshop_id: int | None = None) -> list[dict[str, Any]]:
        """``GET /api/crews/select`` — лёгкий список бригад."""
        return self._request("GET", "/crews/select", params={"workshopId": workshop_id})

    def crew_detail(self, crew_id: int) -> dict[str, Any]:
        """``GET /api/crews/{id}`` — состав, активные заявки, загрузка."""
        return self._request("GET", f"/crews/{crew_id}")

    def crew_add_member(self, crew_id: int, user_id: int) -> list[dict[str, Any]]:
        """``POST /api/crews/{id}/members`` — добавить участника (admin)."""
        return self._request("POST", f"/crews/{crew_id}/members", json={"userId": user_id})

    def crew_remove_member(self, crew_id: int, user_id: int) -> list[dict[str, Any]]:
        """``DELETE /api/crews/{id}/members/{userId}`` — исключить участника."""
        return self._request("DELETE", f"/crews/{crew_id}/members/{user_id}")

    def users_select(
        self,
        *,
        search: str | None = None,
        role: str | None = None,
    ) -> list[dict[str, Any]]:
        """``GET /api/users/select`` — пользователи для выпадающих списков."""
        return self._request("GET", "/users/select", params={"search": search, "role": role})

    def materials(
        self,
        *,
        search: str | None = None,
        only_shortage: bool = False,
        include_inactive: bool = False,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        """``GET /api/materials`` — материалы с поиском и пагинацией."""
        return self._request(
            "GET",
            "/materials",
            params={
                "search": search,
                "onlyShortage": "true" if only_shortage else None,
                "includeInactive": "true" if include_inactive else None,
                "page": page,
                "pageSize": page_size,
            },
        )

    def material_detail(self, material_id: int) -> dict[str, Any]:
        """``GET /api/materials/{id}`` — карточка складской позиции."""
        return self._request("GET", f"/materials/{material_id}")

    def material_shortages(self) -> list[dict[str, Any]]:
        """``GET /api/materials/shortages`` — позиции с остатком ≤ минимума."""
        return self._request("GET", "/materials/shortages")

    def materials_select(self, *, search: str | None = None) -> list[dict[str, Any]]:
        """``GET /api/materials/select`` — материал для выпадающего списка."""
        return self._request("GET", "/materials/select", params={"search": search})

    def material_receipt(
        self,
        material_id: int,
        *,
        quantity: float,
        comment: str | None = None,
    ) -> dict[str, Any]:
        """``POST /api/materials/{id}/receipt`` — приход на склад."""
        return self._request(
            "POST",
            f"/materials/{material_id}/receipt",
            json={"quantity": quantity, "comment": comment or None},
        )

    # ------------------------------------------------------------------ график ТО
    def schedule_list(
        self,
        *,
        workshop_id: int | None = None,
        equipment_id: int | None = None,
        maintenance_type_id: int | None = None,
        status: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> dict[str, Any]:
        """``GET /api/maintenance-schedule`` — график ТО."""
        return self._request(
            "GET",
            "/maintenance-schedule",
            params={
                "workshopId": workshop_id,
                "equipmentId": equipment_id,
                "maintenanceTypeId": maintenance_type_id,
                "status": status,
                "dateFrom": date_from,
                "dateTo": date_to,
                "page": page,
                "pageSize": page_size,
            },
        )

    def schedule_upcoming(self, *, days: int = 7, workshop_id: int | None = None) -> list[dict[str, Any]]:
        """``GET /api/maintenance-schedule/upcoming`` — ближайшие записи."""
        return self._request(
            "GET",
            "/maintenance-schedule/upcoming",
            params={"days": days, "workshopId": workshop_id},
        )

    def schedule_overdue(self, *, workshop_id: int | None = None) -> list[dict[str, Any]]:
        """``GET /api/maintenance-schedule/overdue`` — просроченные записи."""
        return self._request(
            "GET",
            "/maintenance-schedule/overdue",
            params={"workshopId": workshop_id},
        )

    def schedule_detail(self, schedule_id: int) -> dict[str, Any]:
        """``GET /api/maintenance-schedule/{id}`` — запись графика."""
        return self._request("GET", f"/maintenance-schedule/{schedule_id}")

    def schedule_create(
        self,
        *,
        equipment_id: int,
        maintenance_type_id: int,
        planned_date: str,
        crew_id: int | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """``POST /api/maintenance-schedule`` — запись графика."""
        return self._request(
            "POST",
            "/maintenance-schedule",
            json={
                "equipmentId": equipment_id,
                "maintenanceTypeId": maintenance_type_id,
                "plannedDate": planned_date,
                "crewId": crew_id,
                "notes": notes or None,
            },
        )

    def schedule_update(
        self,
        schedule_id: int,
        *,
        planned_date: str | None = None,
        crew_id: int | None = None,
        notes: str | None = None,
    ) -> dict[str, Any]:
        """``PUT /api/maintenance-schedule/{id}`` — только переданные поля."""
        return self._request(
            "PUT",
            f"/maintenance-schedule/{schedule_id}",
            json={"plannedDate": planned_date, "crewId": crew_id, "notes": notes},
        )

    def schedule_change_status(
        self,
        schedule_id: int,
        *,
        status: str,
        completed_date: str | None = None,
    ) -> dict[str, Any]:
        """``PATCH /api/maintenance-schedule/{id}/status`` — смена статуса."""
        return self._request(
            "PATCH",
            f"/maintenance-schedule/{schedule_id}/status",
            json={"status": status, "completedDate": completed_date},
        )

    def schedule_plan_order(self, schedule_id: int) -> dict[str, Any]:
        """``POST /api/maintenance-schedule/{id}/plan`` — заявка из записи."""
        return self._request("POST", f"/maintenance-schedule/{schedule_id}/plan")

    # ------------------------------------------------------------------ заявки
    def work_orders(
        self,
        *,
        search: str | None = None,
        status: str | None = None,
        priority: str | None = None,
        order_type: str | None = None,
        workshop_id: int | None = None,
        equipment_id: int | None = None,
        crew_id: int | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        sort: str = "createdAt",
        order: str = "desc",
        page: int = 1,
        page_size: int = 10,
    ) -> dict[str, Any]:
        """``GET /api/work-orders`` — список заявок с серверной сортировкой."""
        return self._request(
            "GET",
            "/work-orders",
            params={
                "search": search,
                "status": status,
                "priority": priority,
                "orderType": order_type,
                "workshopId": workshop_id,
                "equipmentId": equipment_id,
                "assignedCrewId": crew_id,
                "dateFrom": date_from,
                "dateTo": date_to,
                "sort": sort,
                "order": order,
                "page": page,
                "pageSize": page_size,
            },
        )

    def work_order_detail(self, order_id: int) -> dict[str, Any]:
        """``GET /api/work-orders/{id}`` — карточка заявки."""
        return self._request("GET", f"/work-orders/{order_id}")

    def work_order_by_number(self, number: str) -> dict[str, Any]:
        """``GET /api/work-orders/by-number/{number}`` — заявка по номеру."""
        return self._request("GET", f"/work-orders/by-number/{number}")

    def work_orders_select(self, *, search: str | None = None) -> list[dict[str, Any]]:
        """``GET /api/work-orders/select`` — заявки для выпадающего списка."""
        return self._request("GET", "/work-orders/select", params={"search": search})

    def work_order_create(self, payload: Mapping[str, Any]) -> dict[str, Any]:
        """``POST /api/work-orders`` — создать заявку (номер генерирует БД)."""
        return self._request("POST", "/work-orders", json=payload)

    def work_order_update(self, order_id: int, payload: Mapping[str, Any]) -> dict[str, Any]:
        """``PUT /api/work-orders/{id}`` — изменить переданные поля."""
        return self._request("PUT", f"/work-orders/{order_id}", json=payload)

    def work_order_change_status(
        self,
        order_id: int,
        *,
        status: str,
        reason: str | None = None,
    ) -> dict[str, Any]:
        """``PATCH /api/work-orders/{id}/status`` — перевод по матрице переходов."""
        return self._request(
            "PATCH",
            f"/work-orders/{order_id}/status",
            json={"status": status, "reason": reason or None},
        )

    def work_order_assign_crew(
        self,
        order_id: int,
        *,
        crew_id: int,
        assigned_to: int | None = None,
    ) -> dict[str, Any]:
        """``POST /api/work-orders/{id}/crew`` — назначить бригаду."""
        return self._request(
            "POST",
            f"/work-orders/{order_id}/crew",
            json={"crewId": crew_id, "assignedTo": assigned_to},
        )

    def work_order_start(self, order_id: int) -> dict[str, Any]:
        """``POST /api/work-orders/{id}/start`` — начать работы."""
        return self._request("POST", f"/work-orders/{order_id}/start")

    def work_order_complete(
        self,
        order_id: int,
        *,
        completion_report: str,
        materials: Sequence[Mapping[str, Any]] | None = None,
        actual_end: str | None = None,
    ) -> dict[str, Any]:
        """``POST /api/work-orders/{id}/complete`` — выполнить со списанием."""
        return self._request(
            "POST",
            f"/work-orders/{order_id}/complete",
            json={
                "completionReport": completion_report,
                "actualEnd": actual_end,
                "materials": [dict(item) for item in (materials or [])],
            },
        )

    def work_order_close(self, order_id: int, *, comment: str | None = None) -> dict[str, Any]:
        """``POST /api/work-orders/{id}/close`` — закрыть заявку."""
        return self._request(
            "POST",
            f"/work-orders/{order_id}/close",
            json={"comment": comment or None},
        )

    def work_order_materials(self, order_id: int) -> list[dict[str, Any]]:
        """``GET /api/work-orders/{id}/materials`` — списания по заявке."""
        return self._request("GET", f"/work-orders/{order_id}/materials")

    def work_order_cost(self, order_id: int) -> dict[str, Any]:
        """``GET /api/work-orders/{id}/cost`` — стоимость материалов (сервер)."""
        return self._request("GET", f"/work-orders/{order_id}/cost")

    # ------------------------------------------------------------------ отчёты
    def report_types(self) -> list[dict[str, Any]]:
        """``GET /api/reports`` — каталог типов отчётов."""
        return self._request("GET", "/reports")

    def export_report(
        self,
        *,
        report_type: str,
        date_from: str,
        date_to: str,
        workshop_id: int | None = None,
    ) -> dict[str, Any]:
        """``POST /api/reports/export`` — сформировать отчёт и получить ссылку."""
        return self._request(
            "POST",
            "/reports/export",
            json={
                "reportType": report_type,
                "params": {
                    "dateFrom": date_from,
                    "dateTo": date_to,
                    "workshopId": workshop_id,
                },
            },
        )

    def download_report(self, token: str, target: Path) -> Path:
        """``GET /api/reports/download/{token}`` — сохранить файл по ссылке.

        Ответ отчёта — не конверт, а бинарный файл, поэтому разбор отличается
        от :meth:`_request`. Ссылка живёт ограниченное время (TTL), после
        истечения сервер отвечает 410.

        Raises:
            ApiError: сеть/таймаут, 404 (неизвестный токен) или 410 (истёк).
        """
        url = f"/reports/download/{token}"
        try:
            response = self._client.get(url, headers=self._headers())
        except httpx.TimeoutException as exc:
            raise ApiError(
                "Сервер не ответил при скачивании отчёта. Повторите попытку.",
                kind="timeout",
                retryable=True,
            ) from exc
        except httpx.HTTPError as exc:
            raise ApiError(
                f"Не удалось скачать отчёт ({self._settings.api_base_url}).",
                kind="network",
                retryable=True,
            ) from exc

        if response.status_code >= 400:
            if response.status_code == 410:
                raise ApiError(
                    "Срок действия ссылки на отчёт истёк. Сформируйте отчёт заново.",
                    kind="conflict",
                    status=410,
                    error_code="REPORT_LINK_EXPIRED",
                )
            raise ApiError(
                "Отчёт не найден по ссылке. Сформируйте его заново.",
                kind=_kind_for(response.status_code, None),
                status=response.status_code,
                error_code=f"HTTP_{response.status_code}",
            )

        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)
        return target
