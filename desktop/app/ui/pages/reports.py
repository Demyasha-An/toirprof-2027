"""Экран «Отчёты»: каталог, экспорт PDF/XLSX и скачивание по ссылке.

REST API:

* ``GET /api/reports`` — каталог типов (код, название, формат, параметры);
* ``POST /api/reports/export`` — сформировать отчёт, вернуть временную ссылку;
* ``GET /api/reports/download/{token}`` — отдать файл, пока не истёк TTL.

Ссылка живёт ограниченное время (``ttlSeconds`` из ответа), поэтому экспорт и
скачивание выполняются одной фоновой задачей сразу после формирования.
Файл сохраняется туда, куда указал пользователь; содержимое отчёта
формирует сервер.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.api_client import ApiError
from app.ui.pages.base import BasePage
from app.ui.theme import COLORS
from app.ui.widgets.busy import BusyIndicator
from app.ui.widgets.forms import ErrorLabel
from app.ui.widgets.table import Column, DataTable
from app.utils.formatting import format_date, format_datetime
from app.utils.validators import validate_date_order


class ReportsPage(BasePage):
    """Каталог отчётов и экспорт с немедленным скачиванием."""

    title = "Отчёты"
    subtitle = "Выгрузка отчётов по обслуживанию и ремонту"

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self._types: list[dict[str, Any]] = []
        self._workshops_loaded = False
        self._history: list[dict[str, Any]] = []

        self.add_action("Обновить каталог", self.refresh)

        self._build_catalog()
        self._build_export()
        self._build_history()

    # ------------------------------------------------------------------ построение
    def _build_catalog(self) -> None:
        caption = QLabel("Доступные отчёты")
        caption.setObjectName("SectionTitle")
        self.content_layout.addWidget(caption)

        self.catalog_table = DataTable(
            [
                Column("code", "Код", width=170),
                Column("title", "Название", width=240),
                Column("description", "Состав"),
                Column("format", "Формат", width=90, align="center"),
                Column(
                    "params",
                    "Параметры",
                    width=230,
                    formatter=lambda row: ", ".join(
                        str(item.get("name")) for item in row.get("params") or []
                    )
                    or "—",
                ),
            ],
            paginated=False,
            empty_text="Каталог отчётов пуст",
        )
        self.catalog_table.setMaximumHeight(210)
        self.content_layout.addWidget(self.catalog_table)

    def _build_export(self) -> None:
        frame = QFrame()
        frame.setObjectName("Card")
        frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        caption = QLabel("Сформировать отчёт")
        caption.setObjectName("SectionTitle")
        layout.addWidget(caption)

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel("Тип отчёта"), 0, 0)
        self.type_combo = QComboBox()
        self.type_combo.setMinimumWidth(320)
        grid.addWidget(self.type_combo, 0, 1, 1, 3)

        grid.addWidget(QLabel("Период с"), 1, 0)
        self.date_from = QDateEdit()
        self.date_from.setCalendarPopup(True)
        self.date_from.setDisplayFormat("dd.MM.yyyy")
        today = date.today()
        self.date_from.setDate(QDate(today.year, today.month, 1))
        grid.addWidget(self.date_from, 1, 1)

        grid.addWidget(QLabel("по"), 1, 2)
        self.date_to = QDateEdit()
        self.date_to.setCalendarPopup(True)
        self.date_to.setDisplayFormat("dd.MM.yyyy")
        self.date_to.setDate(QDate(today.year, today.month, today.day))
        grid.addWidget(self.date_to, 1, 3)

        grid.addWidget(QLabel("Цех"), 2, 0)
        self.workshop_combo = QComboBox()
        self.workshop_combo.addItem("Все цеха", None)
        grid.addWidget(self.workshop_combo, 2, 1)
        grid.setColumnStretch(4, 1)
        layout.addLayout(grid)

        hint = QLabel(
            "Файл формируется на сервере, ссылка живёт ограниченное время "
            "(поле «ttlSeconds»). Клиент скачивает файл сразу после формирования."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        layout.addWidget(hint)

        self.error_label = ErrorLabel()
        self.error_label.setParent(frame)
        layout.addWidget(self.error_label)

        actions = QHBoxLayout()
        self.busy = BusyIndicator("Формирование отчёта…")
        actions.addWidget(self.busy)
        actions.addStretch(1)
        self.export_button = QPushButton("Сформировать и скачать…")
        self.export_button.setObjectName("PrimaryButton")
        self.export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.export_button.clicked.connect(self.export)
        actions.addWidget(self.export_button)
        layout.addLayout(actions)

        self.content_layout.addWidget(frame)

    def _build_history(self) -> None:
        caption = QLabel("Сформированные в этом сеансе")
        caption.setObjectName("SectionTitle")
        self.content_layout.addWidget(caption)

        self.history_table = DataTable(
            [
                Column(
                    "createdAt",
                    "Когда",
                    width=150,
                    formatter=lambda row: format_datetime(row.get("createdAt")),
                ),
                Column("title", "Отчёт", width=230),
                Column("period", "Период", width=190),
                Column("fileName", "Файл"),
                Column("size", "Размер", width=110, align="right"),
                Column("status", "Статус", width=150),
            ],
            paginated=False,
            empty_text="Отчёты ещё не формировались",
        )
        self.content_layout.addWidget(self.history_table, 1)

    # ------------------------------------------------------------------ данные
    def on_show(self) -> None:
        if not self._workshops_loaded:
            self._load_workshops()
        self.refresh()

    def refresh(self) -> None:
        """Обновить каталог отчётов (типы формирует API)."""
        self.catalog_table.set_loading(True, "Загрузка каталога…")
        self.ctx.run(
            "reports:catalog",
            self.ctx.api.report_types,
            on_success=self._on_catalog,
            on_done=lambda: self.catalog_table.set_loading(False),
            parent=self,
            component="reports",
        )

    def _on_catalog(self, types: list[dict[str, Any]]) -> None:
        self._types = list(types or [])
        self.catalog_table.set_rows(self._types)
        current = self.type_combo.currentData()
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        for item in self._types:
            label = f"{item.get('title') or item.get('code')} ({item.get('format') or '—'})"
            self.type_combo.addItem(label, item.get("code"))
        index = self.type_combo.findData(current)
        self.type_combo.setCurrentIndex(index if index >= 0 else 0)
        self.type_combo.blockSignals(False)
        self.set_subtitle(f"Отчёты · доступно типов: {len(self._types)}")

    def _load_workshops(self) -> None:
        self._workshops_loaded = True

        def success(workshops: list[dict[str, Any]]) -> None:
            current = self.workshop_combo.currentData()
            self.workshop_combo.blockSignals(True)
            self.workshop_combo.clear()
            self.workshop_combo.addItem("Все цеха", None)
            for workshop in workshops or []:
                self.workshop_combo.addItem(
                    str(workshop.get("name") or workshop.get("code") or "Цех"),
                    workshop.get("id"),
                )
            index = self.workshop_combo.findData(current)
            self.workshop_combo.setCurrentIndex(index if index >= 0 else 0)
            self.workshop_combo.blockSignals(False)

        self.ctx.run(
            "reports:workshops",
            self.ctx.api.workshops,
            on_success=success,
            parent=self,
            component="reports",
            retry_on_error=False,
        )

    # ------------------------------------------------------------------ экспорт
    def export(self) -> None:
        """Проверить период, выбрать файл и запустить формирование."""
        report_type = self.type_combo.currentData()
        if not report_type:
            self.error_label.show_message("Выберите тип отчёта")
            return

        date_from = self.date_from.date().toString("yyyy-MM-dd")
        date_to = self.date_to.date().toString("yyyy-MM-dd")
        date_error = validate_date_order(date_from, date_to, label="Дата окончания")
        if date_error:
            self.error_label.show_message(date_error)
            return
        self.error_label.show_message("")

        selected = next((item for item in self._types if item.get("code") == report_type), {})
        file_format = str(selected.get("format") or "pdf")
        default_name = f"{report_type}_{date_from}_{date_to}.{file_format}"
        target_text, _filter = QFileDialog.getSaveFileName(
            self,
            "Сохранить отчёт",
            str(Path.home() / default_name),
            f"Отчёт (*.{file_format})",
        )
        if not target_text:
            return

        self.busy.start("Формирование отчёта…")
        self.export_button.setEnabled(False)
        self.ctx.run(
            "reports:export",
            self._export_and_download,
            report_type=report_type,
            date_from=date_from,
            date_to=date_to,
            workshop_id=self.workshop_combo.currentData(),
            target=Path(target_text),
            title=str(selected.get("title") or report_type),
            on_success=self._on_exported,
            on_done=self._on_export_done,
            parent=self,
            component="reports",
        )

    def _export_and_download(
        self,
        *,
        report_type: str,
        date_from: str,
        date_to: str,
        workshop_id: int | None,
        target: Path,
        title: str,
    ) -> dict[str, Any]:
        """Сформировать отчёт и сразу скачать его (одна фоновая задача)."""
        link = self.ctx.api.export_report(
            report_type=report_type,
            date_from=date_from,
            date_to=date_to,
            workshop_id=workshop_id,
        )
        token = str(link.get("token") or "")
        if not token:
            raise ApiError("Сервер не вернул ссылку на отчёт", kind="server")
        path = self.ctx.api.download_report(token, target)
        return {
            "title": title,
            "period": f"{format_date(date_from)} — {format_date(date_to)}",
            "fileName": path.name,
            "path": str(path),
            "size": self._format_size(link.get("sizeBytes")),
            "status": "Скачан",
        }

    @staticmethod
    def _format_size(value: Any) -> str:
        try:
            size = int(value or 0)
        except (TypeError, ValueError):
            return "—"
        if size <= 0:
            return "—"
        if size < 1024:
            return f"{size} Б"
        if size < 1024 * 1024:
            return f"{size / 1024:.1f} КБ".replace(".", ",")
        return f"{size / (1024 * 1024):.1f} МБ".replace(".", ",")

    def _on_exported(self, result: dict[str, Any]) -> None:
        from datetime import datetime

        row = dict(result)
        row["createdAt"] = datetime.now().isoformat(timespec="seconds")
        self._history.insert(0, row)
        self.history_table.set_rows(self._history)
        self.ctx.notify(f"Отчёт сохранён: {result.get('fileName')}", "success")

    def _on_export_done(self) -> None:
        self.busy.stop()
        self.export_button.setEnabled(True)


__all__ = ["ReportsPage"]
