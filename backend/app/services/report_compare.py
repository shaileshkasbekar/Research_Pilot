"""Compare two report versions (same project or different projects).

Everything here is deterministic: claims are matched by normalised text, so the
diff shows exactly what was added, removed or re-classified between versions.
Reports created before v2 have no claim snapshot; for those only sections,
sources and contradictions are compared and `claims_available` is False.
"""
import re

_WORD = re.compile(r"[a-z0-9]+")


def _norm(text: str) -> str:
    return " ".join(_WORD.findall((text or "").lower()))


def _refs(report: dict) -> dict[str, dict]:
    out = {}
    for r in (report.get("references") or []) + (report.get("other_sources") or []):
        out[r["url"]] = {"title": r["title"], "url": r["url"], "domain": r.get("domain"), "credibility_label": r.get("credibility_label")}
    return out


def _counts(report: dict) -> dict:
    return dict(report.get("verification_summary") or {})


def compare_reports(base: dict, target: dict) -> dict:
    """Diff `base` (older / left) against `target` (newer / right)."""
    base_claims = {_norm(c["claim"]): c for c in base.get("claims_snapshot") or []}
    target_claims = {_norm(c["claim"]): c for c in target.get("claims_snapshot") or []}
    claims_available = "claims_snapshot" in base and "claims_snapshot" in target

    added = [target_claims[k] for k in target_claims.keys() - base_claims.keys()]
    removed = [base_claims[k] for k in base_claims.keys() - target_claims.keys()]
    changed = [
        {"claim": target_claims[k]["claim"], "from": base_claims[k]["status"], "to": target_claims[k]["status"]}
        for k in base_claims.keys() & target_claims.keys()
        if base_claims[k]["status"] != target_claims[k]["status"]
    ]

    base_refs, target_refs = _refs(base), _refs(target)
    base_contra = {_norm(c.get("topic", "")): c for c in base.get("contradictions") or []}
    target_contra = {_norm(c.get("topic", "")): c for c in target.get("contradictions") or []}
    base_gaps, target_gaps = set(base.get("research_gaps") or []), set(target.get("research_gaps") or [])

    def by_status(items: list[dict]) -> list[dict]:
        return sorted(items, key=lambda c: (c.get("status") or c.get("to") or "", c["claim"]))

    result = {
        "claims_available": claims_available,
        "claims": {"added": by_status(added), "removed": by_status(removed), "status_changed": by_status(changed)},
        "sources": {
            "added": [target_refs[u] for u in sorted(target_refs.keys() - base_refs.keys())],
            "removed": [base_refs[u] for u in sorted(base_refs.keys() - target_refs.keys())],
            "unchanged": len(base_refs.keys() & target_refs.keys()),
        },
        "contradictions": {
            "added": [target_contra[k] for k in target_contra.keys() - base_contra.keys()],
            "resolved_or_removed": [base_contra[k] for k in base_contra.keys() - target_contra.keys()],
        },
        "research_gaps": {"added": sorted(target_gaps - base_gaps), "removed": sorted(base_gaps - target_gaps)},
        "conclusion": {
            "changed": _norm(base.get("conclusion", "")) != _norm(target.get("conclusion", "")),
            "before": base.get("conclusion", ""),
            "after": target.get("conclusion", ""),
        },
        "verification": {"before": _counts(base), "after": _counts(target)},
    }
    result["summary"] = {
        "claims_added": len(added),
        "claims_removed": len(removed),
        "status_changes": len(changed),
        "sources_added": len(result["sources"]["added"]),
        "sources_removed": len(result["sources"]["removed"]),
        "new_contradictions": len(result["contradictions"]["added"]),
        "conclusion_changed": result["conclusion"]["changed"],
    }
    return result


def change_summary_text(diff: dict) -> list[str]:
    """Human-readable lines for the 'What changed' section of a follow-up report."""
    s = diff["summary"]
    lines = [
        f"{s['sources_added']} new source(s) consulted; {s['claims_added']} new claim(s) extracted.",
    ]
    if diff["claims_available"]:
        lines.append(f"{s['status_changes']} existing claim(s) changed verification status.")
    if s["new_contradictions"]:
        lines.append(f"{s['new_contradictions']} new contradiction(s) identified.")
    lines.append("The conclusion was revised." if s["conclusion_changed"] else "The conclusion did not change.")
    return lines
