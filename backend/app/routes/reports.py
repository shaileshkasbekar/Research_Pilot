import re

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_owned_project
from app.database.models import Report, User
from app.database.session import get_db
from app.schemas import ReportOut, ReportVersionOut
from app.services.docx_service import render_report_docx
from app.services.pdf_service import render_report_pdf
from app.services.report_compare import compare_reports

router = APIRouter(prefix="/api/research", tags=["reports"])
compare_router = APIRouter(prefix="/api/reports", tags=["reports"])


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


@router.get("/{project_id}/report/docx")
def download_docx(
    project_id: int,
    version: int | None = Query(default=None, ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    report = _get_report(db, project_id, version)
    return Response(
        content=render_report_docx(report.content),
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="{_filename(report.title, "docx")}"'},
    )


@compare_router.get("/compare")
def compare(
    base_project_id: int,
    target_project_id: int,
    base_version: int | None = Query(default=None, ge=1),
    target_version: int | None = Query(default=None, ge=1),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Compare two report versions: of the same project, or of two different projects you own.

    Omitted versions mean "latest". Returns added/removed claims, verification-status
    changes, new/removed sources and contradictions, and whether the conclusion changed.
    """
    base_project = get_owned_project(base_project_id, user, db)
    target_project = get_owned_project(target_project_id, user, db)
    base = _get_report(db, base_project.id, base_version)
    target = _get_report(db, target_project.id, target_version)
    diff = compare_reports(base.content, target.content)
    side = lambda p, r: {  # noqa: E731
        "project_id": p.id, "topic": p.topic, "version": r.version, "title": r.title, "origin": r.origin,
        "created_at": r.created_at.isoformat() if r.created_at else None,
    }
    return {"base": side(base_project, base), "target": side(target_project, target), **diff}
