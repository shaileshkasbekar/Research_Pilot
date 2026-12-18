"""Agent 2 – Web Research: search, deduplicate, fetch and clean sources.

Also contains the query-refinement step used when evidence is insufficient,
and the gap-search step used when many claims remain unverified.
"""
import logging
from concurrent.futures import ThreadPoolExecutor

from pydantic import BaseModel, Field

from app.agents.prompts import REFINE_SYSTEM
from app.graph.deps import GraphDeps, RunCancelled
from app.graph.depth import get_depth, max_sources
from app.graph.state import ResearchState, log
from app.tools.credibility import evaluate_source
from app.tools.sanitize import clean_text, clean_title, sanitize_web_content
from app.tools.url_utils import content_hash, get_domain, normalize_url

logger = logging.getLogger(__name__)

MIN_FULL_TEXT = 300
MIN_SNIPPET = 150
MAX_STORED_CONTENT = 20_000
ACADEMIC_QUERIES_PER_ROUND = 3  # the public APIs ask for gentle use
DOCUMENT_EVALUATION = {
    "score": 0.6,
    "label": "medium",
    "source_type": "uploaded",
    "factors": {
        "domain": {"score": 0.6, "reason": "Document you uploaded; not assessed automatically"},
        "source_type": {"score": 0.6, "value": "uploaded", "reason": "Provided by you, so its origin is not checked"},
    },
    "weights": {},
}


def _round_robin(lists: list[list]) -> list:
    """Interleave results so every query (and so every question) gets coverage."""
    out, i = [], 0
    while any(i < len(lst) for lst in lists):
        out.extend(lst[i] for lst in lists if i < len(lst))
        i += 1
    return out


def document_sources(state: ResearchState, start_id: int) -> list[dict]:
    """Uploaded documents become sources in the first round (they are already clean text)."""
    existing = state.get("sources") or []
    if not state.get("documents") or any(s["url"].startswith("document://") for s in existing):
        return []
    out = []
    for i, doc in enumerate(state["documents"]):
        text = doc["text"][:MAX_STORED_CONTENT * 3]
        url = f"document://{doc['id']}/{doc['filename']}"
        pages = f"{doc['pages']} pages" if doc.get("pages") else "text file"
        out.append(
            {
                "id": start_id + i,
                "url": url,
                "normalized_url": url,
                "title": clean_title(doc["filename"]) or "Uploaded document",
                "domain": "uploaded document",
                "published_date": None,
                "author": None,
                "snippet": clean_text(text[:600], 600),
                "content": text,
                "content_hash": content_hash(text),
                "fetch_status": "full",
                "query": f"Uploaded by you ({pages})",
                "credibility_score": DOCUMENT_EVALUATION["score"],
                "credibility_label": DOCUMENT_EVALUATION["label"],
                "credibility_reason": DOCUMENT_EVALUATION["factors"]["domain"]["reason"],
                "source_type": "uploaded",
                "evaluation": DOCUMENT_EVALUATION,
            }
        )
    return out


def research_node(state: ResearchState, deps: GraphDeps) -> dict:
    cfg = get_depth(state.get("depth"))
    existing = state.get("sources") or []
    done = {q.lower() for q in state.get("search_queries_done") or []}
    queries = [q for q in state.get("pending_queries") or [] if q.lower() not in done]
    iteration = (state.get("iteration") or 0) + 1
    logs = []
    base = {"pending_queries": [], "iteration": iteration, "search_queries_done": queries}

    documents = document_sources(state, max((s["id"] for s in existing), default=0) + 1)
    if documents:
        logs.append(log("researcher", f"Added {len(documents)} uploaded document(s) as sources"))
        existing = existing + documents
    remaining = max_sources(state) - len(existing)

    if remaining <= 0 or not queries:
        logs.append(log("researcher", "Source limit reached or no new queries; skipping search"))
        return {**base, "sources": documents, "logs": logs} if documents else {**base, "logs": logs}

    def run_search(query: str):
        try:
            return [(query, r) for r in deps.search.search(query, max_results=cfg.results_per_query)]
        except Exception as exc:  # noqa: BLE001
            logs.append(log("researcher", f"Search failed for '{query}': {exc}", "warning"))
            return []

    academic = getattr(deps, "academic", None) if state.get("include_academic") else None

    def run_academic(query: str):
        try:
            return [(query, p) for p in academic.search(query)]
        except Exception as exc:  # noqa: BLE001
            logs.append(log("researcher", f"Academic search failed for '{query}': {exc}", "warning"))
            return []

    deps.check_cancelled(state)
    with ThreadPoolExecutor(max_workers=4) as pool:
        per_query = list(pool.map(run_search, queries))
        per_query_papers = list(pool.map(run_academic, queries[:ACADEMIC_QUERIES_PER_ROUND])) if academic else []
    logs.append(log("researcher", f"Ran {len(queries)} searches (round {iteration})", queries=queries))

    seen_urls = {s["normalized_url"] for s in existing}
    seen_hashes = {s.get("content_hash") for s in existing}
    next_id = max((s["id"] for s in existing), default=0) + 1
    papers = []
    # Up to a third of this round's budget goes to papers, so web coverage stays broad.
    for query, paper in _round_robin(per_query_papers)[: max(1, remaining // 3) * 2]:
        if len(papers) >= max(1, remaining // 3):
            break
        norm = normalize_url(paper.url)
        text, removed = sanitize_web_content(paper.text, MAX_STORED_CONTENT)
        digest = content_hash(text)
        if norm in seen_urls or digest in seen_hashes or len(text) < MIN_SNIPPET:
            continue
        seen_urls.add(norm)
        seen_hashes.add(digest)
        domain = get_domain(paper.url)
        papers.append(
            {
                "id": next_id,
                "url": paper.url,
                "normalized_url": norm,
                "title": clean_title(paper.title) or domain,
                "domain": domain,
                "published_date": paper.year,
                "author": clean_text(paper.author_line or "", 255) or None,
                "snippet": clean_text(paper.abstract, 600),
                "content": text,
                "content_hash": digest,
                "fetch_status": "full",
                "query": query,
            }
        )
        next_id += 1
    if per_query_papers:
        logs.append(log("researcher", f"Academic search found {len(papers)} new paper(s) with abstracts"))
    remaining -= len(papers)

    candidates = []
    for query, result in _round_robin(per_query):
        norm = normalize_url(result.url)
        if norm in seen_urls:
            continue
        seen_urls.add(norm)
        candidates.append((query, result, norm))
        if len(candidates) >= remaining * 2:  # extra headroom for failed fetches
            break

    def fetch(item):
        query, result, norm = item
        if cancelled:
            return item, None, None, 0, None, "cancelled"
        try:
            deps.check_cancelled(state)
        except RunCancelled:
            cancelled.append(True)
            return item, None, None, 0, None, "cancelled"
        try:
            page = deps.fetcher.fetch(result.url)
            text, removed = sanitize_web_content(page.text, MAX_STORED_CONTENT)
            if len(text) >= MIN_FULL_TEXT:
                return item, page, text, removed, "full", None
            reason = "page had too little readable text"
        except Exception as exc:  # noqa: BLE001 - unavailable sites are expected
            page, reason = None, str(exc)
        snippet, removed = sanitize_web_content(result.snippet or "", 2000)
        if len(snippet) >= MIN_SNIPPET:
            return item, page, snippet, removed, "snippet", reason
        return item, None, None, 0, None, reason

    cancelled: list[bool] = []
    with ThreadPoolExecutor(max_workers=6) as pool:
        fetched = list(pool.map(fetch, candidates))
    if cancelled:
        raise RunCancelled()

    new_sources, failed, injections = list(papers), 0, 0
    for (query, result, norm), page, text, removed, status, reason in fetched:
        if text is None:
            failed += 1
            logger.info("Skipped %s: %s", result.url, reason)
            continue
        if len(new_sources) - len(papers) >= remaining:
            break
        digest = content_hash(text)
        if digest in seen_hashes:
            continue  # same article published under another URL
        seen_hashes.add(digest)
        injections += removed
        domain = get_domain(result.url)
        published = (page.published_date if page else None) or result.published_date
        new_sources.append(
            {
                "id": next_id,
                "url": result.url,
                "normalized_url": norm,
                "title": clean_title((page.title if page else None) or result.title or domain) or domain,
                "domain": domain,
                "published_date": (published or None) and str(published)[:32],
                "author": clean_text(getattr(page, "author", None) or "", 255) or None,
                "snippet": clean_text(result.snippet or "", 600),
                "content": text,
                "content_hash": digest,
                "fetch_status": status,
                "query": query,
            }
        )
        next_id += 1

    # Multi-factor evaluation needs the domain mix of ALL sources (independence factor).
    domain_counts: dict[str, int] = {}
    for src in existing + new_sources:
        domain_counts[src["domain"]] = domain_counts.get(src["domain"], 0) + 1
    new_sources = documents + new_sources
    for src in new_sources:
        if src.get("evaluation"):
            continue  # uploaded documents carry their own evaluation
        ev = evaluate_source(
            domain=src["domain"],
            url=src["url"],
            text=src["content"],
            fetch_status=src["fetch_status"],
            published_date=src["published_date"],
            author=src["author"],
            same_domain_count=domain_counts[src["domain"]],
        )
        src.update(
            credibility_score=ev["score"],
            credibility_label=ev["label"],
            credibility_reason=ev["factors"]["domain"]["reason"],
            source_type=ev["source_type"],
            evaluation=ev,
        )

    logs.append(
        log(
            "researcher",
            f"Collected {len(new_sources)} new sources ({failed} unavailable or empty pages skipped)",
            total_sources=len(existing) - len(documents) + len(new_sources),
        )
    )
    if injections:
        logs.append(log("researcher", f"Neutralized {injections} suspicious instruction-like lines in web content", "warning"))
    return {**base, "sources": new_sources, "logs": logs}


class RefinedQueries(BaseModel):
    queries: list[str] = Field(min_length=1, max_length=8)


def refine_queries_node(state: ResearchState, deps: GraphDeps) -> dict:
    cfg = get_depth(state.get("depth"))
    questions = state.get("questions") or []
    claims = state.get("claims") or []
    coverage = {q["index"]: 0 for q in questions}
    for c in claims:
        if c.get("question_index") in coverage:
            coverage[c["question_index"]] += 1
    weakest = sorted(questions, key=lambda q: coverage[q["index"]])[: max(2, cfg.num_questions // 2)]
    done = state.get("search_queries_done") or []
    lines = "\n".join(f"- (claims found: {coverage[q['index']]}) {q['question']}" for q in weakest)
    try:
        result: RefinedQueries = deps.llm.structured(
            REFINE_SYSTEM,
            f"Topic: {state['topic']}\nQuestions needing evidence:\n{lines}\n\nQueries already tried:\n"
            + "\n".join(f"- {q}" for q in done[-20:])
            + f"\n\nWrite {len(weakest) * 2} new queries.",
            RefinedQueries,
            fast=True,
            max_tokens=500,
        )
        queries = [clean_text(q, 150) for q in result.queries]
    except Exception as exc:  # noqa: BLE001 - fall back to deterministic queries
        logger.warning("Query refinement failed: %s", exc)
        queries = [q["question"][:150] for q in weakest]
    done_lower = {d.lower() for d in done}
    queries = [q for q in queries if q and q.lower() not in done_lower]
    return {
        "pending_queries": queries,
        "logs": [log("researcher", f"Evidence insufficient; refined search with {len(queries)} new queries", queries=queries)],
    }


def gap_search_node(state: ResearchState, deps: GraphDeps) -> dict:
    """Search for extra evidence about claims that could not be verified."""
    verifications = state.get("verifications") or {}
    unverified = [c for c in state.get("claims") or [] if verifications.get(c["id"], {}).get("status") == "unverified"]
    unverified.sort(key=lambda c: c.get("claim_type") != "statistic")
    queries = [clean_text(c["claim"], 120) for c in unverified[:3]]
    return {
        "pending_queries": queries,
        "verify_rounds": (state.get("verify_rounds") or 0) + 1,
        "logs": [log("researcher", f"Many claims unverified; searching for additional evidence ({len(queries)} queries)")],
    }
