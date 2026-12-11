from app.graph.routing import (
    route_after_extract,
    route_after_plan,
    route_after_validation,
    route_after_verify,
    route_start,
)


def test_start_routes_resume_to_research():
    assert route_start({}) == "planner"
    assert route_start({"plan_approved": True, "questions": [{"index": 0}]}) == "research"


def test_plan_routing_respects_approval():
    assert route_after_plan({"require_approval": True}) == "await_approval"
    assert route_after_plan({"require_approval": True, "plan_approved": True}) == "research"
    assert route_after_plan({}) == "research"


def test_sufficiency_check():
    enough = {"depth": "quick", "sources": [{}] * 3, "claims": [{}] * 6, "iteration": 1}
    assert route_after_extract(enough) == "verify"
    few = {"depth": "detailed", "sources": [{}] * 2, "claims": [{}] * 2, "iteration": 1}
    assert route_after_extract(few) == "refine"
    exhausted = {**few, "iteration": 2}
    assert route_after_extract(exhausted) == "verify"


def test_verify_routing_triggers_bounded_gap_search():
    claims = [{"id": f"c{i}"} for i in range(4)]
    state = {"depth": "detailed", "claims": claims, "sources": [{}] * 3, "verifications": {}, "verify_rounds": 0}
    assert route_after_verify(state) == "gap_search"
    assert route_after_verify({**state, "verify_rounds": 1}) == "analyze"
    supported = {c["id"]: {"status": "supported"} for c in claims}
    assert route_after_verify({**state, "verifications": supported}) == "analyze"
    assert route_after_verify({**state, "depth": "quick"}) == "analyze"  # quick: no extra rounds


def test_validation_routing():
    assert route_after_validation({"final_report": {"x": 1}}) == "done"
    assert route_after_validation({}) == "rewrite"
