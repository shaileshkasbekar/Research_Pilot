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

from sqlalchemy import select, update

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
    """With the thread backend, runs in progress die with the process. Mark them failed on startup."""
    if get_settings().task_backend != "thread":
        return
    with SessionLocal() as db:
        ids = db.scalars(
            select(ResearchProject.id).where(ResearchProject.status.in_(("queued", "planning", "running")))
        ).all()
        if not ids:
            return
        db.execute(
            update(ResearchProject)
            .where(ResearchProject.id.in_(ids))
            .values(status="failed", error_message="Interrupted by a server restart. Please start a new research run.")
        )
        for pid in ids:
            db.add(AgentLog(project_id=pid, agent="system", level="error", message="Interrupted by a server restart"))
        db.commit()
        logger.warning("Marked %d interrupted research runs as failed", len(ids))


def shutdown() -> None:
    if _executor is not None:
        _executor.shutdown(wait=False, cancel_futures=True)
