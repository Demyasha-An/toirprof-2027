"""Настройки приложения.

Читаются из переменных окружения и файлов ``.env`` в корне проекта, в
каталоге ``api`` и в ``db`` (там лежит пароль PostgreSQL).
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote_plus

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

API_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = API_DIR.parent

# Локальный запуск: эти значения годятся только для разработки.
# В любом другом окружении JWT_SECRET и пароль БД задаются через env.
DEV_JWT_SECRET = "toirprof-local-dev-secret-change-me-in-production"
DEV_DB_PASSWORD = "toirprof"


class Settings(BaseSettings):
    """Конфигурация API, единая точка чтения окружения."""

    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", API_DIR / ".env", PROJECT_ROOT / "db" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    database_url: str | None = Field(default=None, description="Готовая строка подключения")
    postgres_host: str = "127.0.0.1"
    postgres_port: int = 55433
    postgres_db: str = "toirprof"
    postgres_user: str = "toirprof"
    postgres_password: str | None = None

    jwt_secret: str = DEV_JWT_SECRET
    jwt_ttl_minutes: int = 480
    jwt_algorithm: str = "HS256"

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    log_level: str = "INFO"

    # Отчёты: сколько живёт ссылка на скачивание и куда пишутся файлы.
    report_ttl_seconds: int = 15
    report_dir: str | None = Field(
        default=None, description="Каталог отчётов; по умолчанию api/var/reports"
    )

    # SSE: период heartbeat-комментария.
    sse_heartbeat_seconds: float = 15.0

    # Rate limit: не более N запросов в минуту с одного клиента.
    rate_limit_enabled: bool = True
    rate_limit_per_minute: int = 120

    @model_validator(mode="after")
    def _build_database_url(self) -> "Settings":
        """Собирает DATABASE_URL из POSTGRES_*, если он не задан явно."""
        if not self.database_url:
            password = self.postgres_password or DEV_DB_PASSWORD
            self.database_url = (
                f"postgresql+psycopg://{quote_plus(self.postgres_user)}:"
                f"{quote_plus(password)}@{self.postgres_host}:{self.postgres_port}/"
                f"{self.postgres_db}"
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        """CORS-источники в виде списка."""
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def database_uri(self) -> str:
        """Строка подключения SQLAlchemy (после валидатора всегда заполнена)."""
        assert self.database_url is not None
        return self.database_url

    @property
    def reports_path(self) -> Path:
        """Каталог, в который складываются сгенерированные отчёты."""
        if self.report_dir:
            return Path(self.report_dir).expanduser().resolve()
        return API_DIR / "var" / "reports"


@lru_cache
def get_settings() -> Settings:
    """Возвращает единственный экземпляр настроек (кэш на процесс)."""
    return Settings()


settings = get_settings()
