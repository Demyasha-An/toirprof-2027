"""Сброс демонстрационных паролей на ``toirprof``.

В ``db/sql/04_seed.sql`` лежит заглушка вместо bcrypt-хеша, поэтому вход
по документированному паролю без этого шага невозможен. Скрипт меняет
ТОЛЬКО поле ``users.password_hash`` в текущей базе и ничего не делает
со схемой или файлами ``db/``.

Запуск (из каталога ``api``):
    .venv\\Scripts\\python.exe tools\\fix_demo_passwords.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import bcrypt  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.db import SessionLocal  # noqa: E402
from app.models import User  # noqa: E402

DEMO_PASSWORD = "toirprof"


def main() -> int:
    """Проставляет валидный bcrypt-хеш всем пользователям seed."""
    with SessionLocal() as db:
        users = db.execute(select(User)).scalars().all()
        updated = 0
        for user in users:
            try:
                already_ok = bcrypt.checkpw(
                    DEMO_PASSWORD.encode(), user.password_hash.encode()
                )
            except (ValueError, TypeError):
                already_ok = False
            if already_ok:
                continue
            user.password_hash = bcrypt.hashpw(
                DEMO_PASSWORD.encode(), bcrypt.gensalt(rounds=11)
            ).decode()
            updated += 1
        db.commit()

    print(f"Пользователей обработано: {len(users)}, хешей обновлено: {updated}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
