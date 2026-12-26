"""Read-only scan orchestration with shared cache, rate limiting, and per-profile matching."""

from __future__ import annotations

import json
import logging
import os
import uuid
from collections.abc import Callable, Mapping
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from remote_jobs_agent.errors import NotFoundError, RateLimitError, ValidationError
from remote_jobs_agent.models import (
    Criteria,
    FetchResult,
    Job,
    PipelineResult,
    Salary,
)
from remote_jobs_agent.pipeline import normalize_text, run_pipeline
from remote_jobs_agent.services.llm import AgentService
from remote_jobs_agent.services.profiles import Profile, ProfileService
from remote_jobs_agent.sources.allowlist import (
    SourceNetworkError,
    make_safe_transport,
)
from remote_jobs_agent.sources.freehire import (
    FreehireSource,
    build_search_params,
    parse_search_http,
)
from remote_jobs_agent.sources.rate_limit import RateLimiter
from remote_jobs_agent.sources.registry import (
    FREEHIRE_CAPABILITIES,
    ZEROGHOSTJOBS_CAPABILITIES,
    build_source_request,
    canonical_query,
    get_rate_limit_per_minute,
    query_hash,
)
from remote_jobs_agent.sources.zeroghostjobs import (
    ZeroghostjobsSource,
    parse_jobs_json_http,
)
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.web.pagination import Page, PageQuery, build_page, clamp_page

logger = logging.getLogger(__name__)
SCAN_LOCK_TTL_SECONDS = 3600
STALE_RUN_SECONDS = 7200


@dataclass(frozen=True)
class ScanRunResult:
    run_id: str
    status: str
    profile_stats: dict[str, dict[str, Any]]
    warnings: list[str]
    error_code: str | None = None


@dataclass(frozen=True)
class MatchedJob:
    job: Job
    rank: int
    flags: tuple[str, ...]
    matched_skills: tuple[str, ...]
    matched_titles: tuple[str, ...]
    llm_fit: str | None
    llm_relevance: int | None
    llm_summary: str | None
    run_id: str


@dataclass
class ScanRunDetail:
    id: str
    account_id: str
    trigger: str
    status: str
    started_at: str
    finished_at: str | None
    warnings: list[str]
    error_code: str | None
    as_of: str
    profiles: list[dict[str, Any]] = field(default_factory=list)
    fetches: list[dict[str, Any]] = field(default_factory=list)


@dataclass(frozen=True)
class ScanRunSummary:
    id: str
    trigger: str
    status: str
    started_at: str
    finished_at: str | None
    warnings: tuple[str, ...]


def _now() -> datetime:
    return datetime.now(UTC)


def _env_int(name: str, default: int, low: int, high: int) -> int:
    raw = os.environ.get(name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(low, min(high, value))


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parse_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _default_adapters() -> dict[str, Any]:
    return {
        "freehire": FreehireSource(
            transport=make_safe_transport(FREEHIRE_CAPABILITIES), timeout=20.0
        ),
        "zeroghostjobs": ZeroghostjobsSource(
            transport=make_safe_transport(ZEROGHOSTJOBS_CAPABILITIES), timeout=20.0
        ),
    }


def job_from_row(row: Any) -> Job:
    salary_data = json.loads(row["salary_json"]) if row["salary_json"] else None
    salary = Salary(**salary_data) if isinstance(salary_data, dict) else None
    skills = json.loads(row["skills_json"]) if row["skills_json"] else []
    caveats = json.loads(row["caveats_json"]) if row["caveats_json"] else []
    provenance = json.loads(row["provenance_json"]) if row["provenance_json"] else {}
    return Job(
        id=row["job_id"],
        source=row["source"],
        source_id=row["source_id"],
        title=row["title"],
        company=row["company"],
        location=row["location"],
        remote_flag=None if row["remote_flag"] is None else bool(row["remote_flag"]),
        posted_at=row["posted_at"],
        age_days=row["age_days"],
        url=row["url"],
        apply_url=row["apply_url"],
        link_kind=row["link_kind"],
        source_type=row["source_type"],
        skills=skills,
        seniority=row["seniority"],
        salary=salary,
        remote_confidence=row["remote_confidence"] or "unknown",
        caveats=caveats,
        provenance=provenance,
    )


def _matched_fields(job: Job, criteria: Criteria) -> tuple[list[str], list[str]]:
    job_skills = {normalize_text(skill) for skill in job.skills if normalize_text(skill)}
    wanted = set(criteria.skills_any) | set(criteria.skills_all)
    matched_skills = sorted(job_skills & wanted)
    title = normalize_text(job.title)
    matched_titles = [phrase for phrase in criteria.titles_any if phrase in title]
    return matched_skills, matched_titles


class ScanService:
    def __init__(
        self,
        db: Database,
        profiles: ProfileService,
        agent: AgentService | None = None,
        *,
        adapters: Mapping[str, Any] | None = None,
        rate_limiter: RateLimiter | None = None,
        clock: Callable[[], datetime] | None = None,
        cache_ttl_seconds: int | None = None,
        max_source_requests_per_run: int | None = None,
    ) -> None:
        self.db = db
        self.profiles = profiles
        self.agent = agent
        self.adapters: dict[str, Any] = (
            dict(adapters) if adapters is not None else _default_adapters()
        )
        self.rate_limiter = rate_limiter or RateLimiter()
        self.clock = clock or _now
        if cache_ttl_seconds is None:
            cache_ttl_seconds = _env_int("RJA_SOURCE_CACHE_TTL_SECONDS", 300, 0, 86400)
        if max_source_requests_per_run is None:
            max_source_requests_per_run = _env_int("RJA_MAX_SOURCE_REQUESTS_PER_RUN", 20, 1, 60)
        self.cache_ttl_seconds = max(0, cache_ttl_seconds)
        self.max_source_requests_per_run = max(1, min(60, max_source_requests_per_run))

    def _select_profiles(self, account_id: str, profile_ids: list[str] | None) -> list[Profile]:
        if profile_ids is None:
            selected = self.profiles.list_profiles(account_id)
            if not selected:
                raise ValidationError("no profiles")
            return [self.profiles.get_profile(account_id, item.id) for item in selected]
        seen: set[str] = set()
        selected_profiles: list[Profile] = []
        for profile_id in profile_ids:
            if profile_id in seen:
                continue
            seen.add(profile_id)
            selected_profiles.append(self.profiles.get_profile(account_id, profile_id))
        if not selected_profiles:
            raise ValidationError("no profiles")
        return selected_profiles

    def _freehire_query(
        self, account_id: str, profile: Profile, *, run_id: str | None = None
    ) -> tuple[dict[str, str], str]:
        deterministic = build_search_params(
            profile.criteria, min(100, max(1, profile.criteria.limit * 3))
        )
        query_source = "deterministic"
        params: dict[str, str] = dict(deterministic)
        if self.agent is not None and profile.llm_settings.get("enabled"):
            try:
                plan = self.agent.plan_query(
                    account_id, profile.id, source="freehire", run_id=run_id
                )
            except Exception:
                logger.warning("llm plan failed for profile %s", profile.id)
                plan = None
            if plan is not None and plan.source == "freehire":
                candidate = dict(deterministic)
                for key, value in plan.filters.items():
                    if isinstance(value, list):
                        if key in {"countries"}:
                            candidate[key] = ",".join(str(item).upper() for item in value)
                        elif (
                            key == "skills"
                            or key in {"regions", "seniority", "employment_type"}
                            or key == "company_type_exclude"
                        ):
                            candidate[key] = ",".join(str(item).lower() for item in value)
                    else:
                        candidate[key] = str(value)
                try:
                    _, normalized = build_source_request("freehire", candidate)
                except SourceNetworkError:
                    normalized = None
                if normalized is not None:
                    params = normalized
                    query_source = "llm"
        else:
            with suppress(SourceNetworkError):
                _, params = build_source_request("freehire", params)
        return params, query_source

    def _is_fixture_or_offline(self, source: str) -> bool:
        adapter = self.adapters.get(source)
        if adapter is None:
            return True
        return bool(
            getattr(adapter, "fixture_path", None) is not None or getattr(adapter, "offline", False)
        )

    def _cache_get(self, source: str, params: Mapping[str, str], now: datetime) -> str | None:
        if self.cache_ttl_seconds <= 0 or self._is_fixture_or_offline(source):
            return None
        key = query_hash(source, params)
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT response_body, expires_at FROM source_query_cache WHERE cache_key = ?",
                (key,),
            ).fetchone()
        if row is None:
            return None
        try:
            expires = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
        except ValueError:
            return None
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if expires <= now:
            with self.db.transaction(immediate=True) as conn:
                conn.execute("DELETE FROM source_query_cache WHERE cache_key = ?", (key,))
            return None
        return row["response_body"]

    def _cache_set(self, source: str, params: Mapping[str, str], body: str, now: datetime) -> None:
        if self.cache_ttl_seconds <= 0 or self._is_fixture_or_offline(source):
            return
        key = query_hash(source, params)
        expires = now + timedelta(seconds=self.cache_ttl_seconds)
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO source_query_cache(cache_key, source, query_json, response_body, "
                "fetched_at, expires_at) VALUES (?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(cache_key) DO UPDATE SET response_body = excluded.response_body, "
                "fetched_at = excluded.fetched_at, expires_at = excluded.expires_at",
                (key, source, canonical_query(params), body, _iso(now), _iso(expires)),
            )

    def _cached_result(self, source: str, params: Mapping[str, str], body: str) -> FetchResult:
        query = {"mode": "cache", "params": dict(params)}
        if source == "freehire":
            return parse_search_http(200, {}, body, query=query)
        return parse_jobs_json_http(200, {}, body, query=query)

    def _fetch(
        self,
        source: str,
        params: Mapping[str, str],
        *,
        profile: Profile,
        now: datetime,
    ) -> tuple[FetchResult, str, str | None]:
        adapter = self.adapters.get(source)
        if adapter is None:
            return (
                FetchResult(
                    source=source,
                    ok=False,
                    error="source_unavailable",
                    query={"mode": "unavailable"},
                ),
                "failed",
                None,
            )
        cached_body = self._cache_get(source, params, now)
        if cached_body is not None:
            result = self._cached_result(source, params, cached_body)
            result.query["mode"] = "cache"
            return result, "skipped_cache", None
        try:
            self.rate_limiter.consume(source, get_rate_limit_per_minute(source))
        except RateLimitError as exc:
            return (
                FetchResult(
                    source=source,
                    ok=False,
                    error="rate_limited",
                    rate_limit={"retry_after": exc.retry_after},
                    warnings=[f"{source} rate limited; retry later"],
                ),
                "rate_limited",
                "rate_limited",
            )
        try:
            if source == "freehire":
                result = adapter.fetch_params(dict(params))
            else:
                result = adapter.fetch(profile.criteria, profile.criteria.limit)
        except Exception:
            logger.exception("source fetch crashed for %s", source)
            return (
                FetchResult(
                    source=source,
                    ok=False,
                    error="fetch_exception",
                    query={"mode": "error"},
                ),
                "failed",
                "fetch_exception",
            )
        if result.ok and result.raw_body:
            self._cache_set(source, params, result.raw_body, now)
        if result.ok:
            return result, "succeeded", None
        error = result.error or "fetch_failed"
        if error == "rate_limited":
            retry_after = result.rate_limit.get("retry_after")
            self.rate_limiter.notify_429(
                source, int(retry_after) if isinstance(retry_after, int) else None
            )
            return result, "rate_limited", "rate_limited"
        return result, "failed", error.split(":")[0][:80]

    def _record_fetch(
        self,
        *,
        run_id: str,
        account_id: str,
        source: str,
        params: Mapping[str, str],
        result: FetchResult,
        fetch_status: str,
        error_code: str | None,
        now: datetime,
    ) -> None:
        meta = dict(result.meta) if isinstance(result.meta, dict) else {}
        http_status = meta.get("http_status")
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO scan_fetches(id, run_id, account_id, source, query_hash, "
                "query_json, status, http_status, source_meta_json, warnings_json, "
                "rate_limit_json, error_code, fetched_at, duration_ms) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, NULL)",
                (
                    str(uuid.uuid4()),
                    run_id,
                    account_id,
                    source,
                    query_hash(source, params),
                    canonical_query(params),
                    fetch_status,
                    http_status if isinstance(http_status, int) else None,
                    json.dumps(meta, ensure_ascii=False),
                    json.dumps(result.warnings, ensure_ascii=False),
                    json.dumps(result.rate_limit, ensure_ascii=False),
                    error_code,
                    _iso(now),
                ),
            )

    def _upsert_jobs(self, jobs: list[Job], now: datetime) -> None:
        timestamp = _iso(now)
        with self.db.transaction(immediate=True) as conn:
            for job in jobs:
                conn.execute(
                    """
                    INSERT INTO jobs(job_id, source, source_id, title, company, location,
                        remote_flag, posted_at, age_days, url, apply_url, link_kind,
                        source_type, skills_json, seniority, salary_json, remote_confidence,
                        caveats_json, provenance_json, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_id) DO UPDATE SET
                        title = excluded.title,
                        company = excluded.company,
                        location = excluded.location,
                        remote_flag = excluded.remote_flag,
                        posted_at = excluded.posted_at,
                        age_days = excluded.age_days,
                        url = excluded.url,
                        apply_url = excluded.apply_url,
                        link_kind = excluded.link_kind,
                        source_type = excluded.source_type,
                        skills_json = excluded.skills_json,
                        seniority = excluded.seniority,
                        salary_json = excluded.salary_json,
                        remote_confidence = excluded.remote_confidence,
                        caveats_json = excluded.caveats_json,
                        provenance_json = excluded.provenance_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        job.id,
                        job.source,
                        job.source_id,
                        job.title,
                        job.company,
                        job.location,
                        None if job.remote_flag is None else (1 if job.remote_flag else 0),
                        job.posted_at,
                        job.age_days,
                        job.url,
                        job.apply_url,
                        job.link_kind,
                        job.source_type,
                        json.dumps(job.skills, ensure_ascii=False),
                        job.seniority,
                        json.dumps(job.salary.to_dict(), ensure_ascii=False)
                        if job.salary is not None
                        else None,
                        job.remote_confidence,
                        json.dumps(job.caveats, ensure_ascii=False),
                        json.dumps(job.provenance, ensure_ascii=False),
                        timestamp,
                    ),
                )

    def _fetch_sources(
        self,
        run_id: str,
        account_id: str,
        profiles: list[Profile],
        profile_queries: dict[str, tuple[dict[str, str], str]],
        current: datetime,
    ) -> tuple[
        dict[str, FetchResult],
        dict[str, tuple[FetchResult, str]],
        set[str],
        FetchResult | None,
        bool,
        str,
        list[str],
    ]:
        warnings: list[str] = []
        fetched_results: dict[str, FetchResult] = {}
        fetch_failed: set[str] = set()
        freehire_cache: dict[str, tuple[FetchResult, str]] = {}
        freehire_budget_skipped: set[str] = set()
        freehire_unique: dict[str, dict[str, str]] = {}
        for profile in profiles:
            params, _ = profile_queries[profile.id]
            key = query_hash("freehire", params)
            if key not in freehire_unique:
                freehire_unique[key] = params

        fetch_count = 0
        for key, params in freehire_unique.items():
            if fetch_count >= self.max_source_requests_per_run:
                freehire_budget_skipped.add(key)
                result = FetchResult(
                    source="freehire",
                    ok=False,
                    error="request_budget_exceeded",
                    warnings=["freehire request budget exceeded for this run"],
                )
                self._record_fetch(
                    run_id=run_id,
                    account_id=account_id,
                    source="freehire",
                    params=params,
                    result=result,
                    fetch_status="failed",
                    error_code="request_budget_exceeded",
                    now=current,
                )
                fetched_results[f"freehire:{key}"] = result
                fetch_failed.add(f"freehire:{key}")
                warnings.append("request_budget_exceeded")
                continue
            fetch_count += 1
            result, fetch_status, error_code = self._fetch(
                "freehire", params, profile=profiles[0], now=current
            )
            self._record_fetch(
                run_id=run_id,
                account_id=account_id,
                source="freehire",
                params=params,
                result=result,
                fetch_status=fetch_status,
                error_code=error_code,
                now=current,
            )
            fetched_results[f"freehire:{key}"] = result
            if result.ok:
                freehire_cache[key] = (result, fetch_status)
            else:
                fetch_failed.add(f"freehire:{key}")
            warnings.extend(result.warnings)
            if result.error:
                warnings.append(result.error)

        zero_params: dict[str, str] = {}
        zero_result, zero_status, zero_error = self._fetch(
            "zeroghostjobs", zero_params, profile=profiles[0], now=current
        )
        self._record_fetch(
            run_id=run_id,
            account_id=account_id,
            source="zeroghostjobs",
            params=zero_params,
            result=zero_result,
            fetch_status=zero_status,
            error_code=zero_error,
            now=current,
        )
        zero_ok = zero_result.ok
        if not zero_ok:
            warnings.extend(zero_result.warnings)
            if zero_result.error:
                warnings.append(zero_result.error)
        return (
            fetched_results,
            freehire_cache,
            freehire_budget_skipped,
            zero_result,
            zero_ok,
            zero_status,
            warnings,
        )

    @staticmethod
    def _collect_profile_jobs(
        key: str,
        freehire_cache: dict[str, tuple[FetchResult, str]],
        fetched_results: dict[str, FetchResult],
        freehire_budget_skipped: set[str],
        zero_result: FetchResult | None,
        zero_ok: bool,
        zero_status: str,
    ) -> tuple[list[Job], list[str], list[str]]:
        profile_warnings: list[str] = []
        profile_jobs: list[Job] = []
        source_states: list[str] = []
        freehire_entry = freehire_cache.get(key)
        if freehire_entry is not None:
            result, fetch_status = freehire_entry
            profile_jobs.extend(result.jobs)
            profile_warnings.extend(result.warnings)
            source_states.append(fetch_status)
        else:
            source_states.append("failed")
            if key in freehire_budget_skipped:
                profile_warnings.append("request_budget_exceeded")
                profile_warnings.append("freehire request budget exceeded")
            else:
                failed = fetched_results.get(f"freehire:{key}")
                profile_warnings.append(
                    failed.error if failed and failed.error else "freehire fetch failed"
                )
        if zero_ok and zero_result is not None:
            profile_jobs.extend(zero_result.jobs)
            profile_warnings.extend(zero_result.warnings)
            source_states.append(zero_status)
        else:
            source_states.append("failed")
            profile_warnings.append(
                zero_result.error
                if zero_result and zero_result.error
                else "zeroghostjobs fetch failed"
            )
        return profile_jobs, profile_warnings, source_states

    def _record_empty_profile(
        self,
        account_id: str,
        run_id: str,
        profile: Profile,
        query_source: str,
        source_states: list[str],
        profile_warnings: list[str],
    ) -> dict[str, Any]:
        succeeded_states = [
            state for state in source_states if state in {"succeeded", "skipped_cache"}
        ]
        if not succeeded_states:
            profile_status = "failed"
        elif len(succeeded_states) == len(source_states):
            profile_status = "succeeded"
        else:
            profile_status = "partial"
        stats: dict[str, int] = {}
        profile_warnings_json = list(dict.fromkeys(profile_warnings))
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO scan_run_profiles(run_id, account_id, profile_id, "
                "query_source, stats_json, warnings_json, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    account_id,
                    profile.id,
                    query_source,
                    "{}",
                    json.dumps(profile_warnings_json, ensure_ascii=False),
                    profile_status,
                ),
            )
        return {
            "status": profile_status,
            "stats": stats,
            "warnings": profile_warnings_json,
        }

    def _explain_matches(
        self,
        account_id: str,
        profile: Profile,
        run_id: str,
        jobs: list[Job],
        profile_warnings: list[str],
    ) -> dict[str, Any]:
        insights: dict[str, Any] = {}
        if self.agent is None or not profile.llm_settings.get("enabled") or not jobs:
            return insights
        try:
            status = self.agent.is_available(account_id)
            if not status.available:
                profile_warnings.append("llm_fallback")
            else:
                insights = self.agent.explain_matches(
                    account_id,
                    profile.id,
                    run_id=run_id,
                    jobs=jobs,
                    criteria=profile.criteria,
                )
        except Exception:
            logger.warning("llm explanation failed for profile %s", profile.id)
            insights = {}
            profile_warnings.append("llm_fallback")
        return insights

    def _record_matched_profile(
        self,
        account_id: str,
        run_id: str,
        profile: Profile,
        query_source: str,
        unique_jobs: dict[str, Job],
        source_states: list[str],
        profile_warnings: list[str],
        current: datetime,
    ) -> dict[str, Any]:
        self._upsert_jobs(list(unique_jobs.values()), current)
        pipeline_result: PipelineResult = run_pipeline(
            list(unique_jobs.values()), profile.criteria, as_of=current
        )
        insights = self._explain_matches(
            account_id, profile, run_id, pipeline_result.jobs, profile_warnings
        )
        entries = list(enumerate(pipeline_result.jobs))
        if profile.llm_settings.get("ranking_enabled") and insights:
            entries.sort(
                key=lambda item: (
                    -(insights[item[1].id].relevance if item[1].id in insights else 0),
                    item[0],
                )
            )
        created_at = _iso(current)
        with self.db.transaction(immediate=True) as conn:
            for rank, (_index, job) in enumerate(entries, start=1):
                matched_skills, matched_titles = _matched_fields(job, profile.criteria)
                insight = insights.get(job.id)
                conn.execute(
                    "INSERT INTO profile_matches(run_id, profile_id, account_id, job_id, "
                    "rank, flags_json, matched_skills_json, matched_titles_json, llm_fit, "
                    "llm_relevance, llm_summary, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        run_id,
                        profile.id,
                        account_id,
                        job.id,
                        rank,
                        json.dumps(job.flags, ensure_ascii=False),
                        json.dumps(matched_skills, ensure_ascii=False),
                        json.dumps(matched_titles, ensure_ascii=False),
                        insight.fit if insight else None,
                        insight.relevance if insight else None,
                        insight.summary if insight else None,
                        created_at,
                    ),
                )
            if all(state in {"succeeded", "skipped_cache"} for state in source_states):
                profile_status = "succeeded"
            elif any(state in {"succeeded", "skipped_cache"} for state in source_states):
                profile_status = "partial"
            else:
                profile_status = "failed"
            stats = dict(pipeline_result.stats)
            profile_warnings_json = list(dict.fromkeys(profile_warnings))
            conn.execute(
                "INSERT INTO scan_run_profiles(run_id, account_id, profile_id, query_source, "
                "stats_json, warnings_json, status) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    account_id,
                    profile.id,
                    query_source,
                    json.dumps(stats, ensure_ascii=False),
                    json.dumps(profile_warnings_json, ensure_ascii=False),
                    profile_status,
                ),
            )
        return {
            "status": profile_status,
            "stats": stats,
            "warnings": profile_warnings_json,
        }

    def _scan_lock_name(self, account_id: str) -> str:
        return f"scan:{account_id}"

    def _acquire_scan_lock(self, account_id: str, now: datetime) -> str | None:
        lock_name = self._scan_lock_name(account_id)
        owner = str(uuid.uuid4())
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT owner_id, expires_at FROM scheduler_locks WHERE lock_name = ?",
                (lock_name,),
            ).fetchone()
            if row is not None and _parse_iso(row["expires_at"]) > now:  # type: ignore[operator]
                return None
            conn.execute(
                "INSERT INTO scheduler_locks(lock_name, owner_id, acquired_at, expires_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(lock_name) DO UPDATE SET "
                "owner_id = excluded.owner_id, acquired_at = excluded.acquired_at, "
                "expires_at = excluded.expires_at",
                (
                    lock_name,
                    owner,
                    _iso(now),
                    _iso(now + timedelta(seconds=SCAN_LOCK_TTL_SECONDS)),
                ),
            )
        return owner

    def _release_scan_lock(self, account_id: str, owner: str) -> None:
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "DELETE FROM scheduler_locks WHERE lock_name = ? AND owner_id = ?",
                (self._scan_lock_name(account_id), owner),
            )

    def _recover_stale_runs(self, account_id: str, now: datetime) -> int:
        cutoff = _iso(now - timedelta(seconds=STALE_RUN_SECONDS))
        with self.db.transaction(immediate=True) as conn:
            result = conn.execute(
                "UPDATE scan_runs SET status = 'failed', finished_at = ?, "
                "error_code = 'stale_run_recovered' "
                "WHERE account_id = ? AND status = 'running' AND started_at < ?",
                (_iso(now), account_id, cutoff),
            )
            return result.rowcount

    def start_scan(
        self,
        account_id: str,
        *,
        profile_ids: list[str] | None = None,
        trigger: str = "manual",
        now: datetime | None = None,
    ) -> ScanRunResult:
        if trigger not in {"manual", "schedule"}:
            raise ValidationError("invalid scan trigger")
        current = now or self.clock()
        lock_owner = self._acquire_scan_lock(account_id, current)
        if lock_owner is None:
            raise RateLimitError("scan already running", retry_after=5)
        run_id: str | None = None
        try:
            self._recover_stale_runs(account_id, current)
            profiles = self._select_profiles(account_id, profile_ids)
            run_id = str(uuid.uuid4())
            started_at = _iso(current)
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    "INSERT INTO scan_runs(id, account_id, trigger, requested_profile_ids_json, "
                    "as_of, status, started_at, finished_at, warnings_json, error_code, "
                    "created_at) VALUES (?, ?, ?, ?, ?, 'running', ?, NULL, '[]', NULL, ?)",
                    (
                        run_id,
                        account_id,
                        trigger,
                        json.dumps([p.id for p in profiles]),
                        started_at,
                        started_at,
                        started_at,
                    ),
                )

            profile_queries = {
                profile.id: self._freehire_query(account_id, profile, run_id=run_id)
                for profile in profiles
            }
            (
                fetched_results,
                freehire_cache,
                freehire_budget_skipped,
                zero_result,
                zero_ok,
                zero_status,
                warnings,
            ) = self._fetch_sources(run_id, account_id, profiles, profile_queries, current)

            profile_rows: dict[str, dict[str, Any]] = {}
            for profile in profiles:
                params, query_source = profile_queries[profile.id]
                key = query_hash("freehire", params)
                profile_jobs, profile_warnings, source_states = self._collect_profile_jobs(
                    key,
                    freehire_cache,
                    fetched_results,
                    freehire_budget_skipped,
                    zero_result,
                    zero_ok,
                    zero_status,
                )
                unique_jobs: dict[str, Job] = {}
                for job in profile_jobs:
                    unique_jobs.setdefault(job.id, job)
                if not unique_jobs:
                    profile_rows[profile.id] = self._record_empty_profile(
                        account_id,
                        run_id,
                        profile,
                        query_source,
                        source_states,
                        profile_warnings,
                    )
                    continue
                profile_rows[profile.id] = self._record_matched_profile(
                    account_id,
                    run_id,
                    profile,
                    query_source,
                    unique_jobs,
                    source_states,
                    profile_warnings,
                    current,
                )

            statuses = [row["status"] for row in profile_rows.values()]
            if statuses and all(status == "failed" for status in statuses):
                overall = "failed"
            elif any(status != "succeeded" for status in statuses):
                overall = "partial"
            else:
                overall = "succeeded"
            warning_list = list(dict.fromkeys(warnings))
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    "UPDATE scan_runs SET status = ?, finished_at = ?, warnings_json = ?, "
                    "error_code = ? WHERE id = ?",
                    (
                        overall,
                        _iso(self.clock()),
                        json.dumps(warning_list, ensure_ascii=False),
                        None if overall == "succeeded" else "scan_incomplete",
                        run_id,
                    ),
                )
            return ScanRunResult(
                run_id=run_id,
                status=overall,
                profile_stats=profile_rows,
                warnings=warning_list,
                error_code=None if overall == "succeeded" else "scan_incomplete",
            )
        except Exception:
            if run_id is not None:
                with self.db.transaction(immediate=True) as conn:
                    conn.execute(
                        "UPDATE scan_runs SET status = 'failed', finished_at = ?, "
                        "error_code = 'internal_error' WHERE id = ? AND status = 'running'",
                        (_iso(self.clock()), run_id),
                    )
            raise
        finally:
            self._release_scan_lock(account_id, lock_owner)

    def get_run(self, account_id: str, run_id: str) -> ScanRunDetail:
        with self.db.connect() as conn:
            run = conn.execute(
                "SELECT * FROM scan_runs WHERE id = ? AND account_id = ?", (run_id, account_id)
            ).fetchone()
            if run is None:
                raise NotFoundError("scan run not found")
            profile_rows = conn.execute(
                "SELECT srp.*, p.name AS profile_name FROM scan_run_profiles srp "
                "JOIN profiles p ON p.id = srp.profile_id "
                "WHERE srp.run_id = ? AND srp.account_id = ? ORDER BY p.name",
                (run_id, account_id),
            ).fetchall()
            fetches = conn.execute(
                "SELECT * FROM scan_fetches WHERE run_id = ? AND account_id = ? "
                "ORDER BY fetched_at, source",
                (run_id, account_id),
            ).fetchall()
        return ScanRunDetail(
            id=run["id"],
            account_id=run["account_id"],
            trigger=run["trigger"],
            status=run["status"],
            started_at=run["started_at"],
            finished_at=run["finished_at"],
            warnings=json.loads(run["warnings_json"] or "[]"),
            error_code=run["error_code"],
            as_of=run["as_of"],
            profiles=[
                {
                    "profile_id": row["profile_id"],
                    "profile_name": row["profile_name"],
                    "query_source": row["query_source"],
                    "stats": json.loads(row["stats_json"] or "{}"),
                    "warnings": json.loads(row["warnings_json"] or "[]"),
                    "status": row["status"],
                }
                for row in profile_rows
            ],
            fetches=[
                {
                    "source": row["source"],
                    "query": json.loads(row["query_json"] or "{}"),
                    "status": row["status"],
                    "http_status": row["http_status"],
                    "warnings": json.loads(row["warnings_json"] or "[]"),
                    "rate_limit": json.loads(row["rate_limit_json"] or "{}"),
                    "error_code": row["error_code"],
                    "fetched_at": row["fetched_at"],
                }
                for row in fetches
            ],
        )

    def list_runs(self, account_id: str, *, page_query: PageQuery) -> Page[ScanRunSummary]:
        with self.db.connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) AS count FROM scan_runs WHERE account_id = ?", (account_id,)
            ).fetchone()["count"]
            query, _ = clamp_page(page_query, total)
            rows = conn.execute(
                "SELECT id, trigger, status, started_at, finished_at, warnings_json "
                "FROM scan_runs WHERE account_id = ? ORDER BY started_at DESC, id DESC "
                "LIMIT ? OFFSET ?",
                (account_id, query.per_page, (query.page - 1) * query.per_page),
            ).fetchall()
        items = [
            ScanRunSummary(
                id=row["id"],
                trigger=row["trigger"],
                status=row["status"],
                started_at=row["started_at"],
                finished_at=row["finished_at"],
                warnings=tuple(json.loads(row["warnings_json"] or "[]")),
            )
            for row in rows
        ]
        return build_page(items, total, query)

    def _latest_run_id(self, account_id: str, profile_id: str) -> str | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT srp.run_id FROM scan_run_profiles srp "
                "JOIN scan_runs sr ON sr.id = srp.run_id "
                "WHERE srp.account_id = ? AND srp.profile_id = ? "
                "AND srp.status IN ('succeeded', 'partial') "
                "ORDER BY sr.started_at DESC, sr.id DESC LIMIT 1",
                (account_id, profile_id),
            ).fetchone()
        return None if row is None else row["run_id"]

    def latest_run_for_profile(self, account_id: str, profile_id: str) -> ScanRunDetail | None:
        self.profiles.get_profile(account_id, profile_id)
        run_id = self._latest_run_id(account_id, profile_id)
        if run_id is None:
            return None
        try:
            return self.get_run(account_id, run_id)
        except NotFoundError:
            return None

    def latest_matches(self, account_id: str, profile_id: str) -> list[MatchedJob]:
        self.profiles.get_profile(account_id, profile_id)
        run_id = self._latest_run_id(account_id, profile_id)
        if run_id is None:
            return []
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT pm.rank, pm.flags_json, pm.matched_skills_json, pm.matched_titles_json, "
                "pm.llm_fit, pm.llm_relevance, pm.llm_summary, j.* "
                "FROM profile_matches pm JOIN jobs j ON j.job_id = pm.job_id "
                "WHERE pm.run_id = ? AND pm.profile_id = ? AND pm.account_id = ? "
                "ORDER BY pm.rank, pm.job_id",
                (run_id, profile_id, account_id),
            ).fetchall()
        matches: list[MatchedJob] = []
        for row in rows:
            matches.append(
                MatchedJob(
                    job=job_from_row(row),
                    rank=row["rank"],
                    flags=tuple(json.loads(row["flags_json"] or "[]")),
                    matched_skills=tuple(json.loads(row["matched_skills_json"] or "[]")),
                    matched_titles=tuple(json.loads(row["matched_titles_json"] or "[]")),
                    llm_fit=row["llm_fit"],
                    llm_relevance=row["llm_relevance"],
                    llm_summary=row["llm_summary"],
                    run_id=run_id,
                )
            )
        return matches
