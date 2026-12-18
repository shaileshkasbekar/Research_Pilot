import time

from fastapi import APIRouter
from sqlalchemy import text

from app.config import get_settings
from app.database.session import engine

router = APIRouter(prefix="/api", tags=["health"])
STARTED = time.time()


@router.get("/health")
def health() -> dict:
    """Liveness + configuration check, used by Docker and by the frontend on startup."""
    s = get_settings()
    revision = None
    try:
        with engine.connect() as conn:
            started = time.perf_counter()
            conn.execute(text("SELECT 1"))
            db_ms = round((time.perf_counter() - started) * 1000, 1)
            try:
                revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar()
            except Exception:  # noqa: BLE001 - table missing before the first migration
                revision = None
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok, db_ms = False, None
    return {
        "status": "ok" if db_ok else "degraded",
        "app": s.app_name,
        "version": "2.1.0",
        "uptime_seconds": round(time.time() - STARTED),
        "database": "ok" if db_ok else "unavailable",
        "database_backend": s.database_url.split(":")[0].split("+")[0],
        "database_latency_ms": db_ms,
        "schema_revision": revision,
        "llm_configured": bool(s.groq_api_key),
        "search_provider": "tavily" if (s.search_provider != "duckduckgo" and s.tavily_api_key) else "duckduckgo",
        "task_backend": s.task_backend,
        "live_updates": "sse",
    }
