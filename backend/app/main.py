"""FastAPI application entry point.

Run locally:  uvicorn app.main:app --reload   (from the backend/ folder)
API docs:     http://localhost:8000/docs
"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import get_settings
from app.database.session import init_db
from app.logging_config import setup_logging
from app.routes import auth, documents, health, public, reports, research, stats, stream
from app.services import scheduler, task_runner

settings = get_settings()
setup_logging(settings.log_level, settings.log_format)
logger = logging.getLogger("researchpilot")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.environment == "production" and settings.jwt_secret.startswith("dev-only"):
        raise RuntimeError("Set a strong JWT_SECRET before running in production")
    init_db()
    task_runner.recover_interrupted_runs()
    scheduler.start()
    logger.info("ResearchPilot API started (db=%s, tasks=%s)", settings.database_url.split(":")[0], settings.task_backend)
    yield
    scheduler.stop()
    task_runner.shutdown()


app = FastAPI(title="ResearchPilot API", version="2.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(_: Request, exc: RequestValidationError) -> JSONResponse:
    """Return readable validation messages the frontend can show directly."""
    messages = []
    for err in exc.errors():
        field = ".".join(str(p) for p in err["loc"] if p not in ("body", "query"))
        messages.append(f"{field}: {err['msg']}" if field else err["msg"])
    return JSONResponse(status_code=422, content={"detail": "; ".join(messages)})


@app.exception_handler(Exception)
async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error. Please try again."})


for router in (
    health.router,
    auth.router,
    research.router,
    stream.router,
    reports.router,
    reports.compare_router,
    stats.router,
    documents.router,
    public.router,
):
    app.include_router(router)
