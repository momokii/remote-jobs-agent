"""Security headers and request-size guard middleware."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from remote_jobs_agent.web.request_meta import is_secure_request_scope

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
    def __init__(
        self,
        app: ASGIApp,
        *,
        cookie_secure: bool = False,
        trusted_proxies: tuple[str, ...] = ("127.0.0.1", "::1"),
    ) -> None:
        super().__init__(app)
        self.cookie_secure = cookie_secure
        self.trusted_proxies = trusted_proxies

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
        secure_request = is_secure_request_scope(
            request.scope,
            cookie_secure=self.cookie_secure,
            trusted_proxies=self.trusted_proxies,
        )
        if secure_request:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


class BodySizeLimitMiddleware:
    """ASGI body-size ceiling that also covers chunked requests without Content-Length.

    Buffers bounded request bodies (including chunked) before route/multipart
    parsing and replays them; oversized requests receive 413 with the same
    security headers. This is a hard ceiling, not an unbounded stream reader.
    """

    def __init__(
        self,
        app: ASGIApp,
        *,
        max_bytes: int = MAX_BODY_BYTES,
        cookie_secure: bool = False,
        trusted_proxies: tuple[str, ...] = ("127.0.0.1", "::1"),
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.cookie_secure = cookie_secure
        self.trusted_proxies = trusted_proxies

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        method = scope.get("method", "GET")
        if scope.get("type") != "http" or method not in {"POST", "PUT", "PATCH", "DELETE"}:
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
        disconnected: Message | None = None
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                disconnected = message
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

        async def replay_receive() -> Message:
            nonlocal delivered
            if not delivered:
                delivered = True
                if disconnected is not None:
                    return {"type": "http.request", "body": buffered, "more_body": True}
                return {"type": "http.request", "body": buffered, "more_body": False}
            if disconnected is not None:
                return disconnected
            return await receive()

        await self.app(scope, replay_receive, send)

    async def _reject(self, scope: Scope, send: Send) -> None:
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
        response_headers = [
            (b"content-type", content_type),
            (b"content-length", str(len(body)).encode("ascii")),
            (b"content-security-policy", CSP_HEADER.encode("ascii")),
            (b"x-content-type-options", b"nosniff"),
            (b"x-frame-options", b"DENY"),
            (b"referrer-policy", b"same-origin"),
            (b"permissions-policy", b"camera=(), microphone=(), geolocation=()"),
            (b"cache-control", b"no-store"),
        ]
        if is_secure_request_scope(
            scope,
            cookie_secure=self.cookie_secure,
            trusted_proxies=self.trusted_proxies,
        ):
            response_headers.append(
                (b"strict-transport-security", b"max-age=31536000; includeSubDomains")
            )
        await send({"type": "http.response.start", "status": 413, "headers": response_headers})
        await send({"type": "http.response.body", "body": body, "more_body": False})
