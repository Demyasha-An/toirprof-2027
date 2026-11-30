"""Файловое логирование ошибок и событий клиента.

Требование критериев: локальный журнал с временем, типом и описанием ошибки.
Логи пишутся в ``<data_dir>/logs/desktop.log`` с ротацией, чтобы файл не рос
бесконечно. В журнал не попадают токены и пароли.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

LOGGER_NAME = "toirprof.desktop"
_MAX_BYTES = 1_000_000
_BACKUP_COUNT = 3
_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"

_configured = False


def setup_logging(log_dir: Path, level: str = "INFO") -> logging.Logger:
    """Настроить корневой логгер приложения (идемпотентно).

    Args:
        log_dir: каталог для файла журнала.
        level: уровень логирования (``DEBUG``/``INFO``/``WARNING``/``ERROR``).

    Returns:
        Логгер приложения.
    """
    global _configured
    logger = logging.getLogger(LOGGER_NAME)
    if _configured:
        return logger

    log_dir.mkdir(parents=True, exist_ok=True)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    logger.propagate = False

    file_handler = RotatingFileHandler(
        log_dir / "desktop.log",
        maxBytes=_MAX_BYTES,
        backupCount=_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter(_FORMAT, _DATE_FORMAT))
    logger.addHandler(file_handler)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(_FORMAT, _DATE_FORMAT))
    logger.addHandler(console)

    _configured = True
    logger.info("Журнал инициализирован: %s", log_dir / "desktop.log")
    return logger


def get_logger(component: str = "") -> logging.Logger:
    """Дочерний логгер для конкретного модуля интерфейса."""
    name = f"{LOGGER_NAME}.{component}" if component else LOGGER_NAME
    return logging.getLogger(name)


def log_error(
    component: str,
    error_type: str,
    description: str,
    *,
    context: dict[str, Any] | None = None,
) -> None:
    """Записать ошибку в журнал в едином формате.

    Args:
        component: модуль/экран, где произошла ошибка.
        error_type: краткий тип (``network``, ``api``, ``validation``…).
        description: человекочитаемое описание.
        context: дополнительные данные (без секретов).
    """
    logger = get_logger(component)
    suffix = ""
    if context:
        pairs = " ".join(f"{key}={value}" for key, value in context.items())
        suffix = f" | {pairs}"
    logger.error("[%s] %s%s", error_type, description, suffix)
