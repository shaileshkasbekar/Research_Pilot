"""Agent 4 – Fact Verification: check claims against evidence retrieved from OTHER sources.

How the final status is decided (the LLM's confidence is never used as proof):
1. RAG retrieves passages semantically similar to the claim from the vector store.
2. The LLM only labels each passage's relation: supports / partially_supports /
   contradicts / irrelevant. It can only refer to passage ids we gave it.
3. Deterministic code turns these labels into a status:
   - contradicted        : at least one passage contradicts the claim
   - supported           : at least one passage from an independent domain supports it
   - partially_supported : only partial support, or support from the same domain only
   - unverified          : no other source addresses the claim (only its origin states it)
"""
import logging
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.prompts import VERIFIER_SYSTEM
from app.graph.deps import GraphDeps
from app.graph.depth import get_depth
from app.graph.state import ResearchState, log
from app.tools.sanitize import clean_text

logger = logging.getLogger(__name__)

BATCH_SIZE = 4
PASSAGES_PER_CLAIM = 3
PASSAGE_CHARS = 600
TYPE_PRIORITY = {"statistic": 0, "fact": 1, "finding": 2, "definition": 3, "opinion": 4}

Relation = Literal["supports", "partially_supports", "contradicts", "irrelevant"]


class PassageJudgment(BaseModel):
    passage_id: str
    relation: Relation


class ClaimJudgment(BaseModel):
    claim_id: str
    judgments: list[PassageJudgment] = Field(default_factory=list)
    explanation: str = Field(default="", max_length=600)


class VerificationBatch(BaseModel):
    results: list[ClaimJudgment] = Field(default_factory=list)


def compute_status(claim: dict, judged: list[tuple[dict, str]], sources_by_id: dict[int, dict]) -> dict:
    """Deterministically derive a verification status from passage-level judgments."""
    origin = claim["source_id"]
    origin_domain = sources_by_id.get(origin, {}).get("domain")
    supports = [p for p, r in judged if r == "supports"]
    partial = [p for p, r in judged if r == "partially_supports"]
    contra = [p for p, r in judged if r == "contradicts"]

    def independent(p: dict) -> bool:
        return sources_by_id.get(p["citation_number"], {}).get("domain") != origin_domain

    if contra:
        status = "contradicted"
    elif any(independent(p) for p in supports):
        status = "supported"
    elif supports or partial:
        status = "partially_supported"
    else:
        status = "unverified"
    return {
        "status": status,
        "supporting_sources": sorted({origin} | {p["citation_number"] for p in supports + partial}),
        "contradicting_sources": sorted({p["citation_number"] for p in contra}),
    }


def _select_claims(claims: list[dict], existing: dict, budget: int) -> list[dict]:
    todo = [c for c in claims if c["id"] not in existing or existing[c["id"]]["status"] == "unverified"]
    todo.sort(key=lambda c: TYPE_PRIORITY.get(c.get("claim_type", "fact"), 5))
    return todo[:budget]


def verify_node(state: ResearchState, deps: GraphDeps) -> dict:
    cfg = get_depth(state.get("depth"))
    claims = state.get("claims") or []
    sources_by_id = {s["id"]: s for s in state.get("sources") or []}
    verifications = dict(state.get("verifications") or {})
    todo = _select_claims(claims, verifications, cfg.max_verify_claims)
    logs = []

    # 1) Retrieve cross-source evidence for each claim.
    evidence: dict[str, list[dict]] = {}
    for claim in todo:
        try:
            passages = deps.vector_store.query(state["project_id"], claim["claim"], k=PASSAGES_PER_CLAIM + 4)
        except Exception as exc:  # noqa: BLE001
            logs.append(log("verifier", f"Retrieval failed for claim {claim['id']}: {exc}", "warning"))
            passages = []
        others = [p for p in passages if p.citation_number != claim["source_id"]][:PASSAGES_PER_CLAIM]
        evidence[claim["id"]] = [
            {"passage_id": f"E{i + 1}", "citation_number": p.citation_number, "text": clean_text(p.text, PASSAGE_CHARS)}
            for i, p in enumerate(others)
        ]

    with_evidence = [c for c in todo if evidence.get(c["id"])]
    for claim in todo:
        if not evidence.get(claim["id"]):
            verifications[claim["id"]] = {
                "status": "unverified",
                "supporting_sources": [claim["source_id"]],
                "contradicting_sources": [],
                "explanation": "No passage from another source addressed this claim; it is stated only by its origin source.",
            }

    # 2) Ask the LLM to label passages, in small batches.
    for start in range(0, len(with_evidence), BATCH_SIZE):
        deps.check_cancelled(state)
        batch = with_evidence[start : start + BATCH_SIZE]
        blocks = []
        for claim in batch:
            passages = "\n".join(
                f'<source_document id="{p["passage_id"]}">{p["text"]}</source_document>' for p in evidence[claim["id"]]
            )
            blocks.append(f"CLAIM {claim['id']}: {claim['claim']}\nEVIDENCE PASSAGES:\n{passages}")
        try:
            result: VerificationBatch = deps.llm.structured(
                VERIFIER_SYSTEM, "\n\n---\n\n".join(blocks), VerificationBatch, fast=True, max_tokens=1500
            )
            by_id = {r.claim_id: r for r in result.results}
        except Exception as exc:  # noqa: BLE001
            logs.append(log("verifier", f"Verification batch failed: {exc}", "warning"))
            by_id = {}
        for claim in batch:
            judgment = by_id.get(claim["id"])
            passages = {p["passage_id"]: p for p in evidence[claim["id"]]}
            judged = []
            if judgment:
                # Ignore any passage id the model invented.
                judged = [(passages[j.passage_id], j.relation) for j in judgment.judgments if j.passage_id in passages]
            outcome = compute_status(claim, judged, sources_by_id)
            explanation = clean_text(judgment.explanation, 500) if judgment else "Verification could not be completed."
            if outcome["status"] == "unverified" and judgment:
                explanation = "Retrieved passages from other sources did not address this claim. " + explanation
            verifications[claim["id"]] = {**outcome, "explanation": explanation}

    # Claims beyond the verification budget are recorded honestly as unchecked.
    for claim in claims:
        verifications.setdefault(
            claim["id"],
            {
                "status": "unverified",
                "supporting_sources": [claim["source_id"]],
                "contradicting_sources": [],
                "explanation": "Not checked: outside this depth level's verification budget.",
            },
        )

    counts: dict[str, int] = {}
    for v in verifications.values():
        counts[v["status"]] = counts.get(v["status"], 0) + 1
    logs.append(log("verifier", f"Verified {len(todo)} claims against cross-source evidence", counts=counts))
    return {"verifications": verifications, "logs": logs}
