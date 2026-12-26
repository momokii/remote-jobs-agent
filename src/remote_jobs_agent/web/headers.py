"""Security headers and request-size guard middleware."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response

CSP_HEADER = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
    "font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; "
    "form-action 'self'"
)
MAX_BODY_BYTES = 6 * 1024 * 1024
PUBLIC_ICON_PATHS = {
    "/favicon.ico",
    "/favicon.svg",
    "/favicon-32.png",
    "/apple-touch-icon.png",
    "/manifest.webmanifest",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, *, cookie_secure: bool = False) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.cookie_secure = cookie_secure

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_BODY_BYTES:
                    if request.url.path.startswith(
                        "/api"
                    ) or "application/json" in request.headers.get("accept", ""):
                        return JSONResponse(
                            {
                                "error": {
                                    "code": "payload_too_large",
                                    "message": "Request too large",
                                }
                            },
                            status_code=413,
                        )
                    return PlainTextResponse("Request too large", status_code=413)
            except ValueError:
                pass

        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP_HEADER)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault(
            "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
        )
        path = request.url.path
        if not path.startswith("/static/") and path not in PUBLIC_ICON_PATHS:
            response.headers.setdefault("Cache-Control", "no-store")
        secure_request = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
            or self.cookie_secure
        )
        if secure_request:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


class BodySizeLimitMiddleware:
    """ASGI body-size ceiling that also covers chunked requests without Content-Length.

    Pre-reads request bodies for body-bearing methods up to ``max_bytes`` and replays
    the buffered body to the application; oversized streams are rejected with 413
    before route/multipart parsing. Requests with no body pass through untouched.
    """

    def __init__(self, app, *, max_bytes: int = MAX_BODY_BYTES) -> None:  # type: ignore[no-untyped-def]
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send) -> None:  # type: ignore[no-untyped-def]
        if scope.get("type") != "http" or scope.get("method", "GET") not in {
            "POST",
            "PUT",
            "PATCH",
        }:
            await self.app(scope, receive, send)
            return
        declared: int | None = None
        for name, value in scope.get("headers") or []:
            if name.lower() == b"content-length":
                try:
                    declared = int(value.decode("ascii"))
                except (ValueError, UnicodeDecodeError):
                    declared = None
                break
        if declared is not None and (declared < 0 or declared > self.max_bytes):
            await self._reject(scope, send)
            return
        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                break
            body = message.get("body") or b""
            total += len(body)
            if total > self.max_bytes:
                await self._reject(scope, send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break
        buffered = b"".join(chunks)
        delivered = False

        async def replay_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": buffered, "more_body": False}
            return await receive()

        await self.app(scope, replay_receive, send)

    async def _reject(self, scope, send) -> None:  # type: ignore[no-untyped-def]
        headers = {name.lower(): value for name, value in (scope.get("headers") or [])}
        accept = headers.get(b"accept", b"").decode("latin-1", errors="ignore")
        wants_json = scope.get("path", "").startswith("/api") or "application/json" in accept
        if wants_json:
            body = json.dumps(
                {"error": {"code": "payload_too_large", "message": "Request too large"}}
            ).encode("utf-8")
            content_type = b"application/json"
        else:
            body = b"Request too large"
            content_type = b"text/plain; charset=utf-8"
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", content_type),
                    (b"content-length", str(len(body)).encode("ascii")),
                    (b"content-security-policy", CSP_HEADER.encode("ascii")),
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"same-origin"),
                    (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body, "more_body": False})
