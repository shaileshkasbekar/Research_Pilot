"""Ask questions about a finished report.

Answers are grounded in the project's own data: the most relevant passages from
the vector store plus the extracted claims. The model must cite source numbers;
citations that do not belong to the project are removed before the answer is stored.
"""
import logging
import re
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.agents.prompts import QA_SYSTEM
from app.database.models import Evidence, ResearchProject, Source
from app.llm.client import usage_scope

logger = logging.getLogger(__name__)
MAX_CLAIMS = 25
PASSAGES = 8


class QAAnswer(BaseModel):
    answer: str = Field(description="2-6 sentences with [n] citations")
    citations: list[int] = Field(default_factory=list, description="Source numbers used")
    confidence: Literal["high", "medium", "low"] = "medium"
    insufficient: bool = False


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{4,}", text.lower())}


def answer_question(db: Session, project: ResearchProject, question: str, llm, vector_store) -> dict:
    sources = {s.citation_number: s for s in db.scalars(select(Source).where(Source.project_id == project.id)).all()}
    try:
        passages = vector_store.query(project.id, question, k=PASSAGES)
    except Exception as exc:  # noqa: BLE001 - claims alone still give an answer
        logger.warning("Passage search failed for project %s: %s", project.id, exc)
        passages = []

    q_words = _words(question)
    claims = db.scalars(
        select(Evidence).where(Evidence.project_id == project.id).options(joinedload(Evidence.source), joinedload(Evidence.verification))
    ).unique().all()
    claims.sort(key=lambda c: -len(q_words & _words(c.claim)))

    lines = []
    for p in passages:
        lines.append(f'<source_document id="{p.citation_number}" title="{p.title[:120]}">\n{p.text}\n</source_document>')
    claim_lines = []
    for c in claims[:MAX_CLAIMS]:
        status = c.verification.status if c.verification else "unchecked"
        claim_lines.append(f"- [{c.source.citation_number}] ({status}) {c.claim}")
    user = (
        f"Research topic: {project.topic}\n\nQuestion: {question}\n\nEvidence passages:\n"
        + ("\n".join(lines) or "(none)")
        + "\n\nExtracted claims (source number, verification status):\n"
        + ("\n".join(claim_lines) or "(none)")
    )

    with usage_scope() as usage:
        result: QAAnswer = llm.structured(QA_SYSTEM, user, QAAnswer, fast=False, max_tokens=900)

    valid = [n for n in dict.fromkeys(result.citations) if n in sources]
    text = re.sub(r"\[(\d+)\]", lambda m: m.group(0) if int(m.group(1)) in sources else "", result.answer)
    for n in map(int, re.findall(r"\[(\d+)\]", text)):
        if n not in valid:
            valid.append(n)
    insufficient = result.insufficient or not valid
    return {
        "answer": re.sub(r"\s+([.,;:!?])", r"\1", re.sub(r"[ \t]{2,}", " ", text)).strip(),
        "citations": [
            {"number": n, "title": sources[n].title, "url": sources[n].url, "domain": sources[n].domain} for n in valid
        ],
        "confidence": "low" if insufficient else result.confidence,
        "insufficient": insufficient,
        "passages_used": len(passages),
        "llm_usage": usage,
    }
