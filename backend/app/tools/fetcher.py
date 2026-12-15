"""Polite webpage fetching and main-content extraction.

- Respects robots.txt (cached per host).
- Enforces timeouts and a maximum download size.
- Only processes HTML pages.
- SSRF protection: every URL and every redirect hop must resolve to a public address.
- Uses Trafilatura for main-content extraction, BeautifulSoup as a fallback.
"""
import logging
import threading
from dataclasses import dataclass
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx
from bs4 import BeautifulSoup

from app.config import get_settings
from app.tools.url_safety import UnsafeURLError, assert_public_url

logger = logging.getLogger(__name__)

MAX_REDIRECTS = 5


@dataclass
class FetchedPage:
    url: str
    title: str | None
    text: str
    published_date: str | None
    author: str | None = None


class FetchError(Exception):
    pass


class PageFetcher:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._robots: dict[str, RobotFileParser | None] = {}
        self._lock = threading.Lock()

    def _client(self) -> httpx.Client:
        # Redirects are followed manually so that every hop passes the SSRF check.
        return httpx.Client(
            timeout=self.settings.fetch_timeout_seconds,
            follow_redirects=False,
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
                    assert_public_url(f"{base}/robots.txt")
                    with self._client() as client:
                        resp = client.get(f"{base}/robots.txt", timeout=5)
                    if resp.status_code == 200:
                        parser.parse(resp.text.splitlines())
                    else:
                        parser = None  # no robots.txt (or error/redirect) -> allowed
                except (httpx.HTTPError, UnsafeURLError):
                    parser = None
                self._robots[base] = parser
            parser = self._robots[base]
        return True if parser is None else parser.can_fetch(self.settings.user_agent, url)

    def fetch(self, url: str) -> FetchedPage:
        current = url
        try:
            with self._client() as client:
                for _ in range(MAX_REDIRECTS + 1):
                    try:
                        assert_public_url(current)
                    except UnsafeURLError as exc:
                        raise FetchError(f"Blocked unsafe URL: {exc}") from exc
                    if not self.allowed_by_robots(current):
                        raise FetchError("Blocked by robots.txt")
                    with client.stream("GET", current) as resp:
                        if resp.is_redirect:
                            location = resp.headers.get("location")
                            if not location:
                                raise FetchError("Redirect without a Location header")
                            current = urljoin(current, location)
                            continue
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
                    break
                else:
                    raise FetchError("Too many redirects")
            html = b"".join(chunks).decode(encoding, errors="replace")
        except httpx.HTTPError as exc:
            raise FetchError(f"Network error: {exc.__class__.__name__}") from exc
        return self.extract(current, html)

    @staticmethod
    def extract(url: str, html: str) -> FetchedPage:
        title = date = author = None
        text = ""
        try:
            import trafilatura

            text = trafilatura.extract(html, url=url, include_comments=False, include_tables=True) or ""
            meta = trafilatura.extract_metadata(html, default_url=url)
            if meta is not None:
                title, date, author = meta.title, meta.date, meta.author
        except Exception as exc:  # noqa: BLE001 - trafilatura can fail on odd markup
            logger.debug("trafilatura failed for %s: %s", url, exc)
        if len(text) < 200:
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "form", "noscript"]):
                tag.decompose()
            text = soup.get_text("\n", strip=True)
            if not title and soup.title:
                title = soup.title.get_text(strip=True)
        return FetchedPage(url=url, title=title, text=text, published_date=date, author=(author or None) and author[:255])
