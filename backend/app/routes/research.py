from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import get_current_user, get_owned_project
from app.core.rate_limit import rate_limit
from app.database.models import AgentLog, Document, Evidence, Report, ResearchProject, ResearchQuestion, Source, User
from app.database.session import get_db
from app.schemas import (
    ApproveRequest,
    ClaimOut,
    FollowUpRequest,
    LogOut,
    ProgressOut,
    ProjectDetail,
    ProjectPage,
    ProjectSummary,
    QuestionOut,
    ResearchCreate,
    ScheduleRequest,
    SourceOut,
    VerificationOut,
)
from app.routes.documents import document_out
from app.services.follow_up import queue_round, user_follow_up_rounds
from app.services.scheduler import utcnow_naive
from app.services.progress import project_progress
from app.services.task_runner import submit_research

router = APIRouter(prefix="/api/research", tags=["research"])
ACTIVE = ("queued", "planning", "running")
research_limit = rate_limit("research", "research_rate_limit_per_minute")


def _has_report(db: Session, project_id: int) -> bool:
    return bool(db.scalar(select(func.count(Report.id)).where(Report.project_id == project_id)))


def _summary(db: Session, p: ResearchProject) -> ProjectSummary:
    out = ProjectSummary.model_validate(p)
    out.report_available = _has_report(db, p.id)
    out.shared = bool(p.share_token)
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
        perspectives=p.perspectives,
        follow_up=p.follow_up,
        share_token=p.share_token,
        documents=[document_out(d) for d in p.documents],
        questions=[QuestionOut.model_validate(q) for q in p.questions],
        sources=[SourceOut.model_validate(s) for s in p.sources],
        claims=claims,
        logs=[LogOut.model_validate(entry) for entry in reversed(logs)],
    )


@router.post(
    "", response_model=ProjectDetail, status_code=status.HTTP_202_ACCEPTED, dependencies=[Depends(research_limit)]
)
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
    doc_ids = list(dict.fromkeys(body.document_ids))
    max_docs = get_settings().max_documents_per_project
    if len(doc_ids) > max_docs:
        raise HTTPException(status_code=422, detail=f"At most {max_docs} documents can be used in one research project")
    documents = db.scalars(select(Document).where(Document.id.in_(doc_ids), Document.owner_id == user.id)).all() if doc_ids else []
    if len(documents) != len(doc_ids):
        raise HTTPException(status_code=404, detail="Document not found")
    if any(d.project_id is not None for d in documents):
        raise HTTPException(status_code=409, detail="A document is already used by another research project; upload it again")
    project = ResearchProject(
        owner_id=user.id,
        topic=body.topic,
        depth=body.depth,
        require_plan_approval=body.require_plan_approval,
        include_academic=body.include_academic,
    )
    db.add(project)
    db.flush()
    for d in documents:
        d.project_id = project.id
    db.commit()
    submit_research(project.id)
    return _detail(db, project)


@router.get("", response_model=ProjectPage)
def list_research(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    q: str | None = Query(default=None, max_length=200),
    status_filter: str | None = Query(default=None, alias="status", max_length=32),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Paginated history with optional text search and status filter."""
    where = [ResearchProject.owner_id == user.id]
    if q and q.strip():
        where.append(ResearchProject.topic.ilike(f"%{q.strip()}%"))
    if status_filter == "active":
        where.append(ResearchProject.status.in_(ACTIVE + ("awaiting_approval",)))
    elif status_filter:
        where.append(ResearchProject.status == status_filter)
    total = db.scalar(select(func.count(ResearchProject.id)).where(*where)) or 0
    projects = db.scalars(
        select(ResearchProject)
        .where(*where)
        .order_by(ResearchProject.created_at.desc(), ResearchProject.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    with_reports = set(
        db.scalars(select(Report.project_id).where(Report.project_id.in_([p.id for p in projects])).distinct()).all()
    )
    items = []
    for p in projects:
        item = ProjectSummary.model_validate(p)
        item.report_available = p.id in with_reports
        item.shared = bool(p.share_token)
        items.append(item)
    return ProjectPage(items=items, total=total, page=page, page_size=page_size)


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


@router.post(
    "/{project_id}/follow-up",
    response_model=ProjectDetail,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(research_limit)],
)
def start_follow_up(
    project_id: int, body: FollowUpRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """User-controlled follow-up research: investigate new questions on top of a completed project.

    Existing evidence is kept; only the new questions are searched. A new report
    version is created and its differences from the previous version are recorded.
    """
    project = get_owned_project(project_id, user, db)
    if project.status != "completed" or not _has_report(db, project.id):
        raise HTTPException(status_code=409, detail="Follow-up research needs a completed project with a report")
    limit = get_settings().max_follow_ups_per_project
    if user_follow_up_rounds(project) >= limit:
        raise HTTPException(status_code=429, detail=f"This project already used its {limit} follow-up rounds")
    existing = {q.question.lower() for q in project.questions}
    new_questions = [q for q in body.questions if q.lower() not in existing]
    if not new_questions:
        raise HTTPException(status_code=422, detail="These questions were already researched in this project")
    queue_round(db, project, kind="follow_up", new_questions=new_questions)
    db.commit()
    db.expire(project, ["questions"])
    submit_research(project.id)
    return _detail(db, project)


@router.put("/{project_id}/schedule", response_model=ProjectDetail)
def set_schedule(
    project_id: int, body: ScheduleRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    """Scheduled refresh: every N days, search this project's questions again for new sources
    and write a new report version with a "What changed" section. `interval_days: null` turns it off."""
    project = get_owned_project(project_id, user, db)
    if body.interval_days is None:
        project.refresh_interval_days = None
        project.next_refresh_at = None
        message = "Scheduled refresh turned off"
    else:
        if not _has_report(db, project.id):
            raise HTTPException(status_code=409, detail="A schedule needs a project with a finished report")
        limit = get_settings().max_refreshes_per_project
        if (project.refresh_count or 0) >= limit:
            raise HTTPException(status_code=429, detail=f"This project already had its {limit} scheduled refreshes")
        project.refresh_interval_days = body.interval_days
        project.next_refresh_at = utcnow_naive() + timedelta(days=body.interval_days)
        message = f"Scheduled refresh every {body.interval_days} day(s)"
    db.add(AgentLog(project_id=project.id, agent="system", message=message))
    db.commit()
    return _detail(db, project)


@router.get("/{project_id}/progress", response_model=ProgressOut)
def get_progress(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Lightweight status for polling clients (the live view normally uses the SSE stream)."""
    return project_progress(db, get_owned_project(project_id, user, db))


@router.get("/{project_id}/logs", response_model=list[LogOut])
def get_logs(
    project_id: int,
    after_id: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    get_owned_project(project_id, user, db)
    return db.scalars(
        select(AgentLog)
        .where(AgentLog.project_id == project_id, AgentLog.id > after_id, AgentLog.level != "debug")
        .order_by(AgentLog.id)
        .limit(limit)
    ).all()


@router.get("/{project_id}/graph")
def knowledge_graph(project_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Knowledge graph built from stored data: topic -> questions -> claims <-> sources.

    Edges: 'asks' (topic->question), 'answers' (claim->question), 'extracted_from'
    (claim->origin source), 'supports' / 'contradicts' (other source -> claim, from verification).
    """
    from app.services.knowledge_graph import build_knowledge_graph

    return build_knowledge_graph(db, get_owned_project(project_id, user, db))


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
