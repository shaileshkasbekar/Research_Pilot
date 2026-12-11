"""Web search tool with two providers.

- Tavily: search API designed for LLM agents (free tier, needs TAVILY_API_KEY).
- DuckDuckGo (via the `ddgs` package): no key needed, good fallback for development.

`search_provider=auto` uses Tavily when a key is configured, otherwise DuckDuckGo,
and falls back to DuckDuckGo if Tavily fails.
"""
import logging
from dataclasses import dataclass

import httpx

from app.config import get_settings
from app.tools.url_utils import is_http_url

logger = logging.getLogger(__name__)


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str
    published_date: str | None = None
    provider: str = ""


class SearchError(Exception):
    pass


class WebSearchTool:
    def __init__(self) -> None:
        self.settings = get_settings()

    def search(self, query: str, max_results: int = 5) -> list[SearchResult]:
        provider = self.settings.search_provider.lower()
        use_tavily = provider == "tavily" or (provider == "auto" and self.settings.tavily_api_key)
        if use_tavily:
            try:
                return self._tavily(query, max_results)
            except Exception as exc:  # noqa: BLE001 - provider errors vary widely
                if provider == "tavily":
                    raise SearchError(f"Tavily search failed: {exc}") from exc
                logger.warning("Tavily failed (%s); falling back to DuckDuckGo", exc)
        return self._duckduckgo(query, max_results)

    def _tavily(self, query: str, max_results: int) -> list[SearchResult]:
        resp = httpx.post(
            "https://api.tavily.com/search",
            headers={"Authorization": f"Bearer {self.settings.tavily_api_key}"},
            json={"query": query, "max_results": max_results, "search_depth": "basic"},
            timeout=20,
        )
        resp.raise_for_status()
        results = []
        for item in resp.json().get("results", []):
            url = item.get("url", "")
            if is_http_url(url):
                results.append(
                    SearchResult(
                        title=item.get("title") or url,
                        url=url,
                        snippet=item.get("content") or "",
                        published_date=item.get("published_date"),
                        provider="tavily",
                    )
                )
        return results

    def _duckduckgo(self, query: str, max_results: int) -> list[SearchResult]:
        try:
            from ddgs import DDGS
        except ImportError:  # older package name
            try:
                from duckduckgo_search import DDGS  # type: ignore
            except ImportError as exc:
                raise SearchError("No search provider available: install `ddgs` or set TAVILY_API_KEY") from exc
        # Free metasearch backends are individually flaky; try several before giving up.
        raw, errors = [], []
        for backend in ("auto", "bing", "duckduckgo", "brave"):
            try:
                raw = DDGS(timeout=10).text(query, max_results=max_results, backend=backend) or []
            except TypeError:  # very old ddgs/duckduckgo_search without `backend`/`timeout`
                raw = DDGS().text(query, max_results=max_results) or []
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{backend}: {str(exc)[:80]}")
                continue
            if raw:
                break
        if not raw and errors:
            raise SearchError("Free web search failed (" + "; ".join(errors) + "). Consider setting TAVILY_API_KEY.")
        results = []
        for item in raw:
            url = item.get("href") or item.get("url") or ""
            if is_http_url(url):
                results.append(
                    SearchResult(
                        title=item.get("title") or url,
                        url=url,
                        snippet=item.get("body") or "",
                        provider="duckduckgo",
                    )
                )
        return results
