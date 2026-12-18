import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import get_current_user, get_owned_project
from app.core.rate_limit import rate_limit
from app.database.models import AgentLog, Report, ReportQuestion, ResearchProject, User
from app.database.session import get_db
from app.llm.client import add_usage
from app.schemas import AskRequest, ReportOut, ReportQuestionOut, ReportVersionOut, ShareOut
from app.services.docx_service import render_report_docx
from app.services.pdf_service import render_report_pdf
from app.services.report_compare import compare_reports

logger = logging.getLogger(__name__)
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


# ------------------------------------------------------------------ sharing
def share_out(project: ResearchProject) -> ShareOut:
    path = f"/shared/{project.share_token}"
    return ShareOut(
        token=project.share_token,
        path=path,
        url=get_settings().app_base_url.rstrip("/") + path,
        shared_at=project.shared_at,
    )


@router.post("/{project_id}/share", response_model=ShareOut)
def create_share_link(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Create (or return the existing) read-only public link to the latest report."""
    project = get_owned_project(project_id, user, db)
    _get_report(db, project.id, None)  # 404 when there is nothing to share yet
    if not project.share_token:
        project.share_token = secrets.token_urlsafe(24)
        project.shared_at = datetime.now(timezone.utc)
        db.add(AgentLog(project_id=project.id, agent="system", message="Public read-only link created"))
        db.commit()
    return share_out(project)


@router.delete("/{project_id}/share", status_code=status.HTTP_204_NO_CONTENT)
def revoke_share_link(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    if project.share_token:
        project.share_token = None
        project.shared_at = None
        db.add(AgentLog(project_id=project.id, agent="system", message="Public link revoked"))
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------ ask the report
def qa_services():
    """(llm, vector_store) used to answer questions; replaced with fakes in tests."""
    from app.llm.client import LLMService
    from app.rag.vector_store import VectorStore

    return LLMService(), VectorStore()


@router.get("/{project_id}/questions", response_model=list[ReportQuestionOut])
def list_questions(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_owned_project(project_id, user, db)
    return db.scalars(
        select(ReportQuestion).where(ReportQuestion.project_id == project_id).order_by(ReportQuestion.id.desc()).limit(50)
    ).all()


@router.post(
    "/{project_id}/ask",
    response_model=ReportQuestionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit("ask", "research_rate_limit_per_minute"))],
)
def ask_report(
    project_id: int,
    body: AskRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    services=Depends(qa_services),
):
    """Answer a question about the report from the project's own sources, with citations."""
    from app.services.report_qa import answer_question

    project = get_owned_project(project_id, user, db)
    report = _get_report(db, project.id, None)
    if project.status not in ("completed", "failed", "cancelled"):
        raise HTTPException(status_code=409, detail="Wait until the research has finished before asking questions")
    since = datetime.now(timezone.utc) - timedelta(days=1)
    used = db.scalar(
        select(func.count(ReportQuestion.id))
        .join(ResearchProject, ResearchProject.id == ReportQuestion.project_id)
        .where(ResearchProject.owner_id == user.id, ReportQuestion.created_at >= since)
    ) or 0
    limit = get_settings().max_questions_per_day
    if used >= limit:
        raise HTTPException(status_code=429, detail=f"Daily limit of {limit} questions reached. Try again tomorrow.")
    llm, vector_store = services
    try:
        answer = answer_question(db, project, body.question, llm, vector_store)
    except Exception as exc:  # noqa: BLE001 - model or network trouble
        logger.warning("Report Q&A failed for project %s: %s", project.id, exc)
        raise HTTPException(status_code=502, detail="The AI model could not answer right now. Please try again.") from exc
    row = ReportQuestion(project_id=project.id, report_version=report.version, question=body.question, answer=answer)
    db.add(row)
    metrics = dict(project.metrics or {})
    metrics["llm_usage"] = add_usage(metrics.get("llm_usage"), answer.get("llm_usage"))
    project.metrics = metrics
    db.commit()
    db.refresh(row)
    return row
