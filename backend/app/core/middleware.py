"""Log only server-controlled fields. Never log request bodies, headers or raw URLs."""

import json
import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.core.metrics import record

logger = logging.getLogger("uvicorn.error.sada")


def log_event(event: str, **fields: object) -> None:
    logger.info(json.dumps({"event": event, **fields}, separators=(",", ":")))


async def request_log(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    started = time.perf_counter()
    request_id = uuid.uuid4().hex
    request.state.request_id = request_id
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if request.url.scheme == "https":
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        return response
    finally:
        record(status, time.perf_counter() - started)
        route = request.scope.get("route")
        log_event(
            "request",
            request_id=request_id,
            route=getattr(route, "path", "unmatched"),
            method=request.method,
            status=status,
            duration_ms=round(1000 * (time.perf_counter() - started), 1),
        )
