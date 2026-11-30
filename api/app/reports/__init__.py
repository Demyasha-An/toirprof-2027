"""Генераторы отчётов ТОиР-Проф.

* ``pdf`` — ReportLab: сводка по цеху, простои;
* ``xlsx`` — openpyxl: реестр заявок, расход материалов.

Модули этого пакета не обращаются к БД: данные готовит
``app/services/reports.py``.
"""

from __future__ import annotations

__all__ = ["pdf", "xlsx"]
