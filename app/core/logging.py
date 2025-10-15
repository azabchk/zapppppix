"""Logging configuration and middleware.

This module sets up a structured logger for the application and provides
middleware that attaches a unique request identifier (UUID) to each HTTP
request. All log messages emitted during request handling include the
request ID, making it easy to trace the flow of a request through the
system. The request ID is also returned to clients via the ``X-Request-ID``
response header.
"""

import logging
import uuid
from typing import Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.types import ASGIApp

from .config import settings

# Configure the root logger. In a real deployment the logging
# configuration would be more elaborate, sending logs to a file or a
# centralised logging system. Here we configure a basic stream handler
# sufficient for local development and test environments.
logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s [%(levelname)s] [%(request_id)s] %(name)s: %(message)s",
)

# Acquire a logger for the application
logger = logging.getLogger("zapppppix")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Middleware that attaches a unique request ID to each incoming request.

    The generated identifier is stored on the request state object and
    propagated to subsequent middleware and routes. It is also injected
    into the logging record using the ``request_id`` attribute and
    returned to the client via an ``X-Request-ID`` header.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        # Generate a short UUID for this request
        request_id = uuid.uuid4().hex[:12]
        request.state.request_id = request_id

        # Inject the request ID into log records produced during this request
        extra = {"request_id": request_id}
        adapter = logging.LoggerAdapter(logger, extra)
        request.state.logger = adapter

        try:
            response: Response = await call_next(request)
        except Exception as exc:
            # Log unhandled exceptions and return a generic error response
            adapter.exception("Unhandled exception")
            return JSONResponse(status_code=500, content={"detail": "Internal Server Error"})

        # Attach the request ID header to the response for client correlation
        response.headers["X-Request-ID"] = request_id
        return response


def get_logger(request: Request) -> logging.Logger:
    """Return the per-request logger instance.

    This helper can be used in route handlers and services to emit log
    messages that include the current request ID. If called outside the
    context of an HTTP request the root logger is returned instead.
    """

    return getattr(request.state, "logger", logger)