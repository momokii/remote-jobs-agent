"""Read-only adapter for the freehire public JSON API (/jobs/search).

Safety boundaries:
- Only the documented public `GET /jobs/search` endpoint is built and called.
- Never call `/api/v1/go/` (disallowed by robots.txt) or paid `/data/jobs/*`.
- Never scrape HTML or follow redirects; `apply_url` is recorded as a redirect.
- Fixture mode and offline mode never touch the network.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import urlencode

from remote_jobs_agent.models import (
    Criteria,
    FetchResult,
    Flag,
    Job,
    Salary,
    add_caveat,
    add_flag,
    stable_job_id,
)
from remote_jobs_agent.sources.base import USER_AGENT
from remote_jobs_agent.sources.http import HttpResponse, normalize_headers
from remote_jobs_agent.sources.links import classify_apply_url

DEFAULT_BASE_URL = "https://freehire.me/api/v1"
SEARCH_PATH = "/jobs/search"
FORBIDDEN_PATH_FRAGMENTS = ("/go/", "/data/jobs")

_PROVENANCE_KEYS = (
    "public_slug",
    "source",
    "source_type",
    "external_id",
    "url",
    "source_url",
    "apply_url",
    "work_mode",
    "remote",
    "location",
    "countries",
    "regions",
    "cities",
    "posted_at",
    "created_at",
    "updated_at",
    "last_seen_at",
    "closed_at",
    "is_tech",
    "category",
    "reality",
)
_ENRICHMENT_KEYS = (
    "seniority",
    "category",
    "employment_type",
    "salary_min",
    "salary_max",
    "salary_currency",
    "salary_period",
    "experience_years_min",
    "english_level",
    "education_level",
    "visa_sponsorship",
    "company_type",
    "company_size",
    "domains",
    "posting_language",
    "relocation",
)
_RATE_LIMIT_HEADERS = {
    "x-ratelimit-limit": "limit",
    "x-ratelimit-remaining": "remaining",
    "x-ratelimit-reset": "reset",
    "retry-after": "retry_after",
}


def build_search_params(criteria: Criteria, limit: int) -> dict[str, str]:
    """Build only documented, parameterized freehire search filters."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
        raise ValueError("limit must be an integer between 1 and 100")
    params: dict[str, str] = {"work_mode": "remote", "source_type": "ats"}
    if criteria.max_age_days is not None:
        # open_within_days cannot be restated by a board; posted_within_days can.
        params["open_within_days"] = str(criteria.max_age_days)
    if criteria.remote.regions:
        params["regions"] = ",".join(criteria.remote.regions)
    if criteria.remote.countries:
        params["countries"] = ",".join(criteria.remote.countries)
    if criteria.seniority:
        params["seniority"] = ",".join(criteria.seniority)
    if criteria.skills_all:
        params["skills"] = ",".join(criteria.skills_all)
        params["skills_mode"] = "and"
    elif criteria.skills_any:
        params["skills"] = ",".join(criteria.skills_any)
    if criteria.exclude_agencies:
        params["company_type_exclude"] = "agency,outstaff"
    if criteria.salary_min is not None and (criteria.salary_currency or "").upper() in {
        "USD",
        "EUR",
        "GBP",
        "RUB",
    }:
        params["salary_min"] = str(criteria.salary_min)
        params["salary_currency"] = (criteria.salary_currency or "").upper()
    if criteria.employment_type:
        params["employment_type"] = ",".join(criteria.employment_type)
    params["limit"] = str(limit)
    return params


def build_search_url(base_url: str, params: Mapping[str, str]) -> str:
    url = f"{base_url.rstrip('/')}{SEARCH_PATH}?{urlencode(params)}"
    if any(fragment in url for fragment in FORBIDDEN_PATH_FRAGMENTS):
        raise ValueError("refusing forbidden freehire endpoint")
    return url


def _as_str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _as_number(value: Any) -> int | float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    return None


def _string_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result: list[str] = []
    for item in value:
        if isinstance(item, str) and item.strip():
            result.append(" ".join(item.strip().lower().split()))
    return result


def _normalize_seniority(value: Any) -> str | None:
    text = _as_str(value)
    if text is None:
        return None
    normalized = " ".join(text.lower().split())
    return {"mid": "middle"}.get(normalized, normalized)


def _remote_flag(row: Mapping[str, Any]) -> bool | None:
    remote = row.get("remote")
    if isinstance(remote, bool):
        return remote
    work_mode = _as_str(row.get("work_mode"))
    if work_mode is None:
        return None
    mode = work_mode.lower()
    if mode == "remote":
        return True
    if mode in {"hybrid", "onsite"}:
        return False
    return None


def _parse_salary(enrichment: Mapping[str, Any]) -> Salary | None:
    salary = Salary(
        min=_as_number(enrichment.get("salary_min")),
        max=_as_number(enrichment.get("salary_max")),
        currency=_as_str(enrichment.get("salary_currency")),
        period=_as_str(enrichment.get("salary_period")),
    )
    if salary.to_dict():
        return salary
    return None


def _extract_provenance(row: Mapping[str, Any]) -> dict[str, Any]:
    provenance: dict[str, Any] = {}
    for key in _PROVENANCE_KEYS:
        if key in row:
            provenance[key] = copy.deepcopy(row[key])
    enrichment = row.get("enrichment")
    if isinstance(enrichment, dict):
        selected = {
            key: copy.deepcopy(enrichment[key]) for key in _ENRICHMENT_KEYS if key in enrichment
        }
        if selected:
            provenance["enrichment"] = selected
    return provenance


def _parse_job(row: Any) -> tuple[Job | None, str | None]:
    if not isinstance(row, dict):
        return None, "row is not an object"
    slug = _as_str(row.get("public_slug"))
    title = _as_str(row.get("title"))
    company = _as_str(row.get("company"))
    if slug is None:
        return None, "missing public_slug"
    if title is None or company is None:
        return None, "missing title or company"

    raw_apply_url = _as_str(row.get("apply_url"))
    raw_url = _as_str(row.get("url"))
    link_kind = classify_apply_url(raw_apply_url or raw_url)
    enrichment = row.get("enrichment") if isinstance(row.get("enrichment"), dict) else {}
    source_type = (_as_str(row.get("source_type")) or "unknown").lower()

    job = Job(
        id=stable_job_id("freehire", slug),
        source="freehire",
        source_id=slug,
        title=title,
        company=company,
        location=_as_str(row.get("location")),
        remote_flag=_remote_flag(row),
        posted_at=_as_str(row.get("posted_at")),
        age_days=_parse_age_days(row),
        url=raw_url,
        apply_url=raw_apply_url,
        link_kind=link_kind,
        source_type=source_type,
        skills=_string_list(row.get("skills")),
        seniority=_normalize_seniority(enrichment.get("seniority")),
        salary=_parse_salary(enrichment),
        provenance=_extract_provenance(row),
    )
    if link_kind == "aggregator_redirect":
        add_flag(job, Flag.AGGREGATOR_REDIRECT)
        add_caveat(
            job,
            "apply_url is a freehire.me redirect; the public API does not expose "
            "the original employer link (verify at the ATS).",
        )
    elif link_kind == "unknown":
        add_flag(job, Flag.LINK_UNKNOWN)
    return job, None


def _parse_age_days(row: Mapping[str, Any]) -> int | None:
    reality = row.get("reality")
    if isinstance(reality, dict):
        age = _as_int(reality.get("age_days"))
        if age is not None and age >= 0:
            return age
    return None


def _parse_rate_limit_headers(headers: Mapping[str, str] | None) -> dict[str, Any]:
    normalized = normalize_headers(headers)
    result: dict[str, Any] = {}
    for header, key in _RATE_LIMIT_HEADERS.items():
        if header not in normalized:
            continue
        raw = normalized[header].strip()
        try:
            result[key] = int(raw)
        except ValueError:
            result[key] = raw
    return result


def _error_detail(body: str) -> str:
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, TypeError):
        return " ".join(body.split())[:200]
    if isinstance(payload, dict) and payload.get("error"):
        return str(payload["error"])
    return " ".join(body.split())[:200]


def _format_ignored(ignored: Any) -> str:
    if isinstance(ignored, list):
        return ", ".join(str(item) for item in ignored)
    if isinstance(ignored, dict):
        return json.dumps(ignored, sort_keys=True)
    return str(ignored)


def parse_search_http(
    status_code: int,
    headers: Mapping[str, str] | None,
    body: str,
    *,
    query: dict[str, Any] | None = None,
) -> FetchResult:
    """Parse a freehire search HTTP response (success or error) without crashing."""
    rate_limit = _parse_rate_limit_headers(headers)
    query_meta = dict(query) if query else {}

    if status_code == 429:
        retry_after = rate_limit.get("retry_after")
        if retry_after is not None:
            warning = f"freehire rate limited; Retry-After={retry_after}s"
        else:
            warning = "freehire rate limited; no Retry-After header"
        return FetchResult(
            source="freehire",
            ok=False,
            error="rate_limited",
            warnings=[warning],
            meta={"http_status": status_code},
            rate_limit=rate_limit,
            query=query_meta,
        )

    if status_code != 200:
        detail = _error_detail(body)
        error = f"http_{status_code}"
        if detail:
            error = f"{error}: {detail}"
        return FetchResult(
            source="freehire",
            ok=False,
            error=error,
            meta={"http_status": status_code},
            rate_limit=rate_limit,
            query=query_meta,
        )

    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, TypeError) as exc:
        return FetchResult(
            source="freehire",
            ok=False,
            error=f"invalid_json: {exc}",
            meta={"http_status": status_code},
            rate_limit=rate_limit,
            query=query_meta,
        )

    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        return FetchResult(
            source="freehire",
            ok=False,
            error="unexpected_response_shape: 'data' list missing",
            meta={"http_status": status_code},
            rate_limit=rate_limit,
            query=query_meta,
        )

    meta_raw = payload.get("meta") if isinstance(payload.get("meta"), dict) else {}
    ignored = meta_raw.get("ignored_params")
    meta: dict[str, Any] = {
        "http_status": status_code,
        "total": meta_raw.get("total"),
        "limit": meta_raw.get("limit"),
        "offset": meta_raw.get("offset"),
        "ignored_params": ignored,
    }
    if "did_you_mean" in meta_raw:
        meta["did_you_mean"] = meta_raw.get("did_you_mean")

    warnings: list[str] = []
    if ignored:
        warnings.append(f"freehire reported ignored_params: {_format_ignored(ignored)}")

    jobs: list[Job] = []
    skipped: list[str] = []
    for index, row in enumerate(payload["data"]):
        job, reason = _parse_job(row)
        if job is None:
            skipped.append(f"index {index}: {reason}")
        else:
            jobs.append(job)
    if skipped:
        warnings.append(
            f"freehire response skipped {len(skipped)} malformed job row(s): " + "; ".join(skipped)
        )

    return FetchResult(
        source="freehire",
        ok=True,
        jobs=jobs,
        warnings=warnings,
        meta=meta,
        rate_limit=rate_limit,
        query=query_meta,
        raw_body=body,
    )


class FreehireSource:
    """Fixture-first freehire source; live mode makes one bounded GET."""

    name = "freehire"

    def __init__(
        self,
        *,
        base_url: str = DEFAULT_BASE_URL,
        fixture_path: str | Path | None = None,
        offline: bool = False,
        transport: Callable[..., HttpResponse] | None = None,
        timeout: float = 20.0,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.fixture_path = Path(fixture_path) if fixture_path is not None else None
        self.offline = offline
        if transport is None:
            from remote_jobs_agent.sources.allowlist import make_safe_transport
            from remote_jobs_agent.sources.registry import FREEHIRE_CAPABILITIES

            transport = make_safe_transport(FREEHIRE_CAPABILITIES)
        self._transport = transport
        self.timeout = timeout
        self.user_agent = user_agent

    def fetch(self, criteria: Criteria, limit: int) -> FetchResult:
        params = build_search_params(criteria, limit)
        return self.fetch_params(params)

    def fetch_params(self, params: dict[str, str]) -> FetchResult:
        if self.fixture_path is not None:
            query = {
                "mode": "fixture",
                "fixture": str(self.fixture_path),
                "params": params,
            }
            try:
                body = self.fixture_path.read_text(encoding="utf-8")
            except OSError as exc:
                return FetchResult(
                    source=self.name,
                    ok=False,
                    error=f"fixture_error: {exc}",
                    query=query,
                )
            return parse_search_http(200, {}, body, query=query)

        if self.offline:
            return FetchResult(
                source=self.name,
                ok=False,
                error="offline mode: no fixture provided",
                query={"mode": "offline", "params": params},
            )

        url = build_search_url(self.base_url, params)
        query = {"mode": "live", "url": url, "params": params}
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        try:
            response = self._transport(url, headers=headers, timeout=self.timeout)
        except (URLError, TimeoutError, OSError) as exc:
            return FetchResult(
                source=self.name,
                ok=False,
                error=f"network_error: {exc}",
                query=query,
            )
        return parse_search_http(
            response.status,
            response.headers,
            response.body,
            query=query,
        )
