"""Проверка устойчивости: запуск без доступного API и вход при обрыве связи.

Скрипт создаёт приложение с заведомо недоступным адресом API и убеждается,
что интерфейс не падает, показывает сообщение об ошибке подключения, а кнопка
входа возвращается в рабочее состояние после неудачной попытки.

Запуск::

    .venv\\Scripts\\python.exe scripts\\smoke_no_api.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["TOIRPROF_API_URL"] = "http://127.0.0.1:9999"

DESKTOP_ROOT = Path(__file__).resolve().parent.parent
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.main import create_app  # noqa: E402


def pump(app: QApplication, seconds: float) -> None:
    """Крутить цикл событий заданное время."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.05)


def main() -> int:
    app, controller = create_app([])
    controller.start()
    window = controller.login_window
    assert window is not None
    window.resize(980, 660)
    window.show()

    pump(app, 5.0)
    connection_text = window.connection_label.text()
    print("Состояние соединения:", connection_text)
    assert "Нет связи" in connection_text, "ожидалось сообщение об ошибке подключения"

    window.email_edit.setText("admin@pmz.ru")
    window.password_edit.setText("toirprof")
    window.submit()
    pump(app, 8.0)

    message = window.message.text() if window.message.isVisible() else ""
    print("Сообщение после попытки входа:", message)
    print("Кнопка входа активна:", window.submit_button.isEnabled())
    assert window.submit_button.isEnabled(), "кнопка должна разблокироваться после ошибки"
    assert "Нет связи" in message or "Не удалось" in message, "ожидалось сообщение о сети"

    out = DESKTOP_ROOT / "screenshots" / "09-no-api.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    window.grab().save(str(out), "PNG")
    print("Скриншот:", out.name)

    window.close()
    controller.shutdown()
    print("SMOKE OK: приложение без API не падает")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
