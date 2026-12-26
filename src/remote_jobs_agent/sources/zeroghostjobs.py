"""Read-only adapter for zeroghostjobs/daily-remote-tech-jobs jobs.json.

This is a small pilot watchlist, not a sole source of truth. Its remote selection can
include Hybrid roles and Greenhouse ages may use updated_at; caveats are preserved.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any
from urllib.error import URLError

from remote_jobs_agent.models import (
    Criteria,
    FetchResult,
    Flag,
    Job,
    add_caveat,
    add_flag,
    stable_job_id,
)
from remote_jobs_agent.sources.base import USER_AGENT
from remote_jobs_agent.sources.http import HttpResponse
from remote_jobs_agent.sources.links import classify_apply_url

DEFAULT_RAW_URL = (
    "https://raw.githubusercontent.com/zeroghostjobs/daily-remote-tech-jobs/main/jobs.json"
)
_PROVENANCE_KEYS = ("company", "title", "location", "ats", "age_days", "apply_url")


def _as_str(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _age_days(value: Any) -> int | None:
    age = _as_int(value)
    if age is not None and age >= 0:
        return age
    return None


def _extract_provenance(row: Mapping[str, Any]) -> dict[str, Any]:
    return {key: copy.deepcopy(row[key]) for key in _PROVENANCE_KEYS if key in row}


def _parse_job(row: Any) -> tuple[Job | None, str | None]:
    if not isinstance(row, dict):
        return None, "row is not an object"
    company = _as_str(row.get("company"))
    title = _as_str(row.get("title"))
    if company is None or title is None:
        return None, "missing company or title"

    location = _as_str(row.get("location"))
    ats = _as_str(row.get("ats"))
    apply_url = _as_str(row.get("apply_url"))
    age_days = _age_days(row.get("age_days"))
    source_id = apply_url or f"{company}|{title}|{location or ''}"
    link_kind = classify_apply_url(apply_url)

    job = Job(
        id=stable_job_id("zeroghostjobs", source_id),
        source="zeroghostjobs",
        source_id=source_id,
        title=title,
        company=company,
        location=location,
        remote_flag=True,
        posted_at=None,
        age_days=age_days,
        url=None,
        apply_url=apply_url,
        link_kind=link_kind,
        source_type="ats" if ats else "unknown",
        skills=[],
        seniority=None,
        salary=None,
        provenance=_extract_provenance(row),
    )

    if age_days is None:
        add_flag(job, Flag.AGE_UNKNOWN)
    if ats and ats.lower() == "ashby":
        add_caveat(
            job,
            "Ashby isRemote can be true for Hybrid roles; verify workplaceType at the ATS.",
        )
    if ats and ats.lower() == "greenhouse" and age_days is not None:
        add_flag(job, Flag.AGE_WEAK)
        add_caveat(
            job,
            "Greenhouse age_days may be computed from updated_at rather than "
            "first_published; treat age as weak.",
        )
    if link_kind == "unknown":
        add_flag(job, Flag.LINK_UNKNOWN)
        add_caveat(
            job,
            "apply_url host is not a recognized ATS domain; verify the link before trusting it.",
        )
    return job, None


def _error_detail(body: str) -> str:
    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, TypeError):
        return " ".join(body.split())[:200]
    if isinstance(payload, dict) and payload.get("error"):
        return str(payload["error"])
    return " ".join(body.split())[:200]


def parse_jobs_json_http(
    status_code: int,
    headers: Mapping[str, str] | None,
    body: str,
    *,
    query: dict[str, Any] | None = None,
) -> FetchResult:
    """Parse a jobs.json HTTP response (success or error) without crashing."""
    del headers  # jobs.json is static; no rate-limit headers expected
    query_meta = dict(query) if query else {}
    if status_code != 200:
        detail = _error_detail(body)
        error = f"http_{status_code}"
        if detail:
            error = f"{error}: {detail}"
        return FetchResult(
            source="zeroghostjobs",
            ok=False,
            error=error,
            meta={"http_status": status_code},
            query=query_meta,
        )

    try:
        payload = json.loads(body)
    except (json.JSONDecodeError, TypeError) as exc:
        return FetchResult(
            source="zeroghostjobs",
            ok=False,
            error=f"invalid_json: {exc}",
            meta={"http_status": status_code},
            query=query_meta,
        )

    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        return FetchResult(
            source="zeroghostjobs",
            ok=False,
            error="unexpected_response_shape: 'jobs' list missing",
            meta={"http_status": status_code},
            query=query_meta,
        )

    rows = payload["jobs"]
    jobs: list[Job] = []
    skipped: list[str] = []
    for index, row in enumerate(rows):
        job, reason = _parse_job(row)
        if job is None:
            skipped.append(f"index {index}: {reason}")
        else:
            jobs.append(job)

    total_matched = _as_int(payload.get("total_matched"))
    warnings: list[str] = [
        "zeroghostjobs is a pilot watchlist; validate remote status and freshness at the ATS."
    ]
    if total_matched is not None and total_matched > len(jobs):
        warnings.append(
            f"zeroghostjobs jobs.json lists {len(jobs)} of {total_matched} "
            "matched jobs (feed limit)."
        )
    if skipped:
        warnings.append(
            f"zeroghostjobs response skipped {len(skipped)} malformed job row(s): "
            + "; ".join(skipped)
        )

    meta: dict[str, Any] = {
        "http_status": status_code,
        "updated_at": _as_str(payload.get("updated_at")),
        "total_matched": total_matched,
        "max_age_days": _as_int(payload.get("max_age_days")),
        "source": _as_str(payload.get("source")),
    }
    return FetchResult(
        source="zeroghostjobs",
        ok=True,
        jobs=jobs,
        warnings=warnings,
        meta=meta,
        query=query_meta,
        raw_body=body,
    )


class ZeroghostjobsSource:
    """Fixture-first zeroghostjobs watchlist source."""

    name = "zeroghostjobs"

    def __init__(
        self,
        *,
        raw_url: str = DEFAULT_RAW_URL,
        fixture_path: str | Path | None = None,
        offline: bool = False,
        transport: Callable[..., HttpResponse] | None = None,
        timeout: float = 20.0,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.raw_url = raw_url
        self.fixture_path = Path(fixture_path) if fixture_path is not None else None
        self.offline = offline
        if transport is None:
            from remote_jobs_agent.sources.allowlist import make_safe_transport
            from remote_jobs_agent.sources.registry import ZEROGHOSTJOBS_CAPABILITIES

            transport = make_safe_transport(ZEROGHOSTJOBS_CAPABILITIES)
        self._transport = transport
        self.timeout = timeout
        self.user_agent = user_agent

    def fetch(self, criteria: Criteria, limit: int) -> FetchResult:
        del criteria, limit  # no server-side filters; pipeline applies criteria locally
        if self.fixture_path is not None:
            query = {
                "mode": "fixture",
                "fixture": str(self.fixture_path),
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
            return parse_jobs_json_http(200, {}, body, query=query)

        if self.offline:
            return FetchResult(
                source=self.name,
                ok=False,
                error="offline mode: no fixture provided",
                query={"mode": "offline"},
            )

        query = {"mode": "live", "url": self.raw_url}
        headers = {"User-Agent": self.user_agent, "Accept": "application/json"}
        try:
            response = self._transport(
                self.raw_url,
                headers=headers,
                timeout=self.timeout,
            )
        except (URLError, TimeoutError, OSError) as exc:
            return FetchResult(
                source=self.name,
                ok=False,
                error=f"network_error: {exc}",
                query=query,
            )
        return parse_jobs_json_http(
            response.status,
            response.headers,
            response.body,
            query=query,
        )
