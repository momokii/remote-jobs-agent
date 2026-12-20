"""V1 free source registry and URL/parameter validation."""

from __future__ import annotations

import hashlib
import json
import os
from collections.abc import Mapping
from urllib.parse import urlencode

from remote_jobs_agent.sources.allowlist import (
    SourceCapabilities,
    SourceNetworkError,
    validate_query_params,
)

FREEHIRE_CAPABILITIES = SourceCapabilities(
    name="freehire",
    allowed_hosts=frozenset({"freehire.me"}),
    allowed_paths=("/api/v1/jobs/search",),
    mandatory_params={"work_mode": "remote", "source_type": "ats"},
    allowed_params=frozenset(
        {
            "open_within_days",
            "regions",
            "countries",
            "seniority",
            "skills",
            "skills_mode",
            "salary_min",
            "salary_currency",
            "employment_type",
            "company_type_exclude",
            "limit",
        }
    ),
    allowed_content_types=frozenset({"application/json"}),
    rate_limit_per_minute=60,
)

ZEROGHOSTJOBS_CAPABILITIES = SourceCapabilities(
    name="zeroghostjobs",
    allowed_hosts=frozenset({"raw.githubusercontent.com"}),
    allowed_paths=("/zeroghostjobs/daily-remote-tech-jobs/main/jobs.json",),
    mandatory_params={},
    allowed_params=frozenset(),
    allowed_content_types=frozenset({"application/json", "text/plain"}),
    rate_limit_per_minute=10,
)

SOURCE_CAPABILITIES: dict[str, SourceCapabilities] = {
    "freehire": FREEHIRE_CAPABILITIES,
    "zeroghostjobs": ZEROGHOSTJOBS_CAPABILITIES,
}


def get_rate_limit_per_minute(source: str) -> int:
    caps = get_capabilities(source)
    if source == "freehire":
        raw = os.environ.get("RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE")
        if raw:
            try:
                value = int(raw)
            except ValueError:
                value = caps.rate_limit_per_minute
            return max(1, min(300, value))
    return caps.rate_limit_per_minute


FREEHIRE_URL = "https://freehire.me/api/v1/jobs/search"
ZEROGHOSTJOBS_URL = (
    "https://raw.githubusercontent.com/zeroghostjobs/daily-remote-tech-jobs/main/jobs.json"
)


def get_capabilities(source: str) -> SourceCapabilities:
    try:
        return SOURCE_CAPABILITIES[source]
    except KeyError as exc:
        raise SourceNetworkError("unknown source") from exc


def canonical_query(params: Mapping[str, str]) -> str:
    return json.dumps(dict(sorted(params.items())), separators=(",", ":"), sort_keys=True)


def query_hash(source: str, params: Mapping[str, str]) -> str:
    return hashlib.sha256(f"{source}|{canonical_query(params)}".encode()).hexdigest()


def build_source_request(source: str, params: Mapping[str, str]) -> tuple[str, dict[str, str]]:
    caps = get_capabilities(source)
    normalized = validate_query_params(caps, params)
    if source == "freehire":
        url = f"{FREEHIRE_URL}?{urlencode(sorted(normalized.items()))}"
        return url, normalized
    return ZEROGHOSTJOBS_URL, normalized
