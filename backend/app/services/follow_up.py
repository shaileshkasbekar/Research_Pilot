"""Queue a new research round on a completed project.

Used by user-requested follow-up questions and by the scheduled refresh. Existing
evidence is kept; only the given questions are searched, and the new report version
records what changed.
"""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import AgentLog, Evidence, ResearchProject, ResearchQuestion, Source


def queue_round(
    db: Session,
    project: ResearchProject,
    *,
    kind: str,
    new_questions: list[str] | None = None,
    refresh_queries: list[str] | None = None,
) -> None:
    """kind="follow_up": add `new_questions` and research them.
    kind="refresh": search the existing questions again with `refresh_queries` (to find new sources).
    The caller commits and submits the run."""
    positions: list[int] = []
    if kind == "follow_up":
        start = (db.scalar(select(func.max(ResearchQuestion.position)).where(ResearchQuestion.project_id == project.id)) or 0) + 1
        for offset, question in enumerate(new_questions or []):
            db.add(ResearchQuestion(project_id=project.id, position=start + offset, question=question, search_queries=[question[:150]]))
            positions.append(start + offset)
    previous_queries = list((project.follow_up or {}).get("previous_queries") or [])
    project.follow_up = {
        "previous_queries": previous_queries,
        "status": "queued",
        "kind": kind,
        "round": (project.follow_up_round or 0) + 1,
        "questions": list(new_questions or []),
        "question_positions": positions,
        "refresh_queries": list(refresh_queries or []),
        "requested_at": datetime.now(timezone.utc).isoformat(),
        "sources_before": db.scalar(select(func.count(Source.id)).where(Source.project_id == project.id)) or 0,
        "claims_before": db.scalar(select(func.count(Evidence.id)).where(Evidence.project_id == project.id)) or 0,
    }
    project.status = "queued"
    project.error_message = None
    if kind == "refresh":
        message = "Scheduled refresh started: searching for new sources on this topic"
        details = {"queries": list(refresh_queries or [])}
    else:
        message = f"Follow-up research requested with {len(new_questions or [])} new question(s)"
        details = {"questions": list(new_questions or [])}
    db.add(AgentLog(project_id=project.id, agent="system", message=message, details=details))


def user_follow_up_rounds(project: ResearchProject) -> int:
    """Rounds the user asked for (scheduled refreshes do not use up the follow-up allowance)."""
    return max(0, (project.follow_up_round or 0) - (project.refresh_count or 0))
