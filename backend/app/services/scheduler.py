"""Scheduled refresh of research projects.

A light background thread (started with the API) checks every few minutes for
completed projects whose `next_refresh_at` has passed and queues a refresh round:
the existing questions are searched again with dated queries, new sources are
added, and a new report version records what changed.

With several API processes, set REFRESH_SCHEDULER_ENABLED=false on all but one.
"""
import logging
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config import get_settings
from app.database.models import AgentLog, ResearchProject
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)
_stop = threading.Event()
_thread: threading.Thread | None = None


def utcnow_naive() -> datetime:
    """UTC 'now' without tzinfo: MySQL DATETIME columns store naive values."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def refresh_queries(project: ResearchProject, now: datetime) -> list[str]:
    """One dated query per question, so searches differ from every earlier round."""
    stamp = now.strftime("%B %Y")
    queries = []
    for q in sorted(project.questions, key=lambda q: q.position)[:6]:
        base = (q.search_queries or [q.question])[0]
        queries.append(f"{base[:120]} latest {stamp}")
    return queries


def run_due_refreshes(now: datetime | None = None) -> list[int]:
    """Queue every due refresh; returns the project ids started. Safe to call any time."""
    from app.services.follow_up import queue_round
    from app.services.task_runner import submit_research

    settings = get_settings()
    now = now or utcnow_naive()
    started: list[int] = []
    with SessionLocal() as db:
        due = db.scalars(
            select(ResearchProject)
            .where(ResearchProject.next_refresh_at.is_not(None), ResearchProject.next_refresh_at <= now)
            .order_by(ResearchProject.next_refresh_at)
            .limit(20)
        ).all()
        for project in due:
            interval = project.refresh_interval_days
            if not interval or (project.refresh_count or 0) >= settings.max_refreshes_per_project:
                project.next_refresh_at = None
                project.refresh_interval_days = None
                db.add(AgentLog(project_id=project.id, agent="system", message="Scheduled refresh stopped: limit reached"))
                continue
            if project.status != "completed":
                # Busy or failed: try again later instead of interrupting the user.
                project.next_refresh_at = now + timedelta(hours=1)
                continue
            project.next_refresh_at = now + timedelta(days=interval)
            queue_round(db, project, kind="refresh", refresh_queries=refresh_queries(project, now))
            started.append(project.id)
        db.commit()
    for project_id in started:
        submit_research(project_id)
    if started:
        logger.info("Scheduled refresh started for projects %s", started)
    return started


def _loop(interval: int) -> None:
    while not _stop.wait(interval):
        try:
            run_due_refreshes()
        except Exception:  # noqa: BLE001 - the scheduler must keep running
            logger.exception("Scheduled refresh check failed")


def start() -> None:
    global _thread
    settings = get_settings()
    if not settings.refresh_scheduler_enabled or settings.environment == "test" or _thread is not None:
        return
    _stop.clear()
    _thread = threading.Thread(
        target=_loop, args=(settings.refresh_check_interval_seconds,), name="refresh-scheduler", daemon=True
    )
    _thread.start()


def stop() -> None:
    global _thread
    _stop.set()
    _thread = None
