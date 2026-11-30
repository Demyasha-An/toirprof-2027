"""Сборка PDF-отчётов (ReportLab): сводка по цеху и простои.

Модуль только рисует — данные приходят из ``app/services/reports.py``.
Шрифт DejaVu Sans с кириллицей лежит рядом в ``fonts/`` и регистрируется при
первом использовании; если его нет, ищутся системные шрифты, в крайнем
случае — встроенный Helvetica (без кириллицы).
"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

_FONT_DIR = Path(__file__).resolve().parent / "fonts"

# Кандидаты на шрифт с поддержкой кириллицы: сначала встроенный, потом системный.
_FONT_CANDIDATES = (
    (_FONT_DIR / "DejaVuSans.ttf", _FONT_DIR / "DejaVuSans-Bold.ttf"),
    (Path("C:/Windows/Fonts/arial.ttf"), Path("C:/Windows/Fonts/arialbd.ttf")),
    (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
    ),
)

FONT_REGULAR = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
_fonts_ready = False


def _register_fonts() -> None:
    """Регистрирует первый доступный кириллический шрифт (один раз на процесс)."""
    global FONT_REGULAR, FONT_BOLD, _fonts_ready
    if _fonts_ready:
        return
    _fonts_ready = True

    for regular, bold in _FONT_CANDIDATES:
        try:
            if not regular.exists():
                continue
            pdfmetrics.registerFont(TTFont("ToirRegular", str(regular)))
            pdfmetrics.registerFont(
                TTFont("ToirBold", str(bold if bold.exists() else regular))
            )
            pdfmetrics.registerFontFamily(
                "ToirRegular", normal="ToirRegular", bold="ToirBold"
            )
            FONT_REGULAR = "ToirRegular"
            FONT_BOLD = "ToirBold"
            return
        except Exception:  # noqa: BLE001 — пробуем следующий шрифт
            continue


def _styles() -> dict[str, ParagraphStyle]:
    _register_fonts()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle(
            "ToirTitle",
            parent=base["Title"],
            fontName=FONT_BOLD,
            fontSize=16,
            leading=20,
            spaceAfter=4 * mm,
            alignment=TA_CENTER,
        ),
        "subtitle": ParagraphStyle(
            "ToirSubtitle",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=9,
            leading=12,
            textColor=colors.HexColor("#444444"),
            alignment=TA_CENTER,
            spaceAfter=6 * mm,
        ),
        "heading": ParagraphStyle(
            "ToirHeading",
            parent=base["Heading2"],
            fontName=FONT_BOLD,
            fontSize=11,
            leading=14,
            spaceBefore=4 * mm,
            spaceAfter=2 * mm,
            alignment=TA_LEFT,
        ),
        "cell": ParagraphStyle(
            "ToirCell",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=8,
            leading=10,
        ),
        "cell_bold": ParagraphStyle(
            "ToirCellBold",
            parent=base["Normal"],
            fontName=FONT_BOLD,
            fontSize=8,
            leading=10,
        ),
        "footer": ParagraphStyle(
            "ToirFooter",
            parent=base["Normal"],
            fontName=FONT_REGULAR,
            fontSize=7,
            leading=9,
            textColor=colors.HexColor("#777777"),
        ),
    }


def _table_style(header: bool = True) -> TableStyle:
    commands: list[tuple[Any, ...]] = [
        ("FONTNAME", (0, 0), (-1, -1), FONT_REGULAR),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("LEADING", (0, 0), (-1, -1), 10),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#B8C2CC")),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        commands += [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), FONT_BOLD),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F9")]),
        ]
    return TableStyle(commands)


def _doc(buffer: BytesIO, *, landscape_mode: bool) -> SimpleDocTemplate:
    page = landscape(A4) if landscape_mode else A4
    return SimpleDocTemplate(
        buffer,
        pagesize=page,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title="ТОиР-Проф",
        author="ТОиР-Проф",
    )


def _paragraph(text: Any, style: ParagraphStyle) -> Paragraph:
    """Экранирует текст для Paragraph и переносит длинные строки."""
    value = "" if text is None else str(text)
    value = value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return Paragraph(value, style)


def _cell_table(
    header: list[str],
    rows: list[list[Any]],
    widths: list[float],
    styles: dict[str, ParagraphStyle],
) -> Table:
    data: list[list[Any]] = [[_paragraph(col, styles["cell_bold"]) for col in header]]
    for row in rows:
        data.append([_paragraph(value, styles["cell"]) for value in row])
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(_table_style())
    return table


# ---------------------------------------------------------------------------
# Сводка по цеху
# ---------------------------------------------------------------------------


def _num(value: Any) -> str:
    """Число в формате «1 234,56» без лишних нулей."""
    if value is None:
        return "—"
    if isinstance(value, str):
        return value
    try:
        number = float(value)
    except (TypeError, ValueError):
        return str(value)
    if number == int(number):
        return f"{int(number):,}".replace(",", " ")
    formatted = f"{number:,.2f}".replace(",", " ").replace(".", ",")
    return formatted


def build_workshop_summary_pdf(
    *,
    title: str,
    subtitle: str,
    sections: list[dict[str, Any]],
    footer_note: str | None = None,
) -> bytes:
    """PDF «Сводка по цеху»: секции из БД-функции generate_workshop_report."""
    buffer = BytesIO()
    doc = _doc(buffer, landscape_mode=False)
    styles = _styles()
    story: list[Any] = [
        Paragraph(title, styles["title"]),
        Paragraph(subtitle, styles["subtitle"]),
    ]

    available = doc.width
    for section in sections:
        heading = section.get("section") or "Раздел"
        story.append(Paragraph(heading, styles["heading"]))
        rows = section.get("rows") or []
        data: list[list[Any]] = [
            [
                _paragraph("Показатель", styles["cell_bold"]),
                _paragraph("Значение", styles["cell_bold"]),
                _paragraph("Примечание", styles["cell_bold"]),
            ]
        ]
        for row in rows:
            data.append(
                [
                    _paragraph(row.get("item"), styles["cell"]),
                    _paragraph(_num(row.get("value")), styles["cell"]),
                    _paragraph(row.get("note") or "", styles["cell"]),
                ]
            )
        table = Table(data, colWidths=[available * 0.5, available * 0.2, available * 0.3], repeatRows=1)
        table.setStyle(_table_style())
        story.append(table)

    if footer_note:
        story.append(Spacer(1, 8 * mm))
        story.append(Paragraph(footer_note, styles["footer"]))

    doc.build(story)
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Простои
# ---------------------------------------------------------------------------

_DOWNTIME_HEADER = [
    "№ заявки",
    "Оборудование",
    "Инв. №",
    "Цех",
    "Начало",
    "Окончание",
    "Простой, ч",
]


def build_downtime_pdf(
    *,
    title: str,
    subtitle: str,
    orders: list[dict[str, Any]],
    totals: dict[str, Any],
    top_equipment: list[dict[str, Any]],
    footer_note: str | None = None,
) -> bytes:
    """PDF «Простои»: таблица выполненных заявок, итоги и топ оборудования."""
    buffer = BytesIO()
    doc = _doc(buffer, landscape_mode=True)
    styles = _styles()
    story: list[Any] = [
        Paragraph(title, styles["title"]),
        Paragraph(subtitle, styles["subtitle"]),
    ]

    rows: list[list[Any]] = []
    for item in orders:
        rows.append(
            [
                item.get("number"),
                item.get("equipmentName"),
                item.get("inventoryNumber"),
                item.get("workshopName"),
                item.get("start"),
                item.get("end"),
                _num(item.get("hours")),
            ]
        )
    rows.append(
        [
            "Итого",
            f"заявок: {totals.get('orders', 0)}",
            "",
            "",
            "",
            "",
            _num(totals.get("hours", 0)),
        ]
    )

    available = doc.width
    widths = [
        available * 0.10,
        available * 0.27,
        available * 0.11,
        available * 0.13,
        available * 0.13,
        available * 0.13,
        available * 0.13,
    ]
    story.append(_cell_table(_DOWNTIME_HEADER, rows, widths, styles))

    if top_equipment:
        story.append(Paragraph("Топ-5 оборудования по простою", styles["heading"]))
        top_header = ["Инв. №", "Оборудование", "Цех", "Заявок", "Простой, ч", "Доля, %"]
        top_rows = [
            [
                item.get("inventoryNumber"),
                item.get("name"),
                item.get("workshopName"),
                item.get("ordersCount"),
                _num(item.get("hours")),
                _num(item.get("sharePercent")),
            ]
            for item in top_equipment
        ]
        top_widths = [
            available * 0.12,
            available * 0.38,
            available * 0.16,
            available * 0.10,
            available * 0.12,
            available * 0.12,
        ]
        story.append(_cell_table(top_header, top_rows, top_widths, styles))

    if footer_note:
        story.append(Spacer(1, 6 * mm))
        story.append(Paragraph(footer_note, styles["footer"]))

    doc.build(story)
    return buffer.getvalue()


__all__ = ["build_downtime_pdf", "build_workshop_summary_pdf"]
