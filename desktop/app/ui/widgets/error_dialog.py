"""Модальные окна ошибок с кнопками «Повторить попытку» / «Отмена».

Любая сетевая или серверная ошибка, требующая решения пользователя,
показывается модально. Для 400/403/404/409 повтор обычно бессмысленен —
диалог подсказывает, что делать, и предлагает только закрыть окно;
для 5xx/сетевых ошибок доступна кнопка повтора.
"""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.api_client import ApiError
from app.ui.theme import COLORS


class ErrorDialog(QDialog):
    """Модальное окно ошибки.

    Args:
        parent: родительское окно.
        title: заголовок.
        message: основной текст.
        details: дополнительный текст (список полей, код ошибки).
        retryable: показывать ли кнопку «Повторить попытку».
    """

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        message: str,
        *,
        details: str | None = None,
        retryable: bool = True,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(440)
        self.setMaximumWidth(560)
        self._retry = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        badge = QLabel("!")
        badge.setFixedSize(38, 38)
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        badge.setStyleSheet(
            f"background: {COLORS['danger_soft']}; color: {COLORS['danger']};"
            "border-radius: 19px; font-size: 16pt; font-weight: 700;"
        )
        header.addWidget(badge, 0, Qt.AlignmentFlag.AlignTop)

        text_column = QVBoxLayout()
        text_column.setSpacing(6)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 12pt; font-weight: 700; background: transparent;")
        text_column.addWidget(title_label)
        message_label = QLabel(message)
        message_label.setWordWrap(True)
        message_label.setStyleSheet(f"color: {COLORS['text_muted']}; background: transparent;")
        text_column.addWidget(message_label)
        header.addLayout(text_column, 1)
        outer.addLayout(header)

        if details:
            details_frame = QFrame()
            details_frame.setObjectName("FilterBar")
            details_layout = QVBoxLayout(details_frame)
            details_layout.setContentsMargins(12, 10, 12, 10)
            details_label = QLabel(details)
            details_label.setWordWrap(True)
            details_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            details_label.setStyleSheet(f"color: {COLORS['text']}; font-size: 9pt; background: transparent;")
            details_layout.addWidget(details_label)
            outer.addWidget(details_frame)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        buttons.addStretch(1)

        # Кнопки присутствуют всегда (требование к модальным окнам ошибок);
        # для ошибок, где повтор заведомо бессмысленен, повтор деактивирован.
        cancel_button = QPushButton("Отмена")
        cancel_button.setObjectName("SecondaryButton")
        cancel_button.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_button.clicked.connect(self.reject)
        buttons.addWidget(cancel_button)

        retry_button = QPushButton("Повторить попытку")
        retry_button.setObjectName("PrimaryButton")
        retry_button.setCursor(Qt.CursorShape.PointingHandCursor)
        retry_button.setDefault(True)
        retry_button.setEnabled(retryable)
        if retryable:
            retry_button.clicked.connect(self._accept_retry)
        else:
            retry_button.setToolTip("Повтор не поможет: устраните причину и попробуйте снова")
        buttons.addWidget(retry_button)
        outer.addLayout(buttons)

    def _accept_retry(self) -> None:
        self._retry = True
        self.accept()

    @property
    def retry_requested(self) -> bool:
        """Нажал ли пользователь «Повторить попытку»."""
        return self._retry


def describe_error(error: Exception) -> tuple[str, str, str | None, bool]:
    """Разобрать исключение в (заголовок, сообщение, детали, можно_повторить)."""
    if isinstance(error, ApiError):
        details_parts: list[str] = []
        if error.fields:
            details_parts.append(
                "\n".join(f"• {field}: {message}" for field, message in error.fields.items())
            )
        if error.error_code:
            suffix = f" (HTTP {error.status})" if error.status else ""
            details_parts.append(f"Код ошибки: {error.error_code}{suffix}")
        return error.title, error.message, "\n".join(details_parts) or None, error.retryable
    return (
        "Непредвиденная ошибка",
        "Операция не выполнена. Подробности записаны в журнал приложения.",
        f"{type(error).__name__}: {error}",
        True,
    )


def show_error(
    parent: QWidget | None,
    error: Exception,
    *,
    title: str | None = None,
    message: str | None = None,
    retryable: bool | None = None,
) -> bool:
    """Показать модальное окно ошибки.

    Returns:
        ``True``, если пользователь выбрал «Повторить попытку».
    """
    auto_title, auto_message, details, auto_retry = describe_error(error)
    dialog = ErrorDialog(
        parent,
        title or auto_title,
        message or auto_message,
        details=details,
        retryable=auto_retry if retryable is None else retryable,
    )
    dialog.exec()
    return dialog.retry_requested


def show_confirm(
    parent: QWidget | None,
    title: str,
    message: str,
    *,
    confirm_text: str = "Подтвердить",
    destructive: bool = False,
) -> bool:
    """Простое подтверждение действия."""
    dialog = QDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setModal(True)
    dialog.setMinimumWidth(420)

    layout = QVBoxLayout(dialog)
    layout.setContentsMargins(24, 22, 24, 18)
    layout.setSpacing(16)

    label = QLabel(message)
    label.setWordWrap(True)
    layout.addWidget(label)

    buttons = QHBoxLayout()
    buttons.addStretch(1)
    cancel = QPushButton("Отмена")
    cancel.setObjectName("SecondaryButton")
    cancel.setCursor(Qt.CursorShape.PointingHandCursor)
    cancel.clicked.connect(dialog.reject)
    buttons.addWidget(cancel)

    confirm = QPushButton(confirm_text)
    confirm.setObjectName("DangerButton" if destructive else "PrimaryButton")
    confirm.setCursor(Qt.CursorShape.PointingHandCursor)
    confirm.clicked.connect(dialog.accept)
    buttons.addWidget(confirm)
    layout.addLayout(buttons)

    return dialog.exec() == QDialog.DialogCode.Accepted
