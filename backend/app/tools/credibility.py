"""Heuristic source-credibility indicator.

IMPORTANT: this is a transparent, rule-based *indicator*, not a judgment of truth.
It is shown to users together with its reason so they can decide themselves.
"""
import re
from dataclasses import dataclass
from datetime import datetime, timezone

HIGH_DOMAINS = {
    "arxiv.org", "nature.com", "science.org", "sciencedirect.com", "springer.com", "link.springer.com",
    "ieee.org", "ieeexplore.ieee.org", "acm.org", "dl.acm.org", "ncbi.nlm.nih.gov", "pubmed.ncbi.nlm.nih.gov",
    "who.int", "worldbank.org", "imf.org", "oecd.org", "un.org", "europa.eu", "nih.gov", "cdc.gov",
    "thelancet.com", "nejm.org", "bmj.com", "jstor.org", "semanticscholar.org", "plos.org", "cell.com",
}
MEDIUM_HIGH_DOMAINS = {
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "nytimes.com", "theguardian.com", "ft.com",
    "economist.com", "wsj.com", "bloomberg.com", "nature.org", "mckinsey.com", "gartner.com",
    "statista.com", "pewresearch.org", "britannica.com", "developer.mozilla.org", "docs.python.org",
    "learn.microsoft.com", "cloud.google.com", "aws.amazon.com", "github.com", "wikipedia.org",
    "en.wikipedia.org", "hbr.org", "mit.edu", "technologyreview.com",
}
LOW_DOMAINS = {
    "reddit.com", "quora.com", "medium.com", "blogspot.com", "wordpress.com", "tumblr.com",
    "pinterest.com", "facebook.com", "x.com", "twitter.com", "tiktok.com", "instagram.com",
    "answers.com", "fandom.com",
}


@dataclass(frozen=True)
class Credibility:
    score: float
    label: str  # high | medium | low
    reason: str


def _matches(domain: str, domains: set[str]) -> bool:
    return any(domain == d or domain.endswith("." + d) for d in domains)


def assess_credibility(domain: str, has_date: bool = False, full_content: bool = True) -> Credibility:
    domain = domain.lower()
    if _matches(domain, HIGH_DOMAINS) or domain.endswith((".gov", ".edu", ".ac.uk", ".ac.in", ".gov.in", ".int")):
        score, reason = 0.9, "Academic, governmental or intergovernmental publisher"
    elif _matches(domain, MEDIUM_HIGH_DOMAINS):
        score, reason = 0.75, "Established news, reference or official documentation site"
    elif _matches(domain, LOW_DOMAINS):
        score, reason = 0.3, "User-generated content or blogging platform"
    else:
        score, reason = 0.55, "General website (no specific reputation signal)"
    if has_date:
        score += 0.03
    if not full_content:
        score -= 0.1
        reason += "; only a search snippet could be retrieved"
    score = max(0.0, min(1.0, round(score, 2)))
    label = "high" if score >= 0.75 else "medium" if score >= 0.45 else "low"
    return Credibility(score=score, label=label, reason=reason)


# ---------------------------------------------------------------------------
# Multi-factor source evaluation (v2)
#
# Each factor is a small, explainable rule. The UI shows every factor with its
# reason, so users can see WHY a source scored the way it did. None of these
# rules decides whether a claim is true.
# ---------------------------------------------------------------------------
YEAR_RE = re.compile(r"(19|20)\d{2}")
PRIMARY_TEXT_MARKERS = (
    "we found", "our study", "our results", "we surveyed", "we measured", "this study", "our analysis",
    "methodology", "participants", "dataset", "we propose", "abstract", "doi:", "press release", "official statistics",
)
SECONDARY_DOMAINS = {"wikipedia.org", "britannica.com", "medium.com", "reddit.com", "quora.com"}
NEWS_DOMAINS = {
    "reuters.com", "apnews.com", "bbc.com", "bbc.co.uk", "nytimes.com", "theguardian.com", "ft.com",
    "economist.com", "wsj.com", "bloomberg.com", "technologyreview.com", "hbr.org",
}


def _year(published_date: str | None) -> int | None:
    m = YEAR_RE.search(published_date or "")
    return int(m.group(0)) if m else None


def classify_source_type(domain: str, url: str, text: str) -> tuple[str, str]:
    """Return (primary | secondary | unknown, reason)."""
    domain, lowered = domain.lower(), (text or "")[:6000].lower()
    if _matches(domain, HIGH_DOMAINS) or domain.endswith((".gov", ".gov.in", ".int")):
        return "primary", "Original research, official data or a publisher of primary documents"
    hits = sum(marker in lowered for marker in PRIMARY_TEXT_MARKERS)
    if url.lower().split("?")[0].endswith(".pdf") and hits >= 2:
        return "primary", "PDF document that describes its own study, data or method"
    if _matches(domain, SECONDARY_DOMAINS) or _matches(domain, NEWS_DOMAINS) or _matches(domain, LOW_DOMAINS):
        if hits >= 3 and not _matches(domain, SECONDARY_DOMAINS):
            return "primary", "News or blog page that reports its own data or study"
        return "secondary", "Reports, summarises or discusses information from other sources"
    if hits >= 3:
        return "primary", "Text describes its own study, data or method"
    if hits == 0 and len(lowered) > 500:
        return "secondary", "No sign of original data or method in the text"
    return "unknown", "Not enough signals to tell whether this is a primary or secondary source"


def evidence_quality(text: str, fetch_status: str) -> tuple[float, str]:
    """Score 0-1 from concrete content signals: numbers, references to studies, length."""
    if fetch_status != "full" or not text:
        return 0.3, "Only a search snippet was available"
    sample = text[:20_000]
    numbers = len(re.findall(r"\b\d+(?:[.,]\d+)?\s?(?:%|percent|million|billion)?", sample))
    citations = len(re.findall(r"\[\d+\]|\(\w+(?: et al\.)?,? (?:19|20)\d{2}\)|doi\.org|according to", sample, re.I))
    score = 0.35 + min(numbers, 30) / 30 * 0.3 + min(citations, 8) / 8 * 0.25 + (0.1 if len(sample) > 4000 else 0)
    parts = [f"{numbers} figures", f"{citations} references to other work", f"{len(sample):,} characters"]
    return round(min(score, 1.0), 2), "Contains " + ", ".join(parts)


def evaluate_source(
    *,
    domain: str,
    url: str,
    text: str,
    fetch_status: str,
    published_date: str | None,
    author: str | None,
    same_domain_count: int,
    now_year: int | None = None,
) -> dict:
    """Explainable multi-factor evaluation. Returns {'score', 'label', 'factors': {...}, 'source_type'}."""
    now_year = now_year or datetime.now(timezone.utc).year
    base = assess_credibility(domain, has_date=bool(published_date), full_content=fetch_status == "full")
    factors: dict[str, dict] = {"domain": {"score": base.score, "reason": base.reason}}

    year = _year(published_date)
    if year is None:
        factors["recency"] = {"score": 0.5, "reason": "Publication date unknown"}
    else:
        age = max(0, now_year - year)
        rec = 1.0 if age <= 2 else 0.75 if age <= 5 else 0.5 if age <= 10 else 0.3
        factors["recency"] = {"score": rec, "reason": f"Published {year} ({age} year{'s' if age != 1 else ''} ago)"}

    factors["author"] = (
        {"score": 0.8, "reason": f"Named author: {author[:80]}"}
        if author
        else {"score": 0.45, "reason": "No author information found"}
    )

    source_type, type_reason = classify_source_type(domain, url, text)
    factors["source_type"] = {
        "score": {"primary": 0.85, "secondary": 0.55, "unknown": 0.5}[source_type],
        "value": source_type,
        "reason": type_reason,
    }

    q_score, q_reason = evidence_quality(text, fetch_status)
    factors["evidence_quality"] = {"score": q_score, "reason": q_reason}

    if same_domain_count <= 1:
        factors["independence"] = {"score": 0.9, "reason": "Only source from this domain"}
    else:
        factors["independence"] = {
            "score": max(0.3, 0.9 - 0.15 * (same_domain_count - 1)),
            "reason": f"{same_domain_count} sources come from the same domain, so they are not independent",
        }

    weights = {"domain": 0.35, "recency": 0.1, "author": 0.1, "source_type": 0.15, "evidence_quality": 0.2, "independence": 0.1}
    score = round(sum(factors[k]["score"] * w for k, w in weights.items()), 2)
    # "high" also requires a reputable publisher: good content signals alone cannot
    # lift an unknown website to the top label.
    if score >= 0.72 and factors["domain"]["score"] >= 0.7:
        label = "high"
    elif score >= 0.5:
        label = "medium"
    else:
        label = "low"
    return {"score": score, "label": label, "source_type": source_type, "factors": factors, "weights": weights}
