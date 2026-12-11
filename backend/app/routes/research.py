from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import get_current_user, get_owned_project
from app.database.models import AgentLog, Evidence, Report, ResearchProject, ResearchQuestion, User
from app.database.session import get_db
from app.schemas import (
    ApproveRequest,
    ClaimOut,
    LogOut,
    ProjectDetail,
    ProjectSummary,
    QuestionOut,
    ResearchCreate,
    SourceOut,
    VerificationOut,
)
from app.services.task_runner import submit_research

router = APIRouter(prefix="/api/research", tags=["research"])
ACTIVE = ("queued", "planning", "running")


def _has_report(db: Session, project_id: int) -> bool:
    return bool(db.scalar(select(func.count(Report.id)).where(Report.project_id == project_id)))


def _summary(db: Session, p: ResearchProject) -> ProjectSummary:
    out = ProjectSummary.model_validate(p)
    out.report_available = _has_report(db, p.id)
    return out


def _detail(db: Session, p: ResearchProject) -> ProjectDetail:
    db.refresh(p)
    numbers = {s.id: s.citation_number for s in p.sources}
    evidence = db.scalars(select(Evidence).where(Evidence.project_id == p.id).order_by(Evidence.id)).all()
    claims = [
        ClaimOut(
            id=e.id,
            claim_key=e.claim_key,
            claim=e.claim,
            claim_type=e.claim_type,
            supporting_quote=e.supporting_quote,
            question_index=e.question_index,
            source_number=numbers.get(e.source_id, 0),
            verification=VerificationOut.model_validate(e.verification) if e.verification else None,
        )
        for e in evidence
    ]
    logs = db.scalars(
        select(AgentLog).where(AgentLog.project_id == p.id, AgentLog.level != "debug").order_by(AgentLog.id.desc()).limit(200)
    ).all()
    return ProjectDetail(
        **_summary(db, p).model_dump(),
        plan=p.plan,
        analysis=p.analysis,
        questions=[QuestionOut.model_validate(q) for q in p.questions],
        sources=[SourceOut.model_validate(s) for s in p.sources],
        claims=claims,
        logs=[LogOut.model_validate(entry) for entry in reversed(logs)],
    )


@router.post("", response_model=ProjectDetail, status_code=status.HTTP_202_ACCEPTED)
def create_research(body: ResearchCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=1)
    used = db.scalar(
        select(func.count(ResearchProject.id)).where(
            ResearchProject.owner_id == user.id, ResearchProject.created_at >= since
        )
    )
    limit = get_settings().max_research_per_day
    if used >= limit:
        raise HTTPException(status_code=429, detail=f"Daily limit of {limit} research runs reached. Try again tomorrow.")
    project = ResearchProject(
        owner_id=user.id, topic=body.topic, depth=body.depth, require_plan_approval=body.require_plan_approval
    )
    db.add(project)
    db.commit()
    submit_research(project.id)
    return _detail(db, project)


@router.get("", response_model=list[ProjectSummary])
def list_research(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    projects = db.scalars(
        select(ResearchProject)
        .where(ResearchProject.owner_id == user.id)
        .order_by(ResearchProject.created_at.desc())
        .limit(100)
    ).all()
    with_reports = set(
        db.scalars(select(Report.project_id).where(Report.project_id.in_([p.id for p in projects])).distinct()).all()
    )
    out = []
    for p in projects:
        s = ProjectSummary.model_validate(p)
        s.report_available = p.id in with_reports
        out.append(s)
    return out


@router.get("/{project_id}", response_model=ProjectDetail)
def get_research(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _detail(db, get_owned_project(project_id, user, db))


@router.post("/{project_id}/approve", response_model=ProjectDetail)
def approve_plan(
    project_id: int, body: ApproveRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Human-in-the-loop: the user approves (optionally edits) the plan, then research resumes."""
    project = get_owned_project(project_id, user, db)
    if project.status != "awaiting_approval":
        raise HTTPException(status_code=409, detail="This research is not waiting for plan approval")
    if body.questions:
        db.execute(delete(ResearchQuestion).where(ResearchQuestion.project_id == project.id))
        for i, q in enumerate(body.questions):
            db.add(ResearchQuestion(project_id=project.id, position=i, question=q.question.strip(), search_queries=q.search_queries))
    project.status = "queued"
    db.add(AgentLog(project_id=project.id, agent="system", message="Plan approved by user"))
    db.commit()
    db.expire(project, ["questions"])
    submit_research(project.id)
    return _detail(db, project)


@router.post("/{project_id}/cancel", response_model=ProjectDetail)
def cancel_research(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    if project.status not in ACTIVE + ("awaiting_approval",):
        raise HTTPException(status_code=409, detail="Only active research can be cancelled")
    project.status = "cancelled"
    db.add(AgentLog(project_id=project.id, agent="system", level="warning", message="Cancellation requested"))
    db.commit()
    return _detail(db, project)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_research(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    project = get_owned_project(project_id, user, db)
    if project.status in ACTIVE:
        raise HTTPException(status_code=409, detail="Cancel the research before deleting it")
    db.delete(project)
    db.commit()
    try:
        from app.rag.vector_store import VectorStore

        VectorStore().delete_project(project_id)
    except Exception:  # noqa: BLE001 - vector cleanup is best-effort
        pass
    return Response(status_code=status.HTTP_204_NO_CONTENT)
