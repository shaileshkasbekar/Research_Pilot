import re

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned_project
from app.database.models import Report, User
from app.database.session import get_db
from app.schemas import ReportOut, ReportVersionOut
from app.services.pdf_service import render_report_pdf

router = APIRouter(prefix="/api/research", tags=["reports"])


def _get_report(db: Session, project_id: int, version: int | None) -> Report:
    q = select(Report).where(Report.project_id == project_id)
    q = q.where(Report.version == version) if version else q.order_by(Report.version.desc())
    report = db.scalars(q.limit(1)).first()
    if report is None:
        raise HTTPException(status_code=404, detail="No report is available for this research yet")
    return report


def _filename(title: str, ext: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", title).strip("-").lower()[:60] or "research-report"
    return f"{slug}.{ext}"


@router.get("/{project_id}/report", response_model=ReportOut)
def get_report(
    project_id: int,
    version: int | None = Query(default=None, ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    return _get_report(db, project_id, version)


@router.get("/{project_id}/reports", response_model=list[ReportVersionOut])
def list_report_versions(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return db.scalars(select(Report).where(Report.project_id == project_id).order_by(Report.version.desc())).all()


@router.get("/{project_id}/report/pdf")
def download_pdf(
    project_id: int,
    version: int | None = Query(default=None, ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    report = _get_report(db, project_id, version)
    pdf = render_report_pdf(report.content)
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{_filename(report.title, "pdf")}"'},
    )


@router.get("/{project_id}/report/markdown")
def download_markdown(
    project_id: int,
    version: int | None = Query(default=None, ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    report = _get_report(db, project_id, version)
    return Response(
        content=report.markdown,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{_filename(report.title, "md")}"'},
    )
