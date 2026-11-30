"""Экран «Оборудование»: таблица с фильтрами и карточка с тремя вкладками.

Данные — только из REST API: ``/api/equipment`` (список), ``/api/equipment/{id}``
(карточка, история статусов, заявки), ``/api/maintenance-schedule?equipmentId``
(история ТО), ``/api/workshops`` (фильтр по цеху).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui.constants import CRITICALITY_LABELS, EQUIPMENT_STATUSES
from app.ui.pages.base import BasePage
from app.ui.theme import COLORS, criticality_colors, priority_colors, status_colors
from app.ui.widgets.details import DetailDialog
from app.ui.widgets.filters import FilterBar
from app.ui.widgets.table import Badge, Column, DataTable
from app.utils.formatting import format_date, format_datetime, format_hours


def _status_badge(row: dict[str, Any]) -> Badge:
    value = str(row.get("status") or "")
    foreground, background = status_colors(value)
    return Badge(value or "—", foreground, background)


def _criticality_badge(row: dict[str, Any]) -> Badge:
    value = row.get("criticality")
    foreground, background = criticality_colors(value)
    label = CRITICALITY_LABELS.get(int(value or 0), str(value or "—"))
    return Badge(label, foreground, background)


def _priority_badge(row: dict[str, Any]) -> Badge:
    value = str(row.get("priority") or "")
    foreground, background = priority_colors(value)
    return Badge(value or "—", foreground, background)


class EquipmentPage(BasePage):
    """Список оборудования с поиском, фильтрами, сортировкой и пагинацией."""

    title = "Оборудование"
    subtitle = "Парк оборудования предприятия"

    COLUMNS = [
        Column("inventoryNumber", "Инв. №", width=104),
        Column("name", "Наименование"),
        Column("model", "Модель", width=116, formatter=lambda row: str(row.get("model") or "—")),
        Column("workshopName", "Цех", width=186, formatter=lambda row: str(row.get("workshopName") or "—")),
        Column("status", "Статус", width=180, badge=_status_badge),
        Column("criticality", "Критичность", width=158, badge=_criticality_badge),
        Column(
            "commissionDate",
            "Ввод в эксплуатацию",
            width=178,
            align="center",
            formatter=lambda row: format_date(row.get("commissionDate")),
        ),
    ]

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self._page = 1
        self._page_size = context.settings.page_size
        self._workshops_loaded = False

        self.add_action("Обновить", self.refresh)

        self.filters = FilterBar()
        self.filters.add_search("Инв. номер или наименование")
        self.filters.add_combo("workshopId", "Цех:", [("Все цеха", None)], width=200)
        self.filters.add_combo(
            "status",
            "Статус:",
            [("Все статусы", None)] + [(status, status) for status in EQUIPMENT_STATUSES],
            width=200,
        )
        self.filters.add_combo(
            "criticality",
            "Критичность:",
            [("Любая", None)] + [(label, value) for value, label in CRITICALITY_LABELS.items()],
            width=180,
        )
        self.filters.add_checkbox("includeRetired", "Показывать выведенные")
        self.filters.add_stretch()
        self.filters.add_button("Сбросить", self.filters.reset)
        self.filters.changed.connect(lambda: self.load(1))
        self.content_layout.addWidget(self.filters)

        self.table = DataTable(
            self.COLUMNS,
            page_size=self._page_size,
            empty_text="Оборудование не найдено. Измените фильтры или поиск.",
        )
        self.table.row_activated.connect(self.open_card)
        self.table.page_changed.connect(self.load)
        self.table.page_size_changed.connect(self._on_page_size_changed)
        self.content_layout.addWidget(self.table, 1)

    # ------------------------------------------------------------------ данные
    def on_show(self) -> None:
        if not self._workshops_loaded:
            self._load_workshops()
        self.load(self._page)

    def refresh(self) -> None:
        """Перезагрузить текущую страницу."""
        self.load(self._page)

    def _load_workshops(self) -> None:
        """Заполнить фильтр цехов справочником API."""
        self._workshops_loaded = True

        def success(workshops: list[dict[str, Any]]) -> None:
            options: list[tuple[str, Any]] = [("Все цеха", None)]
            for workshop in workshops or []:
                options.append((str(workshop.get("name") or workshop.get("code") or "Цех"), workshop.get("id")))
            self.filters.set_combo_items("workshopId", options)

        self.ctx.run(
            "equipment:workshops",
            self.ctx.api.workshops,
            on_success=success,
            parent=self,
            component="equipment",
            retry_on_error=False,
        )

    def load(self, page: int = 1) -> None:
        """Загрузить страницу списка с текущими фильтрами."""
        self._page = max(int(page), 1)
        values = self.filters.values()
        self.table.set_loading(True, "Загрузка оборудования…")

        self.ctx.run(
            "equipment:list",
            self.ctx.api.equipment_list,
            search=values.get("search"),
            workshop_id=values.get("workshopId"),
            status=values.get("status"),
            criticality=values.get("criticality"),
            include_retired=bool(values.get("includeRetired")),
            page=self._page,
            page_size=self._page_size,
            on_success=self._on_loaded,
            on_done=lambda: self.table.set_loading(False),
            parent=self,
            component="equipment",
        )

    def _on_loaded(self, page: dict[str, Any]) -> None:
        items = list((page or {}).get("items") or [])
        self.table.set_rows(items)
        self.table.set_page_state(
            page=int((page or {}).get("page") or self._page),
            page_size=int((page or {}).get("pageSize") or self._page_size),
            total=int((page or {}).get("total") or 0),
        )
        total = int((page or {}).get("total") or 0)
        self.set_subtitle(f"Парк оборудования · найдено: {total}")
        if not items and total == 0:
            self.table.set_empty_text("Оборудование не найдено. Измените фильтры или поиск.")

    def _on_page_size_changed(self, size: int) -> None:
        self._page_size = size
        self.load(1)

    def open_card(self, row: dict[str, Any]) -> None:
        """Открыть карточку оборудования."""
        equipment_id = row.get("id")
        if equipment_id is None:
            return
        dialog = EquipmentCardDialog(self.ctx, int(equipment_id), self)
        dialog.exec()
        self.refresh()


class _StatusChangeDialog(QDialog):
    """Диалог смены статуса оборудования (PATCH /api/equipment/{id}/status)."""

    def __init__(self, parent: QWidget, current_status: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Смена статуса оборудования")
        self.setModal(True)
        self.setMinimumWidth(430)
        self.status_value: str | None = None
        self.reason_value: str = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 16)
        layout.setSpacing(12)

        caption = QLabel("Новый статус")
        caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(caption)

        self.status_combo = QComboBox()
        for status in EQUIPMENT_STATUSES:
            self.status_combo.addItem(status, status)
        index = self.status_combo.findData(current_status)
        if index >= 0:
            self.status_combo.setCurrentIndex(index)
        layout.addWidget(self.status_combo)

        reason_caption = QLabel("Причина (необязательно)")
        reason_caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(reason_caption)

        self.reason_edit = QLineEdit()
        self.reason_edit.setPlaceholderText("Например, плановый ремонт узла")
        self.reason_edit.setMaxLength(500)
        layout.addWidget(self.reason_edit)

        hint = QLabel("Допустимость перехода проверяет сервер (400/409).")
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SecondaryButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton("Сохранить")
        save.setObjectName("PrimaryButton")
        save.setCursor(Qt.CursorShape.PointingHandCursor)
        save.clicked.connect(self._accept)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _accept(self) -> None:
        self.status_value = str(self.status_combo.currentData() or "")
        self.reason_value = self.reason_edit.text().strip()
        self.accept()


class EquipmentCardDialog(QDialog):
    """Карточка оборудования: основная информация, история заявок, история ТО."""

    def __init__(self, context, equipment_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self.equipment_id = equipment_id
        self._detail: dict[str, Any] = {}
        self._info_loaded = False
        self._orders_loaded = False
        self._schedule_loaded = False

        self.setWindowTitle("Карточка оборудования")
        self.setModal(True)
        self.resize(1080, 760)
        self.setMinimumSize(900, 640)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(12)

        self._crumbs = QLabel("Оборудование › Карточка")
        self._crumbs.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        outer.addWidget(self._crumbs)

        header = QHBoxLayout()
        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title = QLabel("Загрузка…")
        self._title.setStyleSheet("font-size: 15pt; font-weight: 700;")
        titles.addWidget(self._title)
        self._subtitle = QLabel("")
        self._subtitle.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        titles.addWidget(self._subtitle)
        header.addLayout(titles, 1)

        self._status_badge = QLabel("")
        self._status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_badge.setFixedHeight(28)
        self._status_badge.setMinimumWidth(150)
        header.addWidget(self._status_badge)
        outer.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_info_tab(), "Основная информация")
        self.tabs.addTab(self._build_orders_tab(), "История заявок")
        self.tabs.addTab(self._build_schedule_tab(), "История ТО")
        outer.addWidget(self.tabs, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self._status_button = QPushButton("Сменить статус")
        self._status_button.setObjectName("SecondaryButton")
        self._status_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._status_button.clicked.connect(self._change_status)
        self._status_button.setEnabled(bool(self.ctx.session and self.ctx.session.user.can_write_equipment))
        buttons.addWidget(self._status_button)

        refresh = QPushButton("Обновить")
        refresh.setObjectName("SecondaryButton")
        refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        refresh.clicked.connect(self.reload)
        buttons.addWidget(refresh)
        buttons.addStretch(1)

        close = QPushButton("Закрыть")
        close.setObjectName("PrimaryButton")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        outer.addLayout(buttons)

        self.reload()

    # ------------------------------------------------------------------ вкладки
    def _build_info_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        self._info_grid = QGridLayout(body)
        self._info_grid.setContentsMargins(0, 0, 0, 0)
        self._info_grid.setHorizontalSpacing(20)
        self._info_grid.setVerticalSpacing(8)
        self._info_grid.setColumnStretch(1, 1)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)

        history_title = QLabel("История статусов")
        history_title.setStyleSheet("font-size: 11pt; font-weight: 600;")
        layout.addWidget(history_title)

        self.history_table = DataTable(
            [
                Column("status", "Статус", width=210, badge=_status_badge),
                Column(
                    "changedAt",
                    "Дата изменения",
                    width=170,
                    formatter=lambda row: format_datetime(row.get("changedAt")),
                ),
                Column("reason", "Причина", formatter=lambda row: str(row.get("reason") or "—")),
            ],
            paginated=False,
            empty_text="История статусов пуста",
        )
        self.history_table.setFixedHeight(170)
        layout.addWidget(self.history_table)
        return container

    def _build_orders_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        hint = QLabel("Заявки по оборудованию (из карточки API, от новых к старым)")
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(hint)

        self.orders_table = DataTable(
            [
                Column("number", "Номер", width=120),
                Column("title", "Тема"),
                Column("status", "Статус", width=140, badge=_status_badge),
                Column("priority", "Приоритет", width=120, badge=_priority_badge),
                Column(
                    "plannedStart",
                    "План",
                    width=100,
                    align="center",
                    formatter=lambda row: format_date(row.get("plannedStart")),
                ),
                Column(
                    "actualEnd",
                    "Завершена",
                    width=140,
                    formatter=lambda row: format_datetime(row.get("actualEnd")),
                ),
            ],
            paginated=False,
            empty_text="По этому оборудованию заявок нет",
        )
        self.orders_table.row_activated.connect(self._show_order)
        layout.addWidget(self.orders_table, 1)
        return container

    def _build_schedule_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)
        hint = QLabel("Записи графика ТО по оборудованию (GET /api/maintenance-schedule?equipmentId=…)")
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(hint)

        self.schedule_table = DataTable(
            [
                Column(
                    "plannedDate",
                    "Плановая дата",
                    width=130,
                    align="center",
                    formatter=lambda row: format_date(row.get("plannedDate")),
                ),
                Column("maintenanceTypeName", "Вид ТО"),
                Column("status", "Статус", width=150, badge=_status_badge),
                Column(
                    "completedDate",
                    "Выполнено",
                    width=120,
                    align="center",
                    formatter=lambda row: format_date(row.get("completedDate")),
                ),
                Column("crewName", "Бригада", width=150, formatter=lambda row: str(row.get("crewName") or "—")),
            ],
            paginated=False,
            empty_text="Записей графика ТО нет",
        )
        layout.addWidget(self.schedule_table, 1)
        return container

    # ------------------------------------------------------------------ загрузка
    def reload(self) -> None:
        """Перезагрузить карточку и связанные списки."""
        self._title.setText("Загрузка…")
        self.ctx.run(
            f"card:{self.equipment_id}:detail",
            self.ctx.api.equipment_detail,
            self.equipment_id,
            on_success=self._on_detail,
            parent=self,
            component="equipment-card",
        )
        self.ctx.run(
            f"card:{self.equipment_id}:schedule",
            self.ctx.api.schedule_list,
            equipment_id=self.equipment_id,
            page=1,
            page_size=100,
            on_success=self._on_schedule,
            parent=self,
            component="equipment-card",
        )

    def _on_detail(self, detail: dict[str, Any]) -> None:
        self._detail = detail or {}
        self._info_loaded = True
        name = str(detail.get("name") or "Оборудование")
        inventory = str(detail.get("inventoryNumber") or "")
        self._title.setText(name)
        workshop = detail.get("workshopName") or "цех не указан"
        self._subtitle.setText(
            f"{inventory} · {workshop} · ввод {format_date(detail.get('commissionDate'))}"
        )
        self._crumbs.setText(f"Оборудование › {inventory or name}")
        status = str(detail.get("status") or "")
        foreground, background = status_colors(status)
        self._status_badge.setText(status or "—")
        self._status_badge.setStyleSheet(
            f"color: {foreground}; background: {background}; border-radius: 14px;"
            "font-size: 9pt; font-weight: 700; padding: 4px 12px;"
        )

        self._fill_info(detail)
        self.history_table.set_rows(list(detail.get("statusHistory") or []))
        self.orders_table.set_rows(list(detail.get("workOrders") or []))

    def _fill_info(self, detail: dict[str, Any]) -> None:
        while self._info_grid.count():
            item = self._info_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        criticality = detail.get("criticality")
        fields: list[tuple[str, str]] = [
            ("Инвентарный номер", str(detail.get("inventoryNumber") or "—")),
            ("Наименование", str(detail.get("name") or "—")),
            ("Модель", str(detail.get("model") or "—")),
            ("Серийный номер", str(detail.get("serialNumber") or "—")),
            ("Производитель", str(detail.get("manufacturer") or "—")),
            ("Цех", str(detail.get("workshopName") or "—")),
            ("Критичность", CRITICALITY_LABELS.get(int(criticality or 0), str(criticality or "—"))),
            ("Дата ввода", format_date(detail.get("commissionDate"))),
            ("Начало эксплуатации", format_date(detail.get("startDate"))),
            ("Гарантия до", format_date(detail.get("warrantyUntil"))),
            ("Выведено из эксплуатации", format_date(detail.get("decommissionDate"))),
            ("Паспорт", str(detail.get("passportUrl") or "—")),
            ("Примечания", str(detail.get("notes") or "—")),
            ("Создано", format_datetime(detail.get("createdAt"))),
            ("Обновлено", format_datetime(detail.get("updatedAt"))),
        ]
        for index, (label, value) in enumerate(fields):
            column_offset = 0 if index % 2 == 0 else 3
            row_index = index // 2
            caption = QLabel(label)
            caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
            caption.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self._info_grid.addWidget(caption, row_index, column_offset)

            content = QLabel(value if value else "—")
            content.setWordWrap(True)
            content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._info_grid.addWidget(content, row_index, column_offset + 1)
        self._info_grid.setColumnStretch(1, 1)
        self._info_grid.setColumnMinimumWidth(2, 28)
        self._info_grid.setColumnStretch(4, 1)
        self._info_grid.setRowStretch(len(fields) // 2 + 1, 1)

    def _on_schedule(self, page: dict[str, Any]) -> None:
        items = list((page or {}).get("items") or [])
        items.sort(key=lambda row: str(row.get("plannedDate") or ""), reverse=True)
        self.schedule_table.set_rows(items)
        self._schedule_loaded = True

    # ------------------------------------------------------------------ действия
    def _change_status(self) -> None:
        dialog = _StatusChangeDialog(self, str(self._detail.get("status") or ""))
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.status_value:
            return
        payload: dict[str, Any] = {"status": dialog.status_value}
        if dialog.reason_value:
            payload["reason"] = dialog.reason_value

        self._status_button.setEnabled(False)
        self.ctx.submit_mutation(
            self,
            method="PATCH",
            path=f"/equipment/{self.equipment_id}/status",
            payload=payload,
            label="Смена статуса оборудования",
            on_success=lambda _result: self.reload(),
            on_done=lambda: self._status_button.setEnabled(True),
        )

    def _show_order(self, row: dict[str, Any]) -> None:
        order_id = row.get("id")
        if order_id is None:
            return
        self.ctx.run(
            f"card:order:{order_id}",
            self.ctx.api.work_order_detail,
            int(order_id),
            on_success=lambda order: DetailDialog(
                self,
                f"Заявка {order.get('number') or ''}".strip(),
                breadcrumb=f"Оборудование › {self._detail.get('inventoryNumber') or ''} › Заявка",
                fields=[
                    ("Номер", str(order.get("number") or "—")),
                    ("Тема", str(order.get("title") or "—")),
                    ("Статус", str(order.get("status") or "—")),
                    ("Приоритет", str(order.get("priority") or "—")),
                    ("Тип", str(order.get("orderType") or "—")),
                    ("Бригада", str(order.get("crewName") or "не назначена")),
                    ("План", f"{format_date(order.get('plannedStart'))} — {format_date(order.get('plannedEnd'))}"),
                    (
                        "Факт",
                        f"{format_datetime(order.get('actualStart'))} — "
                        f"{format_datetime(order.get('actualEnd'))}",
                    ),
                    ("Простой (с сервера)", format_hours(order.get("downtimeHours"))),
                    ("Описание", str(order.get("description") or "—")),
                ],
            ).exec(),
            parent=self,
            component="equipment-card",
        )
