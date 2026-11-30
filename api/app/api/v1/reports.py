"""Роутер отчётов: каталог типов, экспорт, скачивание по временной ссылке."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.rbac import CurrentUser, scope_workshop_id
from app.schemas.common import Envelope
from app.schemas.reports import (
    ReportExportRequest,
    ReportLinkOut,
    ReportTypeOut,
)
from app.services import reports as reports_service

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get(
    "",
    response_model=Envelope[list[ReportTypeOut]],
    summary="Доступные отчёты",
    description=(
        "Каталог типов отчётов: код, название, формат (pdf/xlsx) и параметры. "
        "Для экспорта — POST /api/reports/export."
    ),
)
def list_reports(user: CurrentUser) -> Envelope[list[ReportTypeOut]]:
    """Список типов отчётов."""
    return Envelope(
        success=True, data=reports_service.list_report_types(), message="OK"
    )


@router.post(
    "/export",
    response_model=Envelope[ReportLinkOut],
    summary="Сформировать отчёт",
    description=(
        "Генерирует PDF/XLSX и возвращает временную ссылку. Файл живёт "
        "REPORT_TTL_SECONDS (по умолчанию 15 с), после — 410 Gone. "
        "Мастер ограничен своим цехом."
    ),
    responses={
        400: {"description": "Неизвестный тип или неверный период"},
        410: {"description": "Ссылка истекла при скачивании"},
    },
)
def export_report(
    payload: ReportExportRequest,
    user: CurrentUser,
    db: Annotated[Session, Depends(get_db)],
) -> Envelope[ReportLinkOut]:
    """Экспорт отчёта."""
    workshop_id = scope_workshop_id(user, payload.params.workshop_id)
    link = reports_service.export_report(
        db,
        report_type=payload.report_type,
        date_from=payload.params.date_from,
        date_to=payload.params.date_to,
        workshop_id=workshop_id,
        user=user,
    )
    return Envelope(
        success=True,
        data=link,
        message="Отчёт сформирован: ссылка действует ограниченное время",
    )


@router.get(
    "/download/{token}",
    summary="Скачать отчёт по временной ссылке",
    description=(
        "Отдаёт файл, пока не истёк TTL. Неизвестный токен — 404, истёкший — 410. "
        "Ссылка самодостаточна: токен и есть право доступа."
    ),
    response_class=FileResponse,
    responses={
        200: {"description": "Файл отчёта"},
        404: {"description": "Неизвестный токен"},
        410: {"description": "Срок действия ссылки истёк"},
    },
)
def download_report(
    token: Annotated[str, Path(min_length=8, max_length=64)],
) -> FileResponse:
    """Скачивание отчёта."""
    record = reports_service.resolve_download(token)
    return FileResponse(
        path=record.path,
        media_type=record.content_type,
        filename=record.file_name,
        headers={"Cache-Control": "no-store"},
    )


__all__ = ["router"]
