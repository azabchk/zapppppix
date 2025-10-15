"""Simple in-memory rate limiting middleware.

The service applies a naive per-key rate limit to deter abuse. It
maintains a mapping from API keys (or client IPs for unauthenticated
requests) to timestamps of recent requests. When more than the
configured number of requests are received within a one minute window
the middleware returns HTTP 429 Too Many Requests.

This mechanism is not distributed and resets when the process
restarts. For production deployments consider integrating with a
distributed rate limiter backed by Redis or another store.
"""

import asyncio
import time
from typing import Callable, Dict, List, Optional

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from .config import settings


class RateLimiterMiddleware(BaseHTTPMiddleware):
    """Middleware implementing naive fixed-window rate limiting."""

    def __init__(self, app: ASGIApp) -> None:
        super().__init__(app)
        self.max_requests = settings.rate_limit_per_minute
        # Mapping from key to a list of UNIX timestamps representing request times
        self._requests: Dict[str, List[float]] = {}
        # Lock to protect updates to the requests map
        self._lock = asyncio.Lock()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Determine the rate limit key based on API key or remote address
        auth = request.headers.get("Authorization", "")
        api_key = None
        if auth:
            parts = auth.split(" ", 1)
            if len(parts) == 2 and parts[0] == "TOKEN":
                api_key = parts[1]
        key = api_key or (request.client.host if request.client else "anonymous")
        current_time = time.time()

        async with self._lock:
            timestamps = self._requests.get(key, [])
            # Remove timestamps older than 60 seconds
            cutoff = current_time - 60.0
            timestamps = [ts for ts in timestamps if ts > cutoff]
            if len(timestamps) >= self.max_requests:
                # Rate limit exceeded
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded"},
                    headers={"Retry-After": "60"},
                )
            # Record current request
            timestamps.append(current_time)
            self._requests[key] = timestamps

        return await call_next(request)