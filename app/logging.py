import logging
import os
import re
import time
import uuid
from contextvars import ContextVar

import structlog
from starlette.types import ASGIApp, Message, Receive, Scope, Send

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")

# userinfo in a URL, including the password, must never reach the logs.
_URL_USERINFO = re.compile(r"([a-z][a-z0-9+.-]*://)[^\s/@]+(?::[^\s@]*)?@", re.IGNORECASE)

_REQUEST_ID_HEADER = b"x-request-id"
_SAFE_REQUEST_ID = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-")


def configure_logging(level: str) -> None:
    numeric = logging.getLevelNamesMapping().get(level.upper(), logging.INFO)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(numeric),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=False,
    )


def sanitize_log_message(message: str) -> str:
    """Remove database URLs and passwords from a log line."""
    redacted = _URL_USERINFO.sub(r"\1***@", message)
    for key in ("DATABASE_URL", "DATABASE_UNPOOLED_URL"):
        secret = os.environ.get(key)
        if secret:
            redacted = redacted.replace(secret, "***")
    return redacted


def current_request_id() -> str:
    value = request_id_ctx.get()
    return value or uuid.uuid4().hex


class RequestLoggingMiddleware:
    """Assign X-Request-Id and emit one JSON log line per request."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _incoming_request_id(scope) or uuid.uuid4().hex
        token = request_id_ctx.set(request_id)
        structlog.contextvars.clear_contextvars()
        structlog.contextvars.bind_contextvars(request_id=request_id)
        state = scope.setdefault("state", {})
        if isinstance(state, dict):
            state["request_id"] = request_id

        status_code = 500
        started = time.perf_counter()

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                headers = list(message.get("headers", []))
                headers.append((_REQUEST_ID_HEADER, request_id.encode("ascii")))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            structlog.get_logger("app.access").info(
                "http_request",
                method=str(scope.get("method", "")),
                path=str(scope.get("path", "")),
                status=status_code,
                duration_ms=duration_ms,
            )
            request_id_ctx.reset(token)
            structlog.contextvars.clear_contextvars()


def _incoming_request_id(scope: Scope) -> str | None:
    headers = scope.get("headers", [])
    raw: bytes | None = None
    for key, value in headers:
        if key.lower() == _REQUEST_ID_HEADER:
            raw = value
            break
    if raw is None:
        return None
    try:
        text = raw.decode("ascii")
    except UnicodeDecodeError:
        return None
    if not text or len(text) > 200 or any(char not in _SAFE_REQUEST_ID for char in text):
        return None
    return text
