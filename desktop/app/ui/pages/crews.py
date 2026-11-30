"""Экран «Бригады»: список, состав и загрузка.

Источник данных — REST API:

* ``GET /api/crews`` — постраничный список с фильтром по цеху и поиском;
* ``GET /api/crews/{id}`` — карточка: участники, активные заявки, загрузка,
  рейтинг (все значения считает сервер);
* ``POST /api/crews/{id}/members`` и ``DELETE /api/crews/{id}/members/{userId}``
  — изменение состава (только admin, проверяет RBAC API).
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.core.session import ROLE_LABELS
from app.ui.pages.base import BasePage
from app.ui.theme import COLORS
from app.ui.widgets.badges import active_badge
from app.ui.widgets.error_dialog import show_confirm
from app.ui.widgets.filters import FilterBar
from app.ui.widgets.forms import ErrorLabel
from app.ui.widgets.table import Column, DataTable
from app.utils.formatting import format_date, format_hours, format_percent


def _role_label(row: dict[str, Any]) -> str:
    """Роль участника по-русски (значение приходит кодом из API)."""
    code = str(row.get("role") or "")
    return ROLE_LABELS.get(code, code or "—")


class CrewsPage(BasePage):
    """Список ремонтных бригад и их загрузка."""

    title = "Бригады"
    subtitle = "Состав бригад, специализация и загрузка"

    COLUMNS = [
        Column("code", "Код", width=100),
        Column("name", "Наименование"),
        Column(
            "specialty",
            "Специализация",
            width=190,
            formatter=lambda row: str(row.get("specialty") or "—"),
        ),
        Column(
            "workshopName",
            "Цех",
            width=190,
            formatter=lambda row: str(row.get("workshopName") or "—"),
        ),
        Column(
            "memberCount",
            "В составе",
            width=110,
            align="center",
            formatter=lambda row: str(row.get("memberCount") or 0),
        ),
        Column("isActive", "Статус", width=112, badge=active_badge),
    ]

    def __init__(self, context, parent: QWidget | None = None) -> None:
        super().__init__(context, parent)
        self._page = 1
        self._page_size = context.settings.page_size
        self._workshops_loaded = False

        self.add_action("Обновить", self.refresh)

        self.filters = FilterBar()
        self.filters.add_search("Код, наименование или специализация")
        self.filters.add_combo("workshopId", "Цех:", [("Все цеха", None)], width=200)
        self.filters.add_checkbox("includeInactive", "Показывать неактивные")
        self.filters.add_stretch()
        self.filters.add_button("Сбросить", self.filters.reset)
        self.filters.changed.connect(lambda: self.load(1))
        self.content_layout.addWidget(self.filters)

        self.table = DataTable(
            self.COLUMNS,
            page_size=self._page_size,
            empty_text="Бригад не найдено. Измените фильтры.",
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
        """Перезагрузить список бригад."""
        self.load(self._page)

    def _load_workshops(self) -> None:
        self._workshops_loaded = True

        def success(workshops: list[dict[str, Any]]) -> None:
            options: list[tuple[str, Any]] = [("Все цеха", None)]
            for workshop in workshops or []:
                options.append((str(workshop.get("name") or workshop.get("code") or "Цех"), workshop.get("id")))
            self.filters.set_combo_items("workshopId", options)

        self.ctx.run(
            "crews:workshops",
            self.ctx.api.workshops,
            on_success=success,
            parent=self,
            component="crews",
            retry_on_error=False,
        )

    def load(self, page: int = 1) -> None:
        """Загрузить страницу списка бригад."""
        self._page = max(int(page), 1)
        values = self.filters.values()
        self.table.set_loading(True, "Загрузка бригад…")
        self.ctx.run(
            "crews:list",
            self.ctx.api.crews,
            workshop_id=values.get("workshopId"),
            search=values.get("search"),
            include_inactive=bool(values.get("includeInactive")),
            page=self._page,
            page_size=self._page_size,
            on_success=self._on_loaded,
            on_done=lambda: self.table.set_loading(False),
            parent=self,
            component="crews",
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
        active = sum(1 for crew in items if crew.get("isActive", True))
        self.set_subtitle(
            f"Бригады · всего: {int(page.get('total') or 0)} · активных на странице: {active}"
        )

    def _on_page_size_changed(self, size: int) -> None:
        self._page_size = size
        self.load(1)

    # ------------------------------------------------------------------ карточка
    def open_card(self, row: dict[str, Any]) -> None:
        """Открыть карточку бригады."""
        crew_id = row.get("id")
        if crew_id is None:
            return
        dialog = CrewCardDialog(self.ctx, int(crew_id), self)
        dialog.exec()
        if dialog.changed:
            self.refresh()


class AddMemberDialog(QDialog):
    """Добавление пользователя в бригаду."""

    def __init__(
        self,
        parent: QWidget,
        users: list[dict[str, Any]],
        *,
        existing_ids: set[int],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Добавить участника")
        self.setModal(True)
        self.setMinimumWidth(460)
        self.payload: dict[str, Any] | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 18)
        layout.setSpacing(12)

        heading = QLabel("Участник бригады")
        heading.setStyleSheet("font-size: 13pt; font-weight: 700;")
        layout.addWidget(heading)

        form = QFormLayout()
        self.combo = QComboBox()
        for item in users:
            if item.get("id") in existing_ids:
                continue
            self.combo.addItem(str(item.get("label") or item.get("id")), item.get("id"))
        form.addRow("Пользователь", self.combo)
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
        submit = QPushButton("Добавить")
        submit.setObjectName("PrimaryButton")
        submit.setCursor(Qt.CursorShape.PointingHandCursor)
        submit.clicked.connect(self._accept)
        buttons.addWidget(submit)
        layout.addLayout(buttons)

        if self.combo.count() == 0:
            self.error_label.show_message("Все доступные пользователи уже в бригаде")

    def _accept(self) -> None:
        user_id = self.combo.currentData()
        if user_id is None:
            self.error_label.show_message("Выберите пользователя")
            return
        self.payload = {"userId": user_id}
        self.accept()


class CrewCardDialog(QDialog):
    """Карточка бригады: загрузка, состав, изменение участников."""

    def __init__(self, context, crew_id: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self.crew_id = crew_id
        self.changed = False
        self._crew: dict[str, Any] = {}

        self.setWindowTitle("Карточка бригады")
        self.setModal(True)
        self.setMinimumSize(900, 640)

        session = context.session
        self._can_manage = bool(session and session.user.can_manage_crews)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(12)

        self._crumbs = QLabel("Бригады › Карточка")
        self._crumbs.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        outer.addWidget(self._crumbs)

        self._title = QLabel("Загрузка…")
        self._title.setStyleSheet("font-size: 15pt; font-weight: 700;")
        outer.addWidget(self._title)

        body = QHBoxLayout()
        body.setSpacing(14)

        info_frame = QFrame()
        info_frame.setObjectName("Card")
        info_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        info_layout = QVBoxLayout(info_frame)
        info_layout.setContentsMargins(16, 14, 16, 14)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        info_body = QWidget()
        self._grid = QGridLayout(info_body)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(16)
        self._grid.setVerticalSpacing(8)
        self._grid.setColumnStretch(1, 1)
        scroll.setWidget(info_body)
        info_layout.addWidget(scroll, 1)
        body.addWidget(info_frame, 2)

        members_frame = QFrame()
        members_frame.setObjectName("Card")
        members_frame.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        members_layout = QVBoxLayout(members_frame)
        members_layout.setContentsMargins(16, 14, 16, 14)
        members_layout.setSpacing(8)

        members_header = QHBoxLayout()
        members_title = QLabel("Состав бригады")
        members_title.setObjectName("SectionTitle")
        members_header.addWidget(members_title)
        members_header.addStretch(1)
        self.add_button = QPushButton("Добавить")
        self.add_button.setObjectName("SecondaryButton")
        self.add_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_button.setEnabled(self._can_manage)
        self.add_button.clicked.connect(self.add_member)
        members_header.addWidget(self.add_button)
        members_layout.addLayout(members_header)

        self.members_table = DataTable(
            [
                Column("fullName", "ФИО"),
                Column("role", "Роль", width=150, formatter=_role_label),
                Column(
                    "joinedAt",
                    "В бригаде с",
                    width=118,
                    align="center",
                    formatter=lambda row: format_date(row.get("joinedAt")),
                ),
                Column(
                    "remove",
                    "",
                    width=102,
                    align="center",
                    formatter=lambda _row: "Исключить" if self._can_manage else "—",
                ),
            ],
            paginated=False,
            empty_text="В бригаде нет участников",
        )
        self.members_table.cell_clicked.connect(self._on_member_cell)
        members_layout.addWidget(self.members_table, 1)
        body.addWidget(members_frame, 3)

        outer.addLayout(body, 1)

        buttons = QHBoxLayout()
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

    # ------------------------------------------------------------------ данные
    def reload(self) -> None:
        """Запросить карточку бригады."""
        self.ctx.run(
            f"crew-card:{self.crew_id}",
            self.ctx.api.crew_detail,
            self.crew_id,
            on_success=self._on_loaded,
            parent=self,
            component="crews",
        )

    def _on_loaded(self, crew: dict[str, Any]) -> None:
        self._crew = crew or {}
        title = str(crew.get("name") or "Бригада")
        self._title.setText(f"{crew.get('code') or ''} · {title}".strip(" ·"))
        self._crumbs.setText(f"Бригады › {crew.get('code') or title}")
        self._fill(crew)
        self.members_table.set_rows(list(crew.get("members") or []))

    def _fill(self, crew: dict[str, Any]) -> None:
        while self._grid.count():
            entry = self._grid.takeAt(0)
            widget = entry.widget()
            if widget is not None:
                widget.deleteLater()

        rating = crew.get("rating")
        fields: list[tuple[str, str]] = [
            ("Код", str(crew.get("code") or "—")),
            ("Наименование", str(crew.get("name") or "—")),
            ("Специализация", str(crew.get("specialty") or "—")),
            ("Цех", str(crew.get("workshopName") or "—")),
            ("Активна", "да" if crew.get("isActive", True) else "нет"),
            ("Участников", str(crew.get("memberCount") or len(crew.get("members") or []))),
            ("Активные заявки", str(crew.get("activeOrders") or 0)),
            ("Из них в работе", str(crew.get("inProgressOrders") or 0)),
            ("Выполнено заявок", str(crew.get("completedOrders") or 0)),
            ("Суммарный простой", format_hours(crew.get("totalDowntimeHours"))),
            ("Загрузка (сервер)", format_percent(crew.get("workloadPercent"))),
            ("Рейтинг", f"{float(rating):.1f} / 5" if rating is not None else "—"),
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

    # ------------------------------------------------------------------ участники
    def add_member(self) -> None:
        """Добавить пользователя в бригаду (admin)."""
        existing = {int(member.get("userId")) for member in self._crew.get("members") or [] if member.get("userId")}

        def users_loaded(users: list[dict[str, Any]]) -> None:
            dialog = AddMemberDialog(self, users or [], existing_ids=existing)
            if dialog.exec() != QDialog.DialogCode.Accepted or not dialog.payload:
                return
            self.ctx.submit_mutation(
                self,
                method="POST",
                path=f"/crews/{self.crew_id}/members",
                payload=dialog.payload,
                label="Добавление участника",
                on_success=self._on_changed,
            )

        self.ctx.run(
            "crew-card:users-select",
            self.ctx.api.users_select,
            on_success=users_loaded,
            parent=self,
            component="crews",
        )

    def _on_member_cell(self, row: dict[str, Any], column: int) -> None:
        if column == 3 and self._can_manage:
            self._remove_member(row)

    def _remove_member(self, member: dict[str, Any]) -> None:
        user_id = member.get("userId")
        if user_id is None:
            return
        full_name = str(member.get("fullName") or user_id)
        if not show_confirm(
            self,
            "Исключение из бригады",
            f"Исключить «{full_name}» из бригады?",
            confirm_text="Исключить",
            destructive=True,
        ):
            return
        self.ctx.submit_mutation(
            self,
            method="DELETE",
            path=f"/crews/{self.crew_id}/members/{int(user_id)}",
            payload={},
            label="Исключение из бригады",
            on_success=self._on_changed,
        )

    def _on_changed(self, _result: Any) -> None:
        self.changed = True
        self.reload()


__all__ = ["AddMemberDialog", "CrewCardDialog", "CrewsPage"]
