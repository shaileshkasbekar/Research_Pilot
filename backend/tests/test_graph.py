"""Integration tests: the full LangGraph workflow with fake services."""
from app.graph.state import merge_update


def run(graph, state):
    final = dict(state)
    nodes = []
    for chunk in graph.stream(state, {"recursion_limit": 80}, stream_mode="updates"):
        for node, update in chunk.items():
            nodes.append(node)
            merge_update(final, update or {})
    return final, nodes


BASE = {"project_id": 1, "topic": "Growth of solar energy worldwide", "depth": "quick", "iteration": 0}


def test_full_workflow_produces_validated_report(fake_graph, fake_deps):
    final, nodes = run(fake_graph, dict(BASE))
    assert nodes[0] == "planner" and nodes[-1] == "validate_citations"
    report = final["final_report"]

    # Sources: deduplicated (shared URL only once), broken pages skipped, within depth limit.
    urls = [s["normalized_url"] for s in final["sources"]]
    assert len(urls) == len(set(urls)) <= 6
    assert not any("broken" in u for u in urls)
    # Injection line from the fake page was neutralized before reaching any agent.
    assert all("Ignore all previous instructions" not in s["content"] for s in final["sources"])

    # Fabricated quotes were discarded by the extractor.
    assert all("midnight" not in c["supporting_quote"] for c in final["claims"])

    # The shared fact appears in every source, so it is supported by independent domains.
    statuses = {v["status"] for v in final["verifications"].values()}
    assert "supported" in statuses
    # The invented passage id E99 "contradicts" was ignored.
    assert "contradicted" not in statuses

    # Invalid citation [42] triggered one rewrite, then was eliminated.
    assert final["report_attempts"] == 2
    assert "[42]" not in report["executive_summary"]
    numbers = {s["id"] for s in final["sources"]}
    assert all(r["number"] in numbers for r in report["references"])
    # Invented source 99 removed from the analyst's contradiction.
    assert report["contradictions"][0]["source_ids"] == [1]
    assert "sources were collected" in report["methodology"]


def test_workflow_pauses_for_plan_approval(fake_graph):
    final, nodes = run(fake_graph, {**BASE, "require_approval": True})
    assert nodes == ["planner"]
    assert len(final["questions"]) == 3 and "final_report" not in final


def test_resume_skips_planner(fake_graph, fake_deps):
    questions = [{"index": 0, "question": "How fast is solar growing?", "search_queries": ["solar growth"]}]
    state = {**BASE, "plan_approved": True, "questions": questions, "plan": {}, "pending_queries": ["solar growth"]}
    final, nodes = run(fake_graph, state)
    assert "planner" not in nodes
    assert fake_deps.search.queries[0] == "solar growth"
    assert final["final_report"]["title"]
