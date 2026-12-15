"""Conditional routing functions: the 'decisions' of the research workflow.

Every loop is bounded by a counter from the depth config, so the graph
always terminates.
"""
from app.graph.depth import get_depth, max_sources
from app.graph.state import ResearchState


def route_start(state: ResearchState) -> str:
    """Resume after human approval: the plan already exists, go straight to research."""
    if state.get("plan_approved") and state.get("questions"):
        return "research"
    return "planner"


def route_after_plan(state: ResearchState) -> str:
    if state.get("require_approval") and not state.get("plan_approved"):
        return "await_approval"  # pause: the user reviews/edits the plan in the UI
    return "research"


def route_after_extract(state: ResearchState) -> str:
    """Evidence sufficiency check."""
    cfg = get_depth(state.get("depth"))
    sources, claims = state.get("sources") or [], state.get("claims") or []
    if len(sources) >= cfg.min_sources and len(claims) >= cfg.min_claims:
        return "verify"
    if (state.get("iteration") or 0) < cfg.max_iterations and len(sources) < max_sources(state):
        return "refine"
    return "verify"  # budget exhausted: continue with what we have (reported as a limitation)


def route_after_verify(state: ResearchState) -> str:
    """If most claims are unsupported, look for more evidence (bounded)."""
    cfg = get_depth(state.get("depth"))
    claims = state.get("claims") or []
    if not claims:
        return "analyze"
    verifications = state.get("verifications") or {}
    unverified = sum(1 for c in claims if verifications.get(c["id"], {}).get("status", "unverified") == "unverified")
    if (
        unverified / len(claims) > 0.5
        and (state.get("verify_rounds") or 0) < cfg.verify_rounds
        and len(state.get("sources") or []) < max_sources(state)
    ):
        return "gap_search"
    return "analyze"


def route_after_validation(state: ResearchState) -> str:
    return "done" if state.get("final_report") else "rewrite"
