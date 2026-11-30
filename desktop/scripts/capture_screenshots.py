"""Снятие скриншотов интерфейса без участия пользователя (offscreen).

Скрипт запускает реальное приложение (PySide6, offscreen-платформа), входит
в API и сохраняет PNG экранов в ``desktop/screenshots``. Используется, чтобы
проверить читаемость интерфейса и приложить доказательства к документации.

Запуск::

    set TOIRPROF_API_URL=http://127.0.0.1:8010
    .venv\\Scripts\\python.exe scripts\\capture_screenshots.py
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

DESKTOP_ROOT = Path(__file__).resolve().parent.parent
if str(DESKTOP_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_ROOT))

from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from app.core.session import Session  # noqa: E402
from app.main import create_app  # noqa: E402
from app.ui.main_window import MainWindow  # noqa: E402
from app.ui.widgets.error_dialog import ErrorDialog  # noqa: E402


def wait_for(app: QApplication, predicate, timeout: float = 12.0) -> bool:
    """Крутить цикл событий, пока условие не выполнится или не истечёт таймаут."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.05)
    app.processEvents()
    return False


def grab(widget: QWidget, path: Path, *, title: str = "") -> None:
    """Сохранить снимок виджета в PNG."""
    widget.repaint()
    QApplication.processEvents()
    pixmap = widget.grab()
    pixmap.save(str(path), "PNG")
    print(f"  сохранено: {path.name} ({pixmap.width()}x{pixmap.height()}px)")


def main() -> int:
    out_dir = DESKTOP_ROOT / "screenshots"
    out_dir.mkdir(parents=True, exist_ok=True)

    app, controller = create_app([])
    print(f"API: {controller.settings.api_base_url}")

    # --- 1. Экран входа -------------------------------------------------
    controller.start()
    login = controller.login_window
    assert login is not None
    wait_for(app, lambda: False, timeout=1.2)
    login.resize(980, 660)
    wait_for(app, lambda: False, timeout=0.3)
    grab(login, out_dir / "01-login.png")

    # --- 2. Вход через API и главное окно ------------------------------
    data = controller.api.login("admin@pmz.ru", "toirprof")
    session = Session.from_login(data, remember=False)
    controller.api.set_token(session.access_token)
    controller.ctx.session = session

    login.close()

    window = MainWindow(controller.ctx)
    window.set_session(session)
    window.resize(1440, 900)
    window.show()
    dashboard = window._pages["dashboard"]  # noqa: SLF001 - диагностический скрипт
    loaded = wait_for(
        app,
        lambda: dashboard._current_summary is not None and dashboard.orders_table.model.rowCount() > 0,  # noqa: SLF001
        timeout=15.0,
    )
    print("дашборд загружен:", loaded)
    wait_for(app, lambda: False, timeout=0.4)
    grab(window, out_dir / "02-dashboard.png")

    # --- 3. Оборудование ----------------------------------------------
    window.navigate("equipment")
    equipment = window._pages["equipment"]  # noqa: SLF001
    loaded = wait_for(app, lambda: equipment.table.model.rowCount() > 0, timeout=12.0)
    print("оборудование загружено:", loaded, "строк:", equipment.table.model.rowCount())
    wait_for(app, lambda: False, timeout=0.3)
    grab(window, out_dir / "03-equipment.png")

    # --- 4. Карточка оборудования -------------------------------------
    from app.ui.pages.equipment import EquipmentCardDialog  # noqa: PLC0415

    card = EquipmentCardDialog(controller.ctx, 2, window)
    card.resize(1080, 760)
    card.show()
    loaded = wait_for(app, lambda: card._info_loaded, timeout=10.0)  # noqa: SLF001
    print("карточка загружена:", loaded)
    wait_for(app, lambda: False, timeout=0.4)
    grab(card, out_dir / "04-equipment-card.png")
    card.close()

    # --- 5. История заявок в карточке --------------------------------
    card2 = EquipmentCardDialog(controller.ctx, 2, window)
    card2.show()
    wait_for(app, lambda: card2._info_loaded, timeout=10.0)  # noqa: SLF001
    card2.tabs.setCurrentIndex(1)
    wait_for(app, lambda: False, timeout=0.4)
    grab(card2, out_dir / "05-equipment-orders.png")
    card2.close()

    # --- 6. Модальное окно ошибки ------------------------------------
    dialog = ErrorDialog(
        window,
        "Ошибка сервера",
        "Сервер не смог обработать запрос. Данные не изменены.",
        details="Код ошибки: INTERNAL_ERROR (HTTP 500)\nПовторите попытку через минуту.",
        retryable=True,
    )
    dialog.show()
    wait_for(app, lambda: False, timeout=0.3)
    grab(dialog, out_dir / "06-error-dialog.png")
    dialog.close()

    # --- 7. Toast-уведомление ----------------------------------------
    window.toasts.success("Изменения сохранены")
    wait_for(app, lambda: False, timeout=0.5)
    grab(window, out_dir / "07-toast.png")

    # --- 8. Заявки: список ---------------------------------------------
    window.navigate("work_orders")
    orders_page = window._pages["work_orders"]  # noqa: SLF001
    wait_for(app, lambda: orders_page.table.model.rowCount() > 0, timeout=12.0)
    wait_for(app, lambda: False, timeout=0.3)
    grab(window, out_dir / "08-work-orders.png")

    # --- 9. Карточка заявки --------------------------------------------
    from app.ui.pages.work_orders import (  # noqa: PLC0415
        OrderCreateDialog,
        WorkOrderCardDialog,
    )

    first_order = orders_page.table.model.row_at(0) or {}
    order_id = int(first_order.get("id") or 1)
    order_card = WorkOrderCardDialog(controller.ctx, order_id, window)
    order_card.resize(1120, 780)
    order_card.show()
    loaded = wait_for(app, lambda: bool(order_card._order), timeout=10.0)  # noqa: SLF001
    print("карточка заявки загружена:", loaded)
    wait_for(app, lambda: False, timeout=0.5)
    grab(order_card, out_dir / "10-work-order-card.png")
    order_card.close()

    # --- 10. Создание заявки -------------------------------------------
    equipment_items = controller.api.equipment_select()
    create_dialog = OrderCreateDialog(window, equipment_items)
    create_dialog.show()
    wait_for(app, lambda: False, timeout=0.3)
    grab(create_dialog, out_dir / "11-work-order-create.png")
    create_dialog.close()

    # --- 11. График ТО --------------------------------------------------
    window.navigate("maintenance")
    schedule_page = window._pages["maintenance"]  # noqa: SLF001
    wait_for(app, lambda: schedule_page.table.model.rowCount() > 0, timeout=12.0)
    wait_for(app, lambda: False, timeout=0.3)
    grab(window, out_dir / "12-schedule.png")

    # --- 12. Материалы: склад и дефицит --------------------------------
    window.navigate("materials")
    materials_page = window._pages["materials"]  # noqa: SLF001
    wait_for(app, lambda: materials_page.table.model.rowCount() > 0, timeout=12.0)
    wait_for(app, lambda: False, timeout=0.3)
    grab(window, out_dir / "13-materials.png")

    materials_page.tabs.setCurrentIndex(1)
    wait_for(app, lambda: materials_page.shortage_table.model.rowCount() >= 0, timeout=5.0)
    wait_for(app, lambda: False, timeout=0.3)
    grab(window, out_dir / "14-materials-shortage.png")
    materials_page.tabs.setCurrentIndex(0)

    # --- 14. Бригады и карточка бригады --------------------------------
    window.navigate("crews")
    crews_page = window._pages["crews"]  # noqa: SLF001
    wait_for(app, lambda: crews_page.table.model.rowCount() > 0, timeout=12.0)
    wait_for(app, lambda: False, timeout=0.3)
    grab(window, out_dir / "15-crews.png")

    from app.ui.pages.crews import CrewCardDialog  # noqa: PLC0415

    first_crew = crews_page.table.model.row_at(0) or {}
    crew_card = CrewCardDialog(controller.ctx, int(first_crew.get("id") or 1), window)
    crew_card.resize(1000, 660)
    crew_card.show()
    wait_for(app, lambda: bool(crew_card._crew), timeout=10.0)  # noqa: SLF001
    wait_for(app, lambda: False, timeout=0.4)
    grab(crew_card, out_dir / "16-crew-card.png")
    crew_card.close()

    # --- 16. Отчёты -----------------------------------------------------
    window.navigate("reports")
    reports_page = window._pages["reports"]  # noqa: SLF001
    wait_for(app, lambda: reports_page.catalog_table.model.rowCount() > 0, timeout=12.0)
    wait_for(app, lambda: False, timeout=0.3)
    grab(window, out_dir / "17-reports.png")

    window.close()
    controller.shutdown()
    print("готово")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
