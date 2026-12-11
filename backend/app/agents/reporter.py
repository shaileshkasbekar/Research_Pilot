"""Agent 6 – Report Generation: write the report draft with inline [n] citations."""
import json

from pydantic import BaseModel, Field

from app.agents.analyst import format_claims, format_sources
from app.agents.prompts import REPORT_SYSTEM
from app.graph.deps import GraphDeps
from app.graph.depth import get_depth
from app.graph.state import ResearchState, log


class ReportSection(BaseModel):
    heading: str = Field(max_length=200)
    content: str = Field(max_length=6000)


class ReportDraft(BaseModel):
    title: str = Field(max_length=250)
    executive_summary: str = Field(max_length=3000)
    introduction: str = Field(max_length=3000)
    findings: list[ReportSection] = Field(min_length=1, max_length=10)
    discussion: str = Field(default="", max_length=4000)
    limitations: str = Field(default="", max_length=2000)
    conclusion: str = Field(max_length=3000)


def insufficient_evidence_draft(topic: str) -> dict:
    """Deterministic report used when no evidence was found (no LLM, so nothing can be invented)."""
    return ReportDraft(
        title=f"Research report: {topic[:200]}",
        executive_summary="ResearchPilot could not collect enough evidence from accessible web sources to answer this topic reliably.",
        introduction=f"This report was requested for the topic: {topic}",
        findings=[ReportSection(heading="No verified findings", content="No evidence-backed claims could be extracted from the sources that were reachable.")],
        limitations="Search results were unavailable, irrelevant, or blocked from automated access.",
        conclusion="Try rephrasing the topic, choosing a deeper research level, or configuring a different search provider.",
    ).model_dump()


def write_report_node(state: ResearchState, deps: GraphDeps) -> dict:
    attempts = (state.get("report_attempts") or 0) + 1
    if not state.get("claims"):
        return {
            "draft_report": insufficient_evidence_draft(state["topic"]),
            "report_attempts": attempts,
            "logs": [log("reporter", "Generated an 'insufficient evidence' report", "warning")],
        }
    cfg = get_depth(state.get("depth"))
    analysis = dict(state.get("analysis") or {})
    analysis.pop("comparison_table", None)  # rendered separately, saves tokens
    questions = "\n".join(f"{q['index']}. {q['question']}" for q in state.get("questions") or [])
    feedback = ""
    if state.get("citation_feedback"):
        feedback = "\n\nYOUR PREVIOUS DRAFT HAD CITATION ERRORS. Fix them:\n" + "\n".join(
            f"- {f}" for f in state["citation_feedback"]
        )
    draft: ReportDraft = deps.llm.structured(
        REPORT_SYSTEM.format(num_findings=min(max(cfg.num_questions, 3), 6)),
        f"Topic: {state['topic']}\nObjective: {(state.get('plan') or {}).get('objective', '')}\n"
        f"Research questions:\n{questions}\n\nAllowed sources (cite by number):\n{format_sources(state)}\n\n"
        f"Verified claims:\n{format_claims(state)}\n\nAnalysis:\n{json.dumps(analysis, ensure_ascii=False)[:6000]}"
        + feedback,
        ReportDraft,
        max_tokens=4000,
    )
    return {
        "draft_report": draft.model_dump(),
        "report_attempts": attempts,
        "logs": [log("reporter", f"Report draft {attempts} written with {len(draft.findings)} findings sections")],
    }
