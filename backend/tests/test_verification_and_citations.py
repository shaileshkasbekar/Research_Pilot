from app.agents.citation_validator import (
    UNCITED_MARK,
    check_citations,
    find_citations,
    strip_invalid,
    validate_citations_node,
)
from app.agents.verifier import compute_status

SOURCES = {1: {"domain": "a.com"}, 2: {"domain": "b.org"}, 3: {"domain": "a.com"}}
CLAIM = {"id": "c1_0", "source_id": 1}


def P(n):
    return {"citation_number": n, "text": "..."}


def test_supported_requires_independent_domain():
    assert compute_status(CLAIM, [(P(2), "supports")], SOURCES)["status"] == "supported"
    # Same publisher domain does not count as independent corroboration.
    assert compute_status(CLAIM, [(P(3), "supports")], SOURCES)["status"] == "partially_supported"


def test_contradiction_wins_and_is_reported():
    out = compute_status(CLAIM, [(P(2), "supports"), (P(3), "contradicts")], SOURCES)
    assert out["status"] == "contradicted"
    assert out["contradicting_sources"] == [3]
    assert out["supporting_sources"] == [1, 2]


def test_irrelevant_only_is_unverified():
    assert compute_status(CLAIM, [(P(2), "irrelevant")], SOURCES)["status"] == "unverified"
    assert compute_status(CLAIM, [], SOURCES)["status"] == "unverified"


def test_find_and_strip_citations():
    text = "A [1]. B [2, 7]. C [9]."
    assert find_citations(text) == [1, 2, 7, 9]
    assert strip_invalid(text, {1, 2}) == "A [1]. B [2]. C."


def test_check_citations_counts_uncited_paragraphs():
    draft = {"executive_summary": "x [1]", "findings": [{"heading": "h", "content": "y" * 100}]}
    stats = check_citations(draft, {1})
    assert stats["uncited_paragraphs"] == 1 and stats["invalid_citations"] == []


def _state(attempts):
    return {
        "topic": "t",
        "depth": "quick",
        "report_attempts": attempts,
        "sources": [
            {"id": 1, "title": "One", "url": "https://a.com/1", "domain": "a.com", "credibility_label": "high", "fetch_status": "full"},
            {"id": 2, "title": "Two", "url": "https://b.org/2", "domain": "b.org", "credibility_label": "medium", "fetch_status": "snippet"},
        ],
        "draft_report": {
            "title": "T",
            "executive_summary": "Fact [1] and invented [5].",
            "introduction": "",
            "findings": [{"heading": "F", "content": "Supported [1].\n\n" + "Uncited sentence " * 10}],
            "discussion": "",
            "limitations": "",
            "conclusion": "Done.",
        },
    }


def test_validator_requests_rewrite_then_finalizes():
    first = validate_citations_node(_state(1))
    assert "final_report" not in first and "[5]" in first["citation_feedback"][0]

    final = validate_citations_node(_state(2))["final_report"]
    assert "[5]" not in final["executive_summary"]
    assert final["findings"][0]["content"].endswith(UNCITED_MARK)
    # References are built only from real collected sources that were actually cited.
    assert [r["number"] for r in final["references"]] == [1]
    assert [r["number"] for r in final["other_sources"]] == [2]
    assert final["citation_stats"]["invalid_citations"] == [5]
