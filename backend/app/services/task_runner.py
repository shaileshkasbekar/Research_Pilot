"""Background execution of research runs.

A research run takes 1-5 minutes, far longer than an HTTP request should wait.
The API therefore only *queues* the run and returns immediately (HTTP 202);
the UI polls for progress.

Two interchangeable backends:
- thread (default): an in-process thread pool. Zero setup, ideal for development.
- celery: tasks go through Redis to separate worker processes. Survives API restarts
  and scales horizontally; used in docker-compose / production.
"""
import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select

from app.config import get_settings
from app.database.models import AgentLog, ResearchProject
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)
_executor: ThreadPoolExecutor | None = None


def submit_research(project_id: int) -> None:
    settings = get_settings()
    if settings.task_backend == "celery":
        from app.worker.celery_app import run_research_task

        run_research_task.delay(project_id)
        return
    global _executor
    if _executor is None:
        _executor = ThreadPoolExecutor(max_workers=settings.thread_workers, thread_name_prefix="research")
    from app.services.research_runner import run_research

    _executor.submit(run_research, project_id)


def recover_interrupted_runs() -> None:
    """Mark runs that can no longer finish as failed (or restore completed follow-ups).

    - thread backend: every active run died with the previous process.
    - celery backend: workers survive API restarts, so only runs with no new log
      for `stale_run_minutes` are treated as stuck.
    """
    settings = get_settings()
    with SessionLocal() as db:
        active = select(ResearchProject).where(ResearchProject.status.in_(("queued", "planning", "running")))
        projects = db.scalars(active).all()
        if settings.task_backend == "celery":
            cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=settings.stale_run_minutes)
            stuck = []
            for p in projects:
                last = db.scalar(select(func.max(AgentLog.created_at)).where(AgentLog.project_id == p.id)) or p.created_at
                if last is not None and last.replace(tzinfo=None) < cutoff:
                    stuck.append(p)
            projects = stuck
        for p in projects:
            follow = dict(p.follow_up or {})
            if follow.get("status") == "queued":
                # A follow-up round died: the previous report is still valid.
                follow["status"] = "failed"
                p.follow_up = follow
                p.status = "completed"
                p.error_message = "Follow-up research was interrupted by a server restart."
            else:
                p.status = "failed"
                p.error_message = "Interrupted by a server restart. Please start a new research run."
            db.add(AgentLog(project_id=p.id, agent="system", level="error", message="Interrupted by a server restart"))
        db.commit()
        if projects:
            logger.warning("Recovered %d interrupted research runs", len(projects))


def shutdown() -> None:
    if _executor is not None:
        _executor.shutdown(wait=False, cancel_futures=True)
