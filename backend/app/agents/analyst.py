"""Agent 5 – Research Analyst: compare findings, explain contradictions, find gaps."""
from pydantic import BaseModel, Field

from app.agents.prompts import ANALYST_SYSTEM
from app.graph.deps import GraphDeps
from app.graph.state import ResearchState, log

MAX_CLAIMS_IN_CONTEXT = 45
STATUS_PRIORITY = {"supported": 0, "contradicted": 1, "partially_supported": 2, "unverified": 3}


class Contradiction(BaseModel):
    topic: str = Field(max_length=200)
    description: str = Field(max_length=1200)
    source_ids: list[int] = Field(default_factory=list)
    possible_explanation: str = Field(default="", max_length=800)


class ComparisonTable(BaseModel):
    title: str = Field(default="Comparison", max_length=200)
    columns: list[str] = Field(min_length=2, max_length=6)
    rows: list[list[str]] = Field(default_factory=list, max_length=12)


class Analysis(BaseModel):
    key_themes: list[str] = Field(default_factory=list)
    similarities: list[str] = Field(default_factory=list)
    differences: list[str] = Field(default_factory=list)
    trends: list[str] = Field(default_factory=list)
    contradictions: list[Contradiction] = Field(default_factory=list)
    research_gaps: list[str] = Field(default_factory=list)
    conclusions: list[str] = Field(default_factory=list)
    follow_up_questions: list[str] = Field(default_factory=list)
    comparison_table: ComparisonTable | None = None


def format_claims(state: ResearchState, limit: int = MAX_CLAIMS_IN_CONTEXT) -> str:
    """Compact, citation-numbered list of claims with their verification status."""
    verifications = state.get("verifications") or {}
    claims = sorted(
        state.get("claims") or [],
        key=lambda c: STATUS_PRIORITY.get(verifications.get(c["id"], {}).get("status", "unverified"), 4),
    )[:limit]
    lines = []
    for c in claims:
        v = verifications.get(c["id"], {"status": "unverified", "supporting_sources": [c["source_id"]]})
        support = ", ".join(str(n) for n in v.get("supporting_sources", [])) or str(c["source_id"])
        line = f"- {c['claim'][:280]} | status: {v['status']} | sources: [{support}]"
        if v.get("contradicting_sources"):
            line += f" | contradicted by: [{', '.join(map(str, v['contradicting_sources']))}]"
        lines.append(line)
    return "\n".join(lines)


def format_sources(state: ResearchState) -> str:
    return "\n".join(
        f"[{s['id']}] {s['title'][:120]} ({s['domain']}, credibility: {s['credibility_label']}"
        + (f", published {s['published_date']}" if s.get("published_date") else "")
        + ")"
        for s in state.get("sources") or []
    )


def analyze_node(state: ResearchState, deps: GraphDeps) -> dict:
    if not state.get("claims"):
        return {
            "analysis": Analysis(research_gaps=["Not enough evidence could be collected to answer the research questions."]).model_dump(),
            "logs": [log("analyst", "No claims available; analysis skipped", "warning")],
        }
    questions = "\n".join(f"{q['index']}. {q['question']}" for q in state.get("questions") or [])
    analysis: Analysis = deps.llm.structured(
        ANALYST_SYSTEM,
        f"Topic: {state['topic']}\nObjective: {(state.get('plan') or {}).get('objective', '')}\n"
        f"Research questions:\n{questions}\n\nSources:\n{format_sources(state)}\n\nClaims:\n{format_claims(state)}",
        Analysis,
        max_tokens=2500,
    )
    valid = {s["id"] for s in state.get("sources") or []}
    for item in analysis.contradictions:
        item.source_ids = [n for n in item.source_ids if n in valid]  # drop invented source numbers
    data = analysis.model_dump()
    return {
        "analysis": data,
        "logs": [
            log(
                "analyst",
                f"Analysis complete: {len(analysis.contradictions)} contradictions, {len(analysis.research_gaps)} research gaps",
            )
        ],
    }
