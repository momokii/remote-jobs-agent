"""Request metadata helpers: trusted-proxy detection and HTTPS inference."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable, Sequence

from starlette.types import Scope


def is_trusted_proxy(host: str | None, trusted_proxies: Sequence[str]) -> bool:
    if not host:
        return False
    try:
        address = ipaddress.ip_address(host.split("%", 1)[0])
    except ValueError:
        return False
    for entry in trusted_proxies:
        try:
            network = ipaddress.ip_network(entry, strict=False)
        except ValueError:
            continue
        if address.version == network.version and address in network:
            return True
    return False


def header_value(scope: Scope, name: str) -> str:
    target = name.lower().encode("latin-1")
    value = ""
    for key, raw_value in scope.get("headers") or []:
        if key.lower() == target:
            value = raw_value.decode("latin-1")
    return value


def is_secure_request_scope(
    scope: Scope,
    *,
    cookie_secure: bool,
    trusted_proxies: Sequence[str],
) -> bool:
    if cookie_secure or scope.get("scheme") == "https":
        return True
    client = scope.get("client")
    client_host = client[0] if client else None
    if not is_trusted_proxy(client_host, trusted_proxies):
        return False
    forwarded = header_value(scope, "x-forwarded-proto")
    # Closest trusted proxy appends the value it observed; use the rightmost one.
    return forwarded.split(",")[-1].strip().lower() == "https"


def validate_trusted_proxy_entries(entries: Iterable[str]) -> None:
    from remote_jobs_agent.errors import ConfigurationError

    for entry in entries:
        try:
            ipaddress.ip_network(entry, strict=False)
        except ValueError as exc:
            raise ConfigurationError(
                "RJA_TRUSTED_PROXIES must contain IP addresses or CIDR networks"
            ) from exc
