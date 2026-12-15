"""Agent 7 – Multi-Perspective Analysis: technical, business, ethical and critical views.

Runs after the analyst and before the report writer. It uses the same verified
claims, so it cannot add evidence; invalid citation numbers are removed
deterministically. If the step fails, the report is still produced without it.
"""
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.analyst import format_claims, format_sources
from app.agents.citation_validator import find_citations, strip_invalid
from app.agents.prompts import PERSPECTIVES_SYSTEM
from app.graph.deps import GraphDeps
from app.graph.state import ResearchState, log

PERSPECTIVE_NAMES = ("technical", "business", "ethical", "critical")


class PerspectiveView(BaseModel):
    summary: str = Field(default="", max_length=1500)
    key_points: list[str] = Field(default_factory=list, max_length=6)
    confidence: Literal["low", "medium", "high"] = "low"


class PerspectiveAnalysis(BaseModel):
    technical: PerspectiveView = Field(default_factory=PerspectiveView)
    business: PerspectiveView = Field(default_factory=PerspectiveView)
    ethical: PerspectiveView = Field(default_factory=PerspectiveView)
    critical: PerspectiveView = Field(default_factory=PerspectiveView)
    agreements: list[str] = Field(default_factory=list, max_length=6)
    disagreements: list[str] = Field(default_factory=list, max_length=6)


CONFIDENCE_ORDER = ("low", "medium", "high")
UNCITED = " (no source cited)"


def evidence_ceiling(cited: list[int], state: dict) -> tuple[str, int]:
    """Highest confidence the cited evidence can justify, from REAL verification results.

    Counts claims from the cited sources (or corroborated by them) that another
    source supported fully or partly: >=3 -> high, >=1 -> medium, 0 -> low.
    """
    cited_set = set(cited)
    verifications = state.get("verifications") or {}
    corroborated = 0
    for claim in state.get("claims") or []:
        v = verifications.get(claim["id"]) or {}
        if v.get("status") not in ("supported", "partially_supported"):
            continue
        if claim["source_id"] in cited_set or cited_set & set(v.get("supporting_sources") or []):
            corroborated += 1
    return ("high" if corroborated >= 3 else "medium" if corroborated >= 1 else "low"), corroborated


def clean_perspectives(result: PerspectiveAnalysis, valid: set[int], state: dict | None = None) -> dict:
    """Remove invented citations, flag uncited points, and cap confidence by verified evidence."""
    data = result.model_dump()
    for name in PERSPECTIVE_NAMES:
        view = data[name]
        view["summary"] = strip_invalid(view["summary"], valid)
        points = [p for p in (strip_invalid(k, valid).strip() for k in view["key_points"]) if p]
        view["key_points"] = [p if find_citations(p) else p + UNCITED for p in points]
        view["cited_sources"] = sorted({n for t in [view["summary"], *view["key_points"]] for n in find_citations(t)})
        ceiling, corroborated = evidence_ceiling(view["cited_sources"], state or {}) if state is not None else ("high", None)
        if not view["cited_sources"]:
            ceiling = "low"  # no evidence cited -> cannot be more than low confidence
        model_level = view["confidence"]
        view["confidence"] = min(model_level, ceiling, key=CONFIDENCE_ORDER.index)
        view["corroborated_claims"] = corroborated
        if view["confidence"] != model_level:
            view["confidence_note"] = (
                f"Lowered from '{model_level}': only {corroborated or 0} corroborated claim(s) back the cited sources."
            )
    data["agreements"] = [strip_invalid(a, valid) for a in data["agreements"]]
    data["disagreements"] = [strip_invalid(d, valid) for d in data["disagreements"]]
    return data


def perspectives_node(state: ResearchState, deps: GraphDeps) -> dict:
    if not state.get("claims"):
        return {"logs": [log("perspectives", "No claims available; perspective analysis skipped", "warning")]}
    result: PerspectiveAnalysis = deps.llm.structured(
        PERSPECTIVES_SYSTEM,
        f"Topic: {state['topic']}\n\nSources:\n{format_sources(state)}\n\nVerified claims:\n{format_claims(state, 35)}",
        PerspectiveAnalysis,
        max_tokens=2200,
    )
    data = clean_perspectives(result, {s["id"] for s in state.get("sources") or []}, state)
    weak = [n for n in PERSPECTIVE_NAMES if data[n]["confidence"] == "low"]
    msg = "Analysed evidence from technical, business, ethical and critical perspectives"
    if weak:
        msg += f" (low evidence for: {', '.join(weak)})"
    return {"perspectives": data, "logs": [log("perspectives", msg)]}
