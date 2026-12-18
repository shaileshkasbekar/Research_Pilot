"""Read-only public report links (no login).

Only the latest report of a project whose owner created a share link is visible;
the response carries no owner information. Revoking the link makes it 404 again.
"""
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.rate_limit import rate_limit
from app.database.models import Report, ResearchProject
from app.database.session import get_db
from app.routes.reports import _filename
from app.schemas import PublicReportOut
from app.services.pdf_service import render_report_pdf

router = APIRouter(
    prefix="/api/public", tags=["public"], dependencies=[Depends(rate_limit("public", "public_rate_limit_per_minute"))]
)


def _shared(db: Session, token: str) -> tuple[ResearchProject, Report]:
    project = db.scalar(select(ResearchProject).where(ResearchProject.share_token == token)) if 16 <= len(token) <= 64 else None
    report = (
        db.scalars(select(Report).where(Report.project_id == project.id).order_by(Report.version.desc()).limit(1)).first()
        if project
        else None
    )
    if project is None or report is None:
        raise HTTPException(status_code=404, detail="This shared report does not exist or the link was turned off")
    return project, report


@router.get("/reports/{token}", response_model=PublicReportOut)
def public_report(token: str, db: Session = Depends(get_db)):
    project, report = _shared(db, token)
    return PublicReportOut(
        topic=project.topic,
        depth=project.depth,
        title=report.title,
        version=report.version,
        content=report.content,
        citation_stats=report.citation_stats,
        created_at=report.created_at,
        shared_at=project.shared_at,
    )


@router.get("/reports/{token}/pdf")
def public_report_pdf(token: str, db: Session = Depends(get_db)):
    _, report = _shared(db, token)
    return Response(
        content=render_report_pdf(report.content),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{_filename(report.title, "pdf")}"'},
    )
