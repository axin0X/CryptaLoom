"""Request guards for the loopback-only HTTP API.

The API deliberately does not use cookies or authentication. That makes a
same-origin policy important: otherwise a browser page on another origin can
use a simple ``POST`` (for example a form submission) to call state-changing
endpoints such as shutdown, or use DNS rebinding to make the API appear
same-origin and read its responses. This module rejects requests whose Host is
not a loopback name and rejects unsafe browser requests whose Origin is not a
loopback origin.
"""

from __future__ import annotations

from urllib.parse import urlsplit

from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "[::1]", "::1", "testserver"})
UNSAFE_ORIGIN_DETAIL = "cross-origin state-changing requests are not allowed"
UNTRUSTED_HOST_DETAIL = "request Host is not a loopback CryptaLoom address"


def host_name(value: str | None) -> str:
    """Return the host part of a Host header without its port.

    IPv6 Host headers are bracketed (``[::1]:8765``), so a plain ``split(':')``
    would incorrectly return ``[``. Keeping the brackets here also makes the
    comparison readable and keeps the accepted-host set explicit.
    """

    if not value:
        return ""
    value = value.strip().lower()
    if value.startswith("["):
        closing = value.find("]")
        return value[: closing + 1] if closing >= 0 else value
    return value.rsplit(":", 1)[0]


def is_loopback_host(value: str | None) -> bool:
    return host_name(value) in LOOPBACK_HOSTS


def is_loopback_origin(value: str | None) -> bool:
    """Accept an explicit browser Origin only when it is a loopback origin.

    The port is intentionally not part of the check: Vite and Playwright use
    loopback ports other than the API port, and the threat is a non-loopback
    origin, not a different local development port.
    """

    if not value or value == "null":
        return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return False
    return parsed.hostname.lower() in {"127.0.0.1", "localhost", "::1"}


class LocalRequestGuard(BaseHTTPMiddleware):
    """Reject untrusted Host values and cross-origin mutations.

    Requests without Origin (CLI, curl, tests) pass the Origin check. Browsers
    include Origin on cross-origin form/fetch mutations; rejecting a
    non-loopback Origin blocks both CSRF-style writes and DNS rebinding before
    the route handler can act.
    """

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not is_loopback_host(request.headers.get("host")):
            return JSONResponse(status_code=403, content={"detail": UNTRUSTED_HOST_DETAIL})

        if request.method.upper() not in SAFE_METHODS:
            origin = request.headers.get("origin")
            if origin is not None and not is_loopback_origin(origin):
                return JSONResponse(status_code=403, content={"detail": UNSAFE_ORIGIN_DETAIL})
            if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
                return JSONResponse(status_code=403, content={"detail": UNSAFE_ORIGIN_DETAIL})

        return await call_next(request)


__all__ = [
    "SAFE_METHODS",
    "UNSAFE_ORIGIN_DETAIL",
    "UNTRUSTED_HOST_DETAIL",
    "LocalRequestGuard",
    "host_name",
    "is_loopback_host",
    "is_loopback_origin",
]
