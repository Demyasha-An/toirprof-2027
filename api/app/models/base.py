"""Базовый класс моделей и общие типы."""

from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Общий declarative base для всех таблиц схемы."""
