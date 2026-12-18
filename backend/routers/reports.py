"""Report generation endpoints for event exports and record downloads."""

from __future__ import annotations
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from backend.core.security import require_report_access
from backend.dependencies import Connection
from backend.services.reporting import build_report_csv, build_report_pdf

router = APIRouter()


@router.get(
    "/api/events/{event_id}/report.csv", dependencies=[Depends(require_report_access)]
)
def export_csv(event_id: str, connection: Connection):
    return Response(
        build_report_csv(connection, event_id),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="event-report-{event_id}.csv"'},
    )


@router.get(
    "/api/events/{event_id}/report.pdf", dependencies=[Depends(require_report_access)]
)
def export_pdf(event_id: str, connection: Connection):
    try:
        content = build_report_pdf(connection, event_id)
    except RuntimeError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="event-report-{event_id}.pdf"'},
    )
