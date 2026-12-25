from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import AppError
from app.core.security import AuthenticatedUser, get_current_user
from app.models.entities import Report
from app.reports.exporter import export_markdown, generate_pdf
from app.schemas.reports import ReportDetailResponse, ReportResponse

router = APIRouter(tags=["reports"])


def _get_owned_report(db: Session, user_id: str, report_id: str) -> Report:
    report = db.scalar(
        select(Report).where(Report.id == report_id, Report.user_id == user_id)
    )
    if report is None:
        raise AppError(code="NOT_FOUND", message="Report not found.", status_code=404)
    return report


@router.get("/api/reports", response_model=list[ReportResponse])
def list_reports(
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ReportResponse]:
    rows = db.scalars(
        select(Report)
        .where(Report.user_id == current_user.uid)
        .order_by(desc(Report.created_at))
    ).all()
    return [
        ReportResponse(
            id=r.id,
            task_id=r.task_id,
            title=r.title,
            version=r.version,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]


@router.get("/api/reports/{report_id}", response_model=ReportDetailResponse)
def get_report(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ReportDetailResponse:
    r = _get_owned_report(db, current_user.uid, report_id)
    return ReportDetailResponse(
        id=r.id,
        task_id=r.task_id,
        title=r.title,
        version=r.version,
        content_markdown=r.content_markdown,
        created_at=r.created_at,
        updated_at=r.updated_at,
    )


@router.delete("/api/reports/{report_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_report(
    report_id: str,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    r = _get_owned_report(db, current_user.uid, report_id)
    db.delete(r)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/api/reports/{report_id}/export")
def export_report(
    report_id: str,
    format: Literal["pdf", "markdown"] = Query(default="markdown"),
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    r = _get_owned_report(db, current_user.uid, report_id)
    if format == "pdf":
        pdf_bytes = generate_pdf(r.title, r.content_markdown)
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={"Content-Disposition": f'attachment; filename="report-{r.id[:8]}.pdf"'},
        )
    md_bytes = export_markdown(r.title, r.content_markdown)
    return Response(
        content=md_bytes,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="report-{r.id[:8]}.md"'},
    )
