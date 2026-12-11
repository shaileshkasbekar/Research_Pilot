from fastapi import APIRouter
from sqlalchemy import text

from app.config import get_settings
from app.database.session import engine

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness + configuration check, used by Docker and by the frontend on startup."""
    s = get_settings()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "app": s.app_name,
        "database": "ok" if db_ok else "unavailable",
        "llm_configured": bool(s.groq_api_key),
        "search_provider": "tavily" if (s.search_provider != "duckduckgo" and s.tavily_api_key) else "duckduckgo",
        "task_backend": s.task_backend,
    }
