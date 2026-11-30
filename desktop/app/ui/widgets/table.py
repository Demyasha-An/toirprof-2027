"""Таблица данных: модель, бейджи, сортировка по колонкам, пагинация.

Таблица серверная: страницу и фильтры задаёт API (``page``/``pageSize``).
Сортировка по клику на заголовок применяется к текущей странице — серверная
сортировка доступна там, где её поддерживает контракт (``/api/work-orders``).
Это осознанное ограничение: клиент не должен подменять серверные выборки.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from PySide6.QtCore import QAbstractTableModel, QModelIndex, QRect, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from app.ui.constants import PAGE_SIZES
from app.ui.theme import COLORS
from app.ui.widgets.busy import BusyIndicator

BadgeRole = Qt.ItemDataRole.UserRole + 1
RawRole = Qt.ItemDataRole.UserRole + 2


@dataclass
class Badge:
    """Цветная плашка в ячейке."""

    text: str
    foreground: str
    background: str


@dataclass
class Column:
    """Описание колонки таблицы.

    Args:
        key: ключ поля в словаре строки.
        title: заголовок.
        width: фиксированная ширина (``None`` — колонка растягивается).
        align: ``left`` | ``center`` | ``right``.
        formatter: функция «строка → текст».
        badge: функция «строка → Badge» для цветной плашки.
        sort_key: ключ сортировки (по умолчанию — отображаемый текст).
    """

    key: str
    title: str
    width: int | None = None
    align: str = "left"
    formatter: Callable[[dict[str, Any]], str] | None = None
    badge: Callable[[dict[str, Any]], Badge | None] | None = None
    sort_key: Callable[[dict[str, Any]], Any] | None = None
    color: str | None = None


def _alignment(name: str) -> Qt.AlignmentFlag:
    return {
        "left": Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
        "center": Qt.AlignmentFlag.AlignCenter,
        "right": Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
    }.get(name, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)


class TableModel(QAbstractTableModel):
    """Модель таблицы поверх списка словарей."""

    def __init__(self, columns: list[Column], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._columns = columns
        self._rows: list[dict[str, Any]] = []

    # ------------------------------------------------------------------ Qt API
    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802, B008 - Qt API
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent: QModelIndex = QModelIndex()) -> int:  # noqa: N802, B008 - Qt API
        return 0 if parent.isValid() else len(self._columns)

    def headerData(  # noqa: N802 - Qt API
        self,
        section: int,
        orientation: Qt.Orientation,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if role != Qt.ItemDataRole.DisplayRole:
            return None
        if orientation == Qt.Orientation.Horizontal and 0 <= section < len(self._columns):
            return self._columns[section].title
        if orientation == Qt.Orientation.Vertical:
            return section + 1
        return None

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        column = self._columns[index.column()]

        if role == Qt.ItemDataRole.DisplayRole:
            if column.formatter is not None:
                return column.formatter(row)
            value = row.get(column.key)
            return "" if value is None else str(value)

        if role == Qt.ItemDataRole.TextAlignmentRole:
            return _alignment(column.align)

        if role == BadgeRole and column.badge is not None:
            return column.badge(row)

        if role == Qt.ItemDataRole.ForegroundRole and column.color:
            return QColor(column.color)

        if role == Qt.ItemDataRole.BackgroundRole:
            background = row.get("_row_bg")
            return QColor(background) if background else None

        if role == RawRole:
            return row.get(column.key)

        if role == Qt.ItemDataRole.ToolTipRole:
            if column.badge is not None:
                badge = column.badge(row)
                return badge.text if badge else None
            value = row.get(column.key)
            return str(value) if value not in (None, "") else None

        return None

    def sort(self, column: int, order: Qt.SortOrder = Qt.SortOrder.AscendingOrder) -> None:
        """Отсортировать строки текущей страницы по колонке."""
        if not (0 <= column < len(self._columns)):
            return
        spec = self._columns[column]

        def key(row: dict[str, Any]) -> Any:
            if spec.sort_key is not None:
                return spec.sort_key(row)
            if spec.badge is not None:
                badge = spec.badge(row)
                return (badge.text if badge else "").lower()
            value = row.get(spec.key)
            if value is None:
                return ""
            if isinstance(value, (int, float)):
                return value
            return str(value).lower()

        self.layoutAboutToBeChanged.emit()
        try:
            self._rows.sort(key=key, reverse=order == Qt.SortOrder.DescendingOrder)
        except TypeError:
            self._rows.sort(key=lambda row: str(key(row)), reverse=order == Qt.SortOrder.DescendingOrder)
        self.layoutChanged.emit()

    # ------------------------------------------------------------------ API
    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        """Заменить содержимое таблицы."""
        self.beginResetModel()
        self._rows = list(rows or [])
        self.endResetModel()

    def row_at(self, row_index: int) -> dict[str, Any] | None:
        """Строка по номеру (для обработки клика)."""
        if 0 <= row_index < len(self._rows):
            return self._rows[row_index]
        return None

    def rows(self) -> list[dict[str, Any]]:
        """Копия строк."""
        return list(self._rows)


class PillDelegate(QStyledItemDelegate):
    """Рисует значение ячейки цветной плашкой со скруглением."""

    def paint(self, painter: QPainter, option, index: QModelIndex) -> None:  # noqa: D401
        badge = index.data(BadgeRole)
        if not isinstance(badge, Badge):
            super().paint(painter, option, index)
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if option.state & QStyle.StateFlag.State_Selected:
            painter.fillRect(option.rect, QColor(COLORS["primary_soft"]))

        font = QFont(option.font)
        font.setPointSizeF(max(option.font.pointSizeF() - 0.5, 7.0))
        font.setBold(True)
        painter.setFont(font)
        metrics = painter.fontMetrics()

        text = metrics.elidedText(badge.text, Qt.TextElideMode.ElideRight, max(option.rect.width() - 26, 20))
        text_width = metrics.horizontalAdvance(text)
        pill_width = min(text_width + 18, option.rect.width() - 12)
        pill_height = min(metrics.height() + 6, option.rect.height() - 8)
        pill = QRect(
            option.rect.left() + 6,
            option.rect.center().y() - pill_height // 2,
            max(pill_width, 28),
            max(pill_height, 18),
        )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(badge.background))
        painter.drawRoundedRect(pill, pill_height / 2, pill_height / 2)

        painter.setPen(QPen(QColor(badge.foreground)))
        painter.drawText(pill, Qt.AlignmentFlag.AlignCenter, text)
        painter.restore()


class PageBar(QWidget):
    """Панель пагинации: размер страницы 25/50/100 и переходы."""

    page_changed = Signal(int)
    page_size_changed = Signal(int)

    def __init__(self, page_size: int = 25, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._page = 1
        self._page_size = page_size
        self._total = 0
        self._total_pages = 1

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        size_label = QLabel("Строк на странице:")
        size_label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt; background: transparent;")
        layout.addWidget(size_label)

        self._size_combo = QComboBox()
        self._size_combo.setFixedWidth(76)
        for size in PAGE_SIZES:
            self._size_combo.addItem(str(size), size)
        index = self._size_combo.findData(page_size)
        self._size_combo.setCurrentIndex(index if index >= 0 else 0)
        self._size_combo.currentIndexChanged.connect(self._on_size_changed)
        layout.addWidget(self._size_combo)

        layout.addStretch(1)

        self._range_label = QLabel("0–0 из 0")
        self._range_label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt; background: transparent;")
        layout.addWidget(self._range_label)

        self._prev = QPushButton("‹ Назад")
        self._prev.setObjectName("SecondaryButton")
        self._prev.setCursor(Qt.CursorShape.PointingHandCursor)
        self._prev.clicked.connect(lambda: self._goto(self._page - 1))
        layout.addWidget(self._prev)

        self._next = QPushButton("Вперёд ›")
        self._next.setObjectName("SecondaryButton")
        self._next.setCursor(Qt.CursorShape.PointingHandCursor)
        self._next.clicked.connect(lambda: self._goto(self._page + 1))
        layout.addWidget(self._next)

    # ------------------------------------------------------------------ API
    def set_state(self, *, page: int, page_size: int, total: int) -> None:
        """Обновить состояние пагинации из ответа сервера."""
        self._page = max(int(page), 1)
        self._page_size = max(int(page_size), 1)
        self._total = max(int(total), 0)
        self._total_pages = max((self._total + self._page_size - 1) // self._page_size, 1)

        if self._total == 0:
            self._range_label.setText("0 записей")
        else:
            first = (self._page - 1) * self._page_size + 1
            last = min(self._page * self._page_size, self._total)
            self._range_label.setText(f"{first}–{last} из {self._total}")

        self._prev.setEnabled(self._page > 1)
        self._next.setEnabled(self._page < self._total_pages)
        if self._size_combo.currentData() != self._page_size:
            self._size_combo.blockSignals(True)
            index = self._size_combo.findData(self._page_size)
            if index >= 0:
                self._size_combo.setCurrentIndex(index)
            self._size_combo.blockSignals(False)

    def _goto(self, page: int) -> None:
        if 1 <= page <= self._total_pages and page != self._page:
            self.page_changed.emit(page)

    def _on_size_changed(self) -> None:
        size = int(self._size_combo.currentData() or self._page_size)
        if size != self._page_size:
            self.page_size_changed.emit(size)


class DataTable(QWidget):
    """Таблица с сортировкой, состоянием загрузки и пагинацией."""

    row_activated = Signal(dict)
    cell_clicked = Signal(dict, int)
    page_changed = Signal(int)
    page_size_changed = Signal(int)

    def __init__(
        self,
        columns: list[Column],
        *,
        page_size: int = 25,
        paginated: bool = True,
        empty_text: str = "Данных нет",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._columns = columns
        self._paginated = paginated
        self._empty_text = empty_text

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._busy = BusyIndicator("Загрузка данных…")
        layout.addWidget(self._busy)

        self.model = TableModel(columns, self)
        self.view = QTableView()
        self.view.setModel(self.model)
        self.view.setSortingEnabled(True)
        self.view.setAlternatingRowColors(True)
        self.view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.view.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.view.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.view.setShowGrid(False)
        self.view.verticalHeader().setVisible(False)
        self.view.verticalHeader().setDefaultSectionSize(38)
        self.view.horizontalHeader().setHighlightSections(False)
        self.view.horizontalHeader().setSortIndicatorShown(True)
        self.view.setWordWrap(False)
        self.view.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.view.doubleClicked.connect(self._on_double_click)
        self.view.clicked.connect(self._on_click)

        header = self.view.horizontalHeader()
        for index, column in enumerate(columns):
            if column.width:
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Fixed)
                self.view.setColumnWidth(index, column.width)
            else:
                header.setSectionResizeMode(index, QHeaderView.ResizeMode.Stretch)
            if column.badge is not None:
                self.view.setItemDelegateForColumn(index, PillDelegate(self.view))

        self._empty_label = QLabel(empty_text)
        self._empty_label.setObjectName("EmptyState")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setWordWrap(True)

        self._stack = QStackedWidget()
        self._stack.addWidget(self.view)
        self._stack.addWidget(self._empty_label)
        layout.addWidget(self._stack, 1)

        self.pagebar = PageBar(page_size)
        self.pagebar.setVisible(paginated)
        self.pagebar.page_changed.connect(self.page_changed)
        self.pagebar.page_size_changed.connect(self.page_size_changed)
        layout.addWidget(self.pagebar)

    # ------------------------------------------------------------------ API
    def set_rows(self, rows: list[dict[str, Any]]) -> None:
        """Показать строки; пустой список — состояние «данных нет»."""
        self.model.set_rows(rows)
        self._stack.setCurrentWidget(self.view if rows else self._empty_label)
        self._empty_label.setText(self._empty_text)

    def set_page_state(self, *, page: int, page_size: int, total: int) -> None:
        """Передать серверную пагинацию в панель."""
        self.pagebar.set_state(page=page, page_size=page_size, total=total)

    def set_loading(self, loading: bool, text: str | None = None) -> None:
        """Включить/выключить индикатор загрузки."""
        if loading:
            self._busy.start(text or "Загрузка данных…")
        else:
            self._busy.stop()

    def set_empty_text(self, text: str) -> None:
        """Изменить текст пустого состояния."""
        self._empty_text = text
        self._empty_label.setText(text)

    def selected_row(self) -> dict[str, Any] | None:
        """Выбранная строка или ``None``."""
        indexes = self.view.selectionModel().selectedRows() if self.view.selectionModel() else []
        if not indexes:
            return None
        return self.model.row_at(indexes[0].row())

    def _on_double_click(self, index: QModelIndex) -> None:
        row = self.model.row_at(index.row())
        if row is not None:
            self.row_activated.emit(row)

    def _on_click(self, index: QModelIndex) -> None:
        row = self.model.row_at(index.row())
        if row is not None:
            self.cell_clicked.emit(row, index.column())
