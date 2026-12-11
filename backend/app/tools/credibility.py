"""Heuristic source-credibility indicator.

IMPORTANT: this is a transparent, rule-based *indicator*, not a judgment of truth.
It is shown to users together with its reason so they can decide themselves.
"""
from dataclasses import dataclass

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
