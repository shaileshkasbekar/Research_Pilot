"""Shared LangGraph state.

LangGraph passes ONE state object through every node. Each node returns only the
keys it changed (a partial update). Keys annotated with `operator.add` are
*appended to* instead of overwritten, which lets several rounds of searching
accumulate sources and claims safely.
"""
import operator
from datetime import datetime, timezone
from typing import Annotated, Any, TypedDict, get_type_hints


class ResearchState(TypedDict, total=False):
    # --- input ---
    project_id: int
    topic: str
    depth: str  # quick | detailed | deep
    require_approval: bool
    plan_approved: bool
    follow_up: bool  # True when extending a completed project with new questions
    source_budget: int  # overrides the depth's max_sources (used by follow-up rounds)
    include_academic: bool  # also search arXiv / PubMed / Semantic Scholar
    documents: list[dict]  # uploaded documents [{"id", "filename", "text", "pages"}], added as sources

    # --- planning ---
    plan: dict
    questions: list[dict]  # [{"index": 0, "question": "...", "search_queries": [...]}]

    # --- searching ---
    pending_queries: list[str]
    search_queries_done: Annotated[list[str], operator.add]
    iteration: int  # number of completed search rounds

    # --- evidence ---
    sources: Annotated[list[dict], operator.add]
    processed_source_ids: Annotated[list[int], operator.add]
    claims: Annotated[list[dict], operator.add]
    verifications: dict  # claim_id -> verification dict
    verify_rounds: int

    # --- analysis & report ---
    analysis: dict
    perspectives: dict  # technical / business / ethical / critical views
    draft_report: dict
    report_attempts: int
    citation_feedback: list[str]
    final_report: dict

    # --- observability ---
    logs: Annotated[list[dict], operator.add]
    errors: Annotated[list[str], operator.add]


APPEND_FIELDS = {
    name
    for name, hint in get_type_hints(ResearchState, include_extras=True).items()
    if operator.add in getattr(hint, "__metadata__", ())
}


def merge_update(state: dict, update: dict) -> dict:
    """Apply a node's partial update to a plain dict the same way LangGraph does."""
    for key, value in update.items():
        if key in APPEND_FIELDS:
            state[key] = list(state.get(key) or []) + list(value or [])
        else:
            state[key] = value
    return state


def log(agent: str, message: str, level: str = "info", **details: Any) -> dict:
    return {
        "agent": agent,
        "level": level,
        "message": message,
        "details": details or None,
        "at": datetime.now(timezone.utc).isoformat(),
    }
