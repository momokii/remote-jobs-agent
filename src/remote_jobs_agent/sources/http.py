"""Minimal stdlib HTTP helper for read-only GET requests."""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Iterable, Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: dict[str, str]
    body: str
    url: str


def normalize_headers(
    headers: Mapping[str, str] | Iterable[tuple[str, str]] | None,
) -> dict[str, str]:
    if headers is None:
        return {}
    items = headers.items() if isinstance(headers, Mapping) else headers
    return {str(key).lower(): str(value) for key, value in items}


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Refuse redirects so a read-only call cannot drift to a forbidden endpoint."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        return None


def http_get(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout: float,
    max_bytes: int | None = None,
) -> HttpResponse:
    """GET a URL without following redirects; HTTP errors are returned as responses."""
    request = urllib.request.Request(url, headers=dict(headers), method="GET")
    opener = urllib.request.build_opener(_NoRedirectHandler)
    try:
        with opener.open(request, timeout=timeout) as response:
            if max_bytes is not None:
                raw = response.read(max_bytes + 1)
                if len(raw) > max_bytes:
                    return HttpResponse(
                        status=413,
                        headers=normalize_headers(response.headers.items()),
                        body="",
                        url=response.geturl(),
                    )
            else:
                raw = response.read()
            body = raw.decode("utf-8", errors="replace")
            return HttpResponse(
                status=int(response.status),
                headers=normalize_headers(response.headers.items()),
                body=body,
                url=response.geturl(),
            )
    except urllib.error.HTTPError as exc:
        raw = exc.read(max_bytes + 1) if max_bytes is not None else exc.read()
        if max_bytes is not None and len(raw) > max_bytes:
            raw = raw[:max_bytes]
        body = raw.decode("utf-8", errors="replace")
        return HttpResponse(
            status=int(exc.code),
            headers=normalize_headers(exc.headers.items() if exc.headers else None),
            body=body,
            url=url,
        )
