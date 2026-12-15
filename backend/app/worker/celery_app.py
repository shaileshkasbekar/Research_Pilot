"""Celery worker (used when TASK_BACKEND=celery).

Start a worker from the backend/ folder:
    celery -A app.worker.celery_app worker --loglevel=info --concurrency=2
(On Windows add `--pool=solo`.)
"""
from celery import Celery

from app.config import get_settings
from app.logging_config import setup_logging

settings = get_settings()
setup_logging(settings.log_level, settings.log_format)

celery_app = Celery("researchpilot", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.update(
    task_acks_late=True,  # if a worker crashes mid-run, the task is redelivered
    worker_prefetch_multiplier=1,  # research tasks are long; take one at a time
    task_time_limit=60 * 30,
    task_soft_time_limit=60 * 25,
)


@celery_app.task(name="research.run")
def run_research_task(project_id: int) -> None:
    from app.database.session import init_db
    from app.services.research_runner import run_research

    init_db()
    run_research(project_id)
