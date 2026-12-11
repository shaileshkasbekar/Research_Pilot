"""Runs the LangGraph workflow for one project and persists every step.

The graph streams one partial update per finished node. After each update we:
  1. check whether the user cancelled the run,
  2. save new questions/sources/claims/verifications/logs to the database,
  3. update the project's current stage (the UI polls this for live progress).

Because results are saved after every node, a long run's progress is never lost
and the human-approval pause can resume from the database later.
"""
import hashlib
import logging
import time
from datetime import datetime, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.agents.planner import unique_queries
from app.database.models import (
    AgentLog,
    Evidence,
    Report,
    ResearchProject,
    ResearchQuestion,
    Source,
    Verification,
)
from app.database.session import SessionLocal
from app.graph.state import merge_update

logger = logging.getLogger(__name__)


class RunCancelled(Exception):
    pass


class ProjectPersister:
    def __init__(self, db: Session, project: ResearchProject) -> None:
        self.db = db
        self.project = project
        self.source_ids = {s.citation_number: s.id for s in project.sources}
        self.evidence_ids = {e.claim_key: e.id for e in project.evidence}

    def apply(self, node: str, update: dict) -> None:
        p, db = self.project, self.db
        for entry in update.get("logs") or []:
            db.add(
                AgentLog(
                    project_id=p.id,
                    agent=entry["agent"][:64],
                    level=entry.get("level", "info"),
                    message=entry["message"][:4000],
                    details=entry.get("details"),
                )
            )
        if "plan" in update:
            p.plan = update["plan"]
        if "questions" in update:
            db.execute(delete(ResearchQuestion).where(ResearchQuestion.project_id == p.id))
            for q in update["questions"]:
                db.add(
                    ResearchQuestion(
                        project_id=p.id, position=q["index"], question=q["question"], search_queries=q["search_queries"]
                    )
                )
        for s in update.get("sources") or []:
            row = Source(
                project_id=p.id,
                citation_number=s["id"],
                url=s["url"],
                normalized_url=s["normalized_url"],
                url_hash=hashlib.sha256(s["normalized_url"].encode("utf-8")).hexdigest(),
                title=s["title"],
                domain=s["domain"][:255],
                published_date=s.get("published_date"),
                snippet=s.get("snippet"),
                content=s.get("content"),
                content_hash=s.get("content_hash"),
                credibility_score=s["credibility_score"],
                credibility_label=s["credibility_label"],
                credibility_reason=s.get("credibility_reason"),
                fetch_status=s["fetch_status"],
                found_by_query=s.get("query"),
            )
            db.add(row)
            db.flush()
            self.source_ids[s["id"]] = row.id
        for c in update.get("claims") or []:
            if c["source_id"] not in self.source_ids:
                continue
            row = Evidence(
                project_id=p.id,
                source_id=self.source_ids[c["source_id"]],
                claim_key=c["id"],
                claim=c["claim"],
                claim_type=c["claim_type"],
                supporting_quote=c["supporting_quote"],
                question_index=c.get("question_index"),
            )
            db.add(row)
            db.flush()
            self.evidence_ids[c["id"]] = row.id
        if "verifications" in update:
            existing = {
                v.evidence_id: v
                for v in db.scalars(
                    select(Verification).join(Evidence).where(Evidence.project_id == p.id)
                ).all()
            }
            for claim_key, v in (update["verifications"] or {}).items():
                evidence_id = self.evidence_ids.get(claim_key)
                if evidence_id is None:
                    continue
                row = existing.get(evidence_id) or Verification(evidence_id=evidence_id)
                row.status = v["status"]
                row.supporting_sources = v.get("supporting_sources", [])
                row.contradicting_sources = v.get("contradicting_sources", [])
                row.explanation = v.get("explanation")
                db.add(row)
        if "analysis" in update:
            p.analysis = update["analysis"]
        if update.get("final_report"):
            self.save_report(update["final_report"])
        p.current_stage = node
        db.commit()

    def save_report(self, report: dict) -> Report:
        from app.agents.citation_validator import report_to_markdown

        version = (
            self.db.scalar(select(func.max(Report.version)).where(Report.project_id == self.project.id)) or 0
        ) + 1
        row = Report(
            project_id=self.project.id,
            version=version,
            title=report["title"][:1000],
            content=report,
            markdown=report_to_markdown(report),
            citation_stats=report.get("citation_stats"),
        )
        self.db.add(row)
        return row


def _initial_state(project: ResearchProject) -> dict:
    resume = bool(project.questions)  # questions exist only after an approved plan
    state = {
        "project_id": project.id,
        "topic": project.topic,
        "depth": project.depth,
        "require_approval": project.require_plan_approval,
        "plan_approved": resume,
        "iteration": 0,
        "verify_rounds": 0,
        "report_attempts": 0,
    }
    if resume:
        questions = [
            {"index": q.position, "question": q.question, "search_queries": list(q.search_queries or [])}
            for q in project.questions
        ]
        state.update(plan=project.plan or {}, questions=questions, pending_queries=unique_queries(questions))
    return state


def _metrics(final: dict, seconds: float) -> dict:
    counts: dict[str, int] = {}
    for v in (final.get("verifications") or {}).values():
        counts[v["status"]] = counts.get(v["status"], 0) + 1
    claims = len(final.get("claims") or [])
    report = final.get("final_report") or {}
    return {
        "duration_seconds": round(seconds, 1),
        "search_queries": len(final.get("search_queries_done") or []),
        "search_rounds": final.get("iteration", 0),
        "sources": len(final.get("sources") or []),
        "claims": claims,
        "verification": counts,
        "claim_support_rate": round((counts.get("supported", 0) + counts.get("partially_supported", 0)) / claims, 3)
        if claims
        else None,
        "report_attempts": final.get("report_attempts", 0),
        "citation_stats": report.get("citation_stats"),
        "node_errors": len(final.get("errors") or []),
    }


def _log(db: Session, project_id: int, message: str, level: str = "info") -> None:
    db.add(AgentLog(project_id=project_id, agent="system", level=level, message=message))


def run_research(project_id: int) -> None:
    """Entry point used by the thread pool and by the Celery worker."""
    from app.graph.builder import get_graph

    db = SessionLocal()
    started = time.perf_counter()
    try:
        project = db.get(ResearchProject, project_id)
        if project is None or project.status != "queued":
            logger.info("Project %s is not queued; skipping", project_id)
            return
        state = _initial_state(project)
        project.status = "running" if state["plan_approved"] else "planning"
        project.started_at = project.started_at or datetime.now(timezone.utc)
        project.error_message = None
        _log(db, project.id, "Research run started" if not state["plan_approved"] else "Plan approved; research resumed")
        db.commit()

        graph = get_graph()
        persister = ProjectPersister(db, project)
        final = dict(state)
        for chunk in graph.stream(state, {"recursion_limit": 80}, stream_mode="updates"):
            for node, update in chunk.items():
                if not update:
                    continue
                db.refresh(project)
                if project.status == "cancelled":
                    raise RunCancelled()
                if node == "planner" and not (project.require_plan_approval and not state["plan_approved"]):
                    project.status = "running"
                persister.apply(node, update)
                merge_update(final, update)

        if final.get("final_report"):
            project.status = "completed"
            project.completed_at = datetime.now(timezone.utc)
            project.metrics = _metrics(final, time.perf_counter() - started)
            _log(db, project.id, "Research completed")
        elif project.require_plan_approval and not state["plan_approved"]:
            project.status = "awaiting_approval"
            _log(db, project.id, "Research plan ready; waiting for your approval")
        else:
            project.status = "failed"
            project.error_message = "The workflow ended without producing a report."
        db.commit()
    except RunCancelled:
        db.rollback()
        _log(db, project_id, "Research cancelled by user", "warning")
        db.commit()
    except Exception as exc:  # noqa: BLE001 - any failure must be recorded on the project
        logger.exception("Research run %s failed", project_id)
        db.rollback()
        project = db.get(ResearchProject, project_id)
        if project is not None:
            project.status = "failed"
            project.error_message = str(exc)[:2000]
            _log(db, project_id, f"Research failed: {str(exc)[:500]}", "error")
            db.commit()
    finally:
        db.close()
