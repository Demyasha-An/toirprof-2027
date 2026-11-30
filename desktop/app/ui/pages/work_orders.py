"""Экран «Заявки»: список, карточка, жизненный цикл и материалы.

Данные и допустимость переходов целиком определяет REST API:

* ``GET /api/work-orders`` — список с фильтрами, серверной сортировкой и
  пагинацией (сортировку поддерживают поля ``createdAt``, ``number``,
  ``priority``, ``status``, ``plannedStart``);
* ``GET /api/work-orders/{id}`` — карточка, списания и таймлайн статусов;
* ``POST /api/work-orders`` — создание (номер генерирует БД);
* ``POST /{id}/crew|/start|/complete|/close`` — переходы жизненного цикла;
* ``GET /{id}/cost`` — стоимость материалов, посчитанная сервером.

Клиент только собирает ввод, проверяет формат (:func:`validate_work_order`)
и отображает серверные значения — никаких расчётов статусов и остатков.
"""

from __future__ import annotations

from datetime import timezone
from typing import Any

from PySide6.QtCore import QDateTime, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateTimeEdit,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from app.ui.constants import (
    ORDER_STATUSES,
    ORDER_TYPES,
    PRIORITIES,
    TERMINAL_ORDER_STATUSES,
)
from app.ui.pages.base import BasePage
from app.ui.theme import COLORS, status_colors
from app.ui.widgets.badges import priority_badge, status_badge
from app.ui.widgets.busy import BusyIndicator
from app.ui.widgets.filters import FilterBar
from app.ui.widgets.forms import ErrorLabel, OptionalDateEdit
from app.ui.widgets.table import Column, DataTable
from app.utils.calculations import (
    calculate_total_material_cost,
    validate_material_items,
    validate_work_order,
)
from app.utils.formatting import format_date, format_datetime, format_hours, format_money

#: Колонка таблицы → поле сортировки API (сортирует сервер).
SORT_KEYS = {
    0: "number",
    4: "status",
    5: "priority",
    7: "plannedStart",
    8: "createdAt",
}

CLOSABLE_STATUSES = ("Создана", "Назначена", "В работе", "Ожидает материалов", "Выполнена")


def _equipment_label(order: dict[str, Any]) -> str:
    inventory = str(order.get("inventoryNumber") or "").strip()
    name = str(order.get("equipmentName") or "").strip()
    return f"{inventory} {name}".strip() or "—"


class WorkOrdersPage(BasePage):
    """Список заявок с фильтрами и карточкой жизненного цикла."""

    title = "Заявки"
    subtitle = "Жизненный цикл заявок: создание → назначение → работа → закрытие"

    COLUMNS = [
        Column("number", "Номер", width=100),
        Column("title", "Тема"),
        Column("orderType", "Тип", width=86),
        Column("equipmentName", "Оборудование", width=160, formatter=_equipment_label),
        Column("status", "Статус", width=132, badge=status_badge),
        Column("priority", "Приоритет", width=118, badge=priority_badge),
        Column("crewName", "Бригада", width=112, formatter=lambda row: str(row.get("crewName") or "—")),
        Column(
            "plannedStart",
            "План",
            width=92,
            align="center",
            formatter=lambda row: format_date(row.get("plannedStart")),
        ),
        Column(
            "createdAt",
            "Создана",
            width=120,
            formatter=lambda row: format_datetime(row.get("createdAt")),
        ),
    ]

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self._page = 1
        self._page_size = context.settings.page_size
        self._sort = "createdAt"
        self._order = "desc"
        self._workshops_loaded = False
        self._equipment_items: list[dict[str, Any]] = []
        self._materials_items: list[dict[str, Any]] = []
        self._crews_items: list[dict[str, Any]] = []
        self._users_items: list[dict[str, Any]] = []

        session = context.session
        if session is not None and session.user.can_write_orders:
            self.add_action("Создать заявку", self.create_order, primary=True)
        self.add_action("Обновить", self.refresh)

        self.filters = FilterBar()
        self.filters.add_search("Номер, тема или описание")
        self.filters.add_combo("workshopId", "Цех:", [("Все цеха", None)], width=190)
        self.filters.add_combo(
            "status",
            "Статус:",
            [("Все статусы", None)] + [(value, value) for value in ORDER_STATUSES],
            width=170,
        )
        self.filters.add_combo(
            "priority",
            "Приоритет:",
            [("Любой", None)] + [(value, value) for value in PRIORITIES],
            width=150,
        )
        self.filters.add_combo(
            "orderType",
            "Тип:",
            [("Все типы", None)] + [(value, value) for value in ORDER_TYPES],
            width=150,
        )
        self.filters.add_stretch()
        self.filters.add_button("Сбросить", self.filters.reset)
        self.filters.changed.connect(lambda: self.load(1))
        self.content_layout.addWidget(self.filters)

        self.table = DataTable(
            self.COLUMNS,
            page_size=self._page_size,
            empty_text="Заявок не найдено. Измените фильтры или создайте заявку.",
        )
        self.table.row_activated.connect(self.open_card)
        self.table.page_changed.connect(self.load)
        self.table.page_size_changed.connect(self._on_page_size_changed)
        self._enable_server_sort()
        self.content_layout.addWidget(self.table, 1)

    # ------------------------------------------------------------------ данные
    def on_show(self) -> None:
        if not self._workshops_loaded:
            self._load_workshops()
        self.load(self._page)

    def refresh(self) -> None:
        """Перезагрузить текущую страницу."""
        self.load(self._page)

    def _enable_server_sort(self) -> None:
        """Сортировка по клику на заголовок уходит на сервер, не в модель."""
        header = self.table.view.horizontalHeader()
        self.table.view.setSortingEnabled(False)
        header.setSortIndicatorShown(True)
        header.setSortIndicator(8, Qt.SortOrder.DescendingOrder)
        header.sectionClicked.connect(self._on_header_clicked)

    def _on_header_clicked(self, index: int) -> None:
        key = SORT_KEYS.get(index)
        if key is None:
            return
        if key == self._sort:
            self._order = "asc" if self._order == "desc" else "desc"
        else:
            self._sort = key
            self._order = "desc"
        order = Qt.SortOrder.AscendingOrder if self._order == "asc" else Qt.SortOrder.DescendingOrder
        self.table.view.horizontalHeader().setSortIndicator(index, order)
        self.load(1)

    def _load_workshops(self) -> None:
        self._workshops_loaded = True

        def success(workshops: list[dict[str, Any]]) -> None:
            options: list[tuple[str, Any]] = [("Все цеха", None)]
            for workshop in workshops or []:
                options.append((str(workshop.get("name") or workshop.get("code") or "Цех"), workshop.get("id")))
            self.filters.set_combo_items("workshopId", options)

        self.ctx.run(
            "work-orders:workshops",
            self.ctx.api.workshops,
            on_success=success,
            parent=self,
            component="work-orders",
            retry_on_error=False,
        )

    def load(self, page: int = 1) -> None:
        """Загрузить страницу списка с текущими фильтрами."""
        self._page = max(int(page), 1)
        values = self.filters.values()
        self.table.set_loading(True, "Загрузка заявок…")
        self.ctx.run(
            "work-orders:list",
            self.ctx.api.work_orders,
            search=values.get("search"),
            status=values.get("status"),
            priority=values.get("priority"),
            order_type=values.get("orderType"),
            workshop_id=values.get("workshopId"),
            sort=self._sort,
            order=self._order,
            page=self._page,
            page_size=self._page_size,
            on_success=self._on_loaded,
            on_done=lambda: self.table.set_loading(False),
            parent=self,
            component="work-orders",
        )

    def _on_loaded(self, page: dict[str, Any]) -> None:
        page = page or {}
        items = list(page.get("items") or [])
        self.table.set_rows(items)
        self.table.set_page_state(
            page=int(page.get("page") or self._page),
            page_size=int(page.get("pageSize") or self._page_size),
            total=int(page.get("total") or 0),
        )
        self.set_subtitle(f"Жизненный цикл заявок · найдено: {int(page.get('total') or 0)}")

    def _on_page_size_changed(self, size: int) -> None:
        self._page_size = size
        self.load(1)

    # ------------------------------------------------------------------ карточка
    def open_card(self, row: dict[str, Any]) -> None:
        """Открыть карточку заявки и обновить список после закрытия."""
        order_id = row.get("id")
        if order_id is None:
            return
        dialog = WorkOrderCardDialog(self.ctx, int(order_id), self)
        dialog.exec()
        if dialog.changed:
            self.refresh()

    # ------------------------------------------------------------------ создание
    def create_order(self) -> None:
        """Загрузить справочники и открыть форму создания заявки."""
        self.ctx.run(
            "work-orders:equipment-for-create",
            self.ctx.api.equipment_select,
            on_success=self._open_create_dialog,
            parent=self,
            component="work-orders",
        )

    def _open_create_dialog(self, equipment_items: list[dict[str, Any]]) -> None:
        dialog = OrderCreateDialog(self, equipment_items or [])
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.payload:
            return
        self.ctx.submit_mutation(
            self,
            method="POST",
            path="/work-orders",
            payload=dialog.payload,
            label="Создание заявки",
            on_success=lambda _result: self.load(1),
        )


class _MaterialUsageRow(QWidget):
    """Строка списания: материал + количество + удаление."""

    def __init__(self, materials: list[dict[str, Any]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.combo = QComboBox()
        for item in materials:
            label = str(item.get("label") or item.get("id"))
            self.combo.addItem(label, item.get("id"))
        layout.addWidget(self.combo, 1)

        self.quantity = QDoubleSpinBox()
        self.quantity.setDecimals(3)
        self.quantity.setMinimum(0.001)
        self.quantity.setMaximum(1_000_000)
        self.quantity.setValue(1)
        self.quantity.setFixedWidth(120)
        self.quantity.setSuffix(" ед.")
        layout.addWidget(self.quantity)

        self.remove_button = QPushButton("✕")
        self.remove_button.setObjectName("SecondaryButton")
        self.remove_button.setFixedWidth(38)
        self.remove_button.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.remove_button)

    def value(self) -> dict[str, Any]:
        """Позиция в формате ``MaterialUsageItem``."""
        return {"materialId": self.combo.currentData(), "quantity": round(self.quantity.value(), 3)}


class OrderCreateDialog(QDialog):
    """Форма создания плановой/аварийной заявки."""

    def __init__(
        self,
        parent: QWidget,
        equipment_items: list[dict[str, Any]],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Новая заявка")
        self.setModal(True)
        self.setMinimumWidth(620)
        self.payload: dict[str, Any] | None = None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(12)

        heading = QLabel("Создание заявки")
        heading.setStyleSheet("font-size: 14pt; font-weight: 700;")
        outer.addWidget(heading)

        hint = QLabel(
            "Номер заявки и статус «Создана» присваивает сервер. "
            "Для аварийной заявки причина отказа обязательна."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        outer.addWidget(hint)

        form = QFormLayout()
        form.setHorizontalSpacing(16)
        form.setVerticalSpacing(9)

        self.type_combo = QComboBox()
        for value in ORDER_TYPES:
            self.type_combo.addItem(value, value)
        form.addRow("Тип заявки", self.type_combo)

        self.priority_combo = QComboBox()
        for value in PRIORITIES:
            self.priority_combo.addItem(value, value)
        self.priority_combo.setCurrentIndex(max(self.priority_combo.findData("Средний"), 0))
        form.addRow("Приоритет", self.priority_combo)

        self.equipment_combo = QComboBox()
        self.equipment_combo.setEditable(True)
        self.equipment_combo.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        for item in equipment_items:
            self.equipment_combo.addItem(str(item.get("label") or item.get("id")), item.get("id"))
        if equipment_items:
            self.equipment_combo.setCurrentIndex(0)
        form.addRow("Оборудование", self.equipment_combo)

        self.title_edit = QLineEdit()
        self.title_edit.setMaxLength(200)
        self.title_edit.setPlaceholderText("Например, замена подшипника шпинделя")
        form.addRow("Краткое описание", self.title_edit)

        self.description_edit = QPlainTextEdit()
        self.description_edit.setPlaceholderText("Подробности работ (необязательно)")
        self.description_edit.setFixedHeight(84)
        form.addRow("Описание", self.description_edit)

        self.failure_edit = QPlainTextEdit()
        self.failure_edit.setPlaceholderText("Что отказало и как проявилось (для аварийной заявки)")
        self.failure_edit.setFixedHeight(70)
        form.addRow("Причина отказа", self.failure_edit)

        self.start_edit = OptionalDateEdit(label="указать начало")
        form.addRow("Плановое начало", self.start_edit)

        self.end_edit = OptionalDateEdit(label="указать окончание")
        form.addRow("Плановое окончание", self.end_edit)

        outer.addLayout(form)

        self.error_label = ErrorLabel()
        outer.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SecondaryButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        submit = QPushButton("Создать заявку")
        submit.setObjectName("PrimaryButton")
        submit.setCursor(Qt.CursorShape.PointingHandCursor)
        submit.clicked.connect(self._accept)
        buttons.addWidget(submit)
        outer.addLayout(buttons)

    def _accept(self) -> None:
        payload: dict[str, Any] = {
            "orderType": self.type_combo.currentData(),
            "priority": self.priority_combo.currentData(),
            "equipmentId": self.equipment_combo.currentData(),
            "title": self.title_edit.text().strip(),
        }
        description = self.description_edit.toPlainText().strip()
        if description:
            payload["description"] = description
        failure_reason = self.failure_edit.toPlainText().strip()
        if failure_reason:
            payload["failureReason"] = failure_reason
        planned_start = self.start_edit.value()
        planned_end = self.end_edit.value()
        if planned_start:
            payload["plannedStart"] = planned_start
        if planned_end:
            payload["plannedEnd"] = planned_end

        errors = validate_work_order(payload)
        if self.error_label.show_errors(errors):
            return
        self.payload = payload
        self.accept()


class AssignCrewDialog(QDialog):
    """Назначение бригады и, при необходимости, ответственного."""

    def __init__(
        self,
        parent: QWidget,
        crews: list[dict[str, Any]],
        users: list[dict[str, Any]],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Назначить бригаду")
        self.setModal(True)
        self.setMinimumWidth(480)
        self.payload: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)

        heading = QLabel("Назначение бригады")
        heading.setStyleSheet("font-size: 13pt; font-weight: 700;")
        layout.addWidget(heading)

        form = QFormLayout()
        form.setVerticalSpacing(9)
        self.crew_combo = QComboBox()
        for item in crews:
            self.crew_combo.addItem(str(item.get("label") or item.get("id")), item.get("id"))
        form.addRow("Бригада", self.crew_combo)

        self.user_combo = QComboBox()
        self.user_combo.addItem("Не указывать", None)
        for item in users:
            self.user_combo.addItem(str(item.get("label") or item.get("id")), item.get("id"))
        form.addRow("Ответственный", self.user_combo)
        layout.addLayout(form)

        hint = QLabel(
            "Сервер переводит заявку в «Назначена» и проверяет занятость бригады "
            "в плановом периоде (409 — конфликт)."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        layout.addWidget(hint)

        self.error_label = ErrorLabel()
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SecondaryButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        submit = QPushButton("Назначить")
        submit.setObjectName("PrimaryButton")
        submit.setCursor(Qt.CursorShape.PointingHandCursor)
        submit.clicked.connect(self._accept)
        buttons.addWidget(submit)
        layout.addLayout(buttons)

    def _accept(self) -> None:
        crew_id = self.crew_combo.currentData()
        if crew_id is None:
            self.error_label.show_message("Выберите бригаду")
            return
        self.payload = {"crewId": crew_id, "assignedTo": self.user_combo.currentData()}
        self.accept()


class CompleteOrderDialog(QDialog):
    """Завершение работ: отчёт, фактическое окончание и списание материалов."""

    def __init__(
        self,
        parent: QWidget,
        materials: list[dict[str, Any]],
        *,
        actual_start: str | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Завершение заявки")
        self.setModal(True)
        self.setMinimumWidth(680)
        self.payload: dict[str, Any] | None = None
        self._materials = materials
        self._rows: list[_MaterialUsageRow] = []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(12)

        heading = QLabel("Завершение работ")
        heading.setStyleSheet("font-size: 13pt; font-weight: 700;")
        outer.addWidget(heading)

        start_hint = QLabel(f"Фактическое начало (с сервера): {format_datetime(actual_start)}")
        start_hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        outer.addWidget(start_hint)

        report_caption = QLabel("Отчёт о выполненных работах *")
        report_caption.setStyleSheet("font-weight: 600;")
        outer.addWidget(report_caption)
        self.report_edit = QPlainTextEdit()
        self.report_edit.setPlaceholderText("Что сделано, какие узлы заменены, замечания")
        self.report_edit.setFixedHeight(100)
        outer.addWidget(self.report_edit)

        end_row = QHBoxLayout()
        self.end_check = QPushButton("Окончание: сейчас (по серверу)")
        self.end_check.setObjectName("SecondaryButton")
        self.end_check.setCheckable(True)
        self.end_check.toggled.connect(self._toggle_end)
        end_row.addWidget(self.end_check)
        self.end_edit = QDateTimeEdit()
        self.end_edit.setCalendarPopup(True)
        self.end_edit.setDisplayFormat("dd.MM.yyyy HH:mm")
        self.end_edit.setDateTime(QDateTime.currentDateTime())
        self.end_edit.setEnabled(False)
        end_row.addWidget(self.end_edit)
        end_row.addStretch(1)
        outer.addLayout(end_row)

        materials_caption = QLabel("Списание материалов")
        materials_caption.setStyleSheet("font-weight: 600;")
        outer.addWidget(materials_caption)

        self.rows_layout = QVBoxLayout()
        self.rows_layout.setSpacing(6)
        outer.addLayout(self.rows_layout)

        add_row = QPushButton("+ Добавить материал")
        add_row.setObjectName("SecondaryButton")
        add_row.setCursor(Qt.CursorShape.PointingHandCursor)
        add_row.clicked.connect(lambda: self.add_material_row())
        add_row.setEnabled(bool(materials))
        outer.addWidget(add_row, 0, Qt.AlignmentFlag.AlignLeft)
        if not materials:
            empty_hint = QLabel("Справочник материалов недоступен: завершение без списания.")
            empty_hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
            outer.addWidget(empty_hint)

        self.cost_label = QLabel("Предварительная стоимость: —")
        self.cost_label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        outer.addWidget(self.cost_label)

        self.error_label = ErrorLabel()
        outer.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SecondaryButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        submit = QPushButton("Завершить")
        submit.setObjectName("PrimaryButton")
        submit.setCursor(Qt.CursorShape.PointingHandCursor)
        submit.clicked.connect(self._accept)
        buttons.addWidget(submit)
        outer.addLayout(buttons)

    # ------------------------------------------------------------------ строки
    def add_material_row(self) -> None:
        """Добавить строку списания."""
        row = _MaterialUsageRow(self._materials, self)
        row.remove_button.clicked.connect(lambda: self._remove_row(row))
        row.quantity.valueChanged.connect(self._update_cost)
        row.combo.currentIndexChanged.connect(self._update_cost)
        self._rows.append(row)
        self.rows_layout.addWidget(row)
        self._update_cost()

    def _remove_row(self, row: _MaterialUsageRow) -> None:
        if row in self._rows:
            self._rows.remove(row)
            row.setParent(None)
            row.deleteLater()
            self._update_cost()

    def _update_cost(self, *_args: Any) -> None:
        """Подсказка стоимости; итог всё равно считает сервер."""
        prices = {
            str(item.get("id")): item.get("price")
            for item in self._materials
            if item.get("price") is not None
        }
        items = []
        for row in self._rows:
            items.append(
                {
                    "materialId": row.combo.currentData(),
                    "quantity": row.quantity.value(),
                    "unitPrice": prices.get(str(row.combo.currentData())),
                }
            )
        if any(item["unitPrice"] is not None for item in items):
            total = calculate_total_material_cost(items)
            self.cost_label.setText(
                f"Предварительная стоимость: {format_money(total)} (итог считает сервер)"
            )
        else:
            self.cost_label.setText("Предварительная стоимость: цены подставит сервер")

    def _toggle_end(self, checked: bool) -> None:
        self.end_edit.setEnabled(checked)
        self.end_check.setText(
            "Окончание: указать" if checked else "Окончание: сейчас (по серверу)"
        )

    # ------------------------------------------------------------------ отправка
    def _accept(self) -> None:
        report = self.report_edit.toPlainText().strip()
        if not report:
            self.error_label.show_message("Заполните отчёт о выполненных работах")
            return
        usages = [row.value() for row in self._rows]
        errors = validate_material_items(usages)
        if self.error_label.show_errors(errors):
            return

        payload: dict[str, Any] = {"completionReport": report, "materials": usages}
        if self.end_check.isChecked():
            naive = self.end_edit.dateTime().toPython()
            aware = naive.astimezone()
            payload["actualEnd"] = aware.astimezone(timezone.utc).isoformat()
        self.payload = payload
        self.accept()


class StatusDialog(QDialog):
    """Ручной перевод статуса (сервер проверит допустимость перехода)."""

    def __init__(self, parent: QWidget, current: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Смена статуса заявки")
        self.setModal(True)
        self.setMinimumWidth(430)
        self.payload: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 16)
        layout.setSpacing(10)

        caption = QLabel(f"Текущий статус: «{current}»")
        caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(caption)

        self.combo = QComboBox()
        for value in ORDER_STATUSES:
            if value != current:
                self.combo.addItem(value, value)
        layout.addWidget(self.combo)

        self.reason_edit = QLineEdit()
        self.reason_edit.setPlaceholderText("Причина (необязательно)")
        self.reason_edit.setMaxLength(500)
        layout.addWidget(self.reason_edit)

        hint = QLabel(
            "«Выполнена» и «Закрыта» требуют отчёта/фактических дат — используйте "
            "кнопки «Завершить» и «Закрыть»."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        layout.addWidget(hint)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SecondaryButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        submit = QPushButton("Применить")
        submit.setObjectName("PrimaryButton")
        submit.setCursor(Qt.CursorShape.PointingHandCursor)
        submit.clicked.connect(self._accept)
        buttons.addWidget(submit)
        layout.addLayout(buttons)

    def _accept(self) -> None:
        self.payload = {
            "status": self.combo.currentData(),
            "reason": self.reason_edit.text().strip() or None,
        }
        self.accept()


class WorkOrderCardDialog(QDialog):
    """Карточка заявки: данные, материалы, таймлайн и переходы."""

    def __init__(self, context, order_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self.order_id = order_id
        self.changed = False
        self._order: dict[str, Any] = {}
        self._cost: dict[str, Any] = {}

        self.setWindowTitle("Карточка заявки")
        self.setModal(True)
        self.resize(1120, 780)
        self.setMinimumSize(940, 640)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 18, 22, 16)
        outer.setSpacing(12)

        self._crumbs = QLabel("Заявки › Карточка")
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

        self._status_label = QLabel("")
        self._status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status_label.setMinimumWidth(150)
        self._status_label.setFixedHeight(28)
        header.addWidget(self._status_label)
        outer.addLayout(header)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_info_tab(), "Заявка")
        self.tabs.addTab(self._build_materials_tab(), "Материалы")
        self.tabs.addTab(self._build_timeline_tab(), "История")
        outer.addWidget(self.tabs, 1)

        self.busy = BusyIndicator("Загрузка карточки…")
        outer.addWidget(self.busy)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        session = context.session
        can_write = bool(session and session.user.can_write_orders)
        can_close = bool(session and session.user.can_close_orders)
        self._can_write = can_write
        self._can_close = can_close

        self.assign_button = self._button("Назначить бригаду", self.assign_crew, can_write)
        self.start_button = self._button("Начать работы", self.start_work, can_write)
        self.complete_button = self._button("Завершить", self.complete_work, can_write)
        self.close_button = self._button("Закрыть заявку", self.close_order, can_close)
        self.status_button = self._button("Сменить статус", self.change_status, can_write)
        buttons.addWidget(self.assign_button)
        buttons.addWidget(self.start_button)
        buttons.addWidget(self.complete_button)
        buttons.addWidget(self.close_button)
        buttons.addWidget(self.status_button)
        buttons.addStretch(1)

        reload_button = QPushButton("Обновить")
        reload_button.setObjectName("SecondaryButton")
        reload_button.setCursor(Qt.CursorShape.PointingHandCursor)
        reload_button.clicked.connect(self.reload)
        buttons.addWidget(reload_button)

        close = QPushButton("Закрыть")
        close.setObjectName("PrimaryButton")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        outer.addLayout(buttons)

        self.reload()

    # ------------------------------------------------------------------ построение
    def _button(self, text: str, slot, enabled: bool) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("SecondaryButton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        button.setEnabled(enabled)
        return button

    def _build_info_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        self._info_grid = QGridLayout(body)
        self._info_grid.setContentsMargins(0, 0, 0, 0)
        self._info_grid.setHorizontalSpacing(20)
        self._info_grid.setVerticalSpacing(8)
        self._info_grid.setColumnStretch(1, 1)
        self._info_grid.setColumnMinimumWidth(2, 28)
        self._info_grid.setColumnStretch(4, 1)
        scroll.setWidget(body)
        layout.addWidget(scroll, 1)
        return container

    def _build_materials_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        self._cost_label = QLabel("Стоимость материалов: загрузка…")
        self._cost_label.setStyleSheet("font-weight: 600;")
        layout.addWidget(self._cost_label)

        self.materials_table = DataTable(
            [
                Column("sku", "Артикул", width=120, formatter=lambda row: str(row.get("sku") or "—")),
                Column("materialName", "Материал"),
                Column("unit", "Ед.", width=70, formatter=lambda row: str(row.get("unit") or "—")),
                Column("quantity", "Кол-во", width=96, align="right"),
                Column(
                    "unitPrice",
                    "Цена",
                    width=120,
                    align="right",
                    formatter=lambda row: format_money(row.get("unitPrice")),
                ),
                Column(
                    "cost",
                    "Стоимость",
                    width=130,
                    align="right",
                    formatter=lambda row: format_money(row.get("cost")),
                ),
            ],
            paginated=False,
            empty_text="Материалы по заявке не списывались",
        )
        layout.addWidget(self.materials_table, 1)
        return container

    def _build_timeline_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        hint = QLabel("Таймлайн из operation_log (GET /api/work-orders/{id})")
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(hint)

        self.timeline_table = DataTable(
            [
                Column(
                    "createdAt",
                    "Когда",
                    width=150,
                    formatter=lambda row: format_datetime(row.get("createdAt")),
                ),
                Column("operation", "Операция", width=150),
                Column(
                    "transition",
                    "Переход",
                    width=230,
                    formatter=lambda row: (
                        f"{row.get('fromStatus') or '—'} → {row.get('toStatus') or '—'}"
                    ),
                ),
                Column("userName", "Пользователь", width=170, formatter=lambda row: str(row.get("userName") or "—")),
                Column("summary", "Комментарий", formatter=lambda row: str(row.get("summary") or "—")),
            ],
            paginated=False,
            empty_text="История статусов пуста",
        )
        layout.addWidget(self.timeline_table, 1)
        return container

    # ------------------------------------------------------------------ данные
    def reload(self) -> None:
        """Перезагрузить карточку и стоимость материалов."""
        self.busy.start("Загрузка карточки…")
        self.ctx.run(
            f"order-card:{self.order_id}:detail",
            self.ctx.api.work_order_detail,
            self.order_id,
            on_success=self._on_detail,
            on_done=self.busy.stop,
            parent=self,
            component="work-order-card",
        )
        self.ctx.run(
            f"order-card:{self.order_id}:cost",
            self.ctx.api.work_order_cost,
            self.order_id,
            on_success=self._on_cost,
            parent=self,
            component="work-order-card",
        )

    def _on_detail(self, order: dict[str, Any]) -> None:
        self._order = order or {}
        number = str(order.get("number") or "")
        self._title.setText(f"Заявка {number}".strip())
        self._subtitle.setText(
            f"{order.get('orderType') or '—'} · {_equipment_label(order)} · "
            f"{order.get('workshopName') or 'цех не указан'}"
        )
        self._crumbs.setText(f"Заявки › {number or order.get('id')}")
        self._render_status(str(order.get("status") or ""))
        self._fill_info(order)
        self.materials_table.set_rows(list(order.get("materials") or []))
        self.timeline_table.set_rows(list(order.get("timeline") or []))
        self._update_buttons()

    def _render_status(self, status: str) -> None:
        foreground, background = status_colors(status)
        self._status_label.setText(status or "—")
        self._status_label.setStyleSheet(
            f"color: {foreground}; background: {background}; border-radius: 14px;"
            "font-size: 9pt; font-weight: 700; padding: 4px 12px;"
        )

    def _on_cost(self, cost: dict[str, Any]) -> None:
        self._cost = cost or {}
        total = format_money(self._cost.get("totalCost"))
        count = int(self._cost.get("itemsCount") or 0)
        self._cost_label.setText(f"Стоимость материалов (сервер): {total} · позиций: {count}")

    def _fill_info(self, order: dict[str, Any]) -> None:
        while self._info_grid.count():
            item = self._info_grid.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        fields: list[tuple[str, str]] = [
            ("Номер", str(order.get("number") or "—")),
            ("Тема", str(order.get("title") or "—")),
            ("Тип", str(order.get("orderType") or "—")),
            ("Приоритет", str(order.get("priority") or "—")),
            ("Статус", str(order.get("status") or "—")),
            ("Оборудование", _equipment_label(order)),
            ("Модель", str(order.get("equipmentModel") or "—")),
            ("Цех", str(order.get("workshopName") or "—")),
            ("Бригада", str(order.get("crewName") or "не назначена")),
            ("Ответственный", str(order.get("assignedToName") or "—")),
            ("Вид ТО", str(order.get("maintenanceTypeName") or "—")),
            ("Создал", str(order.get("createdByName") or "—")),
            (
                "План",
                f"{format_date(order.get('plannedStart'))} — {format_date(order.get('plannedEnd'))}",
            ),
            (
                "Факт",
                f"{format_datetime(order.get('actualStart'))} — "
                f"{format_datetime(order.get('actualEnd'))}",
            ),
            ("Простой (сервер)", format_hours(order.get("downtimeHours"))),
            ("Закрыта", format_datetime(order.get("closedAt"))),
            ("Создана", format_datetime(order.get("createdAt"))),
            ("Обновлена", format_datetime(order.get("updatedAt"))),
            ("Описание", str(order.get("description") or "—")),
            ("Причина отказа", str(order.get("failureReason") or "—")),
            ("Отчёт о выполнении", str(order.get("completionReport") or "—")),
        ]
        for index, (label, value) in enumerate(fields):
            column_offset = 0 if index % 2 == 0 else 3
            row_index = index // 2
            caption = QLabel(label)
            caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
            caption.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            self._info_grid.addWidget(caption, row_index, column_offset)

            content = QLabel(value or "—")
            content.setWordWrap(True)
            content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self._info_grid.addWidget(content, row_index, column_offset + 1)
        self._info_grid.setRowStretch(len(fields) // 2 + 1, 1)

    def _update_buttons(self) -> None:
        status = str(self._order.get("status") or "")
        terminal = status in TERMINAL_ORDER_STATUSES
        self.assign_button.setEnabled(self._can_write and not terminal and status in ("Создана", "Назначена"))
        self.start_button.setEnabled(
            self._can_write and not terminal and status in ("Назначена", "Ожидает материалов")
        )
        self.complete_button.setEnabled(
            self._can_write and not terminal and status in ("В работе", "Ожидает материалов")
        )
        self.close_button.setEnabled(self._can_close and status == "Выполнена")
        self.status_button.setEnabled(self._can_write and not terminal and bool(status))

    # ------------------------------------------------------------------ действия
    def assign_crew(self) -> None:
        """Назначить бригаду: справочники загружаются перед диалогом."""
        workshop_id = self._order.get("workshopId")

        def crews_loaded(crews: list[dict[str, Any]]) -> None:
            def users_loaded(users: list[dict[str, Any]]) -> None:
                dialog = AssignCrewDialog(self, crews or [], users or [])
                if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.payload:
                    return
                self._submit("POST", f"/work-orders/{self.order_id}/crew", dialog.payload, "Назначение бригады")

            self.ctx.run(
                "order-card:users-select",
                self.ctx.api.users_select,
                on_success=users_loaded,
                parent=self,
                component="work-order-card",
            )

        self.ctx.run(
            "order-card:crews-select",
            self.ctx.api.crews_select,
            workshop_id=workshop_id,
            on_success=crews_loaded,
            parent=self,
            component="work-order-card",
        )

    def start_work(self) -> None:
        """Начать работы (фактическое начало ставит сервер)."""
        self._submit("POST", f"/work-orders/{self.order_id}/start", {}, "Старт работ")

    def complete_work(self) -> None:
        """Завершить работы со списанием материалов."""
        actual_start = self._order.get("actualStart")

        def materials_loaded(materials: list[dict[str, Any]]) -> None:
            dialog = CompleteOrderDialog(self, materials or [], actual_start=actual_start)
            if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.payload:
                return
            self._submit(
                "POST",
                f"/work-orders/{self.order_id}/complete",
                dialog.payload,
                "Завершение заявки",
            )

        self.ctx.run(
            "order-card:materials-select",
            self.ctx.api.materials_select,
            on_success=materials_loaded,
            parent=self,
            component="work-order-card",
        )

    def close_order(self) -> None:
        """Закрыть выполненную заявку."""
        from app.ui.widgets.error_dialog import show_confirm

        if not show_confirm(self, "Закрытие заявки", "Закрыть выполненную заявку? Простой пересчитает сервер."):
            return
        self._submit("POST", f"/work-orders/{self.order_id}/close", {}, "Закрытие заявки")

    def change_status(self) -> None:
        """Перевести заявку в другой статус по матрице сервера."""
        dialog = StatusDialog(self, str(self._order.get("status") or ""))
        if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.payload:
            return
        self._submit(
            "PATCH",
            f"/work-orders/{self.order_id}/status",
            dialog.payload,
            "Смена статуса заявки",
        )

    def _submit(self, method: str, path: str, payload: dict[str, Any], label: str) -> None:
        """Отправить изменение через офлайн-очередь контекста."""
        self.ctx.submit_mutation(
            self,
            method=method,
            path=path,
            payload=payload,
            label=label,
            on_success=self._on_mutation_success,
        )

    def _on_mutation_success(self, result: Any) -> None:
        self.changed = True
        self.busy.stop()
        if isinstance(result, dict) and result.get("number"):
            self._on_detail(result)
        else:
            self.reload()


__all__ = [
    "AssignCrewDialog",
    "CompleteOrderDialog",
    "OrderCreateDialog",
    "StatusDialog",
    "WorkOrderCardDialog",
    "WorkOrdersPage",
]
