"""Бизнес-логика отчётов: каталог типов, сбор данных, генерация PDF/XLSX,
временные ссылки на скачивание (TTL) и уборка просроченных файлов.

Схема работы:

1. ``GET /api/reports`` — каталог типов (без БД).
2. ``POST /api/reports/export`` — сервис собирает данные SQL-запросами,
   рендерит файл в ``api/var/reports/`` под именем UUID и регистрирует токен.
3. ``GET /api/reports/download/{token}`` — файл отдаётся, пока не истёк TTL;
   после — 410, неизвестный токен — 404.

Просроченные файлы удаляются при каждом экспорте — отдельный планировщик не
нужен.
"""

from __future__ import annotations

import logging
import re
import threading
import uuid
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.errors import ApiError
from app.models import (
    Equipment,
    Material,
    User,
    WorkOrder,
    WorkOrderMaterial,
    Workshop,
)
from app.reports.pdf import build_downtime_pdf, build_workshop_summary_pdf
from app.reports.xlsx import build_materials_xlsx, build_work_orders_xlsx
from app.schemas.reports import ReportLinkOut, ReportParamOut, ReportTypeOut

logger = logging.getLogger("toirprof.api.reports")

DONE_STATUSES = ("Выполнена", "Закрыта")
ACTIVE_STATUSES = ("Создана", "Назначена", "В работе", "Ожидает материалов")

CONTENT_TYPES = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

_COMMON_PARAMS = (
    ReportParamOut(name="dateFrom", type="date", required=True, description="Начало периода"),
    ReportParamOut(name="dateTo", type="date", required=True, description="Окончание периода"),
    ReportParamOut(
        name="workshopId",
        type="integer",
        required=False,
        description="Цех; не указан — все цеха (мастеру подставляется его цех)",
    ),
)

REPORT_TYPES: dict[str, ReportTypeOut] = {
    "workshop-summary": ReportTypeOut(
        code="workshop-summary",
        title="Сводка по цеху",
        description=(
            "Парк оборудования и статусы, заявки (созданы/выполнены/просрочены), "
            "суммарный простой, среднее время выполнения, частые причины отказов, "
            "топ-5 материалов."
        ),
        format="pdf",
        contentType=CONTENT_TYPES["pdf"],
        params=list(_COMMON_PARAMS),
    ),
    "downtime": ReportTypeOut(
        code="downtime",
        title="Простои оборудования",
        description=(
            "Таблица выполненных заявок с длительностью простоя, итоги и топ-5 "
            "оборудования по суммарному простою."
        ),
        format="pdf",
        contentType=CONTENT_TYPES["pdf"],
        params=list(_COMMON_PARAMS),
    ),
    "work-orders": ReportTypeOut(
        code="work-orders",
        title="Реестр заявок",
        description=(
            "Все заявки, созданные за период: тип, приоритет, статус, оборудование, "
            "бригада, плановые и фактические даты, простой, стоимость материалов."
        ),
        format="xlsx",
        contentType=CONTENT_TYPES["xlsx"],
        params=list(_COMMON_PARAMS),
    ),
    "materials": ReportTypeOut(
        code="materials",
        title="Расход материалов",
        description=(
            "Израсходовано материалов за период: количество, стоимость, текущий "
            "остаток, минимум и дефицит."
        ),
        format="xlsx",
        contentType=CONTENT_TYPES["xlsx"],
        params=list(_COMMON_PARAMS),
    ),
}


# ---------------------------------------------------------------------------
# Хранилище временных ссылок
# ---------------------------------------------------------------------------


@dataclass
class StoredReport:
    """Метаданные выгруженного файла."""

    token: str
    path: Path
    file_name: str
    content_type: str
    created_at: datetime
    expires_at: datetime


_STORE: dict[str, StoredReport] = {}
# Надгробия просроченных токенов: после уборки известный токен обязан
# отвечать 410, а не превращаться в «неизвестный» 404.
_EXPIRED: dict[str, datetime] = {}
_EXPIRED_MAX = 20_000
_STORE_LOCK = threading.Lock()

# Уборка имеет право удалять только файлы, созданные сервисом отчётов:
# UUID + расширение. Чужие файлы и .gitkeep в каталоге не трогаем.
_REPORT_FILE_RE = re.compile(r"^[0-9a-f]{32}\.(?:pdf|xlsx)$")


def list_report_types() -> list[ReportTypeOut]:
    """Каталог доступных отчётов."""
    return list(REPORT_TYPES.values())


def _window(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    """Полуинтервал [from; to+1) по UTC."""
    return (
        datetime.combine(date_from, time.min, tzinfo=timezone.utc),
        datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc),
    )


def _check_period(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise ApiError(
            400, "Поле 'dateTo': окончание периода раньше начала", "VALIDATION_ERROR"
        )
    if (date_to - date_from).days > 366 * 5:
        raise ApiError(
            400,
            "Поле 'dateFrom': период отчёта не может превышать 5 лет",
            "VALIDATION_ERROR",
        )


def _workshop_name(db: Session, workshop_id: int | None) -> str:
    if workshop_id is None:
        return "Все цеха"
    workshop = db.get(Workshop, workshop_id)
    if workshop is None:
        raise ApiError(400, "Поле 'workshopId': цех не найден", "VALIDATION_ERROR")
    return workshop.name


def _fmt_dt(value: datetime | None) -> str:
    return value.strftime("%d.%m.%Y %H:%M") if value else "—"


def _fmt_d(value: date | None) -> str:
    return value.strftime("%d.%m.%Y") if value else "—"


def _period_label(date_from: date, date_to: date) -> str:
    return f"{_fmt_d(date_from)} — {_fmt_d(date_to)}"


# ---------------------------------------------------------------------------
# Сводка по цеху
# ---------------------------------------------------------------------------


def _sections_from_db_function(
    db: Session, workshop_id: int, date_from: date, date_to: date
) -> list[dict[str, Any]]:
    """Секции из функции БД ``generate_workshop_report`` (сохраняем порядок)."""
    rows = db.execute(
        text(
            "SELECT section, item, value_num, value_text "
            "FROM generate_workshop_report(:wid, :dfrom, :dto)"
        ),
        {"wid": workshop_id, "dfrom": date_from, "dto": date_to},
    ).all()

    sections: list[dict[str, Any]] = []
    index: dict[str, dict[str, Any]] = {}
    for section, item, value_num, value_text in rows:
        if section not in index:
            index[section] = {"section": section, "rows": []}
            sections.append(index[section])
        if value_num is not None:
            value, note = value_num, value_text
        else:
            value, note = value_text, None
        index[section]["rows"].append({"item": item, "value": value, "note": note})
    return sections


def _sections_all_workshops(
    db: Session, date_from: date, date_to: date
) -> list[dict[str, Any]]:
    """Те же секции для всех цехов — агрегаты SQL (функция требует один цех)."""
    start, end = _window(date_from, date_to)
    period_end_date = date_to + timedelta(days=1)
    sections: list[dict[str, Any]] = []

    total_equipment = db.execute(
        select(func.count()).select_from(Equipment)
    ).scalar_one()
    sections.append(
        {
            "section": "Парк оборудования",
            "rows": [{"item": "Всего единиц", "value": total_equipment, "note": None}],
        }
    )

    status_rows = db.execute(
        select(Equipment.status, func.count())
        .group_by(Equipment.status)
        .order_by(func.count().desc(), Equipment.status)
    ).all()
    sections.append(
        {
            "section": "Статусы оборудования",
            "rows": [
                {"item": status, "value": count, "note": None}
                for status, count in status_rows
            ],
        }
    )

    def orders_count(*conditions) -> int:
        stmt = (
            select(func.count())
            .select_from(WorkOrder)
            .join(Equipment, Equipment.id == WorkOrder.equipment_id)
            .where(*conditions)
        )
        return db.execute(stmt).scalar_one()

    created = orders_count(WorkOrder.created_at >= start, WorkOrder.created_at < end)
    completed = orders_count(
        WorkOrder.status.in_(DONE_STATUSES),
        WorkOrder.actual_end >= start,
        WorkOrder.actual_end < end,
    )
    # Историческая картина на конец периода, а не на «сегодня»:
    # заявка, закрытая после dateTo, в отчёте за период была открыта и
    # просрочена; отменённая до конца периода — уже не открыта.
    cancelled_before_end = and_(
        WorkOrder.status == "Отменена", WorkOrder.updated_at < end
    )
    overdue = orders_count(
        WorkOrder.planned_end.is_not(None),
        WorkOrder.planned_end < period_end_date,
        or_(WorkOrder.actual_end.is_(None), WorkOrder.actual_end >= end),
        ~cancelled_before_end,
    )
    open_at_end = orders_count(
        WorkOrder.created_at < end,
        or_(WorkOrder.actual_end.is_(None), WorkOrder.actual_end >= end),
        ~cancelled_before_end,
    )
    sections.append(
        {
            "section": "Заявки",
            "rows": [
                {"item": "Создано за период", "value": created, "note": None},
                {"item": "Выполнено за период", "value": completed, "note": None},
                {"item": "Просрочено", "value": overdue, "note": None},
                {"item": "Открыто на конец периода", "value": open_at_end, "note": None},
            ],
        }
    )

    downtime_hours = db.execute(
        select(
            func.coalesce(
                func.sum(func.calculate_downtime(Equipment.id, date_from, date_to)), 0
            )
        ).select_from(Equipment)
    ).scalar_one()
    avg_hours = db.execute(
        select(
            func.coalesce(
                func.avg(
                    func.extract("epoch", WorkOrder.actual_end - WorkOrder.actual_start)
                    / 3600.0
                ),
                0,
            )
        )
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(
            WorkOrder.actual_start.is_not(None),
            WorkOrder.actual_end.is_not(None),
            WorkOrder.actual_end >= start,
            WorkOrder.actual_end < end,
        )
    ).scalar_one()
    sections.append(
        {
            "section": "Простой",
            "rows": [
                {
                    "item": "Суммарно, ч",
                    "value": round(float(downtime_hours or 0), 2),
                    "note": None,
                },
                {
                    "item": "Среднее время выполнения заявки, ч",
                    "value": round(float(avg_hours or 0), 2),
                    "note": None,
                },
            ],
        }
    )

    reasons = db.execute(
        select(WorkOrder.failure_reason, func.count())
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(
            WorkOrder.order_type == "Аварийная",
            WorkOrder.failure_reason.is_not(None),
            WorkOrder.created_at >= start,
            WorkOrder.created_at < end,
        )
        .group_by(WorkOrder.failure_reason)
        .order_by(func.count().desc(), WorkOrder.failure_reason)
        .limit(5)
    ).all()
    if reasons:
        sections.append(
            {
                "section": "Причины отказов",
                "rows": [
                    {"item": reason, "value": count, "note": None}
                    for reason, count in reasons
                ],
            }
        )

    materials = db.execute(
        select(
            Material.sku,
            Material.name,
            func.sum(WorkOrderMaterial.quantity),
            func.sum(WorkOrderMaterial.cost),
        )
        .select_from(WorkOrderMaterial)
        .join(Material, Material.id == WorkOrderMaterial.material_id)
        .join(WorkOrder, WorkOrder.id == WorkOrderMaterial.work_order_id)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(
            WorkOrderMaterial.created_at >= start,
            WorkOrderMaterial.created_at < end,
        )
        .group_by(Material.sku, Material.name)
        .order_by(func.sum(WorkOrderMaterial.quantity).desc(), Material.sku)
        .limit(5)
    ).all()
    if materials:
        sections.append(
            {
                "section": "Материалы",
                "rows": [
                    {
                        "item": f"{sku} — {name}",
                        "value": round(float(quantity or 0), 2),
                        "note": f"расход: {float(cost or 0):.2f} ₽",
                    }
                    for sku, name, quantity, cost in materials
                ],
            }
        )

    return sections


def _render_workshop_summary(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> tuple[bytes, str, str, str]:
    """Возвращает (байты, расширение, content-type, имя файла)."""
    workshop_label = _workshop_name(db, workshop_id)
    if workshop_id is not None:
        sections = _sections_from_db_function(db, workshop_id, date_from, date_to)
    else:
        sections = _sections_all_workshops(db, date_from, date_to)

    content = build_workshop_summary_pdf(
        title="ТОиР-Проф · Сводка по цеху",
        subtitle=f"{workshop_label} · период {_period_label(date_from, date_to)}",
        sections=sections,
        footer_note=(
            "Сформировано автоматически системой ТОиР-Проф. "
            "Источник данных — PostgreSQL, функция generate_workshop_report."
        ),
    )
    name = f"workshop-summary_{date_from.isoformat()}_{date_to.isoformat()}.pdf"
    return content, "pdf", CONTENT_TYPES["pdf"], name


# ---------------------------------------------------------------------------
# Простои
# ---------------------------------------------------------------------------


def _downtime_rows(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> list[dict[str, Any]]:
    start, end = _window(date_from, date_to)
    # Простой обрезается границами периода: заявка, закончившаяся внутри
    # периода, но начавшаяся раньше, не должна целиком попасть в отчёт.
    clipped_hours = (
        func.extract(
            "epoch",
            func.least(WorkOrder.actual_end, end)
            - func.greatest(WorkOrder.actual_start, start),
        )
        / 3600.0
    )
    stmt = (
        select(
            WorkOrder.number,
            WorkOrder.actual_start,
            WorkOrder.actual_end,
            Equipment.name,
            Equipment.inventory_number,
            Workshop.name,
            clipped_hours,
        )
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .join(Workshop, Workshop.id == Equipment.workshop_id)
        .where(
            WorkOrder.actual_start.is_not(None),
            WorkOrder.actual_end.is_not(None),
            WorkOrder.actual_start < end,
            WorkOrder.actual_end > start,
            WorkOrder.status.in_(DONE_STATUSES),
        )
        .order_by(WorkOrder.actual_end)
    )
    if workshop_id is not None:
        stmt = stmt.where(Equipment.workshop_id == workshop_id)

    return [
        {
            "number": number,
            "equipmentName": equipment_name,
            "inventoryNumber": inventory_number,
            "workshopName": workshop_name,
            "start": _fmt_dt(actual_start),
            "end": _fmt_dt(actual_end),
            "hours": round(float(hours or 0), 2),
        }
        for number, actual_start, actual_end, equipment_name, inventory_number,
        workshop_name, hours in db.execute(stmt).all()
    ]


def _top_downtime_equipment(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> list[dict[str, Any]]:
    """Топ-5 оборудования по простою за период (та же логика, что в аналитике)."""
    from app.services import analytics as analytics_service

    report = analytics_service.downtime(db, date_from, date_to, workshop_id, "day")
    return [
        {
            "inventoryNumber": item.inventory_number,
            "name": item.name,
            "workshopName": item.workshop_name,
            "ordersCount": item.orders_count,
            "hours": item.total_downtime_hours,
            "sharePercent": item.share_percent,
        }
        for item in report.top_equipment
    ]


def _render_downtime(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> tuple[bytes, str, str, str]:
    workshop_label = _workshop_name(db, workshop_id)
    rows = _downtime_rows(db, date_from, date_to, workshop_id)
    total_hours = round(sum(item["hours"] for item in rows), 2)

    content = build_downtime_pdf(
        title="ТОиР-Проф · Простои оборудования",
        subtitle=(
            f"{workshop_label} · период {_period_label(date_from, date_to)} · "
            f"заявок: {len(rows)}"
        ),
        orders=rows,
        totals={"orders": len(rows), "hours": total_hours},
        top_equipment=_top_downtime_equipment(db, date_from, date_to, workshop_id),
        footer_note=(
            "Простой рассчитан по пересечению фактических интервалов работ с "
            "границами периода отчёта. Сформировано автоматически системой "
            "ТОиР-Проф."
        ),
    )
    name = f"downtime_{date_from.isoformat()}_{date_to.isoformat()}.pdf"
    return content, "pdf", CONTENT_TYPES["pdf"], name


# ---------------------------------------------------------------------------
# Реестр заявок
# ---------------------------------------------------------------------------


def _work_order_rows(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> list[dict[str, Any]]:
    start, end = _window(date_from, date_to)
    stmt = (
        select(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(WorkOrder.created_at >= start, WorkOrder.created_at < end)
        .order_by(WorkOrder.created_at, WorkOrder.id)
    )
    if workshop_id is not None:
        stmt = stmt.where(Equipment.workshop_id == workshop_id)
    orders = db.execute(stmt).scalars().all()
    if not orders:
        return []

    costs = dict(
        db.execute(
            select(WorkOrderMaterial.work_order_id, func.sum(WorkOrderMaterial.cost))
            .where(WorkOrderMaterial.work_order_id.in_([o.id for o in orders]))
            .group_by(WorkOrderMaterial.work_order_id)
        ).all()
    )

    return [
        {
            "number": order.number,
            "orderType": order.order_type,
            "priority": order.priority,
            "status": order.status,
            "equipmentName": order.equipment.name if order.equipment else None,
            "inventoryNumber": (
                order.equipment.inventory_number if order.equipment else None
            ),
            "workshopName": (
                order.equipment.workshop.name
                if order.equipment and order.equipment.workshop
                else None
            ),
            "crewName": order.crew.name if order.crew else None,
            "plannedStart": _fmt_d(order.planned_start),
            "plannedEnd": _fmt_d(order.planned_end),
            "actualStart": _fmt_dt(order.actual_start),
            "actualEnd": _fmt_dt(order.actual_end),
            "downtimeHours": float(order.downtime_hours or 0),
            "materialCost": round(float(costs.get(order.id) or 0), 2),
        }
        for order in orders
    ]


def _render_work_orders(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> tuple[bytes, str, str, str]:
    workshop_label = _workshop_name(db, workshop_id)
    rows = _work_order_rows(db, date_from, date_to, workshop_id)
    total_cost = round(sum(item["materialCost"] for item in rows), 2)

    content = build_work_orders_xlsx(
        title="ТОиР-Проф · Реестр заявок",
        subtitle=f"{workshop_label} · созданы в период {_period_label(date_from, date_to)}",
        rows=rows,
        total_cost=total_cost,
    )
    name = f"work-orders_{date_from.isoformat()}_{date_to.isoformat()}.xlsx"
    return content, "xlsx", CONTENT_TYPES["xlsx"], name


# ---------------------------------------------------------------------------
# Расход материалов
# ---------------------------------------------------------------------------


def _material_rows(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> list[dict[str, Any]]:
    start, end = _window(date_from, date_to)
    stmt = (
        select(
            Material.sku,
            Material.name,
            Material.unit,
            func.sum(WorkOrderMaterial.quantity),
            func.sum(WorkOrderMaterial.cost),
            Material.stock,
            Material.min_stock,
            Material.supplier,
        )
        .select_from(WorkOrderMaterial)
        .join(Material, Material.id == WorkOrderMaterial.material_id)
        .join(WorkOrder, WorkOrder.id == WorkOrderMaterial.work_order_id)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(
            WorkOrderMaterial.created_at >= start,
            WorkOrderMaterial.created_at < end,
        )
        .group_by(
            Material.sku,
            Material.name,
            Material.unit,
            Material.stock,
            Material.min_stock,
            Material.supplier,
        )
        .order_by(func.sum(WorkOrderMaterial.cost).desc(), Material.sku)
    )
    if workshop_id is not None:
        stmt = stmt.where(Equipment.workshop_id == workshop_id)

    rows = []
    for sku, name, unit, quantity, cost, stock, min_stock, supplier in db.execute(
        stmt
    ).all():
        stock_value = float(stock or 0)
        min_value = float(min_stock or 0)
        rows.append(
            {
                "sku": sku,
                "name": name,
                "unit": unit,
                "quantity": round(float(quantity or 0), 2),
                "cost": round(float(cost or 0), 2),
                "stock": stock_value,
                "minStock": min_value,
                "deficit": round(max(0.0, min_value - stock_value), 2),
                "supplier": supplier,
            }
        )
    return rows


def _render_materials(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> tuple[bytes, str, str, str]:
    workshop_label = _workshop_name(db, workshop_id)
    rows = _material_rows(db, date_from, date_to, workshop_id)

    content = build_materials_xlsx(
        title="ТОиР-Проф · Расход материалов",
        subtitle=f"{workshop_label} · списания за период {_period_label(date_from, date_to)}",
        rows=rows,
        total_quantity=round(sum(item["quantity"] for item in rows), 2),
        total_cost=round(sum(item["cost"] for item in rows), 2),
    )
    name = f"materials_{date_from.isoformat()}_{date_to.isoformat()}.xlsx"
    return content, "xlsx", CONTENT_TYPES["xlsx"], name


# ---------------------------------------------------------------------------
# Хранилище и TTL
# ---------------------------------------------------------------------------


def _remember_expired_locked(token: str, expires_at: datetime) -> None:
    """Запоминает просроченный токен, ограничивая размер надгробий."""
    _EXPIRED[token] = expires_at
    overflow = len(_EXPIRED) - _EXPIRED_MAX
    if overflow > 0:
        # dict сохраняет порядок вставки: удаляем самые старые записи.
        for key in list(_EXPIRED)[:overflow]:
            _EXPIRED.pop(key, None)


def cleanup_expired(now: datetime | None = None) -> int:
    """Удаляет просроченные ссылки и их файлы. Возвращает число удалённых.

    Токен остаётся в ``_EXPIRED``: повторное обращение к известной, но уже
    убранной ссылке должно давать 410, а не 404.
    """
    now = now or datetime.now(timezone.utc)
    with _STORE_LOCK:
        expired = [token for token, item in _STORE.items() if item.expires_at <= now]
        records = [_STORE.pop(token) for token in expired]
        for record in records:
            _remember_expired_locked(record.token, record.expires_at)

    for record in records:
        try:
            record.path.unlink(missing_ok=True)
        except OSError:
            logger.warning("Не удалось удалить файл отчёта %s", record.path)
    return len(records)


def _remove_stale_files(directory: Path, now: datetime, ttl_seconds: int) -> None:
    """Страховка: удаляет только осиротевшие файлы отчётов старше 10 TTL.

    Имя обязано соответствовать ``<uuid>.<pdf|xlsx>``. Чужие файлы,
    ``.gitkeep`` и вложенные каталоги не затрагиваются.
    """
    if not directory.exists():
        return
    threshold = now - timedelta(seconds=max(ttl_seconds * 10, 600))
    for path in directory.iterdir():
        try:
            if (
                path.is_file()
                and _REPORT_FILE_RE.fullmatch(path.name)
                and datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
                < threshold
            ):
                path.unlink(missing_ok=True)
        except OSError:
            continue


def export_report(
    db: Session,
    *,
    report_type: str,
    date_from: date,
    date_to: date,
    workshop_id: int | None,
    user: User | None = None,
) -> ReportLinkOut:
    """Генерирует отчёт, пишет файл и возвращает временную ссылку."""
    if report_type not in REPORT_TYPES:
        raise ApiError(
            400,
            f"Поле 'reportType': неизвестный тип отчёта. Допустимые: "
            f"{', '.join(REPORT_TYPES)}",
            "VALIDATION_ERROR",
        )
    _check_period(date_from, date_to)

    now = datetime.now(timezone.utc)
    cleanup_expired(now)
    ttl = max(1, settings.report_ttl_seconds)

    renderers: dict[str, Callable[..., tuple[bytes, str, str, str]]] = {
        "workshop-summary": _render_workshop_summary,
        "downtime": _render_downtime,
        "work-orders": _render_work_orders,
        "materials": _render_materials,
    }
    content, extension, content_type, file_name = renderers[report_type](
        db, date_from, date_to, workshop_id
    )

    directory = settings.reports_path
    directory.mkdir(parents=True, exist_ok=True)

    token = uuid.uuid4().hex
    path = directory / f"{token}.{extension}"
    path.write_bytes(content)

    # TTL отсчитывается от момента, когда файл уже создан: длинный рендер
    # не должен «съедать» время жизни ссылки.
    created_at = datetime.now(timezone.utc)
    _remove_stale_files(directory, created_at, ttl)
    expires_at = created_at + timedelta(seconds=ttl)
    record = StoredReport(
        token=token,
        path=path,
        file_name=file_name,
        content_type=content_type,
        created_at=created_at,
        expires_at=expires_at,
    )
    with _STORE_LOCK:
        _STORE[token] = record

    logger.info(
        "Отчёт %s сформирован пользователем %s: %s (%d байт, TTL %d с)",
        report_type,
        user.email if user else "—",
        path.name,
        len(content),
        ttl,
    )
    return ReportLinkOut(
        url=f"/api/reports/download/{token}",
        token=token,
        expiresAt=expires_at,
        fileName=file_name,
        contentType=content_type,
        sizeBytes=len(content),
        ttlSeconds=ttl,
    )


def _expired_error() -> ApiError:
    return ApiError(
        410,
        f"Срок действия ссылки истёк (TTL {settings.report_ttl_seconds} с). "
        "Сформируйте отчёт заново",
        "REPORT_EXPIRED",
    )


def resolve_download(token: str) -> StoredReport:
    """Проверяет токен и TTL; возвращает запись о файле.

    Известный, но просроченный/уже убранный токен всегда даёт 410; 404 —
    только для токена, который сервис никогда не выдавал.
    """
    with _STORE_LOCK:
        record = _STORE.get(token)
        known_expired = token in _EXPIRED

    if record is None:
        if known_expired:
            raise _expired_error()
        raise ApiError(
            404,
            "Ссылка на отчёт недействительна или файл уже удалён",
            "NOT_FOUND",
        )

    now = datetime.now(timezone.utc)
    if now >= record.expires_at:
        with _STORE_LOCK:
            _STORE.pop(token, None)
            _remember_expired_locked(token, record.expires_at)
        try:
            record.path.unlink(missing_ok=True)
        except OSError:
            pass
        raise _expired_error()

    if not record.path.exists():
        with _STORE_LOCK:
            _STORE.pop(token, None)
            _remember_expired_locked(token, record.expires_at)
        raise ApiError(410, "Файл отчёта недоступен — сформируйте отчёт заново", "REPORT_EXPIRED")

    return record


__all__ = [
    "REPORT_TYPES",
    "StoredReport",
    "cleanup_expired",
    "export_report",
    "list_report_types",
    "resolve_download",
]
