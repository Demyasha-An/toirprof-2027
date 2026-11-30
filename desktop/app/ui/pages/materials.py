"""Экран «Материалы»: склад, дефицит и приход.

Источник данных — REST API:

* ``GET /api/materials`` — постраничный список с поиском (25/50/100 строк);
* ``GET /api/materials/shortages`` — позиции с остатком не выше минимума;
* ``GET /api/materials/{id}`` — карточка позиции;
* ``POST /api/materials/{id}/receipt`` — приход (остаток увеличивает сервер,
  положительность количества проверяет и клиент, и API).

Клиент не пересчитывает остатки и дефицит: ``isShortage`` и ``deficit``
приходят готовыми.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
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

from app.ui.pages.base import BasePage
from app.ui.theme import COLORS
from app.ui.widgets.badges import active_badge, shortage_badge
from app.ui.widgets.filters import FilterBar
from app.ui.widgets.forms import ErrorLabel
from app.ui.widgets.table import Column, DataTable
from app.utils.formatting import format_datetime, format_money, format_number


class MaterialsPage(BasePage):
    """Складской учёт: список, дефицит, приход."""

    title = "Материалы"
    subtitle = "Склад, остатки и дефицит"

    COLUMNS = [
        Column("sku", "Артикул", width=120),
        Column("name", "Наименование"),
        Column("unit", "Ед.", width=70),
        Column(
            "stock",
            "Остаток",
            width=104,
            align="right",
            formatter=lambda row: format_number(row.get("stock"), digits=2),
        ),
        Column(
            "minStock",
            "Минимум",
            width=104,
            align="right",
            formatter=lambda row: format_number(row.get("minStock"), digits=2),
        ),
        Column("isShortage", "Наличие", width=120, badge=shortage_badge),
        Column("location", "Место", width=140, formatter=lambda row: str(row.get("location") or "—")),
        Column(
            "price",
            "Цена",
            width=120,
            align="right",
            formatter=lambda row: format_money(row.get("price")),
        ),
        Column("isActive", "Статус", width=110, badge=active_badge),
    ]

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self._page = 1
        self._page_size = context.settings.page_size

        session = context.session
        self._can_write = bool(session and session.user.can_manage_materials)
        if self._can_write:
            self.add_action("Оформить приход", self.receipt_for_selected, primary=True)
        self.add_action("Обновить", self.refresh)

        self.filters = FilterBar()
        self.filters.add_search("Артикул, наименование или поставщик")
        self.filters.add_checkbox("includeInactive", "Показывать неактивные")
        self.filters.add_stretch()
        self.filters.add_button("Сбросить", self.filters.reset)
        self.filters.changed.connect(lambda: self.load(1))
        self.content_layout.addWidget(self.filters)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_list_tab(), "Склад")
        self.tabs.addTab(self._build_shortage_tab(), "Дефицит")
        self.tabs.currentChanged.connect(lambda _index: self.load_shortages())
        self.content_layout.addWidget(self.tabs, 1)

    # ------------------------------------------------------------------ вкладки
    def _build_list_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 14, 14, 14)

        self.table = DataTable(
            self.COLUMNS,
            page_size=self._page_size,
            empty_text="Материалы не найдены. Измените поиск.",
        )
        self.table.row_activated.connect(self.open_card)
        self.table.page_changed.connect(self.load)
        self.table.page_size_changed.connect(self._on_page_size_changed)
        layout.addWidget(self.table, 1)
        return container

    def _build_shortage_tab(self) -> QWidget:
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(8)

        hint = QLabel("Остаток не выше минимума (GET /api/materials/shortages)")
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(hint)

        self.shortage_table = DataTable(
            [
                Column("sku", "Артикул", width=120),
                Column("name", "Наименование"),
                Column("unit", "Ед.", width=70),
                Column(
                    "stock",
                    "Остаток",
                    width=104,
                    align="right",
                    formatter=lambda row: format_number(row.get("stock"), digits=2),
                ),
                Column(
                    "minStock",
                    "Минимум",
                    width=104,
                    align="right",
                    formatter=lambda row: format_number(row.get("minStock"), digits=2),
                ),
                Column(
                    "deficit",
                    "Дефицит",
                    width=110,
                    align="right",
                    formatter=lambda row: format_number(row.get("deficit"), digits=2),
                ),
                Column("location", "Место", width=160, formatter=lambda row: str(row.get("location") or "—")),
            ],
            paginated=False,
            empty_text="Дефицита нет: остатки выше минимума",
        )
        self.shortage_table.row_activated.connect(self.open_card)
        layout.addWidget(self.shortage_table, 1)
        return container

    # ------------------------------------------------------------------ данные
    def on_show(self) -> None:
        self.refresh()

    def refresh(self) -> None:
        """Перезагрузить склад и дефицит."""
        self.load(self._page)
        self.load_shortages()

    def load(self, page: int = 1) -> None:
        """Загрузить страницу склада."""
        self._page = max(int(page), 1)
        values = self.filters.values()
        self.table.set_loading(True, "Загрузка материалов…")
        self.ctx.run(
            "materials:list",
            self.ctx.api.materials,
            search=values.get("search"),
            include_inactive=bool(values.get("includeInactive")),
            page=self._page,
            page_size=self._page_size,
            on_success=self._on_loaded,
            on_done=lambda: self.table.set_loading(False),
            parent=self,
            component="materials",
        )

    def load_shortages(self) -> None:
        """Загрузить позиции дефицита."""
        self.shortage_table.set_loading(True, "Загрузка дефицита…")
        self.ctx.run(
            "materials:shortages",
            self.ctx.api.material_shortages,
            on_success=lambda items: self.shortage_table.set_rows(list(items or [])),
            on_done=lambda: self.shortage_table.set_loading(False),
            parent=self,
            component="materials",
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
        total = int(page.get("total") or 0)
        self.set_subtitle(f"Склад · позиций: {total}")

    def _on_page_size_changed(self, size: int) -> None:
        self._page_size = size
        self.load(1)

    # ------------------------------------------------------------------ действия
    def receipt_for_selected(self) -> None:
        """Приход по выбранной строке (или подсказка выбрать строку)."""
        active_table = self.shortage_table if self.tabs.currentIndex() == 1 else self.table
        row = active_table.selected_row() or self.table.selected_row() or self.shortage_table.selected_row()
        if row is None:
            self.ctx.notify("Выберите материал в таблице, чтобы оформить приход", "warning")
            return
        self.open_receipt(row)

    def open_receipt(self, row: dict[str, Any]) -> None:
        """Открыть форму прихода для материала."""
        material_id = row.get("id")
        if material_id is None:
            return
        dialog = ReceiptDialog(self, row)
        if dialog.exec() != QDialog.DialogCode.Accepted or dialog.payload is None:
            return
        self.ctx.submit_mutation(
            self,
            method="POST",
            path=f"/materials/{int(material_id)}/receipt",
            payload=dialog.payload,
            label=f"Приход: {row.get('name') or material_id}",
            on_success=lambda _result: self.refresh(),
        )

    def open_card(self, row: dict[str, Any]) -> None:
        """Открыть карточку материала."""
        material_id = row.get("id")
        if material_id is None:
            return
        MaterialCardDialog(self.ctx, int(material_id), self).exec()
        self.refresh()


class ReceiptDialog(QDialog):
    """Приход материала на склад."""

    def __init__(self, parent: QWidget, material: dict[str, Any]) -> None:
        super().__init__(parent)
        self.setWindowTitle("Приход материала")
        self.setModal(True)
        self.setMinimumWidth(480)
        self.payload: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)

        heading = QLabel(str(material.get("name") or "Материал"))
        heading.setStyleSheet("font-size: 13pt; font-weight: 700;")
        layout.addWidget(heading)

        hint = QLabel(
            f"Артикул {material.get('sku') or '—'} · остаток "
            f"{format_number(material.get('stock'), digits=2)} {material.get('unit') or ''}. "
            "Новый остаток рассчитывает сервер."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(hint)

        form = QFormLayout()
        form.setVerticalSpacing(9)
        self.quantity = QDoubleSpinBox()
        self.quantity.setDecimals(3)
        self.quantity.setMinimum(0.001)
        self.quantity.setMaximum(1_000_000)
        self.quantity.setValue(1)
        self.quantity.setSuffix(f" {material.get('unit') or 'ед.'}")
        form.addRow("Количество", self.quantity)

        self.comment = QLineEdit()
        self.comment.setMaxLength(300)
        self.comment.setPlaceholderText("Например, накладная № 145 (необязательно)")
        form.addRow("Комментарий", self.comment)
        layout.addLayout(form)

        self.error_label = ErrorLabel()
        layout.addWidget(self.error_label)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        cancel = QPushButton("Отмена")
        cancel.setObjectName("SecondaryButton")
        cancel.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        submit = QPushButton("Оформить приход")
        submit.setObjectName("PrimaryButton")
        submit.setCursor(Qt.CursorShape.PointingHandCursor)
        submit.clicked.connect(self._accept)
        buttons.addWidget(submit)
        layout.addLayout(buttons)

    def _accept(self) -> None:
        quantity = round(self.quantity.value(), 3)
        if quantity <= 0:
            self.error_label.show_message("Количество должно быть больше нуля")
            return
        self.payload = {"quantity": quantity, "comment": self.comment.text().strip() or None}
        self.accept()


class MaterialCardDialog(QDialog):
    """Карточка складской позиции."""

    def __init__(self, context, material_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self.material_id = material_id
        self.setWindowTitle("Карточка материала")
        self.setModal(True)
        self.setMinimumSize(640, 480)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(12)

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

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("Закрыть")
        close.setObjectName("PrimaryButton")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        outer.addLayout(buttons)

        self.ctx.run(
            f"material-card:{material_id}",
            self.ctx.api.material_detail,
            material_id,
            on_success=self._on_loaded,
            parent=self,
            component="materials",
        )

    def _on_loaded(self, item: dict[str, Any]) -> None:
        self._title.setText(str(item.get("name") or "Материал"))
        fields: list[tuple[str, str]] = [
            ("Артикул", str(item.get("sku") or "—")),
            ("Наименование", str(item.get("name") or "—")),
            ("Единица", str(item.get("unit") or "—")),
            ("Остаток", format_number(item.get("stock"), digits=2)),
            ("Минимум", format_number(item.get("minStock"), digits=2)),
            ("Дефицит", "да" if item.get("isShortage") else "нет"),
            ("Место хранения", str(item.get("location") or "—")),
            ("Цена", format_money(item.get("price"))),
            ("Поставщик", str(item.get("supplier") or "—")),
            ("Списано всего", format_number(item.get("totalWrittenOff"), digits=2)),
            ("Активен", "да" if item.get("isActive", True) else "нет"),
            ("Создан", format_datetime(item.get("createdAt"))),
            ("Обновлён", format_datetime(item.get("updatedAt"))),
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


__all__ = ["MaterialCardDialog", "MaterialsPage", "ReceiptDialog"]
