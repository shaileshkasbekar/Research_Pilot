"""Runs the LangGraph workflow for one project and persists every step.

The graph streams one partial update per finished node. After each update we:
  1. check whether the user cancelled the run,
  2. save new questions/sources/claims/verifications/logs to the database,
  3. update the project's current stage (the UI polls this for live progress).

Because results are saved after every node, a long run's progress is never lost
and the human-approval pause can resume from the database later.

Follow-up research (v2): a completed project can be extended with new questions.
The runner then rebuilds the full graph state from the database (existing sources,
claims and verifications), searches only for the new questions, re-verifies, and
saves a NEW report version together with a diff against the previous version.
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
from app.graph.deps import RunCancelled
from app.graph.depth import get_depth
from app.graph.state import merge_update
from app.llm.client import add_usage, usage_scope
from app.services.cancellation import is_cancelled

logger = logging.getLogger(__name__)


class ProjectPersister:
    def __init__(self, db: Session, project: ResearchProject, origin: str = "initial") -> None:
        self.db = db
        self.project = project
        self.origin = origin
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
                author=s.get("author"),
                source_type=s.get("source_type") or "unknown",
                evaluation=s.get("evaluation"),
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
        if "perspectives" in update:
            p.perspectives = update["perspectives"]
        if update.get("final_report"):
            self.save_report(update["final_report"])
        p.current_stage = node
        db.commit()

    def save_report(self, report: dict) -> Report:
        from app.agents.citation_validator import report_to_markdown
        from app.services.report_compare import change_summary_text, compare_reports

        version = (
            self.db.scalar(select(func.max(Report.version)).where(Report.project_id == self.project.id)) or 0
        ) + 1
        changes = None
        if self.origin in ("follow_up", "refresh"):
            previous = self.db.scalars(
                select(Report).where(Report.project_id == self.project.id).order_by(Report.version.desc()).limit(1)
            ).first()
            if previous is not None:
                changes = compare_reports(previous.content, report)
                changes["previous_version"] = previous.version
                follow = self.project.follow_up or {}
                report = {
                    **report,
                    "changes": {
                        "previous_version": previous.version,
                        "follow_up_questions": follow.get("questions", []),
                        "kind": follow.get("kind", "follow_up"),
                        "summary": changes["summary"],
                        "lines": change_summary_text(changes),
                    },
                }
        row = Report(
            origin=self.origin,
            changes=changes,
            project_id=self.project.id,
            version=version,
            title=report["title"][:1000],
            content=report,
            markdown=report_to_markdown(report),
            citation_stats=report.get("citation_stats"),
        )
        self.db.add(row)
        return row


def is_follow_up_run(project: ResearchProject) -> bool:
    return bool(project.follow_up) and project.follow_up.get("status") == "queued"


def _follow_up_state(project: ResearchProject) -> dict:
    """Rebuild the complete graph state from the database for a follow-up round."""
    numbers = {s.id: s.citation_number for s in project.sources}
    sources = [
        {
            "id": s.citation_number,
            "url": s.url,
            "normalized_url": s.normalized_url,
            "title": s.title,
            "domain": s.domain,
            "published_date": s.published_date,
            "author": s.author,
            "snippet": s.snippet,
            "content": s.content or s.snippet or "",
            "content_hash": s.content_hash,
            "credibility_score": s.credibility_score,
            "credibility_label": s.credibility_label,
            "credibility_reason": s.credibility_reason,
            "fetch_status": s.fetch_status,
            "query": s.found_by_query,
            "source_type": s.source_type,
            "evaluation": s.evaluation,
        }
        for s in project.sources
    ]
    claims, verifications = [], {}
    for e in project.evidence:
        claims.append(
            {
                "id": e.claim_key,
                "claim": e.claim,
                "claim_type": e.claim_type,
                "supporting_quote": e.supporting_quote,
                "question_index": e.question_index,
                "source_id": numbers.get(e.source_id, 0),
            }
        )
        if e.verification is not None:
            verifications[e.claim_key] = {
                "status": e.verification.status,
                "supporting_sources": list(e.verification.supporting_sources or []),
                "contradicting_sources": list(e.verification.contradicting_sources or []),
                "explanation": e.verification.explanation,
            }
    questions = [
        {"index": q.position, "question": q.question, "search_queries": list(q.search_queries or [])}
        for q in project.questions
    ]
    new_positions = set(project.follow_up.get("question_positions") or [])
    new_questions = [q for q in questions if q["index"] in new_positions]
    old_queries = [qq for q in questions if q["index"] not in new_positions for qq in q["search_queries"]]
    previous_done = list((project.follow_up or {}).get("previous_queries") or [])
    if project.follow_up.get("kind") == "refresh":
        # Search the existing questions again with dated queries to find sources published since.
        pending = list(project.follow_up.get("refresh_queries") or [])
    else:
        pending = unique_queries(new_questions)
    cfg = get_depth(project.depth)
    extra = max(4, cfg.max_sources // 2)
    return {
        "project_id": project.id,
        "topic": project.topic,
        "depth": project.depth,
        "require_approval": False,
        "plan_approved": True,
        "follow_up": True,
        "source_budget": len(sources) + extra,
        "plan": project.plan or {},
        "questions": questions,
        "pending_queries": pending,
        "search_queries_done": old_queries + previous_done,
        "include_academic": project.include_academic,
        "iteration": 0,
        "verify_rounds": 0,
        "report_attempts": 0,
        "sources": sources,
        "processed_source_ids": [s["id"] for s in sources],
        "claims": claims,
        "verifications": verifications,
        "analysis": project.analysis or {},
    }


def _initial_state(project: ResearchProject) -> dict:
    if is_follow_up_run(project):
        return _follow_up_state(project)
    resume = bool(project.questions)  # questions exist only after an approved plan
    state = {
        "project_id": project.id,
        "topic": project.topic,
        "depth": project.depth,
        "require_approval": project.require_plan_approval,
        "plan_approved": resume,
        "include_academic": project.include_academic,
        "iteration": 0,
        "verify_rounds": 0,
        "report_attempts": 0,
    }
    if project.documents:
        # Uploaded documents become sources in the first search round, on top of the web budget.
        state["documents"] = [{"id": d.id, "filename": d.filename, "text": d.text, "pages": d.pages} for d in project.documents]
        state["source_budget"] = get_depth(project.depth).max_sources + len(project.documents)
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


def _store_usage(project: ResearchProject, prior: dict | None, usage: dict, follow_up_completed: bool = False) -> None:
    """Save this run's token usage on the project, added to what earlier runs already used."""
    if not usage.get("calls"):
        return
    metrics = dict(project.metrics or {})
    metrics["llm_usage"] = add_usage(prior, usage)
    if follow_up_completed and metrics.get("follow_up_rounds"):
        rounds = [dict(r) for r in metrics["follow_up_rounds"]]
        rounds[-1]["llm_usage"] = add_usage(None, usage)
        metrics["follow_up_rounds"] = rounds
    project.metrics = metrics


def _log(db: Session, project_id: int, message: str, level: str = "info") -> None:
    db.add(AgentLog(project_id=project_id, agent="system", level=level, message=message))


def _finish_follow_up(project: ResearchProject, status: str, final: dict | None = None, seconds: float = 0) -> None:
    follow = dict(project.follow_up or {})
    follow["status"] = status
    follow["finished_at"] = datetime.now(timezone.utc).isoformat()
    if final is not None:
        # Remember every query used so later rounds never repeat a search.
        follow["previous_queries"] = list(dict.fromkeys(final.get("search_queries_done") or []))[-200:]
    project.follow_up = follow
    if status == "completed" and final is not None:
        project.follow_up_round = (project.follow_up_round or 0) + 1
        if follow.get("kind") == "refresh":
            project.refresh_count = (project.refresh_count or 0) + 1
        previous = dict(project.metrics or {})
        metrics = _metrics(final, seconds)
        metrics["duration_seconds"] = previous.get("duration_seconds", metrics["duration_seconds"])
        metrics["follow_up_rounds"] = list(previous.get("follow_up_rounds") or []) + [
            {
                "round": project.follow_up_round,
                "kind": follow.get("kind", "follow_up"),
                "duration_seconds": round(seconds, 1),
                "sources_added": len(final.get("sources") or []) - follow.get("sources_before", 0),
                "claims_added": len(final.get("claims") or []) - follow.get("claims_before", 0),
            }
        ]
        project.metrics = metrics


def run_research(project_id: int) -> None:
    """Entry point used by the thread pool and by the Celery worker."""
    from app.graph.builder import get_graph

    db = SessionLocal()
    started = time.perf_counter()
    follow_up = False
    prior_usage: dict | None = None
    scope = usage_scope(cancel_check=lambda: is_cancelled(project_id))
    usage = scope.__enter__()
    try:
        project = db.get(ResearchProject, project_id)
        if project is None or project.status != "queued":
            if project is not None and project.status == "cancelled" and is_follow_up_run(project):
                # Follow-up cancelled before it started: the earlier report is still valid.
                project.status = "completed"
                _finish_follow_up(project, "cancelled")
                db.commit()
            logger.info("Project %s is not queued; skipping", project_id)
            return
        follow_up = is_follow_up_run(project)
        prior_usage = (project.metrics or {}).get("llm_usage")
        state = _initial_state(project)
        project.status = "running" if state["plan_approved"] else "planning"
        project.started_at = project.started_at or datetime.now(timezone.utc)
        project.error_message = None
        if follow_up:
            message = f"Follow-up research round {(project.follow_up_round or 0) + 1} started"
        elif state["plan_approved"]:
            message = "Plan approved; research resumed"
        else:
            message = "Research run started"
        _log(db, project.id, message)
        db.commit()
        logger.info("run started", extra={"project_id": project_id, "follow_up": follow_up})

        graph = get_graph()
        origin = "initial"
        if follow_up:
            origin = "refresh" if (project.follow_up or {}).get("kind") == "refresh" else "follow_up"
        persister = ProjectPersister(db, project, origin=origin)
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
            if follow_up:
                _finish_follow_up(project, "completed", final, time.perf_counter() - started)
                _log(db, project.id, "Follow-up research completed; a new report version was created")
            else:
                project.metrics = _metrics(final, time.perf_counter() - started)
                _log(db, project.id, "Research completed")
        elif project.require_plan_approval and not state["plan_approved"]:
            project.status = "awaiting_approval"
            _log(db, project.id, "Research plan ready; waiting for your approval")
        else:
            project.status = "failed"
            project.error_message = "The workflow ended without producing a report."
        _store_usage(project, prior_usage, usage, follow_up_completed=follow_up and project.status == "completed")
        db.commit()
        logger.info("run finished", extra={"project_id": project_id, "status": project.status,
                                           "seconds": round(time.perf_counter() - started, 1)})
    except RunCancelled:
        db.rollback()
        project = db.get(ResearchProject, project_id)
        if project is not None and follow_up:
            # The earlier report is still valid: the project returns to "completed".
            project.status = "completed"
            _finish_follow_up(project, "cancelled")
        if project is not None:
            _store_usage(project, prior_usage, usage)
        _log(db, project_id, "Research cancelled by user", "warning")
        db.commit()
    except Exception as exc:  # noqa: BLE001 - any failure must be recorded on the project
        logger.exception("Research run %s failed", project_id)
        db.rollback()
        project = db.get(ResearchProject, project_id)
        if project is not None:
            if follow_up:
                project.status = "completed"
                project.error_message = f"Follow-up research failed: {str(exc)[:1900]}"
                _finish_follow_up(project, "failed")
            else:
                project.status = "failed"
                project.error_message = str(exc)[:2000]
            _store_usage(project, prior_usage, usage)
            _log(db, project_id, f"Research failed: {str(exc)[:500]}", "error")
            db.commit()
    finally:
        scope.__exit__(None, None, None)
        db.close()
