"""Универсальный диалог просмотра карточки (пара «подпись — значение»)."""

from __future__ import annotations

from collections.abc import Iterable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.ui.theme import COLORS


class DetailDialog(QDialog):
    """Модальное окно с полями карточки.

    Args:
        parent: родитель.
        title: заголовок окна.
        breadcrumb: путь для строки навигации.
        fields: пары ``(подпись, значение)``.
        footer: необязательная подпись внизу (например, источник данных).
    """

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        *,
        breadcrumb: str = "",
        fields: Iterable[tuple[str, str]] = (),
        footer: str = "",
        width: int = 620,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(width)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 18)
        outer.setSpacing(12)

        if breadcrumb:
            crumbs = QLabel(breadcrumb)
            crumbs.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt; background: transparent;")
            outer.addWidget(crumbs)

        heading = QLabel(title)
        heading.setStyleSheet("font-size: 14pt; font-weight: 700; background: transparent;")
        outer.addWidget(heading)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        body = QWidget()
        grid = QGridLayout(body)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(9)

        for row_index, (label, value) in enumerate(fields):
            caption = QLabel(label)
            caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt; background: transparent;")
            caption.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
            grid.addWidget(caption, row_index, 0)

            content = QLabel(value if value not in ("", None) else "—")
            content.setWordWrap(True)
            content.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            content.setStyleSheet("background: transparent; font-size: 10pt;")
            grid.addWidget(content, row_index, 1)

        grid.setColumnStretch(1, 1)
        grid.setRowStretch(len(list(fields)) + 1, 1)
        scroll.setWidget(body)
        outer.addWidget(scroll, 1)

        if footer:
            note = QLabel(footer)
            note.setWordWrap(True)
            note.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt; background: transparent;")
            outer.addWidget(note)

        buttons = QHBoxLayout()
        buttons.addStretch(1)
        close = QPushButton("Закрыть")
        close.setObjectName("SecondaryButton")
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.clicked.connect(self.accept)
        buttons.addWidget(close)
        outer.addLayout(buttons)
