"""Security headers and request-size guard middleware."""

from __future__ import annotations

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
