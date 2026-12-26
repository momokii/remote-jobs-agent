"""Outbound URL allowlist, DNS/IP guard, and safe transport wrapper."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

from remote_jobs_agent.errors import AppError
from remote_jobs_agent.iso_codes import ISO_3166_ALPHA2, ISO_4217_CODES
from remote_jobs_agent.sources.http import HttpResponse, http_get

REGIONS = {"global", "north_america", "latam", "eu", "uk", "mena", "africa", "apac", "cis", "none"}
SENIORITY = {"intern", "junior", "middle", "senior", "lead", "staff", "principal", "c_level"}
EMPLOYMENT_TYPES = {"full_time", "part_time", "contract", "internship", "fellowship", "freelance"}

Resolver = Callable[..., list[tuple[object, ...]]]


class SourceNetworkError(AppError):
    code = "source_network_error"


@dataclass(frozen=True)
class SourceCapabilities:
    name: str
    allowed_hosts: frozenset[str]
    allowed_paths: tuple[str, ...]
    mandatory_params: Mapping[str, str]
    allowed_params: frozenset[str]
    max_response_bytes: int = 5 * 1024 * 1024
    allowed_content_types: frozenset[str] = frozenset({"application/json", "text/plain"})
    rate_limit_per_minute: int = 60


def _resolve_ips(host: str, resolver: Resolver) -> list[str]:
    try:
        infos = resolver(host, 443, type=socket.SOCK_STREAM)
    except TypeError:
        try:
            infos = resolver(host, 443)
        except OSError as exc:
            raise SourceNetworkError("source host cannot be resolved") from exc
    except OSError as exc:
        raise SourceNetworkError("source host cannot be resolved") from exc
    ips: list[str] = []
    for info in infos or []:
        sockaddr = info[4] if isinstance(info, tuple) and len(info) >= 5 else None
        if not isinstance(sockaddr, tuple) or not sockaddr:
            continue
        ips.append(str(sockaddr[0]))
    if not ips:
        raise SourceNetworkError("source host has no address")
    return ips


def resolve_outbound_url(
    url: str,
    capabilities: SourceCapabilities,
    *,
    resolver: Resolver = socket.getaddrinfo,
) -> tuple[str, tuple[str, ...]]:
    """Validate URL/allowlist and resolve all addresses; return URL and public IPs."""
    try:
        parts = urlsplit(url)
    except ValueError as exc:
        raise SourceNetworkError("invalid source url") from exc
    if parts.scheme != "https":
        raise SourceNetworkError("source url must use https")
    if parts.username or parts.password:
        raise SourceNetworkError("source url must not include credentials")
    host = (parts.hostname or "").lower()
    if host not in capabilities.allowed_hosts:
        raise SourceNetworkError("source host is not allowlisted")
    if parts.port not in {None, 443}:
        raise SourceNetworkError("source port is not allowlisted")
    if parts.fragment:
        raise SourceNetworkError("source url must not include a fragment")
    path = parts.path or "/"
    if path not in capabilities.allowed_paths:
        raise SourceNetworkError("source path is not allowlisted")
    if capabilities.name == "freehire" and path != "/api/v1/jobs/search":
        raise SourceNetworkError("source path is not allowlisted")
    addresses = _resolve_ips(host, resolver)
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError as exc:
            raise SourceNetworkError("source host resolved to an invalid address") from exc
        if not ip.is_global:
            raise SourceNetworkError("source host resolves to a non-public address")
    return url, tuple(addresses)


def validate_outbound_url(
    url: str,
    capabilities: SourceCapabilities,
    *,
    resolver: Resolver = socket.getaddrinfo,
) -> str:
    return resolve_outbound_url(url, capabilities, resolver=resolver)[0]


def _check_int_query(name: str, raw: str, minimum: int, maximum: int) -> None:
    try:
        value = int(raw)
    except ValueError as exc:
        raise SourceNetworkError(f"invalid query parameter {name}") from exc
    if not minimum <= value <= maximum:
        raise SourceNetworkError(f"invalid query parameter {name}")


def _csv_list(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


def validate_query_params(
    capabilities: SourceCapabilities, params: Mapping[str, str]
) -> dict[str, str]:
    if not isinstance(params, Mapping) or any(
        not isinstance(key, str) or not isinstance(value, str) for key, value in params.items()
    ):
        raise SourceNetworkError("query parameters must be strings")
    allowed = capabilities.allowed_params | set(capabilities.mandatory_params)
    unknown = set(params) - allowed
    if unknown:
        raise SourceNetworkError(f"query parameter not allowed: {sorted(unknown)[0]}")
    for key, expected in capabilities.mandatory_params.items():
        if key in params and params[key] != expected:
            raise SourceNetworkError(f"mandatory query parameter cannot change: {key}")
    normalized = {key: str(value) for key, value in params.items()}
    for key, expected in capabilities.mandatory_params.items():
        normalized[key] = expected
    if not capabilities.allowed_params and set(normalized) != set(capabilities.mandatory_params):
        raise SourceNetworkError("this source accepts no query parameters")
    if "limit" in normalized:
        _check_int_query("limit", normalized["limit"], 1, 100)
    if "open_within_days" in normalized:
        _check_int_query("open_within_days", normalized["open_within_days"], 0, 365)
    if "skills" in normalized:
        skills = _csv_list(normalized["skills"])
        if not skills or len(skills) > 10:
            raise SourceNetworkError("invalid skills parameter")
    if "skills_mode" in normalized and normalized["skills_mode"] not in {"or", "and"}:
        raise SourceNetworkError("invalid skills_mode parameter")
    if "countries" in normalized:
        countries = _csv_list(normalized["countries"])
        if any(code.upper() not in ISO_3166_ALPHA2 for code in countries):
            raise SourceNetworkError("invalid countries parameter")
    if "regions" in normalized:
        regions = _csv_list(normalized["regions"])
        if any(region.lower() not in REGIONS for region in regions):
            raise SourceNetworkError("invalid regions parameter")
    if "seniority" in normalized:
        levels = _csv_list(normalized["seniority"])
        if any(level.lower() not in SENIORITY for level in levels):
            raise SourceNetworkError("invalid seniority parameter")
    if "employment_type" in normalized:
        types = _csv_list(normalized["employment_type"])
        if any(item.lower() not in EMPLOYMENT_TYPES for item in types):
            raise SourceNetworkError("invalid employment_type parameter")
    if "company_type_exclude" in normalized:
        excluded = _csv_list(normalized["company_type_exclude"])
        if any(item.lower() not in {"agency", "outstaff"} for item in excluded):
            raise SourceNetworkError("invalid company_type_exclude parameter")
    if "salary_min" in normalized:
        _check_int_query("salary_min", normalized["salary_min"], 0, 100_000_000)
    if "salary_currency" in normalized:
        currency = normalized["salary_currency"].upper()
        if currency not in ISO_4217_CODES:
            raise SourceNetworkError("invalid salary_currency parameter")
        if capabilities.name == "freehire" and currency not in {"USD", "EUR", "GBP", "RUB"}:
            raise SourceNetworkError("unsupported salary_currency parameter")
        normalized["salary_currency"] = currency
    return normalized


def make_safe_transport(
    capabilities: SourceCapabilities, *, resolver: Resolver = socket.getaddrinfo
) -> Callable[..., HttpResponse]:
    def transport(url: str, *, headers: Mapping[str, str], timeout: float) -> HttpResponse:
        validated_url, ips = resolve_outbound_url(url, capabilities, resolver=resolver)
        response = http_get(
            validated_url,
            headers=headers,
            timeout=timeout,
            max_bytes=capabilities.max_response_bytes,
            connect_ip=ips[0],
        )
        if response.status == 200:
            content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
            if content_type not in capabilities.allowed_content_types:
                return HttpResponse(status=415, headers=response.headers, body="", url=response.url)
        return response

    return transport
