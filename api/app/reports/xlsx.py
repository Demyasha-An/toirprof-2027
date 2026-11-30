"""Сборка XLSX-отчётов (openpyxl): реестр заявок и расход материалов.

Модуль только рисует — данные приходят из ``app/services/reports.py``.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

_HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
_HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
_TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1F4E79")
_SUBTITLE_FONT = Font(name="Calibri", size=10, italic=True, color="555555")
_THIN = Side(style="thin", color="B8C2CC")
_BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)


def _write_sheet(
    workbook: Workbook,
    *,
    sheet_title: str,
    title: str,
    subtitle: str,
    headers: list[str],
    rows: list[list[Any]],
    widths: list[float],
    number_formats: dict[int, str] | None = None,
    total_row: list[Any] | None = None,
) -> None:
    sheet = workbook.create_sheet(sheet_title)

    # Шапка отчёта: заголовок и подзаголовок в объединённых ячейках.
    last_column = get_column_letter(len(headers))
    sheet.merge_cells(f"A1:{last_column}1")
    sheet["A1"] = title
    sheet["A1"].font = _TITLE_FONT
    sheet["A1"].alignment = Alignment(horizontal="left", vertical="center")
    sheet.row_dimensions[1].height = 22

    sheet.merge_cells(f"A2:{last_column}2")
    sheet["A2"] = subtitle
    sheet["A2"].font = _SUBTITLE_FONT
    sheet["A2"].alignment = Alignment(horizontal="left", vertical="center")

    header_row = 4
    for column, header in enumerate(headers, start=1):
        cell = sheet.cell(row=header_row, column=column, value=header)
        cell.fill = _HEADER_FILL
        cell.font = _HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = _BORDER

    for row_index, row in enumerate(rows, start=header_row + 1):
        for column, value in enumerate(row, start=1):
            cell = sheet.cell(row=row_index, column=column, value=value)
            cell.border = _BORDER
            cell.alignment = Alignment(vertical="top", wrap_text=False)
            if number_formats and column in number_formats:
                cell.number_format = number_formats[column]

    if total_row is not None:
        row_index = header_row + len(rows) + 1
        for column, value in enumerate(total_row, start=1):
            cell = sheet.cell(row=row_index, column=column, value=value)
            cell.font = Font(bold=True)
            cell.fill = PatternFill("solid", fgColor="E7EEF6")
            cell.border = _BORDER
            if number_formats and column in number_formats:
                cell.number_format = number_formats[column]

    for column, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(column)].width = width

    sheet.freeze_panes = f"A{header_row + 1}"
    sheet.auto_filter.ref = f"A{header_row}:{last_column}{header_row + max(len(rows), 1)}"


def build_work_orders_xlsx(
    *,
    title: str,
    subtitle: str,
    rows: list[dict[str, Any]],
    total_cost: float,
) -> bytes:
    """Реестр заявок: одна строка — заявка, внизу итог по стоимости материалов."""
    workbook = Workbook()
    workbook.remove(workbook.active)

    headers = [
        "Номер",
        "Тип",
        "Приоритет",
        "Статус",
        "Оборудование",
        "Инв. №",
        "Цех",
        "Бригада",
        "План: начало",
        "План: окончание",
        "Факт: начало",
        "Факт: окончание",
        "Простой, ч",
        "Материалы, ₽",
    ]
    sheet_rows = [
        [
            item.get("number"),
            item.get("orderType"),
            item.get("priority"),
            item.get("status"),
            item.get("equipmentName"),
            item.get("inventoryNumber"),
            item.get("workshopName"),
            item.get("crewName"),
            item.get("plannedStart"),
            item.get("plannedEnd"),
            item.get("actualStart"),
            item.get("actualEnd"),
            float(item.get("downtimeHours") or 0),
            float(item.get("materialCost") or 0),
        ]
        for item in rows
    ]

    _write_sheet(
        workbook,
        sheet_title="Заявки",
        title=title,
        subtitle=subtitle,
        headers=headers,
        rows=sheet_rows,
        widths=[14, 12, 11, 14, 34, 12, 18, 22, 13, 13, 19, 19, 11, 14],
        number_formats={13: "0.00", 14: "#,##0.00"},
        total_row=[
            f"Итого: {len(sheet_rows)}",
            "", "", "", "", "", "", "", "", "", "", "", "",
            round(total_cost, 2),
        ],
    )
    return _to_bytes(workbook)


def build_materials_xlsx(
    *,
    title: str,
    subtitle: str,
    rows: list[dict[str, Any]],
    total_quantity: float,
    total_cost: float,
) -> bytes:
    """Расход материалов: количество, стоимость, остаток и дефицит."""
    workbook = Workbook()
    workbook.remove(workbook.active)

    headers = [
        "Артикул",
        "Наименование",
        "Ед.",
        "Израсходовано",
        "Стоимость, ₽",
        "Остаток",
        "Минимум",
        "Дефицит",
        "Поставщик",
    ]
    sheet_rows = [
        [
            item.get("sku"),
            item.get("name"),
            item.get("unit"),
            float(item.get("quantity") or 0),
            float(item.get("cost") or 0),
            float(item.get("stock") or 0),
            float(item.get("minStock") or 0),
            float(item.get("deficit") or 0),
            item.get("supplier"),
        ]
        for item in rows
    ]

    _write_sheet(
        workbook,
        sheet_title="Материалы",
        title=title,
        subtitle=subtitle,
        headers=headers,
        rows=sheet_rows,
        widths=[14, 38, 8, 14, 15, 12, 12, 12, 24],
        number_formats={4: "0.00", 5: "#,##0.00", 6: "0.00", 7: "0.00", 8: "0.00"},
        total_row=[
            "Итого", "", "", round(total_quantity, 2), round(total_cost, 2),
            "", "", "", "",
        ],
    )
    return _to_bytes(workbook)


def _to_bytes(workbook: Workbook) -> bytes:
    buffer = BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


__all__ = ["build_materials_xlsx", "build_work_orders_xlsx"]
