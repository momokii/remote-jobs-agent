"""Minimal stdlib HTTPS helper with DNS-pinned connections (no redirects)."""

from __future__ import annotations

import http.client
import socket
import ssl
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit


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


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection that connects to a pre-validated IP but uses the URL host.

    TCP connects to ``connect_ip``; ``Host`` header and TLS SNI/certificate
    hostname verification still use the original URL hostname.
    """

    def __init__(
        self,
        host: str,
        port: int,
        *,
        connect_ip: str,
        timeout: float,
        context: ssl.SSLContext,
    ) -> None:
        super().__init__(host, port, timeout=timeout, context=context)
        self._connect_ip = connect_ip

    def connect(self) -> None:
        sock = socket.create_connection((self._connect_ip, self.port), self.timeout)
        try:
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            sock.close()
            raise


def http_request(
    method: str,
    url: str,
    *,
    headers: Mapping[str, str],
    timeout: float,
    body: bytes | None = None,
    max_bytes: int | None = None,
    connect_ip: str | None = None,
    connect_ips: Sequence[str] | None = None,
) -> HttpResponse:
    """Perform one HTTPS request without redirects, optionally pinning TCP to IPs.

    Tries validated pinned candidates in order for connection establishment; once
    connected, request/response failures are not retried. Network/TLS failures
    raise ``OSError`` (or a subclass); HTTP error statuses are normal responses
    with bounded body reads when ``max_bytes`` is set.
    """
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise OSError("outbound URL must use https")
    host = parsed.hostname
    port = parsed.port or 443
    target = parsed.path or "/"
    if parsed.query:
        target += f"?{parsed.query}"
    candidates = list(connect_ips or ([connect_ip] if connect_ip else [host]))
    if not candidates:
        raise OSError("outbound URL has no validated address")
    context = ssl.create_default_context()
    last_error: OSError | None = None
    connection: _PinnedHTTPSConnection | None = None
    for candidate in candidates:
        connection = _PinnedHTTPSConnection(
            host,
            port,
            connect_ip=candidate,
            timeout=timeout,
            context=context,
        )
        try:
            connection.connect()
        except OSError as exc:
            last_error = exc
            connection.close()
            connection = None
            continue
        break
    if connection is None:
        raise OSError(str(last_error or "outbound connect failed")) from last_error
    try:
        connection.request(method, target, body=body, headers=dict(headers))
        response = connection.getresponse()
        raw = response.read(max_bytes + 1) if max_bytes is not None else response.read()
        response_headers = normalize_headers(response.getheaders())
        status = int(response.status)
    except http.client.HTTPException as exc:
        raise OSError(str(exc)) from exc
    finally:
        connection.close()
    if max_bytes is not None and len(raw) > max_bytes:
        return HttpResponse(status=413, headers=response_headers, body="", url=url)
    return HttpResponse(
        status=status,
        headers=response_headers,
        body=raw.decode("utf-8", errors="replace"),
        url=url,
    )


def http_get(
    url: str,
    *,
    headers: Mapping[str, str],
    timeout: float,
    max_bytes: int | None = None,
    connect_ip: str | None = None,
    connect_ips: Sequence[str] | None = None,
) -> HttpResponse:
    """GET a URL without following redirects; HTTP errors are returned as responses."""
    return http_request(
        "GET",
        url,
        headers=headers,
        timeout=timeout,
        max_bytes=max_bytes,
        connect_ip=connect_ip,
        connect_ips=connect_ips,
    )
