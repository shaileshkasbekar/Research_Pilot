"""ResearchPilot evaluation harness: measurable quality metrics with the REAL services.

Usage (from the backend/ folder, with GROQ_API_KEY in .env):
    python -m eval.run_eval                 # full evaluation (verification + research runs)
    python -m eval.run_eval --only verify   # only the labelled verification cases (fast, cheap)
    python -m eval.run_eval --limit 2       # only the first 2 research questions

Metrics
- verification_accuracy   : verifier labels vs. hand-labelled claim/passage pairs
- contradiction_recall    : share of known contradictions the verifier detected
- contradiction_precision : share of "contradicts" labels that were correct
- source_relevance        : share of sources whose text contains the expected keywords
- reference_domain_hits   : share of runs that found >=1 source from a known reference domain
- citation_correctness    : valid citations / all citations in the draft report
- claim_support_rate      : (supported + partially supported) / all claims
- unsupported_claim_rate  : unverified / all claims
- uncited_paragraph_rate  : finding paragraphs without any citation
- completion_time_s       : wall-clock seconds per run
- workflow_failure_rate   : runs that raised or produced no report

Results are printed and saved to eval/results/<timestamp>.json.
"""
import argparse
import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.verifier import VERIFIER_SYSTEM, VerificationBatch  # noqa: E402
from app.graph.state import merge_update  # noqa: E402
from app.logging_config import setup_logging  # noqa: E402

HERE = Path(__file__).parent
DATASET = json.loads((HERE / "dataset.json").read_text(encoding="utf-8"))


def eval_verification(llm) -> dict:
    cases = DATASET["verification_cases"]
    blocks = [
        f'CLAIM v{i}: {c["claim"]}\nEVIDENCE PASSAGES:\n<source_document id="E1">{c["passage"]}</source_document>'
        for i, c in enumerate(cases)
    ]
    predicted = {}
    for start in range(0, len(blocks), 4):
        result: VerificationBatch = llm.structured(
            VERIFIER_SYSTEM, "\n\n---\n\n".join(blocks[start : start + 4]), VerificationBatch, fast=True
        )
        for r in result.results:
            rel = next((j.relation for j in r.judgments if j.passage_id == "E1"), "irrelevant")
            predicted[r.claim_id] = rel
    rows, correct = [], 0
    for i, c in enumerate(cases):
        pred = predicted.get(f"v{i}", "missing")
        correct += pred == c["expected"]
        rows.append({"claim": c["claim"][:60], "expected": c["expected"], "predicted": pred})
    true_contra = [r for r in rows if r["expected"] == "contradicts"]
    pred_contra = [r for r in rows if r["predicted"] == "contradicts"]
    return {
        "cases": rows,
        "verification_accuracy": round(correct / len(cases), 3),
        "contradiction_recall": round(sum(r["predicted"] == "contradicts" for r in true_contra) / len(true_contra), 3)
        if true_contra
        else None,
        "contradiction_precision": round(sum(r["expected"] == "contradicts" for r in pred_contra) / len(pred_contra), 3)
        if pred_contra
        else None,
    }


def eval_research(limit: int | None) -> dict:
    from app.graph.builder import get_graph
    from app.rag.vector_store import VectorStore

    graph, store = get_graph(), VectorStore()
    runs = []
    for i, case in enumerate(DATASET["research_questions"][:limit]):
        project_id = 900_000 + i
        store.delete_project(project_id)
        state = {"project_id": project_id, "topic": case["topic"], "depth": case["depth"], "iteration": 0}
        started = time.perf_counter()
        print(f"\n▶ {case['id']}: {case['topic']}")
        try:
            final = dict(state)
            for chunk in graph.stream(state, {"recursion_limit": 80}, stream_mode="updates"):
                for node, update in chunk.items():
                    print(f"   · {node}")
                    merge_update(final, update or {})
            error = None if final.get("final_report") else "no report produced"
        except Exception as exc:  # noqa: BLE001
            final, error = state, str(exc)
        seconds = time.perf_counter() - started
        store.delete_project(project_id)
        runs.append(score_run(case, final, seconds, error))
        print(f"   done in {seconds:.0f}s" + (f" (FAILED: {error})" if error else ""))
    ok = [r for r in runs if not r["failed"]]

    def avg(key):
        vals = [r[key] for r in ok if r[key] is not None]
        return round(statistics.mean(vals), 3) if vals else None

    return {
        "runs": runs,
        "summary": {
            "runs": len(runs),
            "workflow_failure_rate": round(sum(r["failed"] for r in runs) / len(runs), 3) if runs else None,
            **{k: avg(k) for k in (
                "source_relevance", "reference_domain_hit", "citation_correctness", "claim_support_rate",
                "unsupported_claim_rate", "uncited_paragraph_rate", "completion_time_s", "sources", "claims",
            )},
        },
    }


def score_run(case: dict, final: dict, seconds: float, error: str | None) -> dict:
    sources = final.get("sources") or []
    claims = final.get("claims") or []
    report = final.get("final_report") or {}
    stats = report.get("citation_stats") or {}
    verifications = final.get("verifications") or {}
    keywords = [k.lower() for k in case["expected_keywords"]]
    relevant = sum(1 for s in sources if sum(k in s["content"].lower() for k in keywords) >= max(1, len(keywords) - 1))
    domains = {s["domain"] for s in sources}
    hit = any(d == ref or d.endswith("." + ref) for d in domains for ref in case["reference_domains"])
    statuses = [v["status"] for v in verifications.values()]
    total_cit = stats.get("total_citations") or 0
    return {
        "id": case["id"],
        "failed": error is not None,
        "error": error,
        "completion_time_s": round(seconds, 1),
        "sources": len(sources),
        "claims": len(claims),
        "source_relevance": round(relevant / len(sources), 3) if sources else None,
        "reference_domain_hit": 1.0 if hit else 0.0,
        "citation_correctness": round((total_cit - len(stats.get("invalid_citations", []))) / total_cit, 3) if total_cit else None,
        "claim_support_rate": round(sum(s in ("supported", "partially_supported") for s in statuses) / len(statuses), 3) if statuses else None,
        "unsupported_claim_rate": round(statuses.count("unverified") / len(statuses), 3) if statuses else None,
        "contradictions_found": statuses.count("contradicted"),
        "uncited_paragraph_rate": round(stats["uncited_paragraphs"] / stats["finding_paragraphs"], 3)
        if stats.get("finding_paragraphs")
        else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", choices=["verify", "research"])
    parser.add_argument("--limit", type=int, default=None)
    args = parser.parse_args()
    setup_logging("WARNING")
    results: dict = {"timestamp": datetime.now().isoformat(timespec="seconds")}

    if args.only != "research":
        from app.llm.client import LLMService

        print("Evaluating verification on labelled cases…")
        results["verification"] = eval_verification(LLMService())
        print(json.dumps({k: v for k, v in results["verification"].items() if k != "cases"}, indent=2))
    if args.only != "verify":
        print("Running research workflow evaluation (this uses web search and Groq tokens)…")
        results["research"] = eval_research(args.limit)
        print(json.dumps(results["research"]["summary"], indent=2))

    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"eval-{datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"\nSaved results to {out}")


if __name__ == "__main__":
    main()
