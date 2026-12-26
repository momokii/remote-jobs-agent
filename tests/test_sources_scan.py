"""Source allowlist, rate limiting, pipeline v2, and scan orchestration tests."""

from __future__ import annotations

import socket
from datetime import UTC, datetime
from pathlib import Path

import pytest

from remote_jobs_agent.criteria import parse_criteria
from remote_jobs_agent.errors import NotFoundError, RateLimitError
from remote_jobs_agent.models import FetchResult, Job, Salary
from remote_jobs_agent.pipeline import run_pipeline
from remote_jobs_agent.services.llm.schemas import QueryPlan
from remote_jobs_agent.services.scan import ScanService
from remote_jobs_agent.sources.allowlist import (
    SourceCapabilities,
    SourceNetworkError,
    make_safe_transport,
    validate_outbound_url,
    validate_query_params,
)
from remote_jobs_agent.sources.freehire import parse_search_http
from remote_jobs_agent.sources.http import HttpResponse
from remote_jobs_agent.sources.rate_limit import RateLimiter
from remote_jobs_agent.sources.registry import (
    FREEHIRE_CAPABILITIES,
    build_source_request,
)
from remote_jobs_agent.sources.zeroghostjobs import parse_jobs_json_http

FIXTURES = Path(__file__).parent / "fixtures"
AS_OF = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def _resolver_with(ip: str):
    def resolver(host: str, port: int, type=None):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))]

    return resolver


def test_validate_outbound_url_allowlist_and_ssrf_guard() -> None:
    url = "https://freehire.me/api/v1/jobs/search?work_mode=remote"
    public = _resolver_with("93.184.216.34")
    assert validate_outbound_url(url, FREEHIRE_CAPABILITIES, resolver=public) == url
    for bad in (
        "http://freehire.me/api/v1/jobs/search",
        "https://evil.example/api/v1/jobs/search",
        "https://freehire.me/api/v1/go/slug",
        "https://freehire.me/api/v1/data/jobs/search",
        "https://user:pass@freehire.me/api/v1/jobs/search",
        "https://freehire.me:8443/api/v1/jobs/search",
        "https://freehire.me/api/v1/jobs/search#frag",
    ):
        with pytest.raises(SourceNetworkError):
            validate_outbound_url(bad, FREEHIRE_CAPABILITIES, resolver=public)
    for ip in ("127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"):
        with pytest.raises(SourceNetworkError):
            validate_outbound_url(url, FREEHIRE_CAPABILITIES, resolver=_resolver_with(ip))
    with pytest.raises(SourceNetworkError):
        validate_outbound_url(
            url,
            FREEHIRE_CAPABILITIES,
            resolver=lambda host, port, type=None: (_ for _ in ()).throw(OSError("dns")),
        )


def test_query_params_validation_and_build_source_request() -> None:
    url, params = build_source_request(
        "freehire",
        {"skills": "go,kubernetes", "countries": "id", "limit": "20", "open_within_days": "7"},
    )
    assert validate_query_params(FREEHIRE_CAPABILITIES, {"countries": "AQ"})["countries"] == "AQ"
    assert params["work_mode"] == "remote"
    assert params["source_type"] == "ats"
    assert "Skills" not in url
    assert "skills=go%2Ckubernetes" in url
    for bad in (
        {"work_mode": "hybrid"},
        {"q": "free text"},
        {"limit": "101"},
        {"skills": ",".join(f"s{i}" for i in range(11))},
        {"countries": "USA"},
        {"countries": "ZZ"},
        {"regions": "mars"},
        {"company_type_exclude": "evil"},
        {"open_within_days": "-1"},
        {"salary_min": "100", "salary_currency": "JPY"},
        {"salary_min": "100", "salary_currency": "ZZZ"},
    ):
        with pytest.raises(SourceNetworkError):
            validate_query_params(FREEHIRE_CAPABILITIES, bad)
    zcaps = SourceCapabilities(
        name="zeroghostjobs",
        allowed_hosts=frozenset({"raw.githubusercontent.com"}),
        allowed_paths=("/jobs.json",),
        mandatory_params={},
        allowed_params=frozenset(),
    )
    with pytest.raises(SourceNetworkError):
        validate_query_params(zcaps, {"limit": "1"})


def test_safe_transport_checks_content_type_and_size(monkeypatch) -> None:
    def fake_http_get(url, *, headers, timeout, max_bytes=None, connect_ips=None):
        assert max_bytes == FREEHIRE_CAPABILITIES.max_response_bytes
        return HttpResponse(
            status=200,
            headers={"content-type": "application/json; charset=utf-8"},
            body="{}",
            url=url,
        )

    monkeypatch.setattr("remote_jobs_agent.sources.allowlist.http_get", fake_http_get)
    transport = make_safe_transport(FREEHIRE_CAPABILITIES, resolver=_resolver_with("93.184.216.34"))
    response = transport(
        "https://freehire.me/api/v1/jobs/search",
        headers={"User-Agent": "test"},
        timeout=10,
    )
    assert response.status == 200

    def wrong_type(url, *, headers, timeout, max_bytes=None, connect_ips=None):
        return HttpResponse(
            status=200,
            headers={"content-type": "text/html"},
            body="<html>",
            url=url,
        )

    monkeypatch.setattr("remote_jobs_agent.sources.allowlist.http_get", wrong_type)
    response = transport(
        "https://freehire.me/api/v1/jobs/search",
        headers={"User-Agent": "test"},
        timeout=10,
    )
    assert response.status == 415


def test_safe_transport_pins_checked_ip_without_second_resolution(monkeypatch) -> None:
    calls: list[str] = []

    def resolver(host: str, port: int, type=None):
        calls.append(host)
        if len(calls) > 1:
            raise AssertionError("transport must not resolve the hostname again")
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", port))]

    seen: list[str | None] = []

    def fake_http_get(url, *, headers, timeout, max_bytes=None, connect_ips=None):
        seen.append(connect_ips)
        return HttpResponse(
            status=200,
            headers={"content-type": "application/json; charset=utf-8"},
            body="{}",
            url=url,
        )

    monkeypatch.setattr("remote_jobs_agent.sources.allowlist.http_get", fake_http_get)
    transport = make_safe_transport(FREEHIRE_CAPABILITIES, resolver=resolver)
    response = transport(
        "https://freehire.me/api/v1/jobs/search",
        headers={"User-Agent": "test"},
        timeout=10,
    )
    assert response.status == 200
    assert seen == [("93.184.216.34",)]
    assert len(calls) == 1


def test_pinned_https_connection_uses_ip_and_original_server_hostname(monkeypatch) -> None:
    from remote_jobs_agent.sources import http as http_module

    addresses: list[tuple[str, int]] = []
    server_names: list[str] = []

    class FakeSocket:
        def close(self) -> None:
            pass

    class FakeContext:
        def wrap_socket(self, sock, *, server_hostname):
            server_names.append(server_hostname)
            return sock

    def fake_create_connection(address, timeout=None, source_address=None):
        addresses.append(address)
        return FakeSocket()

    monkeypatch.setattr(http_module.socket, "create_connection", fake_create_connection)
    connection = http_module._PinnedHTTPSConnection(
        "freehire.me",
        443,
        connect_ip="93.184.216.34",
        timeout=5,
        context=FakeContext(),
    )
    connection.connect()
    assert addresses == [("93.184.216.34", 443)]
    assert server_names == ["freehire.me"]


def test_rate_limiter_window_and_429_cooldown() -> None:
    now = [0.0]
    limiter = RateLimiter(clock=lambda: now[0])
    limiter.consume("freehire", 2)
    now[0] = 1.0
    limiter.consume("freehire", 2)
    with pytest.raises(RateLimitError) as excinfo:
        limiter.consume("freehire", 2)
    assert excinfo.value.retry_after and excinfo.value.retry_after >= 1
    now[0] = 60.0
    limiter.consume("freehire", 2)
    limiter.notify_429("zeroghostjobs", 30)
    with pytest.raises(RateLimitError):
        limiter.consume("zeroghostjobs", 10)
    now[0] = 100.0
    limiter.consume("zeroghostjobs", 10)


def _pipeline_job(job_id: str = "job-1", **overrides) -> Job:
    defaults = {
        "id": job_id,
        "source": "freehire",
        "source_id": job_id,
        "title": "Senior Backend Engineer",
        "company": "Example Co",
        "location": "Remote",
        "remote_flag": True,
        "age_days": 2,
        "link_kind": "aggregator_redirect",
        "source_type": "ats",
        "skills": ["go"],
        "seniority": "senior",
        "salary": Salary(min=100000, max=140000, currency="USD", period="year"),
        "provenance": {
            "work_mode": "remote",
            "enrichment": {"company_type": "product", "employment_type": "full_time"},
        },
    }
    defaults.update(overrides)
    return Job(**defaults)


def test_pipeline_v2_salary_employment_exclusions() -> None:
    criteria = parse_criteria(
        {
            "version": 2,
            "salary_min": 120000,
            "salary_currency": "USD",
            "employment_type": ["full_time"],
            "exclude_companies": ["bad corp"],
            "exclude_keywords": ["unpaid"],
        }
    )
    keep = _pipeline_job("keep", company="Good Co", title="Backend Engineer")
    below = _pipeline_job(
        "below", company="Good Co 2", salary=Salary(min=50000, max=90000, currency="USD")
    )
    unknown_salary = _pipeline_job("unknown-salary", company="Good Co 3", salary=None)
    wrong_type = _pipeline_job(
        "wrong-type",
        company="Good Co 4",
        provenance={
            "work_mode": "remote",
            "enrichment": {"company_type": "product", "employment_type": "contract"},
        },
    )
    unknown_type = _pipeline_job(
        "unknown-type",
        company="Good Co 5",
        provenance={"work_mode": "remote", "enrichment": {"company_type": "product"}},
    )
    excluded_company = _pipeline_job("bad-co", company="Bad Corp Inc")
    keyword = _pipeline_job("keyword", company="Good Co 6", title="Unpaid Backend Intern")
    result = run_pipeline(
        [keep, below, unknown_salary, wrong_type, unknown_type, excluded_company, keyword],
        criteria,
        as_of=AS_OF,
    )
    kept = {job.id: job for job in result.jobs}
    assert "keep" in kept
    assert "unknown-salary" in kept
    assert "unknown-type" in kept
    assert "salary_unknown" in kept["unknown-salary"].flags
    assert "employment_type_unknown" in kept["unknown-type"].flags
    excluded = {job.id: job for job in result.excluded}
    assert "salary_below_min" in excluded["below"].flags
    assert "employment_type_mismatch" in excluded["wrong-type"].flags
    assert "company_excluded" in excluded["bad-co"].flags
    assert "keyword_excluded" in excluded["keyword"].flags


class _FixtureFreehire:
    def __init__(self) -> None:
        self.calls: list[dict[str, str]] = []
        self.body = (FIXTURES / "freehire_search_ok.json").read_text(encoding="utf-8")

    def fetch_params(self, params: dict[str, str]) -> FetchResult:
        self.calls.append(dict(params))
        result = parse_search_http(200, {}, self.body, query={"mode": "fixture", "params": params})
        result.raw_body = self.body
        return result


class _FixtureZeroghost:
    def __init__(self) -> None:
        self.calls = 0
        self.body = (FIXTURES / "zeroghostjobs_jobs.json").read_text(encoding="utf-8")

    def fetch(self, criteria, limit) -> FetchResult:
        self.calls += 1
        result = parse_jobs_json_http(200, {}, self.body, query={"mode": "fixture"})
        result.raw_body = self.body
        return result


def _profile(env, owner, name: str = "Backend", criteria: dict | None = None):
    payload = criteria or {
        "version": 2,
        "titles_any": ["backend", "go", "software engineer", "platform engineer"],
        "skills_any": ["go", "python", "kubernetes"],
        "seniority": ["middle", "senior"],
        "remote": {"countries": ["ID"], "regions": ["apac"]},
        "max_age_days": 7,
        "exclude_agencies": True,
        "limit": 10,
    }
    return env.services.profiles.create_profile(owner.id, name=name, criteria=payload)


def test_scan_service_fixture_end_to_end_and_isolation(env, owner, member) -> None:
    profile = _profile(env, owner)
    freehire = _FixtureFreehire()
    zero = _FixtureZeroghost()
    scan = env.services.scan
    scan.adapters = {"freehire": freehire, "zeroghostjobs": zero}
    result = scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    assert result.status == "succeeded"
    assert result.profile_stats[profile.id]["stats"]["shortlisted"] == 1
    assert len(freehire.calls) == 1
    assert zero.calls == 1
    matches = scan.latest_matches(owner.id, profile.id)
    assert [m.job.title for m in matches] == ["Senior Go Engineer"]
    assert "aggregator_redirect" in matches[0].flags
    detail = scan.get_run(owner.id, result.run_id)
    assert detail.status == "succeeded"
    assert detail.fetches
    assert detail.profiles[0]["profile_name"] == "Backend"
    with pytest.raises(NotFoundError):
        scan.get_run(member.id, result.run_id)
    with pytest.raises(NotFoundError):
        scan.latest_matches(member.id, profile.id)
    with pytest.raises(NotFoundError):
        scan.start_scan(member.id, profile_ids=[profile.id], trigger="manual")
    runs = scan.list_runs(
        owner.id,
        page_query=__import__(
            "remote_jobs_agent.web.pagination", fromlist=["PageQuery"]
        ).PageQuery(),
    )
    assert runs.total == 1


def test_scan_coalesces_identical_queries_and_respects_request_budget(env, owner) -> None:
    first = _profile(env, owner, "Backend One")
    second = _profile(env, owner, "Backend Two")
    third = _profile(
        env,
        owner,
        "Different",
        criteria={"version": 2, "titles_any": ["data"], "skills_any": ["python"], "limit": 5},
    )
    freehire = _FixtureFreehire()
    zero = _FixtureZeroghost()
    env.services.scan.adapters = {"freehire": freehire, "zeroghostjobs": zero}
    result = env.services.scan.start_scan(
        owner.id, profile_ids=[first.id, second.id], trigger="manual", now=AS_OF
    )
    assert result.status == "succeeded"
    assert len(freehire.calls) == 1
    assert zero.calls == 1

    # Two distinct queries with a budget of one fetch => partial result.
    freehire.calls.clear()
    env.services.scan.cache_ttl_seconds = 0
    env.services.scan.max_source_requests_per_run = 1
    result2 = env.services.scan.start_scan(
        owner.id, profile_ids=[first.id, third.id], trigger="manual", now=AS_OF
    )
    assert result2.status == "partial"
    assert "request_budget_exceeded" in result2.warnings
    assert len(freehire.calls) == 1


def test_scan_cache_and_failure_handling(env, owner) -> None:
    profile = _profile(env, owner)
    freehire = _FixtureFreehire()
    zero = _FixtureZeroghost()
    scan = ScanService(
        env.services.db,
        env.services.profiles,
        env.services.agent,
        adapters={"freehire": freehire, "zeroghostjobs": zero},
        cache_ttl_seconds=300,
        clock=lambda: AS_OF,
    )
    first = scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    assert first.status == "succeeded"
    assert len(freehire.calls) == 1
    second = scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    assert second.status == "succeeded"
    assert len(freehire.calls) == 1
    assert zero.calls == 1
    detail = scan.get_run(owner.id, second.run_id)
    assert {fetch["status"] for fetch in detail.fetches} == {"skipped_cache"}

    class _FailingFreehire:
        def fetch_params(self, params):
            return FetchResult(
                source="freehire",
                ok=False,
                error="rate_limited",
                rate_limit={"retry_after": 60},
                warnings=["freehire rate limited"],
            )

    class _FailingZero:
        def fetch(self, criteria, limit):
            return FetchResult(source="zeroghostjobs", ok=False, error="http_503")

    scan2 = ScanService(
        env.services.db,
        env.services.profiles,
        adapters={"freehire": _FailingFreehire(), "zeroghostjobs": _FailingZero()},
        cache_ttl_seconds=0,
    )
    failed = scan2.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    assert failed.status == "failed"
    detail_failed = scan2.get_run(owner.id, failed.run_id)
    assert any(fetch["status"] == "rate_limited" for fetch in detail_failed.fetches)


def test_scan_llm_query_plan_integration(env, owner) -> None:
    profile = _profile(env, owner)
    profile = env.services.profiles.set_llm_settings(owner.id, profile.id, {"enabled": True})

    class _StubAgent:
        def plan_query(self, account_id, profile_id, *, source="freehire", run_id=None):
            assert source == "freehire"
            return QueryPlan(
                source="freehire",
                reason="stub",
                filters={"open_within_days": 5, "skills": ["go"]},
            )

        def is_available(self, account_id):
            return type("Status", (), {"available": False})()

        def explain_matches(self, *args, **kwargs):
            return {}

    freehire = _FixtureFreehire()
    zero = _FixtureZeroghost()
    scan = ScanService(
        env.services.db,
        env.services.profiles,
        _StubAgent(),
        adapters={"freehire": freehire, "zeroghostjobs": zero},
        cache_ttl_seconds=0,
    )
    result = scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    assert result.status == "succeeded"
    assert freehire.calls[0]["open_within_days"] == "5"
    detail = scan.get_run(owner.id, result.run_id)
    assert detail.profiles[0]["query_source"] == "llm"


def test_scan_env_knobs_and_empty_success(env, owner, monkeypatch) -> None:
    monkeypatch.setenv("RJA_SOURCE_CACHE_TTL_SECONDS", "42")
    monkeypatch.setenv("RJA_MAX_SOURCE_REQUESTS_PER_RUN", "3")
    monkeypatch.setenv("RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE", "120")
    from remote_jobs_agent.sources.registry import get_rate_limit_per_minute

    assert get_rate_limit_per_minute("freehire") == 120
    scan = ScanService(
        env.services.db,
        env.services.profiles,
        adapters={"freehire": _FixtureFreehire(), "zeroghostjobs": _FixtureZeroghost()},
    )
    assert scan.cache_ttl_seconds == 42
    assert scan.max_source_requests_per_run == 3

    class _EmptyFreehire:
        def fetch_params(self, params):
            return FetchResult(source="freehire", ok=True, jobs=[], query={"mode": "fixture"})

    class _EmptyZero:
        def fetch(self, criteria, limit):
            return FetchResult(source="zeroghostjobs", ok=True, jobs=[], query={"mode": "fixture"})

    profile = _profile(env, owner)
    empty_scan = ScanService(
        env.services.db,
        env.services.profiles,
        adapters={"freehire": _EmptyFreehire(), "zeroghostjobs": _EmptyZero()},
        cache_ttl_seconds=0,
    )
    result = empty_scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    assert result.status == "succeeded"
    assert result.profile_stats[profile.id]["status"] == "succeeded"


def test_live_adapters_default_to_safe_transport_guard() -> None:
    from remote_jobs_agent.sources.freehire import FreehireSource
    from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource

    for source, url in (
        (FreehireSource(), "http://freehire.me/api/v1/jobs/search"),
        (ZeroghostjobsSource(), "http://raw.githubusercontent.com/zeroghostjobs/daily-remote-tech-jobs/main/jobs.json"),
    ):
        with pytest.raises(SourceNetworkError):
            source._transport(url, headers={}, timeout=1)


def test_scan_lock_prevents_concurrent_runs_and_recovers_stale_run(env, owner) -> None:
    from datetime import timedelta

    profile = _profile(env, owner)
    freehire = _FixtureFreehire()
    zero = _FixtureZeroghost()
    scan = env.services.scan
    scan.adapters = {"freehire": freehire, "zeroghostjobs": zero}
    lock_name = f"scan:{owner.id}"
    future = AS_OF + timedelta(hours=1)
    with env.services.db.transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO scheduler_locks(lock_name, owner_id, acquired_at, expires_at) "
            "VALUES (?, 'other', ?, ?)",
            (
                lock_name,
                AS_OF.isoformat().replace("+00:00", "Z"),
                future.isoformat().replace("+00:00", "Z"),
            ),
        )
    with pytest.raises(RateLimitError):
        scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    # Expired lock can be taken over; a stale running run is marked failed first.
    with env.services.db.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE scheduler_locks SET expires_at = ? WHERE lock_name = ?",
            ((AS_OF - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"), lock_name),
        )
        conn.execute(
            "INSERT INTO scan_runs(id, account_id, trigger, requested_profile_ids_json, as_of, "
            "status, started_at, finished_at, warnings_json, error_code, created_at) "
            "VALUES ('stale-run', ?, 'manual', ?, ?, 'running', ?, NULL, '[]', NULL, ?)",
            (
                owner.id,
                "[]",
                AS_OF.isoformat().replace("+00:00", "Z"),
                (AS_OF - timedelta(hours=3)).isoformat().replace("+00:00", "Z"),
                (AS_OF - timedelta(hours=3)).isoformat().replace("+00:00", "Z"),
            ),
        )
    result = scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    assert result.status == "succeeded"
    with env.services.db.connect() as conn:
        stale = conn.execute(
            "SELECT status, error_code FROM scan_runs WHERE id = 'stale-run'"
        ).fetchone()
        assert stale["status"] == "failed"
        assert stale["error_code"] == "stale_run_recovered"
        lock = conn.execute(
            "SELECT 1 FROM scheduler_locks WHERE lock_name = ?", (lock_name,)
        ).fetchone()
        assert lock is None


def test_rate_limiter_is_thread_safe() -> None:
    from concurrent.futures import ThreadPoolExecutor

    from remote_jobs_agent.sources.rate_limit import RateLimiter

    limiter = RateLimiter(clock=lambda: 100.0)
    successes = 0
    failures = 0

    def worker() -> str:
        try:
            limiter.consume("freehire", 3)
            return "ok"
        except RateLimitError:
            return "limited"

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: worker(), range(8)))
    successes = outcomes.count("ok")
    failures = outcomes.count("limited")
    assert successes == 3
    assert failures == 5


def test_scan_exception_marks_run_failed_and_releases_lease(env, owner, monkeypatch) -> None:
    profile = _profile(env, owner)
    scan = env.services.scan

    def boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(scan, "_fetch_sources", boom)
    with pytest.raises(RuntimeError):
        scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF)
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT id, status, error_code FROM scan_runs WHERE account_id = ? "
            "ORDER BY created_at DESC LIMIT 1",
            (owner.id,),
        ).fetchone()
        assert row["status"] == "failed"
        assert row["error_code"] == "internal_error"
        assert conn.execute(
            "SELECT 1 FROM scheduler_locks WHERE lock_name = ?", (f"scan:{owner.id}",)
        ).fetchone() is None


def test_http_request_falls_back_to_next_pinned_ip(monkeypatch) -> None:
    from remote_jobs_agent.sources import http as http_module

    attempted: list[str] = []

    class FakeResponse:
        status = 200

        def read(self, amount=None):
            return b"ok"

        def getheaders(self):
            return [("Content-Type", "text/plain")]

    class FakeConnection:
        def __init__(self, host, port, *, connect_ip, timeout, context):
            self._connect_ip = connect_ip

        def connect(self):
            attempted.append(self._connect_ip)
            if self._connect_ip.startswith("2001:"):
                raise OSError("ipv6 unreachable")

        def request(self, method, target, body=None, headers=None):
            pass

        def getresponse(self):
            return FakeResponse()

        def close(self):
            pass

    monkeypatch.setattr(http_module, "_PinnedHTTPSConnection", FakeConnection)
    response = http_module.http_request(
        "GET",
        "https://freehire.me/api/v1/jobs/search",
        headers={},
        timeout=5,
        connect_ips=("2001:4860:4860::8888", "93.184.216.34"),
        max_bytes=100,
    )
    assert response.status == 200
    assert response.body == "ok"
    assert attempted == ["2001:4860:4860::8888", "93.184.216.34"]
