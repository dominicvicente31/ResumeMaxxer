"""Protections for running the API as a public demo (adapted from the Live Demo Kit).

Off unless DEMO_MODE is set, so local development is unchanged. Settings are
read on every request, from the environment:

    DEMO_MODE             replay | hybrid | live   (unset: off)
                          replay: only saved examples (demo_fixtures); nothing calls the model
                          hybrid: saved examples first, anything else calls the model
                          live:   everything calls the model
    DEMO_RATE_LIMIT       model-calling requests per visitor per window   (default 5)
    DEMO_RATE_WINDOW      window length in seconds                       (default 3600)
    DEMO_DAILY_CAP        model-calling requests per day, all visitors   (default 40)
    DEMO_MAX_BODY_BYTES   largest accepted request body                  (default 2 MiB)
    DEMO_FRAME_ANCESTORS  who may embed the app in an iframe

The limits are in memory: they reset when the server restarts and are per
instance. llm.py's daily cap on calls and tokens and a monthly spend limit on
the API key are the backstops.
"""

from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque

from fastapi import FastAPI, HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse, Response

DEFAULT_FRAME_ANCESTORS = "'self' https://dominic-vicente.com https://www.dominic-vicente.com"


def mode() -> str:
    """"replay", "hybrid", "live", or "" when the demo guard is off."""
    value = os.environ.get("DEMO_MODE", "").strip().lower()
    return value if value in {"replay", "hybrid", "live"} else ""


def _setting(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name) or default)
    except ValueError:
        return default


class _Limiter:
    """Sliding-window limit per visitor plus a daily cap for everyone."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._day = ""
        self._today = 0
        self._lock = threading.Lock()

    def check(self, visitor: str) -> tuple[bool, str, int]:
        """(allowed, reason, retry after seconds). An allowed request is counted."""
        limit, window = _setting("DEMO_RATE_LIMIT", 5), _setting("DEMO_RATE_WINDOW", 3600)
        now = time.time()
        with self._lock:
            day = time.strftime("%Y-%m-%d")
            if day != self._day:
                self._day, self._today = day, 0
            hits = self._hits[visitor]
            while hits and now - hits[0] > window:
                hits.popleft()
            if len(hits) >= limit:
                return False, "You've reached the demo limit for now. Try one of the examples, or come back later.", int(window - (now - hits[0])) + 1
            if self._today >= _setting("DEMO_DAILY_CAP", 40):
                return False, "The demo has reached today's limit. Try one of the examples, or come back tomorrow.", 3600
            hits.append(now)
            self._today += 1
            return True, "", 0


_limiter = _Limiter()


def _visitor(request: Request) -> str:
    # Behind the host's proxy the client is the first X-Forwarded-For entry. A
    # visitor can fake it, which only gets around the per-visitor limit; the
    # daily caps still hold.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def charge(request: Request) -> None:
    """Count one model-calling request against the demo limits; 429 when over.

    Endpoints call this right before calling the model, after any saved example
    has been served, so trying the examples never uses up a visitor's limit.
    A no-op when the demo guard is off.
    """
    if not mode():
        return
    allowed, reason, retry_after = _limiter.check(_visitor(request))
    if not allowed:
        raise HTTPException(429, reason, headers={"Retry-After": str(retry_after)})


class _DemoGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if mode():
            length = request.headers.get("content-length", "")
            if length.isdigit() and int(length) > _setting("DEMO_MAX_BODY_BYTES", 2 * 1024 * 1024):
                return JSONResponse({"detail": "That file is too large for the demo (2 MB at most)."}, status_code=413)
        response = await call_next(request)
        if mode():
            ancestors = os.environ.get("DEMO_FRAME_ANCESTORS") or DEFAULT_FRAME_ANCESTORS
            response.headers["Content-Security-Policy"] = f"frame-ancestors {ancestors}"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response


def install_demo_guard(app: FastAPI) -> None:
    """Add the demo middleware and GET /health (the host's health check).

    Call before adding CORSMiddleware, so CORS stays the outer layer and the
    browser can read this guard's 413 and 429 replies.
    """
    app.add_middleware(_DemoGuardMiddleware)

    @app.get("/health", include_in_schema=False)
    def health() -> dict[str, str]:
        return {"status": "ok", "mode": mode() or "off"}
