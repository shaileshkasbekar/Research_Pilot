"""Knowledge graph of one research project, built only from stored rows."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Evidence, ResearchProject

MAX_CLAIMS = 150


def build_knowledge_graph(db: Session, project: ResearchProject) -> dict:
    nodes: list[dict] = [{"id": "topic", "type": "topic", "label": project.topic[:160]}]
    edges: list[dict] = []
    for q in project.questions:
        nodes.append({"id": f"q{q.position}", "type": "question", "label": q.question, "index": q.position})
        edges.append({"source": "topic", "target": f"q{q.position}", "type": "asks"})

    by_number = {s.citation_number: s for s in project.sources}
    numbers = {s.id: s.citation_number for s in project.sources}
    used_sources: set[int] = set()
    evidence = db.scalars(
        select(Evidence).where(Evidence.project_id == project.id).order_by(Evidence.id).limit(MAX_CLAIMS)
    ).all()
    question_ids = {q.position for q in project.questions}
    for e in evidence:
        status = e.verification.status if e.verification else "unverified"
        cid = f"c{e.id}"
        origin = numbers.get(e.source_id)
        nodes.append(
            {
                "id": cid,
                "type": "claim",
                "label": e.claim,
                "status": status,
                "claim_type": e.claim_type,
                "quote": e.supporting_quote,
                "explanation": e.verification.explanation if e.verification else None,
            }
        )
        if e.question_index in question_ids:
            edges.append({"source": cid, "target": f"q{e.question_index}", "type": "answers"})
        if origin is not None:
            used_sources.add(origin)
            edges.append({"source": cid, "target": f"s{origin}", "type": "extracted_from"})
        if e.verification:
            for n in e.verification.supporting_sources or []:
                if n != origin and n in by_number:
                    used_sources.add(n)
                    edges.append({"source": f"s{n}", "target": cid, "type": "supports"})
            for n in e.verification.contradicting_sources or []:
                if n in by_number:
                    used_sources.add(n)
                    edges.append({"source": f"s{n}", "target": cid, "type": "contradicts"})

    for n in sorted(used_sources):
        s = by_number[n]
        nodes.append(
            {
                "id": f"s{n}",
                "type": "source",
                "label": s.title,
                "number": n,
                "domain": s.domain,
                "url": s.url,
                "credibility": s.credibility_label,
                "score": s.credibility_score,
                "source_type": s.source_type,
            }
        )
    counts: dict[str, int] = {}
    for edge in edges:
        counts[edge["type"]] = counts.get(edge["type"], 0) + 1
    return {
        "nodes": nodes,
        "edges": edges,
        "stats": {
            "questions": len(project.questions),
            "claims": len(evidence),
            "sources": len(used_sources),
            "edges": counts,
            "truncated": len(evidence) >= MAX_CLAIMS,
        },
    }
