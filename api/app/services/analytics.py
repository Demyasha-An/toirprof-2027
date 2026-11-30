"""Аналитика и дашборд: все агрегаты — SQL-запросами по фактическим данным."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlalchemy import Date, Integer, func, literal_column, select, text
from sqlalchemy.orm import Session

from app.core.errors import ApiError
from app.models import (
    Crew,
    Equipment,
    EquipmentStatusHistory,
    MaintenanceSchedule,
    WorkOrder,
    WorkOrderMaterial,
)
from app.schemas.analytics import (
    AnalyticsReport,
    CrewEfficiency,
    CrewRatingReport,
    DashboardSummary,
    DowntimePoint,
    DowntimeReport,
    EquipmentDowntimeSlice,
    NamedSlice,
    TrendPoint,
)

ACTIVE_STATUSES = ("Создана", "Назначена", "В работе", "Ожидает материалов")
DONE_STATUSES = ("Выполнена", "Закрыта")
GRANULARITIES = ("day", "week", "month")


def _window(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    """Полуинтервал [from; to+1) по UTC."""
    start = datetime.combine(date_from, time.min, tzinfo=timezone.utc)
    end = datetime.combine(date_to + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return start, end


def _check_period(date_from: date, date_to: date) -> None:
    if date_to < date_from:
        raise ApiError(
            400,
            "Поле 'dateTo': окончание периода раньше начала",
            "VALIDATION_ERROR",
        )


def _check_granularity(granularity: str) -> None:
    if granularity not in GRANULARITIES:
        raise ApiError(
            400,
            "Поле 'period': допустимые значения — day, week, month",
            "VALIDATION_ERROR",
        )


def _percent(part: float, total: float) -> float:
    return round(part / total * 100.0, 2) if total else 0.0


def _workshop_filter(stmt, workshop_id: int | None):
    """Ограничение по цеху через join equipment."""
    if workshop_id is None:
        return stmt
    return stmt.where(Equipment.workshop_id == workshop_id)


# ---------------------------------------------------------------------------
# Дашборд
# ---------------------------------------------------------------------------


def dashboard_summary(
    db: Session, date_from: date, date_to: date, workshop_id: int | None
) -> DashboardSummary:
    """Сводные KPI для дашборда."""
    start, end = _window(date_from, date_to)
    now = datetime.now(timezone.utc)
    last30 = now - timedelta(days=30)
    today = date.today()

    # Парк оборудования.
    total_equipment = db.execute(
        _workshop_filter(
            select(func.count()).select_from(Equipment).where(
                Equipment.status != "Выведено из эксплуатации"
            ),
            workshop_id,
        )
    ).scalar_one()
    in_repair = db.execute(
        _workshop_filter(
            select(func.count()).select_from(Equipment).where(
                Equipment.status == "В ремонте"
            ),
            workshop_id,
        )
    ).scalar_one()
    in_idle = db.execute(
        _workshop_filter(
            select(func.count()).select_from(Equipment).where(
                Equipment.status == "В простое"
            ),
            workshop_id,
        )
    ).scalar_one()

    # Используем явный конструктор select(...).select_from(WorkOrder).join(...)
    # чтобы не зависеть от атрибута на mapped-классе.

    def count_orders(*conds) -> int:
        stmt = (
            select(func.count())
            .select_from(WorkOrder)
            .join(Equipment, Equipment.id == WorkOrder.equipment_id)
            .where(*conds)
        )
        stmt = _workshop_filter(stmt, workshop_id)
        return db.execute(stmt).scalar_one()

    active_orders = count_orders(WorkOrder.status.in_(ACTIVE_STATUSES))
    orders_today = count_orders(
        WorkOrder.planned_start == today,
        WorkOrder.status.in_(ACTIVE_STATUSES),
    )
    completed_last_30d = count_orders(
        WorkOrder.status.in_(DONE_STATUSES),
        WorkOrder.actual_end.is_not(None),
        WorkOrder.actual_end >= last30,
    )

    # Среднее время выполнения (часы) за период.
    avg_hours = db.execute(
        _workshop_filter(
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
            ),
            workshop_id,
        )
    ).scalar_one()

    # Простой за 30 дней по функции БД calculate_downtime.
    downtime_30d = db.execute(
        _workshop_filter(
            select(
                func.coalesce(
                    func.sum(
                        func.calculate_downtime(
                            Equipment.id,
                            last30.date(),
                            now.date(),
                        )
                    ),
                    0,
                )
            ).select_from(Equipment),
            workshop_id,
        )
    ).scalar_one()

    # Выполнение ТО: доля выполненных записей графика за период.
    sched_total = db.execute(
        _workshop_filter(
            select(func.count())
            .select_from(MaintenanceSchedule)
            .join(Equipment, Equipment.id == MaintenanceSchedule.equipment_id)
            .where(
                MaintenanceSchedule.planned_date >= date_from,
                MaintenanceSchedule.planned_date <= date_to,
            ),
            workshop_id,
        )
    ).scalar_one()
    sched_done = db.execute(
        _workshop_filter(
            select(func.count())
            .select_from(MaintenanceSchedule)
            .join(Equipment, Equipment.id == MaintenanceSchedule.equipment_id)
            .where(
                MaintenanceSchedule.planned_date >= date_from,
                MaintenanceSchedule.planned_date <= date_to,
                MaintenanceSchedule.status == "Выполнено",
            ),
            workshop_id,
        )
    ).scalar_one()
    plan_percent = _percent(sched_done, sched_total)

    # Аварийность и стоимость материалов за период.
    period_orders = count_orders(
        WorkOrder.created_at >= start, WorkOrder.created_at < end
    )
    emergency = count_orders(
        WorkOrder.order_type == "Аварийная",
        WorkOrder.created_at >= start,
        WorkOrder.created_at < end,
    )
    material_cost = db.execute(
        _workshop_filter(
            select(func.coalesce(func.sum(WorkOrderMaterial.cost), 0))
            .select_from(WorkOrderMaterial)
            .join(WorkOrder, WorkOrder.id == WorkOrderMaterial.work_order_id)
            .join(Equipment, Equipment.id == WorkOrder.equipment_id)
            .where(
                WorkOrderMaterial.created_at >= start,
                WorkOrderMaterial.created_at < end,
            ),
            workshop_id,
        )
    ).scalar_one()

    # Срезы.
    by_status = _equipment_status_slices(db, workshop_id)
    by_workshop = _orders_by_workshop(db, start, end, workshop_id)
    by_priority = _orders_grouped(db, WorkOrder.priority, start, end, workshop_id, None)
    by_order_type = _orders_grouped(db, WorkOrder.order_type, start, end, workshop_id, None)

    return DashboardSummary(
        periodFrom=date_from,
        periodTo=date_to,
        totalEquipment=total_equipment,
        inRepair=in_repair,
        inIdle=in_idle,
        activeOrders=active_orders,
        ordersToday=orders_today,
        completedLast30d=completed_last_30d,
        averageCompletionHours=round(float(avg_hours), 2),
        downtimeHours30d=round(float(downtime_30d), 2),
        maintenancePlanPercent=plan_percent,
        emergencyShare=_percent(emergency, period_orders),
        totalMaterialCost=round(float(material_cost), 2),
        byStatus=by_status,
        byWorkshop=by_workshop,
        byPriority=by_priority,
        byOrderType=by_order_type,
    )


def _equipment_status_slices(db: Session, workshop_id: int | None) -> list[NamedSlice]:
    stmt = select(Equipment.status, func.count()).group_by(Equipment.status)
    stmt = _workshop_filter(stmt, workshop_id)
    rows = db.execute(stmt).all()
    total = sum(row[1] for row in rows)
    return [
        NamedSlice(label=status, value=count, percent=_percent(count, total))
        for status, count in sorted(rows, key=lambda r: -r[1])
    ]


def _orders_grouped(
    db: Session,
    column,
    start: datetime,
    end: datetime,
    workshop_id: int | None,
    extra_cond,
) -> list[NamedSlice]:
    stmt = (
        select(column, func.count())
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(WorkOrder.created_at >= start, WorkOrder.created_at < end)
        .group_by(column)
    )
    if extra_cond is not None:
        stmt = stmt.where(extra_cond)
    stmt = _workshop_filter(stmt, workshop_id)
    rows = db.execute(stmt).all()
    total = sum(row[1] for row in rows)
    return [
        NamedSlice(label=label, value=count, percent=_percent(count, total))
        for label, count in sorted(rows, key=lambda r: -r[1])
    ]


def _orders_by_workshop(
    db: Session, start: datetime, end: datetime, workshop_id: int | None
) -> list[NamedSlice]:
    stmt = (
        select(Equipment.workshop_id, Equipment.id, func.count())
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(WorkOrder.created_at >= start, WorkOrder.created_at < end)
        .group_by(Equipment.workshop_id, Equipment.id)
    )
    # Считаем через название цеха.
    stmt = (
        select(func.coalesce(Equipment.workshop_id, 0).label("wid"), func.count())
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(WorkOrder.created_at >= start, WorkOrder.created_at < end)
        .group_by("wid")
    )
    stmt = _workshop_filter(stmt, workshop_id)
    rows = db.execute(stmt).all()
    total = sum(row[1] for row in rows)
    names = dict(
        db.execute(text("SELECT id, name FROM workshops")).all()
    )
    return [
        NamedSlice(id=wid or None, label=names.get(wid, "—"), value=count,
                   percent=_percent(count, total))
        for wid, count in sorted(rows, key=lambda r: -r[1])
    ]


# ---------------------------------------------------------------------------
# Аналитика: распределения и тренд
# ---------------------------------------------------------------------------


def analytics(
    db: Session,
    date_from: date,
    date_to: date,
    workshop_id: int | None,
    granularity: str,
) -> AnalyticsReport:
    """Распределения и тренд заявок за период."""
    _check_period(date_from, date_to)
    _check_granularity(granularity)
    start, end = _window(date_from, date_to)

    return AnalyticsReport(
        periodFrom=date_from,
        periodTo=date_to,
        granularity=granularity,
        equipmentByStatus=_equipment_status_slices(db, workshop_id),
        ordersByWorkshop=_orders_by_workshop(db, start, end, workshop_id),
        ordersByType=_orders_grouped(db, WorkOrder.order_type, start, end, workshop_id, None),
        ordersByPriority=_orders_grouped(db, WorkOrder.priority, start, end, workshop_id, None),
        trend=_trend(db, start, end, workshop_id, granularity),
    )


def _trend(
    db: Session, start: datetime, end: datetime, workshop_id: int | None, granularity: str
) -> list[TrendPoint]:
    """Тренд созданных и выполненных заявок по интервалам."""
    trunc = func.date_trunc(granularity, WorkOrder.created_at)
    created_stmt = (
        select(trunc.label("bucket"), func.count())
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(WorkOrder.created_at >= start, WorkOrder.created_at < end)
        .group_by(literal_column("bucket"))
    )
    created_stmt = _workshop_filter(created_stmt, workshop_id)
    created = {
        _bucket_key(bucket): count for bucket, count in db.execute(created_stmt).all()
    }

    done_trunc = func.date_trunc(granularity, WorkOrder.actual_end)
    done_stmt = (
        select(done_trunc.label("bucket"), func.count())
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(
            WorkOrder.actual_end.is_not(None),
            WorkOrder.actual_end >= start,
            WorkOrder.actual_end < end,
            WorkOrder.status.in_(DONE_STATUSES),
        )
        .group_by(literal_column("bucket"))
    )
    done_stmt = _workshop_filter(done_stmt, workshop_id)
    done = {_bucket_key(bucket): count for bucket, count in db.execute(done_stmt).all()}

    keys = sorted(set(created) | set(done))
    return [
        TrendPoint(period=key, created=created.get(key, 0), completed=done.get(key, 0))
        for key in keys
    ]


def _bucket_key(bucket) -> str:
    if isinstance(bucket, datetime):
        return bucket.date().isoformat()
    return str(bucket)


# ---------------------------------------------------------------------------
# Простои
# ---------------------------------------------------------------------------


def downtime(
    db: Session,
    date_from: date,
    date_to: date,
    workshop_id: int | None,
    granularity: str,
) -> DowntimeReport:
    """Динамика простоев временным рядом + топ-5 оборудования."""
    _check_period(date_from, date_to)
    _check_granularity(granularity)
    start, end = _window(date_from, date_to)

    trunc = func.date_trunc(granularity, WorkOrder.actual_start)
    timeline_stmt = (
        select(
            trunc.label("bucket"),
            func.coalesce(
                func.sum(
                    func.extract("epoch", WorkOrder.actual_end - WorkOrder.actual_start)
                    / 3600.0
                ),
                0,
            ),
            func.count(),
        )
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(
            WorkOrder.actual_start.is_not(None),
            WorkOrder.actual_end.is_not(None),
            WorkOrder.actual_end >= start,
            WorkOrder.actual_end < end,
            WorkOrder.status.in_(DONE_STATUSES),
        )
        .group_by(literal_column("bucket"))
        .order_by(literal_column("bucket"))
    )
    timeline_stmt = _workshop_filter(timeline_stmt, workshop_id)
    timeline = [
        DowntimePoint(
            period=_bucket_key(bucket), downtimeHours=round(float(hours), 2), orders=count
        )
        for bucket, hours, count in db.execute(timeline_stmt).all()
    ]

    top_stmt = (
        select(
            Equipment.id,
            Equipment.inventory_number,
            Equipment.name,
            Equipment.workshop_id,
            func.count(WorkOrder.id),
            func.coalesce(
                func.sum(
                    func.extract("epoch", WorkOrder.actual_end - WorkOrder.actual_start)
                    / 3600.0
                ),
                0,
            ),
        )
        .select_from(WorkOrder)
        .join(Equipment, Equipment.id == WorkOrder.equipment_id)
        .where(
            WorkOrder.actual_start.is_not(None),
            WorkOrder.actual_end.is_not(None),
            WorkOrder.actual_end >= start,
            WorkOrder.actual_end < end,
            WorkOrder.status.in_(DONE_STATUSES),
        )
        .group_by(Equipment.id, Equipment.inventory_number, Equipment.name,
                  Equipment.workshop_id)
        .order_by(
            func.sum(
                func.extract("epoch", WorkOrder.actual_end - WorkOrder.actual_start)
            ).desc()
        )
        .limit(5)
    )
    top_stmt = _workshop_filter(top_stmt, workshop_id)
    top_rows = db.execute(top_stmt).all()
    names = dict(db.execute(text("SELECT id, name FROM workshops")).all())
    total_hours = sum(float(row[5]) for row in top_rows) or sum(
        float(pt.downtimeHours) for pt in timeline
    )
    top_equipment = [
        EquipmentDowntimeSlice(
            equipmentId=row[0],
            inventoryNumber=row[1],
            name=row[2],
            workshopName=names.get(row[3]),
            ordersCount=row[4],
            totalDowntimeHours=round(float(row[5]), 2),
            sharePercent=_percent(float(row[5]), total_hours),
        )
        for row in top_rows
    ]

    return DowntimeReport(
        periodFrom=date_from,
        periodTo=date_to,
        granularity=granularity,
        timeline=timeline,
        topEquipment=top_equipment,
    )


# ---------------------------------------------------------------------------
# Рейтинг бригад
# ---------------------------------------------------------------------------


def crews(db: Session, date_from: date, date_to: date) -> CrewRatingReport:
    """Рейтинг бригад за период: назначено, выполнено, в срок, среднее время, простой."""
    _check_period(date_from, date_to)
    start, end = _window(date_from, date_to)

    rows = db.execute(
        select(
            Crew.id,
            Crew.code,
            Crew.name,
            func.count(WorkOrder.id),
            func.coalesce(
                func.sum(
                    func.cast(
                        func.coalesce(WorkOrder.status.in_(DONE_STATUSES), False),
                        Integer,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    func.cast(
                        (
                            WorkOrder.status.in_(DONE_STATUSES)
                            & (WorkOrder.planned_end.is_(None)
                               | (WorkOrder.actual_end <= WorkOrder.planned_end))
                        ),
                        Integer,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.avg(
                    func.extract("epoch", WorkOrder.actual_end - WorkOrder.actual_start)
                    / 3600.0
                ),
                0,
            ),
            func.coalesce(func.sum(WorkOrder.downtime_hours), 0),
        )
        .select_from(Crew)
        .outerjoin(
            WorkOrder,
            (WorkOrder.crew_id == Crew.id)
            & (WorkOrder.created_at >= start)
            & (WorkOrder.created_at < end),
        )
        .group_by(Crew.id, Crew.code, Crew.name)
        .order_by(Crew.code)
    ).all()

    # Стоимость материалов по бригаде за период.
    cost_rows = db.execute(
        select(
            WorkOrder.crew_id,
            func.coalesce(func.sum(WorkOrderMaterial.cost), 0),
        )
        .select_from(WorkOrderMaterial)
        .join(WorkOrder, WorkOrder.id == WorkOrderMaterial.work_order_id)
        .where(
            WorkOrder.crew_id.is_not(None),
            WorkOrderMaterial.created_at >= start,
            WorkOrderMaterial.created_at < end,
        )
        .group_by(WorkOrder.crew_id)
    ).all()
    costs = {crew_id: float(total) for crew_id, total in cost_rows}

    result: list[CrewEfficiency] = []
    for crew_id, code, name, assigned, completed, in_time, avg_hours, dt in rows:
        assigned = int(assigned or 0)
        completed = int(completed or 0)
        in_time = int(in_time or 0)
        avg_hours = float(avg_hours or 0)
        dt = float(dt or 0)
        # Рейтинг 0..5: 60% — доля выполненных, 40% — доля в срок.
        completion_share = (completed / assigned) if assigned else 0.0
        in_time_share = (in_time / completed) if completed else 0.0
        rating = round(5.0 * (0.6 * completion_share + 0.4 * in_time_share), 2)
        result.append(
            CrewEfficiency(
                crewId=crew_id,
                code=code,
                name=name,
                assigned=assigned,
                completed=completed,
                inTime=in_time,
                averageCompletionHours=round(avg_hours, 2),
                totalDowntimeHours=round(dt, 2),
                totalMaterialCost=round(costs.get(crew_id, 0.0), 2),
                rating=rating,
            )
        )
    result.sort(key=lambda item: item.rating, reverse=True)
    return CrewRatingReport(periodFrom=date_from, periodTo=date_to, crews=result)
