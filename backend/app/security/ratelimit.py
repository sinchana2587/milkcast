"""In-memory sliding-window rate limiter for sensitive endpoints.

NOTE: state is per-process. For multi-worker / multi-instance production deployments,
put the API behind a reverse proxy rate limit (e.g. nginx limit_req) or swap this
implementation for a shared store such as Redis. Documented in docs/DEPLOYMENT.md.
"""
from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import Request

from app.core.errors import AppError


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window_seconds: int = 60) -> None:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window_seconds:
                q.popleft()
            if len(q) >= limit:
                retry_after = int(window_seconds - (now - q[0])) + 1
                raise AppError(
                    429,
                    "RATE_LIMITED",
                    "Too many attempts. Please wait before trying again.",
                    {"retry_after_seconds": retry_after},
                    headers={"Retry-After": str(retry_after)},
                )
            q.append(now)

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    # Only trust the direct peer; configure the proxy (uvicorn --proxy-headers --forwarded-allow-ips)
    # to rewrite request.client when deployed behind a trusted reverse proxy.
    return request.client.host if request.client else "unknown"
