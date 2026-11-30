"""Тесты автоблокировки при бездействии.

Таймер проверяется без реального ожидания: отметка активности сдвигается
методом :meth:`IdleLocker.mark_idle`.
"""

from __future__ import annotations

import pytest

from app.core.lock import IdleLocker


@pytest.fixture()
def locker(qapp):
    """Локер, включённый без установки фильтра событий."""
    instance = IdleLocker(idle_seconds=15)
    instance._enabled = True  # noqa: SLF001 - включаем без QApplication-фильтра
    return instance


def test_locks_after_idle_threshold(locker):
    """AAA: после 15 секунд бездействия испускается сигнал блокировки."""
    signals: list[str] = []
    locker.locked.connect(lambda: signals.append("locked"))

    locker.mark_idle(16)
    locker._tick()  # noqa: SLF001 - проверяем саму логику таймера

    assert signals == ["locked"]
    assert locker.is_locked is True


def test_does_not_lock_before_threshold(locker):
    """Меньше порога — блокировки нет."""
    signals: list[str] = []
    locker.locked.connect(lambda: signals.append("locked"))

    locker.mark_idle(5)
    locker._tick()  # noqa: SLF001

    assert signals == []
    assert locker.is_locked is False


def test_activity_resets_timer(locker):
    """Действие пользователя сбрасывает счётчик бездействия."""
    locker.mark_idle(16)
    locker.reset()
    signals: list[str] = []
    locker.locked.connect(lambda: signals.append("locked"))

    locker._tick()  # noqa: SLF001

    assert signals == []


def test_unlock_restores_work(locker):
    """После успешного ввода пароля сеанс снова активен."""
    locker.mark_idle(16)
    locker._tick()  # noqa: SLF001
    assert locker.is_locked

    locker.unlock()

    assert locker.is_locked is False


def test_force_lock_emits_once(locker):
    """Кнопка «Заблокировать» срабатывает, но не дублирует сигнал."""
    signals: list[str] = []
    locker.locked.connect(lambda: signals.append("locked"))

    locker.force_lock()
    locker.force_lock()

    assert signals == ["locked"]


def test_force_lock_ignored_when_disabled(qapp):
    """Выключенный локер не блокирует сеанс (например, до входа)."""
    instance = IdleLocker(idle_seconds=15)
    signals: list[str] = []
    instance.locked.connect(lambda: signals.append("locked"))

    instance.force_lock()

    assert signals == []
    assert instance.is_locked is False


def test_idle_seconds_is_clamped_to_positive():
    """Нулевой/отрицательный порог приводится к 1 секунде."""
    assert IdleLocker(idle_seconds=0).idle_seconds == 1
    assert IdleLocker(idle_seconds=-5).idle_seconds == 1
