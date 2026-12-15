"""Simple sliding-window rate limiting for sensitive endpoints.

Used on login/registration (password guessing), research creation and follow-up
research (expensive LLM work). Limits are counted per client IP and endpoint.

The counter lives in process memory, which is correct for the default single API
process. When the API is scaled to several processes/servers, each keeps its own
counter; move the store to Redis in that case (documented in the README).
"""
import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.config import get_settings


class SlidingWindowLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: float) -> float | None:
        """Record a request. Returns None if allowed, otherwise seconds until a slot frees up."""
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and hits[0] <= now - window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return max(0.0, hits[0] + window_seconds - now)
            hits.append(now)
            return None

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = SlidingWindowLimiter()


def client_ip(request: Request) -> str:
    # Behind nginx (docker-compose) the real client address is forwarded in X-Real-IP.
    if get_settings().trust_proxy_headers:
        forwarded = request.headers.get("x-real-ip") or request.headers.get("x-forwarded-for", "").split(",")[0]
        if forwarded.strip():
            return forwarded.strip()
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, setting: str, window_seconds: float = 60.0):
    """FastAPI dependency: allow at most `settings.<setting>` requests per window per IP."""

    def dependency(request: Request) -> None:
        limit = getattr(get_settings(), setting)
        if limit <= 0:
            return
        retry = limiter.hit(f"{name}:{client_ip(request)}", limit, window_seconds)
        if retry is not None:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail=f"Too many requests. Please wait {int(retry) + 1} seconds and try again.",
                headers={"Retry-After": str(int(retry) + 1)},
            )

    return dependency
