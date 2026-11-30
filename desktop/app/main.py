"""Точка входа настольного клиента ТОиР-Проф (PySide6, нативные виджеты).

Запуск::

    desktop\\.venv\\Scripts\\python.exe -m app.main

Приложение не содержит WebView/Electron/Tauri: только Qt Widgets. Все данные
получает через REST API, локально хранит лишь токен, настройки, журнал и
офлайн-очередь.
"""

from __future__ import annotations

import json
import sys
import traceback

from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication, QMessageBox

from app.api_client import ApiClient
from app.config import APP_NAME, ORGANIZATION, Settings, StoredSession, load_settings
from app.core.logging import get_logger, log_error, setup_logging
from app.core.offline import OfflineQueue
from app.core.session import Session
from app.core.workers import TaskRunner
from app.ui.context import AppContext
from app.ui.login import LoginWindow
from app.ui.main_window import MainWindow
from app.ui.theme import apply_theme


# ---------------------------------------------------------------------- хранилище
def load_stored_session(settings: Settings) -> StoredSession | None:
    """Прочитать сохранённую сессию («Запомнить меня»), если файл есть."""
    path = settings.session_file
    if not path.exists():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        return StoredSession.from_dict(raw)
    except (json.JSONDecodeError, OSError, TypeError):
        log_error("storage", "session", f"Не удалось прочитать {path}")
        return None


def save_stored_session(settings: Settings, session: Session) -> None:
    """Сохранить токен и профиль для автовхода."""
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    payload = StoredSession(
        email=session.user.email,
        access_token=session.access_token,
        expires_at=session.expires_at.isoformat(),
        user=session.user.raw,
    ).to_dict()
    try:
        settings.session_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as exc:  # pragma: no cover - права доступа
        log_error("storage", "session", f"Не удалось сохранить сессию: {exc}")


def clear_stored_session(settings: Settings) -> None:
    """Удалить сохранённую сессию (выход из системы)."""
    try:
        settings.session_file.unlink(missing_ok=True)
    except OSError as exc:  # pragma: no cover
        log_error("storage", "session", f"Не удалось удалить сессию: {exc}")


# ---------------------------------------------------------------------- контроллер
class ApplicationController(QObject):
    """Управляет переходами «вход ↔ главное окно» и временем жизни сессии."""

    def __init__(self, app: QApplication, settings: Settings) -> None:
        super().__init__()
        self.app = app
        self.settings = settings
        self.logger = get_logger("main")

        self.api = ApiClient(settings)
        self.runner = TaskRunner(self)
        self.offline = OfflineQueue(settings.offline_queue_file)
        self.ctx = AppContext(settings, self.api, self.runner, self.offline, parent=self)

        self.login_window: LoginWindow | None = None
        self.main_window: MainWindow | None = None
        self._notice = ""

    # ------------------------------------------------------------------ экраны
    def start(self) -> None:
        """Показать экран входа."""
        self._show_login()

    def _show_login(self) -> None:
        remembered = load_stored_session(self.settings)
        window = LoginWindow(self.ctx, remembered=remembered)
        if self._notice:
            window.set_notice(self._notice)
            self._notice = ""
        window.logged_in.connect(self._on_logged_in)
        window.show()
        self.login_window = window

    def _on_logged_in(self, session: Session) -> None:
        """Успешный вход: сохранить сессию и открыть главное окно."""
        self.ctx.session = session
        self.ctx.api.set_token(session.access_token)
        if session.remember:
            save_stored_session(self.settings, session)
        else:
            clear_stored_session(self.settings)

        window = MainWindow(self.ctx)
        window.logout_requested.connect(self._on_logout)
        window.session_expired.connect(self._on_session_expired)
        window.set_session(session)
        window.show()
        self.main_window = window

        if self.login_window is not None:
            self.login_window.close()
            self.login_window.deleteLater()
            self.login_window = None

        self.logger.info("Вход выполнен: %s (%s)", session.user.email, session.user.role)

    def _on_logout(self) -> None:
        """Пользователь вышел сам."""
        self._teardown_session(notice="")
        self._show_login()

    def _on_session_expired(self) -> None:
        """Сервер ответил 401 — токен недействителен."""
        self._teardown_session(notice="Сессия истекла. Войдите снова.")
        self._show_login()

    def _teardown_session(self, *, notice: str) -> None:
        self._notice = notice
        clear_stored_session(self.settings)
        self.ctx.api.set_token(None)
        self.ctx.session = None
        if self.main_window is not None:
            window = self.main_window
            self.main_window = None
            window.blockSignals(True)
            window.close()
            window.deleteLater()

    def shutdown(self) -> None:
        """Аккуратно закрыть сетевые ресурсы."""
        try:
            self.runner.cancel_all()
            self.api.close()
        except Exception as exc:  # noqa: BLE001 - при выходе не мешаем закрытию
            log_error("main", "shutdown", str(exc))


def _install_exception_hook(app: QApplication) -> None:
    """Показать диалог при непойманном исключении и записать его в журнал."""

    def handler(exc_type, exc_value, exc_tb) -> None:  # noqa: ANN001 - сигнатура sys
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
        log_error("crash", exc_type.__name__, str(exc_value), context={"trace": text[:2000]})
        try:
            QMessageBox.critical(
                None,
                "Непредвиденная ошибка",
                "Приложение перехватило ошибку и продолжило работу.\n"
                "Подробности записаны в журнал.",
            )
        except Exception:  # pragma: no cover - окно могло быть уже уничтожено
            pass

    sys.excepthook = handler


def create_app(argv: list[str] | None = None) -> tuple[QApplication, ApplicationController]:
    """Создать ``QApplication``, настроить логирование и контроллер."""
    settings = load_settings()
    settings.ensure_directories()
    setup_logging(settings.log_dir, settings.log_level)

    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(ORGANIZATION)
    app.setApplicationDisplayName(f"{APP_NAME} — {ORGANIZATION}")
    apply_theme(app)
    _install_exception_hook(app)

    controller = ApplicationController(app, settings)
    app.aboutToQuit.connect(controller.shutdown)
    return app, controller


def main() -> int:
    """Точка входа."""
    app, controller = create_app()
    controller.start()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
