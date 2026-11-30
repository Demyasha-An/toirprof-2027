"""Конфигурация настольного клиента ТОиР-Проф.

Все значения читаются из переменных окружения / файла ``.env`` рядом с
каталогом ``desktop``. Значения по умолчанию рассчитаны на локальный запуск
API (``http://127.0.0.1:8000``).

Модуль не содержит бизнес-логики: только параметры подключения и пути
локального хранения (токен, журнал, офлайн-очередь).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

APP_NAME = "ТОиР-Проф"
APP_VERSION = "0.1.0"
ORGANIZATION = "АО «ПМЗ»"

DESKTOP_ROOT = Path(__file__).resolve().parent.parent
PROJECT_ROOT = DESKTOP_ROOT.parent

load_dotenv(DESKTOP_ROOT / ".env")


def _env_int(name: str, default: int) -> int:
    """Прочитать целочисленную переменную окружения, игнорируя мусор."""
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def default_data_dir() -> Path:
    """Каталог локальных данных приложения (токен, очередь, журнал)."""
    override = os.getenv("TOIRPROF_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser()
    base = os.getenv("APPDATA") or os.getenv("XDG_CONFIG_HOME")
    if base:
        return Path(base) / "TOiR-Prof"
    return Path.home() / ".toirprof"


@dataclass(frozen=True)
class Settings:
    """Параметры работы клиента.

    Значения неизменяемы после старта: перезапуск приложения — самый
    предсказуемый способ применить новую конфигурацию.
    """

    api_base_url: str = "http://127.0.0.1:8000"
    api_timeout_seconds: float = 10.0
    api_connect_timeout_seconds: float = 4.0
    idle_lock_seconds: int = 15
    dashboard_refresh_seconds: int = 60
    page_size: int = 25
    data_dir: Path = field(default_factory=default_data_dir)
    log_level: str = "INFO"
    verify_ssl: bool = True

    @property
    def api_prefix(self) -> str:
        return "/api"

    @property
    def api_url(self) -> str:
        return f"{self.api_base_url.rstrip('/')}{self.api_prefix}"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    @property
    def screenshots_dir(self) -> Path:
        return DESKTOP_ROOT / "screenshots"

    @property
    def session_file(self) -> Path:
        return self.state_dir / "session.json"

    @property
    def offline_queue_file(self) -> Path:
        return self.state_dir / "offline_queue.json"

    def ensure_directories(self) -> None:
        """Создать каталоги локального состояния, если их нет."""
        for path in (self.data_dir, self.log_dir, self.state_dir, self.screenshots_dir):
            path.mkdir(parents=True, exist_ok=True)


def load_settings() -> Settings:
    """Собрать настройки из окружения."""
    return Settings(
        api_base_url=os.getenv("TOIRPROF_API_URL", "http://127.0.0.1:8000").strip(),
        api_timeout_seconds=_env_float("TOIRPROF_API_TIMEOUT", 10.0),
        api_connect_timeout_seconds=_env_float("TOIRPROF_API_CONNECT_TIMEOUT", 4.0),
        idle_lock_seconds=_env_int("TOIRPROF_IDLE_LOCK_SECONDS", 15),
        dashboard_refresh_seconds=_env_int("TOIRPROF_DASHBOARD_REFRESH_SECONDS", 60),
        page_size=_env_int("TOIRPROF_PAGE_SIZE", 25),
        data_dir=default_data_dir(),
        log_level=os.getenv("TOIRPROF_LOG_LEVEL", "INFO").strip() or "INFO",
        verify_ssl=os.getenv("TOIRPROF_VERIFY_SSL", "1").strip() not in {"0", "false", "False"},
    )


def utc_now() -> datetime:
    """Текущее время в UTC (единая точка для расчёта срока токена)."""
    return datetime.now(timezone.utc)


@dataclass
class StoredSession:
    """Состояние сессии, которое можно сохранить на диск («Запомнить меня»)."""

    email: str
    access_token: str
    expires_at: str
    user: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "email": self.email,
            "accessToken": self.access_token,
            "expiresAt": self.expires_at,
            "user": self.user,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> StoredSession:
        return cls(
            email=str(raw.get("email") or ""),
            access_token=str(raw.get("accessToken") or ""),
            expires_at=str(raw.get("expiresAt") or ""),
            user=dict(raw.get("user") or {}),
        )

    def is_valid(self, *, skew_seconds: int = 30) -> bool:
        """Токен ещё действует (с запасом на сетевую задержку)."""
        if not self.access_token or not self.expires_at:
            return False
        try:
            expires = datetime.fromisoformat(self.expires_at)
        except ValueError:
            return False
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        return expires - timedelta(seconds=skew_seconds) > utc_now()
