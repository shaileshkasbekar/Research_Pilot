"""Citation Validation + final report assembly (deterministic, no LLM).

- Finds every [n] / [n, m] marker in the draft.
- Citations to non-existent sources are reported back to the Report agent for
  one rewrite; if they persist they are removed.
- Findings paragraphs with no citation are explicitly marked "(no source cited)".
- The reference list is built from OUR collected sources, never from LLM text,
  so references cannot be fabricated.
- The methodology section is generated from real run statistics.
"""
import re
from datetime import datetime, timezone

from app.graph.state import ResearchState, log

CITATION_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
UNCITED_MARK = " *(no source cited)*"
TEXT_FIELDS = ("executive_summary", "introduction", "discussion", "limitations", "conclusion")
MAX_REPORT_ATTEMPTS = 2


def find_citations(text: str) -> list[int]:
    return [int(n) for m in CITATION_RE.finditer(text or "") for n in m.group(1).split(",")]


def strip_invalid(text: str, valid: set[int]) -> str:
    def repl(m: re.Match) -> str:
        keep = [n.strip() for n in m.group(1).split(",") if int(n) in valid]
        return f"[{', '.join(keep)}]" if keep else ""

    return re.sub(r" +([.,;:])", r"\1", CITATION_RE.sub(repl, text or ""))


def _all_texts(draft: dict) -> list[str]:
    return [draft.get(f, "") for f in TEXT_FIELDS] + [s["content"] for s in draft.get("findings", [])]


def check_citations(draft: dict, valid: set[int]) -> dict:
    cited = [n for t in _all_texts(draft) for n in find_citations(t)]
    invalid = sorted({n for n in cited if n not in valid})
    paragraphs = [p for s in draft.get("findings", []) for p in s["content"].split("\n\n") if p.strip()]
    uncited = [p for p in paragraphs if not find_citations(p) and len(p) > 80]
    return {
        "total_citations": len(cited),
        "invalid_citations": invalid,
        "cited_sources": sorted({n for n in cited if n in valid}),
        "uncited_paragraphs": len(uncited),
        "finding_paragraphs": len(paragraphs),
    }


def _mark_uncited(content: str) -> str:
    out = []
    for p in content.split("\n\n"):
        if p.strip() and len(p) > 80 and not find_citations(p) and "(unverified)" not in p:
            p = p.rstrip() + UNCITED_MARK
        out.append(p)
    return "\n\n".join(out)


def verification_counts(state: ResearchState) -> dict[str, int]:
    counts = {"supported": 0, "partially_supported": 0, "contradicted": 0, "unverified": 0}
    for v in (state.get("verifications") or {}).values():
        counts[v["status"]] = counts.get(v["status"], 0) + 1
    return counts


def build_methodology(state: ResearchState) -> str:
    sources = state.get("sources") or []
    full = sum(1 for s in sources if s["fetch_status"] == "full")
    c = verification_counts(state)
    cfg_name = state.get("depth", "quick")
    return (
        f"This report was produced by ResearchPilot at the '{cfg_name}' depth level. The topic was broken into "
        f"{len(state.get('questions') or [])} research questions, and {len(state.get('search_queries_done') or [])} web searches "
        f"were run over {state.get('iteration', 1)} search round(s). After removing duplicate URLs and duplicate content, "
        f"{len(sources)} sources were collected ({full} with full page text, {len(sources) - full} from search snippets only).\n\n"
        f"{len(state.get('claims') or [])} claims were extracted. Every claim is linked to a verbatim passage from its source; "
        "claims whose passage could not be found in the source text were discarded automatically.\n\n"
        "Each claim was then checked against passages retrieved by semantic search (RAG) from the other sources. "
        f"Results: {c['supported']} supported, {c['partially_supported']} partially supported, "
        f"{c['contradicted']} contradicted and {c['unverified']} unverified. Verification statuses are computed from the "
        "retrieved evidence, not from the language model's confidence. Source credibility labels are rule-based "
        "indicators (publisher type), not judgments of truth."
    )


def gap_intelligence(state: ResearchState) -> dict:
    """Deterministic research-gap analysis from real evidence coverage (no LLM).

    For every research question: how many claims answer it and how well they are
    verified. Weakly covered questions, unresolved contradictions and claims that
    rest on a single source are reported as concrete gaps.
    """
    verifications = state.get("verifications") or {}
    sources = {s["id"]: s for s in state.get("sources") or []}
    per_q = []
    for q in state.get("questions") or []:
        claims = [c for c in state.get("claims") or [] if c.get("question_index") == q["index"]]
        statuses = [verifications.get(c["id"], {}).get("status", "unverified") for c in claims]
        supported = statuses.count("supported") + statuses.count("partially_supported")
        domains = {sources.get(c["source_id"], {}).get("domain") for c in claims} - {None}
        if not claims:
            coverage = "none"
        elif supported >= 2 and len(domains) >= 2:
            coverage = "strong"
        elif supported >= 1:
            coverage = "moderate"
        else:
            coverage = "weak"
        per_q.append(
            {
                "index": q["index"],
                "question": q["question"],
                "claims": len(claims),
                "supported": supported,
                "contradicted": statuses.count("contradicted"),
                "unverified": statuses.count("unverified"),
                "independent_domains": len(domains),
                "coverage": coverage,
            }
        )
    claims = state.get("claims") or []
    single_source = [
        {"claim": c["claim"][:300], "source": c["source_id"]}
        for c in claims
        if verifications.get(c["id"], {}).get("status", "unverified") == "unverified"
        and c.get("claim_type") in ("statistic", "finding")
    ][:8]
    contested = [
        {"claim": c["claim"][:300], "sources": verifications[c["id"]].get("contradicting_sources", [])}
        for c in claims
        if verifications.get(c["id"], {}).get("status") == "contradicted"
    ][:8]
    snippet_share = (
        round(sum(1 for s in sources.values() if s["fetch_status"] == "snippet") / len(sources), 2) if sources else None
    )
    return {
        "questions": per_q,
        "uncovered_questions": [q["question"] for q in per_q if q["coverage"] in ("none", "weak")],
        "single_source_claims": single_source,
        "contested_claims": contested,
        "snippet_only_share": snippet_share,
    }


def claims_snapshot(state: ResearchState) -> list[dict]:
    """Compact copy of every claim and its status, stored with the report so versions can be compared."""
    verifications = state.get("verifications") or {}
    return [
        {
            "key": c["id"],
            "claim": c["claim"][:500],
            "type": c.get("claim_type"),
            "source": c["source_id"],
            "status": verifications.get(c["id"], {}).get("status", "unverified"),
        }
        for c in state.get("claims") or []
    ]


def assemble_final_report(state: ResearchState, draft: dict, stats: dict) -> dict:
    sources = {s["id"]: s for s in state.get("sources") or []}
    valid = set(sources)
    clean = {f: strip_invalid(draft.get(f, ""), valid) for f in TEXT_FIELDS}
    findings = [
        {"heading": s["heading"], "content": _mark_uncited(strip_invalid(s["content"], valid))}
        for s in draft.get("findings", [])
    ]
    cited = sorted({n for t in list(clean.values()) + [f["content"] for f in findings] for n in find_citations(t)})
    analysis = state.get("analysis") or {}
    contradictions = [c for c in analysis.get("contradictions", []) if c.get("description")]
    counts = verification_counts(state)
    auto_limits = []
    if counts["unverified"]:
        auto_limits.append(f"{counts['unverified']} claims could not be independently corroborated by a second source.")
    snippet_only = sum(1 for s in sources.values() if s["fetch_status"] == "snippet")
    if snippet_only:
        auto_limits.append(f"{snippet_only} sources could only be read through search-result snippets.")
    if stats["invalid_citations"]:
        auto_limits.append(f"{len(stats['invalid_citations'])} invalid citation(s) generated by the model were removed.")
    auto_limits.append("Only publicly accessible web pages were consulted; paywalled and robots-restricted content was not accessed.")

    def ref(n: int) -> dict:
        s = sources[n]
        return {
            "number": n,
            "title": s["title"],
            "url": s["url"],
            "domain": s["domain"],
            "published_date": s.get("published_date"),
            "credibility_label": s["credibility_label"],
        }

    return {
        "title": draft.get("title") or f"Research report: {state['topic'][:200]}",
        "topic": state["topic"],
        "depth": state.get("depth", "quick"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "executive_summary": clean["executive_summary"],
        "introduction": clean["introduction"],
        "methodology": build_methodology(state),
        "research_questions": [q["question"] for q in state.get("questions") or []],
        "findings": findings,
        "discussion": clean["discussion"],
        "comparison_table": analysis.get("comparison_table"),
        "contradictions": contradictions,
        "research_gaps": analysis.get("research_gaps", []),
        "gap_analysis": gap_intelligence(state),
        "perspectives": state.get("perspectives"),
        "claims_snapshot": claims_snapshot(state),
        "follow_up_questions": analysis.get("follow_up_questions", []),
        "limitations": clean["limitations"],
        "automatic_limitations": auto_limits,
        "conclusion": clean["conclusion"],
        "verification_summary": counts,
        "references": [ref(n) for n in cited],
        "other_sources": [ref(n) for n in sorted(valid - set(cited))],
    }


def validate_citations_node(state: ResearchState, deps=None) -> dict:
    draft = state.get("draft_report") or {}
    valid = {s["id"] for s in state.get("sources") or []}
    stats = check_citations(draft, valid)
    attempts = state.get("report_attempts") or 1
    if stats["invalid_citations"] and attempts < MAX_REPORT_ATTEMPTS:
        feedback = [
            f"Citation(s) {stats['invalid_citations']} do not exist. Allowed source numbers: {sorted(valid)}.",
        ]
        return {
            "citation_feedback": feedback,
            "logs": [log("citation_validator", f"Found invalid citations {stats['invalid_citations']}; requesting a rewrite", "warning")],
        }
    final = assemble_final_report(state, draft, stats)
    stats["references"] = len(final["references"])
    final["citation_stats"] = stats
    return {
        "final_report": final,
        "logs": [
            log(
                "citation_validator",
                f"Citations validated: {stats['total_citations']} citations to {len(stats['cited_sources'])} sources; "
                f"{len(stats['invalid_citations'])} invalid removed; {stats['uncited_paragraphs']} paragraphs flagged as uncited",
            )
        ],
    }


def report_to_markdown(report: dict) -> str:
    """Markdown export of the final report (citations become links to the source URL)."""
    urls = {r["number"]: r["url"] for r in report.get("references", [])}

    def link(text: str) -> str:
        return CITATION_RE.sub(
            lambda m: "[" + ", ".join(f"[{n.strip()}]({urls.get(int(n), '#')})" for n in m.group(1).split(",")) + "]",
            text or "",
        )

    md = [f"# {report['title']}", "", f"*Topic:* {report['topic']}  ", f"*Depth:* {report['depth']}  ", f"*Generated:* {report['generated_at'][:19]} UTC", ""]
    changes = report.get("changes")
    if changes:
        md += [f"## What Changed Since Version {changes.get('previous_version')}"]
        md += [f"- Follow-up question: {q}" for q in changes.get("follow_up_questions", [])]
        md += [f"- {line}" for line in changes.get("lines", [])] + [""]
    md += ["## Executive Summary", link(report["executive_summary"]), "", "## Introduction", link(report["introduction"]), ""]
    md += ["## Methodology", report["methodology"], ""]
    if report.get("research_questions"):
        md += ["### Research Questions"] + [f"{i + 1}. {q}" for i, q in enumerate(report["research_questions"])] + [""]
    md += ["## Findings"]
    for f in report["findings"]:
        md += [f"### {f['heading']}", link(f["content"]), ""]
    if report.get("discussion"):
        md += ["## Discussion", link(report["discussion"]), ""]
    table = report.get("comparison_table")
    if table and table.get("rows"):
        md += [f"## {table.get('title') or 'Comparison'}", "| " + " | ".join(table["columns"]) + " |", "|" + "---|" * len(table["columns"])]
        md += ["| " + " | ".join((row + [""] * len(table["columns"]))[: len(table["columns"])]) + " |" for row in table["rows"]]
        md.append("")
    if report.get("contradictions"):
        md.append("## Contradictory Findings")
        for c in report["contradictions"]:
            refs = ", ".join(f"[{n}]" for n in c.get("source_ids", []))
            md += [f"**{c['topic']}** {refs}", "", c["description"], ""]
            if c.get("possible_explanation"):
                md += [f"*Possible explanation:* {c['possible_explanation']}", ""]
    persp = report.get("perspectives")
    if persp:
        md.append("## Multi-Perspective Analysis")
        for name in ("technical", "business", "ethical", "critical"):
            view = persp.get(name) or {}
            if not view.get("summary") and not view.get("key_points"):
                continue
            md += [f"### {name.title()} perspective (evidence: {view.get('confidence', 'low')})", link(view.get("summary", ""))]
            md += [f"- {link(k)}" for k in view.get("key_points", [])] + [""]
        if persp.get("agreements"):
            md += ["**Where perspectives agree**"] + [f"- {link(a)}" for a in persp["agreements"]] + [""]
        if persp.get("disagreements"):
            md += ["**Tensions and trade-offs**"] + [f"- {link(d)}" for d in persp["disagreements"]] + [""]
    if report.get("research_gaps"):
        md += ["## Research Gaps"] + [f"- {g}" for g in report["research_gaps"]] + [""]
    gaps = report.get("gap_analysis") or {}
    if gaps.get("questions"):
        md += ["### Evidence coverage by research question", "| Question | Claims | Supported | Contradicted | Coverage |", "|---|---|---|---|---|"]
        md += [f"| {q['question']} | {q['claims']} | {q['supported']} | {q['contradicted']} | {q['coverage']} |" for q in gaps["questions"]]
        md.append("")
    md += ["## Limitations", link(report.get("limitations", ""))] + [f"- {x}" for x in report.get("automatic_limitations", [])] + [""]
    md += ["## Conclusion", link(report["conclusion"]), ""]
    if report.get("follow_up_questions"):
        md += ["## Suggested Follow-up Questions"] + [f"- {q}" for q in report["follow_up_questions"]] + [""]
    md.append("## References")
    for r in report["references"]:
        date = f" ({r['published_date']})" if r.get("published_date") else ""
        md.append(f"{r['number']}. [{r['title']}]({r['url']}) — {r['domain']}{date}")
    return "\n".join(md)
