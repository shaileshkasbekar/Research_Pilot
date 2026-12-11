"""Polite webpage fetching and main-content extraction.

- Respects robots.txt (cached per host).
- Enforces timeouts and a maximum download size.
- Only processes HTML pages.
- Uses Trafilatura for main-content extraction, BeautifulSoup as a fallback.
"""
import logging
import threading
from dataclasses import dataclass
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.config import get_settings

logger = logging.getLogger(__name__)


@dataclass
class FetchedPage:
    url: str
    title: str | None
    text: str
    published_date: str | None


class FetchError(Exception):
    pass


class PageFetcher:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._robots: dict[str, RobotFileParser | None] = {}
        self._lock = threading.Lock()

    def _client(self) -> httpx.Client:
        return httpx.Client(
            timeout=self.settings.fetch_timeout_seconds,
            follow_redirects=True,
            headers={"User-Agent": self.settings.user_agent, "Accept": "text/html,application/xhtml+xml"},
        )

    def allowed_by_robots(self, url: str) -> bool:
        if not self.settings.respect_robots_txt:
            return True
        parts = urlsplit(url)
        base = f"{parts.scheme}://{parts.netloc}"
        with self._lock:
            if base not in self._robots:
                parser: RobotFileParser | None = RobotFileParser()
                try:
                    with self._client() as client:
                        resp = client.get(f"{base}/robots.txt", timeout=5)
                    if resp.status_code == 200:
                        parser.parse(resp.text.splitlines())
                    else:
                        parser = None  # no robots.txt (or error) -> allowed
                except httpx.HTTPError:
                    parser = None
                self._robots[base] = parser
            parser = self._robots[base]
        return True if parser is None else parser.can_fetch(self.settings.user_agent, url)

    def fetch(self, url: str) -> FetchedPage:
        if not self.allowed_by_robots(url):
            raise FetchError("Blocked by robots.txt")
        try:
            with self._client() as client, client.stream("GET", url) as resp:
                if resp.status_code >= 400:
                    raise FetchError(f"HTTP {resp.status_code}")
                ctype = resp.headers.get("content-type", "")
                if "html" not in ctype.lower():
                    raise FetchError(f"Unsupported content type: {ctype or 'unknown'}")
                chunks, size = [], 0
                for chunk in resp.iter_bytes():
                    size += len(chunk)
                    if size > self.settings.fetch_max_bytes:
                        break
                    chunks.append(chunk)
                encoding = resp.encoding or "utf-8"
            html = b"".join(chunks).decode(encoding, errors="replace")
        except httpx.HTTPError as exc:
            raise FetchError(f"Network error: {exc.__class__.__name__}") from exc
        return self.extract(url, html)

    @staticmethod
    def extract(url: str, html: str) -> FetchedPage:
        title = date = None
        text = ""
        try:
            import trafilatura

            text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True) or ""
            meta = trafilatura.extract_metadata(html, default_url=url)
            if meta is not None:
                title, date = meta.title, meta.date
        except Exception as exc:  # noqa: BLE001 - trafilatura can fail on odd markup
            logger.debug("trafilatura failed for %s: %s", url, exc)
        if len(text) < 200:
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
                tag.decompose()
            text = soup.get_text("\n", strip=True)
            if not title and soup.title:
                title = soup.title.get_text(strip=True)
        return FetchedPage(url=url, title=title, text=text, published_date=date)
