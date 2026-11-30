"""Главное окно: боковое меню, верхняя панель, стек экранов, автоблокировка.

Навигация сгруппирована по смыслу, активный пункт подсвечен. Верхняя панель
показывает ФИО, роль, цех, аватар, состояние связи, очередь офлайн-операций
и кнопки блокировки/выхода.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.config import APP_VERSION, ORGANIZATION
from app.core.lock import IdleLocker
from app.core.logging import log_error
from app.core.session import Session
from app.ui.context import AppContext
from app.ui.pages.crews import CrewsPage
from app.ui.pages.dashboard import DashboardPage
from app.ui.pages.equipment import EquipmentPage
from app.ui.pages.maintenance import MaintenancePage
from app.ui.pages.materials import MaterialsPage
from app.ui.pages.reports import ReportsPage
from app.ui.pages.work_orders import WorkOrdersPage
from app.ui.theme import COLORS
from app.ui.widgets.breadcrumbs import Breadcrumbs
from app.ui.widgets.busy import LoadingButton
from app.ui.widgets.error_dialog import show_confirm
from app.ui.widgets.toast import ToastManager
from app.utils.formatting import initials

NAV_GROUPS: tuple[tuple[str, tuple[tuple[str, str, str], ...]], ...] = (
    (
        "РАБОЧЕЕ ПРОСТРАНСТВО",
        (
            ("dashboard", "Главная", "Главная"),
            ("equipment", "Оборудование", "Оборудование"),
            ("work_orders", "Заявки", "Заявки"),
            ("maintenance", "График ТО", "График ТО"),
        ),
    ),
    (
        "РЕСУРСЫ",
        (
            ("materials", "Материалы", "Материалы"),
            ("crews", "Бригады", "Бригады"),
        ),
    ),
    (
        "АНАЛИЗ",
        (("reports", "Отчёты", "Отчёты"),),
    ),
)


class LockDialog(QDialog):
    """Запрос пароля после автоблокировки.

    Пароль проверяется сервером через ``POST /api/auth/login`` — клиент
    не хранит и не сверяет хеши.
    """

    def __init__(self, context: AppContext, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = context
        self.setWindowTitle("Экран заблокирован")
        self.setModal(True)
        self.setFixedWidth(430)
        self.setWindowFlag(Qt.WindowType.WindowCloseButtonHint, False)

        session = context.session
        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 20)
        layout.setSpacing(12)

        avatar = QLabel(initials(session.user.full_name if session else ""))
        avatar.setFixedSize(52, 52)
        avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        avatar.setStyleSheet(
            f"background: {COLORS['primary']}; color: white; border-radius: 26px;"
            "font-size: 15pt; font-weight: 700;"
        )
        layout.addWidget(avatar, 0, Qt.AlignmentFlag.AlignHCenter)

        title = QLabel("Сеанс заблокирован")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 14pt; font-weight: 700;")
        layout.addWidget(title)

        if session:
            subtitle = QLabel(f"{session.user.full_name}\nВведите пароль, чтобы продолжить работу")
            subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
            subtitle.setStyleSheet(f"color: {COLORS['text_muted']}; font-size: 9pt;")
            layout.addWidget(subtitle)

        self.password_edit = QLineEdit()
        self.password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.password_edit.setPlaceholderText("Пароль")
        self.password_edit.returnPressed.connect(self._unlock)
        layout.addWidget(self.password_edit)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_label.setStyleSheet(f"color: {COLORS['danger']}; font-size: 8pt;")
        self.error_label.hide()
        layout.addWidget(self.error_label)

        self.unlock_button = LoadingButton("Разблокировать", busy_text="Проверка…")
        self.unlock_button.setMinimumHeight(38)
        self.unlock_button.clicked.connect(self._unlock)
        layout.addWidget(self.unlock_button)

        logout = QPushButton("Выйти из учётной записи")
        logout.setObjectName("SecondaryButton")
        logout.setCursor(Qt.CursorShape.PointingHandCursor)
        logout.clicked.connect(self.reject)
        layout.addWidget(logout)

        self.password_edit.setFocus()

    def _unlock(self) -> None:
        if self.unlock_button.is_busy:
            return
        password = self.password_edit.text()
        session = self.ctx.session
        if not password:
            self._show_error("Введите пароль")
            return
        if session is None:
            self.reject()
            return

        self.error_label.hide()
        self.unlock_button.set_busy(True)

        def success(_data: dict) -> None:
            self.unlock_button.set_busy(False)
            self.accept()

        def failure(error: Exception) -> None:
            self.unlock_button.set_busy(False)
            kind = getattr(error, "kind", "")
            if kind == "auth":
                self._show_error("Неверный пароль. Попробуйте ещё раз.")
                self.password_edit.selectAll()
                self.password_edit.setFocus()
            elif kind in {"network", "timeout"}:
                self._show_error(
                    "Нет связи с сервером: разблокировка возможна только после проверки пароля API."
                )
            else:
                self._show_error(getattr(error, "message", "Не удалось разблокировать сеанс"))
            log_error("lock", kind or "error", str(error))

        self.ctx.runner.run(
            "lock:unlock",
            self.ctx.api.login,
            session.user.email,
            password,
            on_success=success,
            on_error=failure,
        )

    def _show_error(self, message: str) -> None:
        self.error_label.setText(message)
        self.error_label.show()


class MainWindow(QMainWindow):
    """Основное окно приложения."""

    logout_requested = Signal()
    session_expired = Signal()

    def __init__(self, context: AppContext) -> None:
        super().__init__()
        self.ctx = context
        self._nav_buttons: dict[str, QPushButton] = {}
        self._pages: dict[str, Any] = {}
        self._current_key = ""

        self.setWindowTitle(f"{ORGANIZATION} · ТОиР-Проф")
        self.resize(1440, 900)
        self.setMinimumSize(1180, 720)

        self.toasts = ToastManager(self)
        self.ctx.attach_toasts(self.toasts)
        self.ctx.main_window = self

        self._build_ui()
        self._build_pages()
        self._wire_context()
        self._install_shortcuts()

        self.idle = IdleLocker(self.ctx.settings.idle_lock_seconds, self)
        self.idle.locked.connect(self._on_idle_locked)
        if self.ctx.settings.idle_lock_seconds > 0:
            self.idle.start()

        self._queue_timer = QTimer(self)
        self._queue_timer.setInterval(20_000)
        self._queue_timer.timeout.connect(self._try_flush_queue)
        self._queue_timer.start()

        self.navigate("dashboard")
        self._update_top_bar()

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        central = QWidget()
        central.setObjectName("ContentRoot")
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar())
        root.addWidget(self._build_content(), 1)
        self.setCentralWidget(central)

    def _build_sidebar(self) -> QWidget:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(238)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(14, 20, 14, 16)
        layout.setSpacing(4)

        brand = QLabel("ТОиР-Проф")
        brand.setObjectName("BrandTitle")
        brand.setContentsMargins(6, 0, 0, 0)
        layout.addWidget(brand)

        brand_sub = QLabel(ORGANIZATION)
        brand_sub.setObjectName("BrandSubtitle")
        brand_sub.setContentsMargins(6, 0, 0, 0)
        layout.addWidget(brand_sub)
        layout.addSpacing(10)

        for group_title, items in NAV_GROUPS:
            caption = QLabel(group_title)
            caption.setObjectName("NavSection")
            layout.addWidget(caption)
            for key, label, _title in items:
                button = QPushButton(label)
                button.setObjectName("NavButton")
                button.setCursor(Qt.CursorShape.PointingHandCursor)
                button.setCheckable(False)
                button.clicked.connect(lambda _checked=False, k=key: self.navigate(k))
                button.setProperty("active", "false")
                layout.addWidget(button)
                self._nav_buttons[key] = button

        layout.addStretch(1)
        footer = QLabel(f"Версия {APP_VERSION}\nАвтоблокировка: {self.ctx.settings.idle_lock_seconds} с")
        footer.setObjectName("SidebarFooter")
        footer.setContentsMargins(6, 0, 0, 0)
        layout.addWidget(footer)
        return sidebar

    def _build_content(self) -> QWidget:
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        layout.addWidget(self._build_top_bar())

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(24, 10, 24, 0)
        body_layout.setSpacing(6)

        self.breadcrumbs = Breadcrumbs()
        body_layout.addWidget(self.breadcrumbs)

        self.stack = QStackedWidget()
        body_layout.addWidget(self.stack, 1)
        layout.addWidget(body, 1)
        return content

    def _build_top_bar(self) -> QWidget:
        bar = QFrame()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(72)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(24, 10, 24, 10)
        layout.setSpacing(12)

        self.avatar = QLabel("?")
        self.avatar.setObjectName("Avatar")
        self.avatar.setFixedSize(38, 38)
        self.avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.avatar)

        names = QVBoxLayout()
        names.setSpacing(0)
        self.name_label = QLabel("—")
        self.name_label.setObjectName("UserName")
        names.addWidget(self.name_label)
        self.meta_label = QLabel("—")
        self.meta_label.setObjectName("UserMeta")
        names.addWidget(self.meta_label)
        layout.addLayout(names)

        layout.addStretch(1)

        self.connection_label = QLabel("● Онлайн")
        self.connection_label.setStyleSheet(f"color: {COLORS['success']}; font-size: 9pt; font-weight: 600;")
        layout.addWidget(self.connection_label)

        self.queue_button = QPushButton("Очередь: 0")
        self.queue_button.setObjectName("SecondaryButton")
        self.queue_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.queue_button.setToolTip("Отложенные операции: нажмите, чтобы отправить сейчас")
        self.queue_button.clicked.connect(self._flush_queue_clicked)
        self.queue_button.setVisible(False)
        layout.addWidget(self.queue_button)

        lock_button = QPushButton("Заблокировать")
        lock_button.setObjectName("SecondaryButton")
        lock_button.setCursor(Qt.CursorShape.PointingHandCursor)
        lock_button.clicked.connect(self._lock_now)
        layout.addWidget(lock_button)

        logout_button = QPushButton("Выйти")
        logout_button.setObjectName("SecondaryButton")
        logout_button.setCursor(Qt.CursorShape.PointingHandCursor)
        logout_button.clicked.connect(self._logout)
        layout.addWidget(logout_button)
        return bar

    def _build_pages(self) -> None:
        factories = {
            "dashboard": DashboardPage,
            "equipment": EquipmentPage,
            "work_orders": WorkOrdersPage,
            "maintenance": MaintenancePage,
            "materials": MaterialsPage,
            "crews": CrewsPage,
            "reports": ReportsPage,
        }
        for key, factory in factories.items():
            page = factory(self.ctx)
            self._pages[key] = page
            self.stack.addWidget(page)

    def _wire_context(self) -> None:
        self.ctx.queue_changed.connect(self._update_queue_badge)
        self.ctx.connectivity_changed.connect(self._on_connectivity)
        self.ctx.unauthorized.connect(self._on_unauthorized)
        self.ctx.api.set_unauthorized_handler(self.ctx.unauthorized.emit)
        self._update_queue_badge(self.ctx.offline.count())

    def _install_shortcuts(self) -> None:
        order = ["dashboard", "equipment", "work_orders", "maintenance", "materials", "crews", "reports"]
        for index, key in enumerate(order, start=1):
            shortcut = QShortcut(QKeySequence(f"Ctrl+{index}"), self)
            shortcut.activated.connect(lambda k=key: self.navigate(k))
        lock_shortcut = QShortcut(QKeySequence("Ctrl+L"), self)
        lock_shortcut.activated.connect(self._lock_now)
        refresh_shortcut = QShortcut(QKeySequence("F5"), self)
        refresh_shortcut.activated.connect(self._refresh_current)

    # ------------------------------------------------------------------ сессия
    def set_session(self, session: Session) -> None:
        """Применить профиль пользователя к верхней панели."""
        self.ctx.session = session
        self.avatar.setText(initials(session.user.full_name))
        self.name_label.setText(session.user.full_name)
        self.meta_label.setText(f"{session.user.role_name} · {session.user.workshop_label}")
        self.setWindowTitle(f"{ORGANIZATION} · ТОиР-Проф — {session.user.full_name}")
        self._update_top_bar()

    def _update_top_bar(self) -> None:
        session = self.ctx.session
        if session is None:
            return
        self.meta_label.setText(f"{session.user.role_name} · {session.user.workshop_label}")
        if self.ctx.is_online:
            self.connection_label.setText("● Онлайн")
            self.connection_label.setStyleSheet(
                f"color: {COLORS['success']}; font-size: 9pt; font-weight: 600;"
            )
        else:
            self.connection_label.setText("● Нет связи")
            self.connection_label.setStyleSheet(
                f"color: {COLORS['danger']}; font-size: 9pt; font-weight: 600;"
            )

    # ------------------------------------------------------------------ навигация
    def navigate(self, key: str) -> None:
        """Переключить экран и обновить крошки/активный пункт меню."""
        page = self._pages.get(key)
        if page is None:
            return
        if self._current_key and self._current_key != key:
            self.idle.reset()

        self._current_key = key
        self.stack.setCurrentWidget(page)

        for nav_key, button in self._nav_buttons.items():
            button.setProperty("active", "true" if nav_key == key else "false")
            button.style().unpolish(button)
            button.style().polish(button)

        title = next(
            (item_title for _group, items in NAV_GROUPS for nav_key, _label, item_title in items if nav_key == key),
            key,
        )
        self.breadcrumbs.set_path(["ТОиР-Проф", title])

        try:
            page.activate()
        except Exception as exc:  # noqa: BLE001 - экран не должен ронять окно
            log_error("main-window", "page", str(exc), context={"page": key})
            self.toasts.error("Не удалось открыть раздел. Подробности в журнале.")

    def _refresh_current(self) -> None:
        page = self._pages.get(self._current_key)
        if page is not None and hasattr(page, "refresh"):
            page.refresh()
            self.toasts.info("Данные обновляются…")

    # ------------------------------------------------------------------ офлайн
    def _update_queue_badge(self, count: int) -> None:
        self.queue_button.setText(f"Очередь: {count}")
        self.queue_button.setVisible(count > 0)

    def _flush_queue_clicked(self) -> None:
        if self.ctx.offline.is_empty():
            self.toasts.info("Очередь пуста — все изменения отправлены.")
            return
        self.toasts.info(f"Отправка отложенных операций ({self.ctx.offline.count()})…")
        self.ctx.flush_offline(self)

    def _try_flush_queue(self) -> None:
        """Фоновая попытка отправить очередь (автоотправка после восстановления)."""
        if self.ctx.offline.is_empty():
            return
        if not self.ctx.is_online:
            # Сначала проверим связь, чтобы не плодить диалоги ошибок.
            self.ctx.runner.run(
                "health:probe",
                self.ctx.api.health,
                on_success=lambda _data: self.ctx.flush_offline(self),
                on_error=lambda exc: log_error("health", "probe", str(exc)),
            )
            return
        self.ctx.flush_offline(self)

    # ------------------------------------------------------------------ блокировка
    def _lock_now(self) -> None:
        if self.ctx.session is None:
            return
        self.idle.force_lock()

    def _on_idle_locked(self) -> None:
        if self.ctx.session is None:
            return
        self.toasts.info("Сеанс заблокирован из-за бездействия")
        dialog = LockDialog(self.ctx, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.idle.unlock()
            self.toasts.success("Сеанс разблокирован")
        else:
            self._logout()

    def _on_unauthorized(self, _error: Any) -> None:
        log_error("main-window", "auth", "Сессия истекла или токен отозван")
        self.session_expired.emit()
    def _on_connectivity(self, online: bool) -> None:
        self._update_top_bar()
        if online:
            self.toasts.success("Связь с сервером восстановлена")
            self._try_flush_queue()
        else:
            self.toasts.warning("Связь с сервером потеряна. Изменения сохраняются в очередь.")

    # ------------------------------------------------------------------ выход
    def _logout(self) -> None:
        if not show_confirm(self, "Выход из системы", "Завершить сеанс и вернуться к экрану входа?"):
            return
        self._do_logout()

    def _do_logout(self) -> None:
        self.idle.stop()
        self._queue_timer.stop()
        self.ctx.runner.cancel_all()
        self.toasts.clear()
        self.logout_requested.emit()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API
        """Корректно завершить фоновые задачи при закрытии окна."""
        self.idle.stop()
        self.ctx.runner.cancel_all()
        self.ctx.runner.wait(2000)
        super().closeEvent(event)
