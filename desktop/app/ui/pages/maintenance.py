"""Экран «График ТО»: список записей, ближайшие и просроченные, план работ.

Данные — только из REST API:

* ``GET /api/maintenance-schedule`` — постраничный график с фильтрами;
* ``GET /api/maintenance-schedule/upcoming`` и ``/overdue`` — срезы;
* ``POST /api/maintenance-schedule/{id}/plan`` — плановая заявка из записи
  (номер, статус и связь с графиком формирует сервер).

Просроченность и ``daysLeft`` приходят с сервера и не пересчитываются.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui.constants import SCHEDULE_STATUSES, TERMINAL_SCHEDULE_STATUSES
from app.ui.pages.base import BasePage
from app.ui.pages.work_orders import WorkOrderCardDialog
from app.ui.theme import COLORS
from app.ui.widgets.badges import schedule_badge
from app.ui.widgets.filters import FilterBar
from app.ui.widgets.table import Column, DataTable
from app.utils.formatting import format_date, format_datetime, humanize_days_left

UPCOMING_PERIODS = ((7, "7 дней"), (14, "14 дней"), (30, "30 дней"))


def _equipment_cell(row: dict[str, Any]) -> str:
    inventory = str(row.get("inventoryNumber") or "").strip()
    name = str(row.get("equipmentName") or "").strip()
    return f"{inventory} {name}".strip() or "—"


def _schedule_columns() -> list[Column]:
    return [
        Column(
            "plannedDate",
            "Плановая дата",
            width=150,
            align="center",
            formatter=lambda row: format_date(row.get("plannedDate")),
        ),
        Column("equipmentName", "Оборудование", width=228, formatter=_equipment_cell),
        Column(
            "maintenanceTypeName",
            "Вид ТО",
            width=160,
            formatter=lambda row: str(row.get("maintenanceTypeName") or "—"),
        ),
        Column("status", "Статус", width=150, badge=schedule_badge),
        Column("crewName", "Бригада", width=150, formatter=lambda row: str(row.get("crewName") or "—")),
        Column(
            "daysLeft",
            "Срок",
            width=130,
            formatter=lambda row: (
                "—"
                if str(row.get("status") or "") in TERMINAL_SCHEDULE_STATUSES
                else humanize_days_left(row.get("daysLeft"))
            ),
        ),
        Column(
            "workOrderNumber",
            "Заявка",
            width=120,
            formatter=lambda row: str(row.get("workOrderNumber") or "—"),
        ),
    ]


class MaintenancePage(BasePage):
    """График планового обслуживания с созданием заявок."""

    title = "График ТО"
    subtitle = "Плановое обслуживание: ближайшие и просроченные работы"

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self._page = 1
        self._page_size = context.settings.page_size
        self._reference_loaded = False

        self.add_action("Обновить", self.refresh)

        self.filters = FilterBar()
        self.filters.add_combo("workshopId", "Цех:", [("Все цеха", None)], width=190)
        self.filters.add_combo(
            "status",
            "Статус:",
            [("Все статусы", None)] + [(value, value) for value in SCHEDULE_STATUSES],
            width=180,
        )
        self.filters.add_combo(
            "maintenanceTypeId",
            "Вид ТО:",
            [("Все виды", None)],
            width=190,
        )
        self.filters.add_combo(
            "upcomingDays",
            "Ближайшие:",
            [(label, value) for value, label in UPCOMING_PERIODS],
            width=130,
        )
        self.filters.add_stretch()
        self.filters.add_button("Сбросить", self.filters.reset)
        self.filters.changed.connect(self._on_filters_changed)
        self.content_layout.addWidget(self.filters)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_list_tab(), "Все записи")
        self.tabs.addTab(self._build_upcoming_tab(), "Ближайшие")
        self.tabs.addTab(self._build_overdue_tab(), "Просроченные")
        self.tabs.currentChanged.connect(self._on_tab_changed)
        self.content_layout.addWidget(self.tabs, 1)

    # ------------------------------------------------------------------ вкладки
    def _build_list_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 14, 14, 14)

        self.table = DataTable(
            _schedule_columns(),
            page_size=self._page_size,
            empty_text="Записей графика нет. Измените фильтры.",
        )
        self.table.row_activated.connect(self.open_card)
        self.table.page_changed.connect(self.load)
        self.table.page_size_changed.connect(self._on_page_size_changed)
        layout.addWidget(self.table, 1)
        return container

    def _build_upcoming_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        self._upcoming_hint = QLabel("Записи на ближайшие 7 дней (GET /maintenance-schedule/upcoming)")
        self._upcoming_hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(self._upcoming_hint)

        self.upcoming_table = DataTable(
            _schedule_columns(),
            paginated=False,
            empty_text="На ближайшие дни записей нет",
        )
        self.upcoming_table.row_activated.connect(self.open_card)
        layout.addWidget(self.upcoming_table, 1)
        return container

    def _build_overdue_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)
        hint = QLabel("Плановые даты в прошлом, работы не выполнены (GET /maintenance-schedule/overdue)")
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(hint)

        self.overdue_table = DataTable(
            _schedule_columns(),
            paginated=False,
            empty_text="Просроченных записей нет",
        )
        self.overdue_table.row_activated.connect(self.open_card)
        layout.addWidget(self.overdue_table, 1)
        return container

    # ------------------------------------------------------------------ данные
    def on_show(self) -> None:
        if not self._reference_loaded:
            self._load_references()
        self.refresh()

    def refresh(self) -> None:
        """Обновить все вкладки графика."""
        self.load(self._page)
        self.load_upcoming()
        self.load_overdue()

    def _on_filters_changed(self) -> None:
        self.load(1)
        self.load_upcoming()
        self.load_overdue()

    def _on_tab_changed(self, _index: int) -> None:
        self.refresh()

    def _load_references(self) -> None:
        """Заполнить фильтры цехами и видами ТО."""
        self._reference_loaded = True

        def workshops_loaded(workshops: list[dict[str, Any]]) -> None:
            options: list[tuple[str, Any]] = [("Все цеха", None)]
            for workshop in workshops or []:
                options.append((str(workshop.get("name") or workshop.get("code") or "Цех"), workshop.get("id")))
            self.filters.set_combo_items("workshopId", options)

        def types_loaded(types: list[dict[str, Any]]) -> None:
            options: list[tuple[str, Any]] = [("Все виды", None)]
            for item in types or []:
                options.append((str(item.get("name") or item.get("code") or "Вид ТО"), item.get("id")))
            self.filters.set_combo_items("maintenanceTypeId", options)

        self.ctx.run(
            "schedule:workshops",
            self.ctx.api.workshops,
            on_success=workshops_loaded,
            parent=self,
            component="schedule",
            retry_on_error=False,
        )
        self.ctx.run(
            "schedule:types",
            self.ctx.api.maintenance_types,
            on_success=types_loaded,
            parent=self,
            component="schedule",
            retry_on_error=False,
        )

    def _workshop_id(self) -> int | None:
        return self.filters.values().get("workshopId")

    def load(self, page: int = 1) -> None:
        """Загрузить страницу общего списка."""
        self._page = max(int(page), 1)
        values = self.filters.values()
        self.table.set_loading(True, "Загрузка графика…")
        self.ctx.run(
            "schedule:list",
            self.ctx.api.schedule_list,
            workshop_id=values.get("workshopId"),
            maintenance_type_id=values.get("maintenanceTypeId"),
            status=values.get("status"),
            page=self._page,
            page_size=self._page_size,
            on_success=self._on_list_loaded,
            on_done=lambda: self.table.set_loading(False),
            parent=self,
            component="schedule",
        )

    def load_upcoming(self) -> None:
        """Загрузить записи на ближайшие N дней."""
        days = int(self.filters.values().get("upcomingDays") or 7)
        self._upcoming_hint.setText(
            f"Записи на ближайшие {days} дн. (GET /maintenance-schedule/upcoming)"
        )
        self.upcoming_table.set_loading(True, "Загрузка ближайших ТО…")
        self.ctx.run(
            "schedule:upcoming",
            self.ctx.api.schedule_upcoming,
            days=days,
            workshop_id=self._workshop_id(),
            on_success=lambda items: self.upcoming_table.set_rows(list(items or [])),
            on_done=lambda: self.upcoming_table.set_loading(False),
            parent=self,
            component="schedule",
        )

    def load_overdue(self) -> None:
        """Загрузить просроченные записи."""
        self.overdue_table.set_loading(True, "Загрузка просроченных ТО…")
        self.ctx.run(
            "schedule:overdue",
            self.ctx.api.schedule_overdue,
            workshop_id=self._workshop_id(),
            on_success=lambda items: self.overdue_table.set_rows(list(items or [])),
            on_done=lambda: self.overdue_table.set_loading(False),
            parent=self,
            component="schedule",
        )

    def _on_list_loaded(self, page: dict[str, Any]) -> None:
        page = page or {}
        items = list(page.get("items") or [])
        self.table.set_rows(items)
        self.table.set_page_state(
            page=int(page.get("page") or self._page),
            page_size=int(page.get("pageSize") or self._page_size),
            total=int(page.get("total") or 0),
        )
        self.set_subtitle(f"Плановое обслуживание · записей: {int(page.get('total') or 0)}")

    def _on_page_size_changed(self, size: int) -> None:
        self._page_size = size
        self.load(1)

    # ------------------------------------------------------------------ карточка
    def open_card(self, row: dict[str, Any]) -> None:
        """Открыть карточку записи графика."""
        schedule_id = row.get("id")
        if schedule_id is None:
            return
        dialog = ScheduleCardDialog(self.ctx, int(schedule_id), self)
        dialog.exec()
        if dialog.changed:
            self.refresh()


class ScheduleCardDialog(QDialog):
    """Карточка записи графика с созданием заявки."""

    def __init__(self, context, schedule_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self.schedule_id = schedule_id
        self.changed = False
        self._item: dict[str, Any] = {}

        self.setWindowTitle("Запись графика ТО")
        self.setModal(True)
        self.setMinimumSize(760, 560)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(12)

        self._crumbs = QLabel("График ТО › Запись")
        self._crumbs.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        outer.addWidget(self._crumbs)

        self._title = QLabel("Загрузка…")
        self._title.setStyleSheet("font-size: 14pt; font-weight: 700;")
        outer.addWidget(self._title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        self._grid = QGridLayout(body)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(18)
        self._grid.setVerticalSpacing(8)
        self._grid.setColumnStretch(1, 1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        self._hint = QLabel("")
        self._hint.setWordWrap(True)
        self._hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        outer.addWidget(self._hint)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        session = context.session
        self._can_write = bool(session and session.user.can_write_orders)
        self.plan_button = QPushButton("Создать заявку")
        self.plan_button.setObjectName("PrimaryButton")
        self.plan_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.plan_button.clicked.connect(self.plan_order)
        buttons.addWidget(self.plan_button)
        buttons.addStretch(1)

        refresh = QPushButton("Обновить")
        refresh.setObjectName("SecondaryButton")
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.clicked.connect(self.reload)
        buttons.addWidget(refresh)

        close = QPushButton("Закрыть")
        close.setObjectName("SecondaryButton")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        outer.addLayout(buttons)

        self.reload()

    # ------------------------------------------------------------------ данные
    def reload(self) -> None:
        """Запросить свежую запись графика."""
        self.ctx.run(
            f"schedule-card:{self.schedule_id}",
            self.ctx.api.schedule_detail,
            self.schedule_id,
            on_success=self._on_loaded,
            parent=self,
            component="schedule-card",
        )

    def _on_loaded(self, item: dict[str, Any]) -> None:
        self._item = item or {}
        title = str(item.get("maintenanceTypeName") or "Запись графика")
        self._title.setText(f"{title} · {_equipment_cell(item)}")
        self._crumbs.setText(f"График ТО › {format_date(item.get('plannedDate'))}")
        self._fill(item)
        self._update_actions()

    def _fill(self, item: dict[str, Any]) -> None:
        while self._grid.count():
            entry = self._grid.takeAt(0)
            widget = entry.widget()
            if widget is not None:
                widget.deleteLater()

        fields: list[tuple[str, str]] = [
            ("Запись", str(item.get("id") or "—")),
            ("Оборудование", _equipment_cell(item)),
            ("Цех", str(item.get("workshopName") or "—")),
            ("Вид ТО", str(item.get("maintenanceTypeName") or "—")),
            ("Интервал", f"{item.get('intervalDays')} дн." if item.get("intervalDays") else "—"),
            ("Плановая дата", format_date(item.get("plannedDate"))),
            ("Статус", str(item.get("status") or "—")),
            ("Бригада", str(item.get("crewName") or "не назначена")),
            ("Срок", humanize_days_left(item.get("daysLeft"))),
            ("Выполнено", format_date(item.get("completedDate"))),
            ("Заявка", str(item.get("workOrderNumber") or "—")),
            ("Примечания", str(item.get("notes") or "—")),
            ("Создана", format_datetime(item.get("createdAt"))),
            ("Обновлена", format_datetime(item.get("updatedAt"))),
        ]
        for index, (label, value) in enumerate(fields):
            caption = QLabel(label)
            caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
            caption.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self._grid.addWidget(caption, index, 0)
            content = QLabel(value or "—")
            content.setWordWrap(True)
            content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._grid.addWidget(content, index, 1)
        self._grid.setRowStretch(len(fields) + 1, 1)

    def _update_actions(self) -> None:
        status = str(self._item.get("status") or "")
        has_order = self._item.get("workOrderId") is not None
        terminal = status in TERMINAL_SCHEDULE_STATUSES
        self.plan_button.setEnabled(self._can_write and not has_order and not terminal)
        if has_order:
            self._hint.setText(
                f"Заявка уже создана: {self._item.get('workOrderNumber') or self._item.get('workOrderId')}"
            )
        elif terminal:
            self._hint.setText(f"Статус «{status}»: создать заявку нельзя")
        else:
            self._hint.setText(
                "Сервер создаст плановую заявку, свяжет её с записью и переведёт "
                "запись в «Назначено»."
            )

    # ------------------------------------------------------------------ действие
    def plan_order(self) -> None:
        """Создать плановую заявку из записи графика."""
        self.plan_button.setEnabled(False)
        self.ctx.submit_mutation(
            self,
            method="POST",
            path=f"/maintenance-schedule/{self.schedule_id}/plan",
            payload={},
            label="Заявка из графика ТО",
            on_success=self._on_planned,
            on_done=lambda: self.plan_button.setEnabled(True),
        )

    def _on_planned(self, order: Any) -> None:
        self.changed = True
        if isinstance(order, dict) and order.get("id") is not None:
            WorkOrderCardDialog(self.ctx, int(order["id"]), self).exec()
        self.reload()
