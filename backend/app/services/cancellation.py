"""Cancellation check used inside long-running graph nodes.

Reads the project status from the database (so it also works when the run is in a
Celery worker process). Results are cached for a short time to avoid one query per
fetched page.
"""
import threading
import time

from app.database.models import ResearchProject
from app.database.session import SessionLocal

_CACHE_SECONDS = 2.0
_cache: dict[int, tuple[float, bool]] = {}
_lock = threading.Lock()


def is_cancelled(project_id: int) -> bool:
    now = time.monotonic()
    with _lock:
        hit = _cache.get(project_id)
        if hit and now - hit[0] < _CACHE_SECONDS:
            return hit[1]
    with SessionLocal() as db:
        project = db.get(ResearchProject, project_id)
        cancelled = project is None or project.status == "cancelled"
    with _lock:
        _cache[project_id] = (now, cancelled)
    return cancelled
