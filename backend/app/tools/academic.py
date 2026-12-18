"""Academic paper search: arXiv, PubMed and Semantic Scholar (free public APIs, no key needed).

Each paper becomes a research source whose text is its title + abstract. Abstracts are
written by the authors, so claims extracted from them are quoted from the paper itself.
Every provider is optional: a provider that fails or rate-limits is skipped, never fatal.
"""
import logging
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import httpx

from app.config import get_settings

logger = logging.getLogger(__name__)

ARXIV_URL = "https://export.arxiv.org/api/query"
PUBMED_SEARCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
PUBMED_FETCH = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi"
S2_URL = "https://api.semanticscholar.org/graph/v1/paper/search"
TIMEOUT = 15.0

_STOP = set(
    "a an and are as at be by can do does for from has have how in into is it its of on or that the their them "
    "these this those to was were what when where which who why will with about between compared versus vs "
    "role impact effect effects main key".split()
)


@dataclass
class Paper:
    title: str
    url: str
    abstract: str
    provider: str  # arxiv | pubmed | semantic_scholar
    year: str | None = None
    venue: str | None = None
    authors: list[str] = field(default_factory=list)

    @property
    def author_line(self) -> str | None:
        if not self.authors:
            return None
        return ", ".join(self.authors[:3]) + (" et al." if len(self.authors) > 3 else "")

    @property
    def text(self) -> str:
        meta = " · ".join(x for x in (self.venue, self.year, self.author_line) if x)
        return f"{self.title}\n{meta}\n\nAbstract: {self.abstract}".strip()


def keywords(query: str, limit: int = 5) -> list[str]:
    words = re.findall(r"[A-Za-z0-9][A-Za-z0-9\-]+", query.lower())
    out: list[str] = []
    for w in words:
        if len(w) > 2 and w not in _STOP and w not in out:
            out.append(w)
    return out[:limit]


def _clean(text: str | None) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


class AcademicSearchTool:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.headers = {"User-Agent": self.settings.user_agent}

    @property
    def providers(self) -> list[str]:
        return [p.strip() for p in self.settings.academic_providers.split(",") if p.strip()]

    def search(self, query: str, max_results: int | None = None) -> list[Paper]:
        """Search all enabled providers in parallel; results are interleaved, abstracts required."""
        n = max_results or self.settings.academic_results_per_query
        funcs = {"arxiv": self._arxiv, "pubmed": self._pubmed, "semantic_scholar": self._semantic_scholar}
        enabled = [(name, funcs[name]) for name in self.providers if name in funcs]

        def run(item):
            name, fn = item
            try:
                return [p for p in fn(query, n) if len(p.abstract) >= 150]
            except Exception as exc:  # noqa: BLE001 - every provider is optional
                logger.warning("Academic search via %s failed: %s", name, exc)
                return []

        with ThreadPoolExecutor(max_workers=max(1, len(enabled))) as pool:
            per_provider = list(pool.map(run, enabled))
        out, i = [], 0
        while any(i < len(lst) for lst in per_provider):
            out.extend(lst[i] for lst in per_provider if i < len(lst))
            i += 1
        return out

    # ------------------------------------------------------------ providers
    def _arxiv(self, query: str, n: int) -> list[Paper]:
        terms = keywords(query, 4)
        if not terms:
            return []
        params = {"search_query": " AND ".join(f"all:{t}" for t in terms), "start": 0, "max_results": n}
        resp = httpx.get(ARXIV_URL, params=params, headers=self.headers, timeout=TIMEOUT)
        resp.raise_for_status()
        ns = {"a": "http://www.w3.org/2005/Atom"}
        papers = []
        for entry in ET.fromstring(resp.text).findall("a:entry", ns):
            url = _clean(entry.findtext("a:id", default="", namespaces=ns)).replace("http://", "https://")
            if not url:
                continue
            papers.append(
                Paper(
                    title=_clean(entry.findtext("a:title", default="", namespaces=ns)),
                    url=url,
                    abstract=_clean(entry.findtext("a:summary", default="", namespaces=ns)),
                    provider="arxiv",
                    year=(entry.findtext("a:published", default="", namespaces=ns) or "")[:4] or None,
                    venue="arXiv preprint",
                    authors=[_clean(a.findtext("a:name", default="", namespaces=ns)) for a in entry.findall("a:author", ns)],
                )
            )
        return papers

    def _pubmed(self, query: str, n: int) -> list[Paper]:
        term = " ".join(keywords(query, 6)) or query
        resp = httpx.get(
            PUBMED_SEARCH,
            params={"db": "pubmed", "term": term, "retmax": n, "retmode": "json", "sort": "relevance"},
            headers=self.headers,
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        ids = resp.json().get("esearchresult", {}).get("idlist", [])[:n]
        if not ids:
            return []
        resp = httpx.get(
            PUBMED_FETCH, params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"}, headers=self.headers, timeout=TIMEOUT
        )
        resp.raise_for_status()
        papers = []
        for art in ET.fromstring(resp.text).findall(".//PubmedArticle"):
            pmid = art.findtext(".//PMID")
            abstract = " ".join(_clean("".join(t.itertext())) for t in art.findall(".//Abstract/AbstractText"))
            if not pmid or not abstract:
                continue
            authors = []
            for a in art.findall(".//AuthorList/Author"):
                name = " ".join(x for x in (a.findtext("ForeName"), a.findtext("LastName")) if x)
                if name:
                    authors.append(name)
            papers.append(
                Paper(
                    title=_clean("".join(art.find(".//ArticleTitle").itertext())) if art.find(".//ArticleTitle") is not None else "",
                    url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                    abstract=abstract,
                    provider="pubmed",
                    year=art.findtext(".//PubDate/Year") or None,
                    venue=_clean(art.findtext(".//Journal/Title")) or "PubMed",
                    authors=authors,
                )
            )
        return papers

    def _semantic_scholar(self, query: str, n: int) -> list[Paper]:
        headers = dict(self.headers)
        if self.settings.semantic_scholar_api_key:
            headers["x-api-key"] = self.settings.semantic_scholar_api_key
        resp = httpx.get(
            S2_URL,
            params={"query": " ".join(keywords(query, 6)) or query, "limit": n, "fields": "title,abstract,url,year,venue,authors"},
            headers=headers,
            timeout=TIMEOUT,
        )
        resp.raise_for_status()
        papers = []
        for item in resp.json().get("data") or []:
            if not item.get("abstract") or not item.get("url"):
                continue
            papers.append(
                Paper(
                    title=_clean(item.get("title")),
                    url=item["url"],
                    abstract=_clean(item.get("abstract")),
                    provider="semantic_scholar",
                    year=str(item["year"]) if item.get("year") else None,
                    venue=_clean(item.get("venue")) or "Semantic Scholar",
                    authors=[_clean(a.get("name")) for a in item.get("authors") or [] if a.get("name")],
                )
            )
        return papers
