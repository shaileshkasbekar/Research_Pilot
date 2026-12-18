"""Dashboard statistics, usage and evaluation results.

Every number returned here is computed from the database (or from evaluation
result files written by `python -m eval.run_eval`). Nothing is estimated or
hard-coded: when there is no data, empty lists / zeros / null are returned and
the UI shows an empty state.
"""
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.deps import get_current_user
from app.database.models import Evidence, Report, ResearchProject, Source, User, Verification
from app.database.session import get_db

router = APIRouter(prefix="/api", tags=["statistics"])
ACTIVE = ("queued", "planning", "running")


def _day(value) -> str:
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)[:10]


def _daily(rows, days: int) -> list[dict]:
    """Fill a contiguous day series (oldest first) from (datetime, status) rows."""
    today = datetime.now(timezone.utc).date()
    series = {(today - timedelta(days=i)).isoformat(): {"started": 0, "completed": 0, "failed": 0} for i in range(days)}
    for created, status in rows:
        key = _day(created)
        if key in series:
            series[key]["started"] += 1
            if status == "completed":
                series[key]["completed"] += 1
            elif status == "failed":
                series[key]["failed"] += 1
    return [{"date": k, **v} for k, v in sorted(series.items())]


@router.get("/stats/dashboard")
def dashboard(
    days: int = Query(default=14, ge=7, le=90), user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    owner = ResearchProject.owner_id == user.id
    by_status = dict(
        db.execute(select(ResearchProject.status, func.count(ResearchProject.id)).where(owner).group_by(ResearchProject.status)).all()
    )
    by_depth = dict(
        db.execute(select(ResearchProject.depth, func.count(ResearchProject.id)).where(owner).group_by(ResearchProject.depth)).all()
    )
    total = sum(by_status.values())

    completed = db.scalars(select(ResearchProject.metrics).where(owner, ResearchProject.status == "completed")).all()
    durations = [m["duration_seconds"] for m in completed if m and m.get("duration_seconds") is not None]
    support_rates = [m["claim_support_rate"] for m in completed if m and m.get("claim_support_rate") is not None]

    claim_status = dict(
        db.execute(
            select(Verification.status, func.count(Verification.id))
            .join(Evidence, Verification.evidence_id == Evidence.id)
            .join(ResearchProject, Evidence.project_id == ResearchProject.id)
            .where(owner)
            .group_by(Verification.status)
        ).all()
    )
    total_claims = db.scalar(select(func.count(Evidence.id)).join(ResearchProject).where(owner)) or 0
    credibility = dict(
        db.execute(
            select(Source.credibility_label, func.count(Source.id)).join(ResearchProject).where(owner).group_by(Source.credibility_label)
        ).all()
    )
    source_types = dict(
        db.execute(
            select(Source.source_type, func.count(Source.id)).join(ResearchProject).where(owner).group_by(Source.source_type)
        ).all()
    )
    top_domains = [
        {"domain": d, "count": c}
        for d, c in db.execute(
            select(Source.domain, func.count(Source.id).label("n"))
            .join(ResearchProject)
            .where(owner)
            .group_by(Source.domain)
            .order_by(func.count(Source.id).desc())
            .limit(8)
        ).all()
    ]
    since = datetime.now(timezone.utc) - timedelta(days=days)
    activity_rows = db.execute(
        select(ResearchProject.created_at, ResearchProject.status).where(owner, ResearchProject.created_at >= since)
    ).all()
    recent = db.scalars(select(ResearchProject).where(owner).order_by(ResearchProject.created_at.desc()).limit(6)).all()
    reports = db.scalar(select(func.count(Report.id)).join(ResearchProject).where(owner)) or 0
    follow_up_reports = db.scalar(
        select(func.count(Report.id)).join(ResearchProject).where(owner, Report.origin == "follow_up")
    ) or 0

    return {
        "projects": {
            "total": total,
            "completed": by_status.get("completed", 0),
            "active": sum(by_status.get(s, 0) for s in ACTIVE),
            "awaiting_approval": by_status.get("awaiting_approval", 0),
            "failed": by_status.get("failed", 0),
            "cancelled": by_status.get("cancelled", 0),
            "by_status": by_status,
            "by_depth": by_depth,
        },
        "reports": {"total": reports, "follow_up_versions": follow_up_reports},
        "duration": {
            "average_seconds": round(sum(durations) / len(durations), 1) if durations else None,
            "fastest_seconds": min(durations) if durations else None,
            "slowest_seconds": max(durations) if durations else None,
            "samples": len(durations),
        },
        "claims": {
            "total": total_claims,
            "by_status": claim_status,
            "average_support_rate": round(sum(support_rates) / len(support_rates), 3) if support_rates else None,
        },
        "sources": {
            "total": sum(credibility.values()),
            "by_credibility": credibility,
            "by_type": source_types,
            "top_domains": top_domains,
        },
        "activity": _daily(activity_rows, days),
        "recent": [
            {
                "id": p.id,
                "topic": p.topic,
                "status": p.status,
                "depth": p.depth,
                "created_at": p.created_at.replace(tzinfo=timezone.utc).isoformat() if p.created_at else None,
            }
            for p in recent
        ],
    }


@router.get("/stats/usage")
def usage(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    s = get_settings()
    now = datetime.now(timezone.utc)
    owner = ResearchProject.owner_id == user.id
    last_24h = db.scalar(
        select(func.count(ResearchProject.id)).where(owner, ResearchProject.created_at >= now - timedelta(days=1))
    ) or 0
    rows = db.execute(
        select(ResearchProject.created_at, ResearchProject.status).where(owner, ResearchProject.created_at >= now - timedelta(days=30))
    ).all()
    project_rows = db.execute(
        select(ResearchProject.created_at, ResearchProject.metrics).where(owner, ResearchProject.metrics.is_not(None))
    ).all()
    searches = sum((m or {}).get("search_queries", 0) for _, m in project_rows)
    follow_ups = db.scalar(select(func.coalesce(func.sum(ResearchProject.follow_up_round), 0)).where(owner)) or 0
    return {
        "daily_limit": s.max_research_per_day,
        "used_last_24h": last_24h,
        "remaining_today": max(0, s.max_research_per_day - last_24h),
        "follow_ups_per_project": s.max_follow_ups_per_project,
        "follow_up_rounds_used": int(follow_ups),
        "web_searches_total": searches,
        "rate_limits_per_minute": {"auth": s.auth_rate_limit_per_minute, "research": s.research_rate_limit_per_minute},
        "daily": _daily(rows, 30),
        "token_usage_tracked": True,
        "tokens": _token_summary(project_rows, 30),
    }


def _token_summary(project_rows, days: int) -> dict:
    """Language-model token usage recorded on each run (metrics.llm_usage). Older runs have none."""
    today = datetime.now(timezone.utc).date()
    series = {(today - timedelta(days=i)).isoformat(): 0 for i in range(days)}
    total = recent = input_tokens = output_tokens = calls = runs = 0
    by_model: dict[str, dict] = {}
    for created, metrics in project_rows:
        u = (metrics or {}).get("llm_usage")
        if not u:
            continue
        runs += 1
        t = int(u.get("total_tokens") or 0)
        total += t
        input_tokens += int(u.get("input_tokens") or 0)
        output_tokens += int(u.get("output_tokens") or 0)
        calls += int(u.get("calls") or 0)
        key = _day(created)
        if key in series:
            series[key] += t
            recent += t
        for model, v in (u.get("by_model") or {}).items():
            m = by_model.setdefault(model, {"model": model, "calls": 0, "total_tokens": 0})
            m["calls"] += int(v.get("calls") or 0)
            m["total_tokens"] += int(v.get("total_tokens") or 0)
    return {
        "runs_with_usage": runs,
        "total_tokens": total,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "llm_calls": calls,
        "last_30_days": recent,
        "average_per_run": round(total / runs) if runs else None,
        "by_model": sorted(by_model.values(), key=lambda m: -m["total_tokens"]),
        "daily": [{"date": k, "tokens": v} for k, v in sorted(series.items())],
    }


def _results_dir() -> Path:
    path = Path(get_settings().eval_results_dir)
    if not path.is_absolute():
        path = Path(__file__).resolve().parents[2] / path
    return path


@router.get("/eval/results")
def eval_results(_: User = Depends(get_current_user)):
    """Results of offline evaluation runs. Empty when `python -m eval.run_eval` has never been run."""
    folder = _results_dir()
    runs = []
    for file in sorted(folder.glob("eval-*.json"), reverse=True)[:20] if folder.is_dir() else []:
        try:
            data = json.loads(file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        verification = data.get("verification") or {}
        research = data.get("research") or {}
        runs.append(
            {
                "file": file.name,
                "timestamp": data.get("timestamp"),
                "verification": {k: v for k, v in verification.items() if k != "cases"} or None,
                "verification_cases": verification.get("cases", [])[:50],
                "research": research.get("summary"),
                "research_runs": (research.get("runs") or [])[:20],
            }
        )
    return {"runs": runs, "results_dir_exists": folder.is_dir()}
