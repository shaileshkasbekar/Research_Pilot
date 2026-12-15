"""Real progress for the live view, derived from the workflow stage stored in the DB.

The percentage is the position of the last *finished* workflow step in the fixed
pipeline order - not a timer or an animation - so it never claims work that has
not happened. Loops (refine/gap search) move the stage back, which is shown honestly.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database.models import AgentLog, Evidence, ResearchProject, Source, Verification

STAGES = [
    ("planner", "Planning research questions"),
    ("research", "Searching and reading sources"),
    ("extract", "Extracting evidence-backed claims"),
    ("verify", "Cross-checking claims"),
    ("analyze", "Analysing findings"),
    ("perspectives", "Multi-perspective analysis"),
    ("write_report", "Writing the report"),
    ("validate_citations", "Validating citations"),
]
STAGE_ALIASES = {"refine_queries": "extract", "gap_search": "verify"}
TERMINAL = {"completed", "failed", "cancelled", "awaiting_approval"}


def project_progress(db: Session, project: ResearchProject) -> dict:
    names = [s[0] for s in STAGES]
    stage = STAGE_ALIASES.get(project.current_stage or "", project.current_stage)
    index = names.index(stage) + 1 if stage in names else 0
    if project.status == "completed":
        percent, label = 100, "Completed"
    elif project.status in ("failed", "cancelled"):
        percent, label = round(index / len(STAGES) * 100), project.status.title()
    elif project.status == "awaiting_approval":
        percent, label = round(1 / len(STAGES) * 100), "Waiting for plan approval"
    elif project.status == "queued":
        percent, label = round(index / len(STAGES) * 100), "Queued"
    else:
        percent = round(index / len(STAGES) * 100)
        label = STAGES[index][1] if index < len(STAGES) else "Finishing"
    pid = project.id
    counts = {
        "sources": db.scalar(select(func.count(Source.id)).where(Source.project_id == pid)) or 0,
        "claims": db.scalar(select(func.count(Evidence.id)).where(Evidence.project_id == pid)) or 0,
        "verified": db.scalar(
            select(func.count(Verification.id)).join(Evidence).where(Evidence.project_id == pid)
        )
        or 0,
    }
    last_log = db.scalar(select(func.max(AgentLog.id)).where(AgentLog.project_id == pid)) or 0
    return {
        "id": pid,
        "status": project.status,
        "current_stage": project.current_stage,
        "stage_index": index,
        "stage_count": len(STAGES),
        "stage_label": label,
        "percent": percent,
        "counts": counts,
        "error_message": project.error_message,
        "follow_up": project.follow_up,
        "last_log_id": last_log,
    }
