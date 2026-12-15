"""Agent 3 – Information Extraction: source text -> claims with verbatim supporting quotes.

Anti-hallucination guard: every claim must come with a quote that we can find
in the source text ourselves. Claims whose quote is not found are discarded.
"""
import logging
import re
from difflib import SequenceMatcher
from typing import Literal

from pydantic import BaseModel, Field

from app.agents.prompts import EXTRACTOR_SYSTEM
from app.graph.deps import GraphDeps
from app.graph.depth import get_depth
from app.graph.state import ResearchState, log
from app.tools.sanitize import wrap_source

logger = logging.getLogger(__name__)

EXTRACTION_WINDOW = 4000  # characters of each source sent to the LLM (token budget)


class ExtractedClaim(BaseModel):
    claim: str = Field(min_length=10, max_length=600)
    claim_type: Literal["fact", "statistic", "finding", "opinion", "definition"] = "fact"
    supporting_quote: str = Field(min_length=8, max_length=1000)
    question_index: int | None = None


class ExtractionResult(BaseModel):
    claims: list[ExtractedClaim] = Field(default_factory=list)


def _norm(text: str) -> str:
    text = text.lower().replace("“", '"').replace("”", '"').replace("’", "'")
    text = re.sub(r"[^\w\s%.,$-]", " ", text)
    text = re.sub(r"\s+([%.,])", r"\1", text)
    return re.sub(r"\s+", " ", text).strip()


def quote_in_text(quote: str, text: str, threshold: float = 0.85) -> bool:
    """True if the quote appears in the text verbatim or nearly verbatim.

    Small differences (whitespace, punctuation, a changed word) are tolerated;
    paraphrases and invented quotes are not.
    """
    q, t = _norm(quote), _norm(text)
    if len(q) < 8:
        return False
    if q in t:
        return True
    # Anchor on the longest common block, then compare the aligned window of the text.
    anchor = SequenceMatcher(None, t, q, autojunk=False).find_longest_match(0, len(t), 0, len(q))
    if anchor.size < 0.3 * len(q):
        return False
    start = max(0, anchor.a - anchor.b)
    window = t[start : start + len(q) + 10]
    return SequenceMatcher(None, window, q, autojunk=False).ratio() >= threshold


def extract_node(state: ResearchState, deps: GraphDeps) -> dict:
    cfg = get_depth(state.get("depth"))
    processed = set(state.get("processed_source_ids") or [])
    todo = [s for s in state.get("sources") or [] if s["id"] not in processed]
    questions = state.get("questions") or []
    q_lines = "\n".join(f"{q['index']}. {q['question']}" for q in questions)
    claims, logs, dropped = [], [], 0

    for source in todo:
        deps.check_cancelled(state)
        try:
            chunks = deps.vector_store.add_source(state["project_id"], source)
        except Exception as exc:  # noqa: BLE001
            chunks = 0
            logs.append(log("extractor", f"Could not index source [{source['id']}] for retrieval: {exc}", "warning"))
        try:
            result: ExtractionResult = deps.llm.structured(
                EXTRACTOR_SYSTEM.format(max_claims=cfg.claims_per_source),
                f"Research topic: {state['topic']}\nResearch questions:\n{q_lines}\n\n"
                + wrap_source(source["id"], source["title"], source["content"][:EXTRACTION_WINDOW]),
                ExtractionResult,
                fast=True,
                max_tokens=1500,
            )
        except Exception as exc:  # noqa: BLE001 - one bad source must not stop the run
            logs.append(log("extractor", f"Extraction failed for source [{source['id']}]: {exc}", "warning"))
            continue
        kept = 0
        for item in result.claims[: cfg.claims_per_source]:
            if not quote_in_text(item.supporting_quote, source["content"]):
                dropped += 1
                continue
            qi = item.question_index if item.question_index in {q["index"] for q in questions} else None
            claims.append(
                {
                    "id": f"c{source['id']}_{kept}",
                    "source_id": source["id"],
                    "claim": item.claim.strip(),
                    "claim_type": item.claim_type,
                    "supporting_quote": item.supporting_quote.strip(),
                    "question_index": qi,
                }
            )
            kept += 1
        logger.info("Source %s: %d claims, %d passages indexed", source["id"], kept, chunks)

    logs.append(log("extractor", f"Extracted {len(claims)} evidence-backed claims from {len(todo)} sources"))
    if dropped:
        logs.append(
            log("extractor", f"Discarded {dropped} claims whose quotes could not be found in the source text", "warning")
        )
    return {"claims": claims, "processed_source_ids": [s["id"] for s in todo], "logs": logs}
