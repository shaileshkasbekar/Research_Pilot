"""Server-Sent Events: live research progress without heavy polling.

Browsers' EventSource cannot send an Authorization header, so the client first
asks for a short-lived *stream token* (JWT, scoped to ONE project, typ="stream")
with its normal bearer token, then opens:

    GET /api/research/{id}/events?token=<stream token>

The stream sends:
    event: progress  -> real stage/percent/counts (only when something changed)
    event: logs      -> new agent log entries since the last event
    event: done      -> final status; the server then closes the stream
Comment lines (": ping") keep proxies from closing an idle connection.

The runner writes progress to the database after every workflow step, so this
endpoint simply watches the database. It therefore works with both the thread
and the Celery backend, and across several API processes.
"""
import asyncio
import json
import time

import anyio
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from app.config import get_settings
from app.core.deps import get_current_user, get_owned_project
from app.core.security import create_stream_token, decode_stream_token
from app.database.models import AgentLog, ResearchProject, User
from app.database.session import SessionLocal, get_db
from app.schemas import LogOut, StreamTokenOut
from app.services.progress import TERMINAL, project_progress

router = APIRouter(prefix="/api/research", tags=["live updates"])
HEARTBEAT_SECONDS = 15
MAX_STREAM_SECONDS = 30 * 60  # the client reconnects with a fresh token after this


@router.post("/{project_id}/stream-token", response_model=StreamTokenOut)
def stream_token(project_id: int, user: User = Depends(get_current_user), db=Depends(get_db)):
    get_owned_project(project_id, user, db)
    return StreamTokenOut(
        token=create_stream_token(user.id, project_id), expires_in=get_settings().stream_token_ttl_seconds
    )


def _event(name: str, data) -> str:
    return f"event: {name}\ndata: {json.dumps(data, default=str, ensure_ascii=False)}\n\n"


def _snapshot(project_id: int, after_log_id: int) -> tuple[dict | None, list[dict]]:
    with SessionLocal() as db:
        project = db.get(ResearchProject, project_id)
        if project is None:
            return None, []
        progress = project_progress(db, project)
        logs = db.scalars(
            select(AgentLog)
            .where(AgentLog.project_id == project_id, AgentLog.id > after_log_id, AgentLog.level != "debug")
            .order_by(AgentLog.id)
            .limit(200)
        ).all()
        return progress, [LogOut.model_validate(entry).model_dump(mode="json") for entry in logs]


@router.get("/{project_id}/events")
async def research_events(
    project_id: int,
    request: Request,
    token: str = Query(min_length=10, max_length=2000),
    after: int = Query(default=0, ge=0, description="Only send logs with an id greater than this"),
):
    user_id = decode_stream_token(token, project_id)
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid or expired stream token")
    with SessionLocal() as db:
        project = db.get(ResearchProject, project_id)
        if project is None or project.owner_id != user_id:
            raise HTTPException(status_code=404, detail="Research project not found")

    interval = max(0.2, get_settings().stream_poll_interval_seconds)

    async def generate():
        last_log, last_progress = after, None
        started = last_beat = time.monotonic()
        yield "retry: 3000\n\n"
        while True:
            progress, logs = await anyio.to_thread.run_sync(_snapshot, project_id, last_log)
            if progress is None:
                yield _event("error", {"detail": "Research project not found"})
                return
            if logs:
                last_log = logs[-1]["id"]
                yield _event("logs", logs)
            comparable = {k: v for k, v in progress.items() if k != "last_log_id"}
            if comparable != last_progress:
                last_progress = comparable
                yield _event("progress", progress)
            if progress["status"] in TERMINAL:
                yield _event("done", {"status": progress["status"]})
                return
            now = time.monotonic()
            if now - started > MAX_STREAM_SECONDS:
                yield _event("reconnect", {"reason": "stream lifetime reached"})
                return
            if now - last_beat > HEARTBEAT_SECONDS:
                last_beat = now
                yield ": ping\n\n"
            if await request.is_disconnected():
                return
            await asyncio.sleep(interval)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "Connection": "keep-alive"},
    )
