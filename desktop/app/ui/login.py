"""Окно авторизации: e-mail, пароль, «Запомнить меня», обработка ошибок."""

from __future__ import annotations

from datetime import datetime, timezone

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.api_client import ApiError
from app.config import APP_VERSION, ORGANIZATION, StoredSession
from app.core.logging import log_error
from app.core.session import Session, SessionUser
from app.ui.context import AppContext
from app.ui.theme import COLORS, status_colors
from app.ui.widgets.busy import LoadingButton
from app.utils.validators import validate_login


class LoginWindow(QWidget):
    """Экран входа.

    Signals:
        logged_in: успешный вход; передаёт :class:`Session`.
    """

    logged_in = Signal(object)

    def __init__(self, context: AppContext, remembered: StoredSession | None = None) -> None:
        super().__init__()
        self.ctx = context
        self._remembered = remembered
        self.setWindowTitle(f"{ORGANIZATION} · ТОиР-Проф — вход")
        self.setMinimumSize(900, 600)
        self.resize(960, 640)

        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_brand_panel(), 0)
        root.addWidget(self._build_form_panel(), 1)

        self._prefill(remembered)
        self._check_connection()

    # ------------------------------------------------------------------ вид
    def _build_brand_panel(self) -> QWidget:
        panel = QFrame()
        panel.setObjectName("BrandPanel")
        panel.setFixedWidth(380)
        panel.setStyleSheet(f"#BrandPanel {{ background: {COLORS['sidebar']}; }}")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(38, 44, 38, 34)
        layout.setSpacing(14)

        logo = QLabel("ТОиР-Проф")
        logo.setStyleSheet("color: #ffffff; font-size: 26pt; font-weight: 800;")
        layout.addWidget(logo)

        subtitle = QLabel("Система технического обслуживания и ремонта")
        subtitle.setWordWrap(True)
        subtitle.setStyleSheet(f"color: {COLORS['text_soft']}; font-size: 11pt;")
        layout.addWidget(subtitle)

        layout.addSpacing(26)
        for title, text in (
            ("Оборудование", "карточки, история статусов и заявок"),
            ("Плановое ТО", "график, сроки, просроченные работы"),
            ("Заявки", "жизненный цикл от создания до закрытия"),
            ("Материалы", "склад, дефицит, списание по заявкам"),
        ):
            item = QLabel(f"—  {title}\n     {text}")
            item.setStyleSheet("color: #cbd5e1; font-size: 9pt;")
            layout.addWidget(item)

        layout.addStretch(1)
        footer = QLabel(f"{ORGANIZATION}\nВерсия клиента {APP_VERSION}")
        footer.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        layout.addWidget(footer)
        return panel

    def _build_form_panel(self) -> QWidget:
        panel = QWidget()
        panel.setObjectName("FormPanel")
        panel.setStyleSheet(f"#FormPanel {{ background: {COLORS['bg']}; }}")
        outer = QVBoxLayout(panel)
        outer.setContentsMargins(60, 40, 60, 40)
        outer.addStretch(1)

        card = QFrame()
        card.setObjectName("Card")
        card.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        card.setMaximumWidth(460)
        card.setMinimumWidth(420)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(30, 28, 30, 26)
        layout.setSpacing(10)

        heading = QLabel("Вход в систему")
        heading.setStyleSheet("font-size: 18pt; font-weight: 700;")
        layout.addWidget(heading)

        caption = QLabel("Введите корпоративный e-mail и пароль")
        caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(caption)
        layout.addSpacing(8)

        email_caption = QLabel("E-mail")
        email_caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(email_caption)
        self.email_edit = QLineEdit()
        self.email_edit.setPlaceholderText("master@pmz.ru")
        self.email_edit.setClearButtonEnabled(True)
        self.email_edit.returnPressed.connect(self._focus_password)
        self.email_edit.textChanged.connect(lambda: self._clear_field_error("email"))
        layout.addWidget(self.email_edit)
        self.email_error = QLabel("")
        self.email_error.setStyleSheet(f"color: {COLORS['danger']}; font-size: 8pt;")
        self.email_error.hide()
        layout.addWidget(self.email_error)

        password_caption = QLabel("Пароль")
        password_caption.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
        layout.addWidget(password_caption)
        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Введите пароль")
        self.password_edit.returnPressed.connect(self.submit)
        self.password_edit.textChanged.connect(lambda: self._clear_field_error("password"))

        password_row = QHBoxLayout()
        password_row.setSpacing(6)
        password_row.addWidget(self.password_edit, 1)

        self._toggle_button = QPushButton("Показать")
        self._toggle_button.setObjectName("SecondaryButton")
        self._toggle_button.setCheckable(True)
        self._toggle_button.setFixedWidth(92)
        self._toggle_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_button.toggled.connect(self._toggle_password)
        password_row.addWidget(self._toggle_button)
        layout.addLayout(password_row)
        self.password_error = QLabel("")
        self.password_error.setStyleSheet(f"color: {COLORS['danger']}; font-size: 8pt;")
        self.password_error.hide()
        layout.addWidget(self.password_error)

        options = QHBoxLayout()
        self.remember_check = QCheckBox("Запомнить меня")
        options.addWidget(self.remember_check)
        options.addStretch(1)
        layout.addLayout(options)

        self.message = QLabel("")
        self.message.setWordWrap(True)
        self.message.setObjectName("BannerError")
        self.message.setStyleSheet(
            f"background: {COLORS['danger_soft']}; border: 1px solid #fca5a5;"
            f"border-radius: 8px; padding: 9px 12px; color: {COLORS['danger']}; font-size: 9pt;"
        )
        self.message.hide()
        layout.addWidget(self.message)

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedHeight(4)
        self.progress.hide()
        layout.addWidget(self.progress)

        self.submit_button = LoadingButton("Войти", busy_text="Проверка учётных данных…")
        self.submit_button.setMinimumHeight(40)
        self.submit_button.clicked.connect(self.submit)
        layout.addWidget(self.submit_button)

        layout.addSpacing(6)
        connection_row = QHBoxLayout()
        connection_row.setSpacing(8)
        self.connection_label = QLabel("Проверка соединения с API…")
        self.connection_label.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 8pt;")
        connection_row.addWidget(self.connection_label, 1)
        self.retry_connection = QPushButton("Повторить")
        self.retry_connection.setObjectName("GhostButton")
        self.retry_connection.setCursor(Qt.CursorShape.PointingHandCursor)
        self.retry_connection.clicked.connect(self._check_connection)
        self.retry_connection.hide()
        connection_row.addWidget(self.retry_connection)
        layout.addLayout(connection_row)

        demo = QLabel("Демо-доступ: admin@pmz.ru / toirprof")
        demo.setStyleSheet(f"color: {COLORS['text_soft']}; font-size: 8pt;")
        layout.addWidget(demo)

        outer.addWidget(card, 0, Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(1)
        return panel

    # ------------------------------------------------------------------ состояние
    def _prefill(self, remembered: StoredSession | None) -> None:
        """Подставить сохранённый e-mail и восстановить токен, если он жив."""
        if remembered is None:
            self.email_edit.setFocus()
            return
        if remembered.email:
            self.email_edit.setText(remembered.email)
        self.remember_check.setChecked(True)
        if remembered.is_valid():
            self._auto_login(remembered)
            return
        self.password_edit.setFocus()

    def _auto_login(self, remembered: StoredSession) -> None:
        """Тихая попытка входа по сохранённому токену."""
        self.ctx.api.set_token(remembered.access_token)
        self._set_busy(True)
        self.connection_label.setText("Восстановление сессии…")

        def success(profile: dict) -> None:
            self._set_busy(False)
            try:
                expires_at = datetime.fromisoformat(remembered.expires_at)
            except ValueError:
                expires_at = datetime.now(timezone.utc)
            session = Session(
                access_token=remembered.access_token,
                user=SessionUser.from_api(profile or {}),
                expires_at=expires_at,
                remember=True,
            )
            self.logged_in.emit(session)

        def failure(error: Exception) -> None:
            self._set_busy(False)
            self.ctx.api.set_token(None)
            self.connection_label.setText("Сохранённая сессия истекла — войдите снова")
            log_error("login", "auto-login", str(error))
            self.password_edit.setFocus()

        self.ctx.runner.run(
            "login:auto",
            self.ctx.api.me,
            on_success=success,
            on_error=failure,
        )

    def _set_busy(self, busy: bool) -> None:
        self.submit_button.set_busy(busy)
        self.progress.setVisible(busy)
        self.email_edit.setEnabled(not busy)
        self.password_edit.setEnabled(not busy)
        self.remember_check.setEnabled(not busy)
        self._toggle_button.setEnabled(not busy)

    def _toggle_password(self, shown: bool) -> None:
        self.password_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if shown else QLineEdit.EchoMode.Password
        )
        self._toggle_button.setText("Скрыть" if shown else "Показать")

    def _focus_password(self) -> None:
        self.password_edit.setFocus()

    # ------------------------------------------------------------------ валидация
    def _mark_invalid(self, field: str, message: str) -> None:
        edit = self.email_edit if field == "email" else self.password_edit
        label = self.email_error if field == "email" else self.password_error
        edit.setProperty("invalid", True)
        edit.style().unpolish(edit)
        edit.style().polish(edit)
        label.setText(message)
        label.show()

    def _clear_field_error(self, field: str) -> None:
        edit = self.email_edit if field == "email" else self.password_edit
        label = self.email_error if field == "email" else self.password_error
        edit.setProperty("invalid", False)
        edit.style().unpolish(edit)
        edit.style().polish(edit)
        label.hide()

    def _clear_all_errors(self) -> None:
        self._clear_field_error("email")
        self._clear_field_error("password")
        self.message.hide()

    def _show_message(self, text: str) -> None:
        self.message.setText(text)
        self.message.setVisible(True)
        # QLabel с переносом слов не всегда пересчитывает высоту после показа,
        # поэтому высоту баннера считаем по метрикам шрифта.
        available = max(self.message.width(), 380) - 24
        metrics = self.message.fontMetrics()
        bounds = metrics.boundingRect(
            0,
            0,
            available,
            10_000,
            Qt.TextFlag.TextWordWrap,
            text,
        )
        self.message.setMinimumHeight(bounds.height() + 22)
        self.message.updateGeometry()

    def set_notice(self, text: str) -> None:
        """Показать информационное сообщение (например, «сессия истекла»)."""
        if text:
            self._show_message(text)

    # ------------------------------------------------------------------ вход
    def submit(self) -> None:
        """Отправить данные на сервер (асинхронно, с блокировкой кнопки)."""
        if self.submit_button.is_busy:
            return
        self._clear_all_errors()

        email = self.email_edit.text().strip().lower()
        password = self.password_edit.text()
        errors = validate_login(email, password)
        if errors:
            for field, message in errors.items():
                self._mark_invalid(field, message)
            return

        self._set_busy(True)
        self.connection_label.setText("Соединение с API…")
        remember = self.remember_check.isChecked()

        def success(data: dict) -> None:
            self._set_busy(False)
            try:
                session = Session.from_login(data, remember=remember)
            except (KeyError, TypeError, ValueError) as exc:  # pragma: no cover - защита
                log_error("login", "parse", str(exc))
                self._show_message("Сервер вернул неожиданный ответ. Повторите попытку.")
                return
            self.ctx.api.set_token(session.access_token)
            self.connection_label.setText("Соединение установлено")
            self.logged_in.emit(session)

        def failure(error: Exception) -> None:
            self._set_busy(False)
            self.ctx.api.set_token(None)
            self._handle_login_error(error)

        self.ctx.runner.run(
            "login:submit",
            self.ctx.api.login,
            email,
            password,
            on_success=success,
            on_error=failure,
        )

    def _handle_login_error(self, error: Exception) -> None:
        """Разные сообщения для 401 / 403 / 5xx / сети (требование критериев)."""
        if isinstance(error, ApiError):
            if error.status == 401:
                if error.error_code == "INVALID_CREDENTIALS":
                    self._show_message("Неверный e-mail или пароль. Проверьте раскладку клавиатуры.")
                else:
                    self._show_message("Сессия недействительна. Войдите заново.")
                self.password_edit.selectAll()
                self.password_edit.setFocus()
            elif error.status == 403:
                self._show_message(
                    "Учётная запись отключена или недостаточно прав. Обратитесь к администратору."
                )
            elif error.status == 400:
                self._show_message(f"Проверьте введённые данные: {error.message}")
            elif error.kind in {"network", "timeout"}:
                self._show_message(
                    f"Нет связи с сервером ({self.ctx.settings.api_base_url}). "
                    "Проверьте, что API запущен, и повторите попытку."
                )
                self.connection_label.setText("Соединение не установлено")
                self.retry_connection.show()
            elif error.status and error.status >= 500:
                self._show_message(
                    "Ошибка на стороне сервера (500). Повторите попытку через минуту."
                )
            else:
                self._show_message(error.message)
            log_error("login", error.kind, error.message, context={"status": error.status})
            return
        self._show_message("Непредвиденная ошибка. Подробности в журнале приложения.")
        log_error("login", "exception", str(error))

    # ------------------------------------------------------------------ соединение
    def _check_connection(self) -> None:
        """Проверить доступность API при открытии окна."""
        self.retry_connection.hide()
        self.connection_label.setText("Проверка соединения с API…")

        def success(_data: dict) -> None:
            foreground, _background = status_colors("В работе")
            self.connection_label.setText(f"API доступен: {self.ctx.settings.api_base_url}")
            self.connection_label.setStyleSheet(f"color: {foreground}; font-size: 8pt;")

        def failure(error: Exception) -> None:
            self.connection_label.setText(
                f"Нет связи с API ({self.ctx.settings.api_base_url}). Запустите сервер и повторите."
            )
            self.connection_label.setStyleSheet(f"color: {COLORS['danger']}; font-size: 8pt;")
            self.retry_connection.show()
            log_error("login", "health", str(error))

        self.ctx.runner.run(
            "login:health",
            self.ctx.api.health,
            on_success=success,
            on_error=failure,
        )
