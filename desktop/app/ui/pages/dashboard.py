"""Экран «Главная» — дашборд с KPI, последними заявками и ближайшими ТО.

Все числа приходят из API: ``/api/dashboard/summary`` (KPI), ``/api/work-orders``
(последние заявки), ``/api/maintenance-schedule/upcoming`` и ``/overdue``.
Клиент только форматирует значения и сравнивает два серверных среза, чтобы
показать подпись тренда.
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app.ui.pages.base import BasePage
from app.ui.theme import COLORS, priority_colors, status_colors
from app.ui.widgets.cards import KpiCard
from app.ui.widgets.details import DetailDialog
from app.ui.widgets.table import Badge, Column, DataTable
from app.utils.calculations import trend_delta
from app.utils.formatting import (
    format_date,
    format_datetime,
    format_hours,
    format_money,
    humanize_days_left,
    truncate,
)

_PERIOD_DAYS = 30


def _status_badge(row: dict[str, Any]) -> Badge:
    value = str(row.get("status") or "")
    foreground, background = status_colors(value)
    return Badge(value or "—", foreground, background)


def _priority_badge(row: dict[str, Any]) -> Badge:
    value = str(row.get("priority") or "")
    foreground, background = priority_colors(value)
    return Badge(value or "—", foreground, background)


class DashboardPage(BasePage):
    """Главный экран с показателями и списками."""

    title = "Главная"
    subtitle = "Сводка по техническому обслуживанию и ремонту"

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self._current_summary: dict[str, Any] | None = None
        self._previous_summary: dict[str, Any] | None = None

        self.add_action("Обновить", self.refresh)
        self._refresh_label = QLabel("")
        self._refresh_label.setObjectName("PageSubtitle")
        self.actions_layout.addWidget(self._refresh_label)

        self._build_kpi()
        self._build_lists()

        self._timer = QTimer(self)
        self._timer.setInterval(max(self.ctx.settings.dashboard_refresh_seconds, 10) * 1000)
        self._timer.timeout.connect(self._auto_refresh)

        self.ctx.connectivity_changed.connect(self._on_connectivity)

        # Заглушки значений до первого ответа сервера.
        self._refresh_label.setText("Обновление каждые 60 с")

    # ------------------------------------------------------------------ построение
    def _build_kpi(self) -> None:
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(14)
        self.card_equipment = KpiCard("Оборудование", COLORS["primary"], hint="Всего в эксплуатации")
        self.card_active = KpiCard("Активные заявки", COLORS["info"], hint="В работе, назначены, ждут материалов")
        self.card_today = KpiCard("Заявки на сегодня", COLORS["warning"], hint="Плановые и аварийные на текущую дату")
        self.card_avg = KpiCard("Среднее время выполнения", COLORS["success"], hint="По закрытым заявкам за 30 дней")
        for index, card in enumerate(
            (self.card_equipment, self.card_active, self.card_today, self.card_avg)
        ):
            grid.addWidget(card, 0, index)
            grid.setColumnStretch(index, 1)
        self.content_layout.addLayout(grid)

    def _build_lists(self) -> None:
        lists = QHBoxLayout()
        lists.setSpacing(14)

        orders_frame = QFrame()
        orders_frame.setObjectName("Card")
        orders_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        orders_layout = QVBoxLayout(orders_frame)
        orders_layout.setContentsMargins(16, 14, 16, 14)
        orders_layout.setSpacing(10)

        orders_header = QHBoxLayout()
        orders_title = QLabel("Последние заявки")
        orders_title.setObjectName("SectionTitle")
        orders_header.addWidget(orders_title)
        orders_header.addStretch(1)
        orders_hint = QLabel("10 последних по дате создания")
        orders_hint.setObjectName("CardHint")
        orders_header.addWidget(orders_hint)
        orders_layout.addLayout(orders_header)

        self.orders_table = DataTable(
            [
                Column("number", "Номер", width=112),
                Column("title", "Тема"),
                Column("priority", "Приоритет", width=118, badge=_priority_badge),
                Column("status", "Статус", width=126, badge=_status_badge),
                Column(
                    "action",
                    "Действие",
                    width=112,
                    align="center",
                    formatter=lambda _row: "Подробнее",
                    color=COLORS["primary"],
                ),
            ],
            paginated=False,
            empty_text="Заявок пока нет",
        )
        self.orders_table.row_activated.connect(self._open_order)
        self.orders_table.cell_clicked.connect(self._on_order_cell_clicked)
        orders_layout.addWidget(self.orders_table, 1)
        lists.addWidget(orders_frame, 3)

        schedule_frame = QFrame()
        schedule_frame.setObjectName("Card")
        schedule_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        schedule_layout = QVBoxLayout(schedule_frame)
        schedule_layout.setContentsMargins(16, 14, 16, 14)
        schedule_layout.setSpacing(10)

        schedule_header = QHBoxLayout()
        schedule_title = QLabel("Ближайшие ТО · 7 дней")
        schedule_title.setObjectName("SectionTitle")
        schedule_header.addWidget(schedule_title)
        schedule_header.addStretch(1)
        self.overdue_label = QLabel("")
        self.overdue_label.setStyleSheet(f"color: {COLORS['danger']}; font-size: 9pt; font-weight: 600;")
        schedule_header.addWidget(self.overdue_label)
        schedule_layout.addLayout(schedule_header)

        self.schedule_table = DataTable(
            [
                Column(
                    "plannedDate",
                    "Дата",
                    width=80,
                    align="center",
                    formatter=lambda row: format_date(row.get("plannedDate")),
                ),
                Column("equipmentName", "Оборудование"),
                Column("status", "Статус", width=104, badge=_status_badge),
                Column("daysLeft", "Срок", width=104, formatter=lambda row: humanize_days_left(row.get("daysLeft"))),
            ],
            paginated=False,
            empty_text="На ближайшие 7 дней записей нет",
        )
        schedule_layout.addWidget(self.schedule_table, 1)
        lists.addWidget(schedule_frame, 2)

        self.content_layout.addLayout(lists, 1)

    # ------------------------------------------------------------------ данные
    def on_show(self) -> None:
        """Первая загрузка и запуск автообновления."""
        self.refresh()
        if not self._timer.isActive():
            self._timer.start()

    def showEvent(self, event) -> None:  # noqa: N802 - Qt API
        super().showEvent(event)
        if not self._timer.isActive():
            self._timer.start()

    def hideEvent(self, event) -> None:  # noqa: N802 - Qt API
        self._timer.stop()
        super().hideEvent(event)

    def refresh(self) -> None:
        """Перезагрузить все блоки дашборда."""
        today = date.today()
        current_from = today - timedelta(days=_PERIOD_DAYS - 1)
        previous_to = current_from - timedelta(days=1)
        previous_from = previous_to - timedelta(days=_PERIOD_DAYS - 1)
        workshop_id = self.ctx.session.user.workshop_id if self.ctx.session else None

        self.card_equipment.set_hint("Загрузка…")
        self._refresh_label.setText("Обновление…")

        self.ctx.run(
            "dash:summary:current",
            self.ctx.api.dashboard_summary,
            date_from=current_from.isoformat(),
            date_to=today.isoformat(),
            workshop_id=workshop_id,
            on_success=self._on_current_summary,
            on_done=self._on_refresh_finished,
            parent=self,
            component="dashboard",
        )
        self.ctx.run(
            "dash:summary:previous",
            self.ctx.api.dashboard_summary,
            date_from=previous_from.isoformat(),
            date_to=previous_to.isoformat(),
            workshop_id=workshop_id,
            on_success=self._on_previous_summary,
            parent=self,
            component="dashboard",
        )
        self.ctx.run(
            "dash:orders",
            self.ctx.api.work_orders,
            sort="createdAt",
            order="desc",
            page=1,
            page_size=10,
            workshop_id=workshop_id,
            on_success=self._on_orders,
            parent=self,
            component="dashboard",
        )
        self.ctx.run(
            "dash:schedule",
            self._load_schedule,
            workshop_id=workshop_id,
            on_success=self._on_schedule,
            parent=self,
            component="dashboard",
        )

    def _load_schedule(self, *, workshop_id: int | None) -> dict[str, Any]:
        """Запросить ближайшие и просроченные записи графика (2 вызова API)."""
        upcoming = self.ctx.api.schedule_upcoming(days=7, workshop_id=workshop_id)
        overdue = self.ctx.api.schedule_overdue(workshop_id=workshop_id)
        return {"upcoming": upcoming or [], "overdue": overdue or []}

    def _auto_refresh(self) -> None:
        """Тихое обновление по таймеру (без диалогов ошибок)."""
        if not self.isVisible():
            return
        self.refresh()

    # ------------------------------------------------------------------ обработчики
    def _on_current_summary(self, data: dict[str, Any]) -> None:
        self._current_summary = data or {}
        self._render_kpi()

    def _on_previous_summary(self, data: dict[str, Any]) -> None:
        self._previous_summary = data or {}
        self._render_kpi()

    def _render_kpi(self) -> None:
        current = self._current_summary
        if not current:
            return
        previous = self._previous_summary or {}

        total = current.get("totalEquipment")
        self.card_equipment.set_value(f"{int(total or 0)}")
        self.card_equipment.set_hint(
            f"В ремонте: {int(current.get('inRepair') or 0)} · в простое: {int(current.get('inIdle') or 0)}"
        )
        self._set_delta(self.card_equipment, current, previous, "totalEquipment", unit=" ед.")

        active = current.get("activeOrders")
        self.card_active.set_value(f"{int(active or 0)}")
        emergency_share = current.get("emergencyShare")
        self.card_active.set_hint(
            f"Доля аварийных: {float(emergency_share or 0):.0f} %"
            if emergency_share is not None
            else "Активные заявки"
        )
        self._set_delta(self.card_active, current, previous, "activeOrders", unit="")

        today_orders = current.get("ordersToday")
        self.card_today.set_value(f"{int(today_orders or 0)}")
        self.card_today.set_hint(f"Выполнено за 30 дней: {int(current.get('completedLast30d') or 0)}")
        self._set_delta(self.card_today, current, previous, "ordersToday", unit="")

        average = current.get("averageCompletionHours")
        self.card_avg.set_value(format_hours(average, empty="0,0 ч"))
        plan_percent = current.get("maintenancePlanPercent")
        self.card_avg.set_hint(
            f"Выполнение плана ТО: {float(plan_percent or 0):.0f} %"
            if plan_percent is not None
            else "Среднее время выполнения"
        )
        self._set_delta(
            self.card_avg,
            current,
            previous,
            "averageCompletionHours",
            unit=" ч",
            inverse=True,
        )

    def _set_delta(
        self,
        card: KpiCard,
        current: dict[str, Any],
        previous: dict[str, Any],
        key: str,
        *,
        unit: str = "",
        inverse: bool = False,
    ) -> None:
        """Подпись тренда: сравнение двух серверных срезов (только отображение)."""
        if not previous:
            card.set_trend("нет данных для сравнения", "flat")
            return
        delta = trend_delta(current.get(key), previous.get(key))
        if delta is None:
            card.set_trend("нет данных для сравнения", "flat")
            return
        if abs(delta) < 0.05:
            card.set_trend("без изменений к прошлому периоду", "flat")
            return
        arrow = "▲" if delta > 0 else "▼"
        sign = "+" if delta > 0 else "−"
        if isinstance(delta, float) and delta % 1:
            number = f"{abs(delta):.1f}".replace(".", ",")
        else:
            number = f"{abs(int(delta))}"
        tone = "up" if delta > 0 else "down"
        if inverse:
            tone = "down" if delta > 0 else "up"
        card.set_trend(f"{arrow} {sign}{number}{unit} к прошлому периоду", tone)

    def _on_orders(self, page: dict[str, Any]) -> None:
        items = list((page or {}).get("items") or [])
        self.orders_table.set_rows(items)
        total = (page or {}).get("total")
        if total is not None:
            self.set_subtitle(f"Сводка по ТОиР · заявок всего: {int(total)}")
        self.orders_table.set_loading(False)

    def _on_schedule(self, payload: dict[str, Any]) -> None:
        upcoming = list(payload.get("upcoming") or [])
        overdue = list(payload.get("overdue") or [])
        rows: list[dict[str, Any]] = []
        seen: set[int] = set()

        for item in overdue:
            row = dict(item)
            row["isOverdue"] = True
            row["_row_bg"] = "#fef2f2"
            rows.append(row)
            if row.get("id") is not None:
                seen.add(row["id"])
        for item in upcoming:
            if item.get("id") in seen:
                continue
            row = dict(item)
            row["_row_bg"] = None
            rows.append(row)

        rows.sort(key=lambda row: str(row.get("plannedDate") or ""))
        self.schedule_table.set_rows(rows)
        self.overdue_label.setText(f"Просрочено: {len(overdue)}" if overdue else "")
        self.schedule_table.set_loading(False)

    def _on_refresh_finished(self) -> None:
        from datetime import datetime

        self.orders_table.set_loading(False)
        self._refresh_label.setText(f"Обновлено в {datetime.now():%H:%M}")

    def _on_order_cell_clicked(self, row: dict[str, Any], column: int) -> None:
        if column == 4:  # колонка «Подробнее»
            self._open_order(row)

    def _open_order(self, row: dict[str, Any]) -> None:
        """Открыть карточку заявки (данные — из ``GET /api/work-orders/{id}``)."""
        order_id = row.get("id")
        if order_id is None:
            return
        self.ctx.run(
            f"order:{order_id}",
            self.ctx.api.work_order_detail,
            int(order_id),
            on_success=self._show_order_dialog,
            parent=self,
            component="dashboard",
        )

    def _show_order_dialog(self, order: dict[str, Any]) -> None:
        materials = order.get("materials") or []
        fields = [
            ("Номер", str(order.get("number") or "—")),
            ("Тема", str(order.get("title") or "—")),
            ("Статус", str(order.get("status") or "—")),
            ("Приоритет", str(order.get("priority") or "—")),
            ("Тип", str(order.get("orderType") or "—")),
            ("Оборудование", f"{order.get('inventoryNumber') or ''} {order.get('equipmentName') or ''}".strip() or "—"),
            ("Цех", str(order.get("workshopName") or "—")),
            ("Бригада", str(order.get("crewName") or "не назначена")),
            ("Вид ТО", str(order.get("maintenanceTypeName") or "—")),
            ("Плановый срок", f"{format_date(order.get('plannedStart'))} — {format_date(order.get('plannedEnd'))}"),
            ("Фактически", f"{format_datetime(order.get('actualStart'))} — {format_datetime(order.get('actualEnd'))}"),
            ("Простой (с сервера)", format_hours(order.get("downtimeHours"))),
            ("Материалы", f"{len(materials)} поз. · {format_money(order.get('cost'))}"),
            ("Описание", str(order.get("description") or "—")),
            ("Причина отказа", str(order.get("failureReason") or "—")),
            (
                "Отчёт о выполнении",
                truncate(order.get("completionReport"), 180) if order.get("completionReport") else "—",
            ),
        ]
        dialog = DetailDialog(
            self,
            f"Заявка {order.get('number') or ''}".strip(),
            breadcrumb="Главная › Заявки › Карточка",
            fields=fields,
            footer="Источник: GET /api/work-orders/{id}. Значения простоя и стоимости рассчитаны сервером.",
        )
        dialog.exec()

    def _on_connectivity(self, online: bool) -> None:
        if online:
            self._refresh_label.setText("Связь восстановлена")
        else:
            self._refresh_label.setText("Нет связи с сервером")
