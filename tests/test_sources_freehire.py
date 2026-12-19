"""T3 tests: Freehire public API adapter (fixture-first, no network)."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.error import URLError

import pytest

from remote_jobs_agent.criteria import parse_criteria
from remote_jobs_agent.models import Salary, stable_job_id
from remote_jobs_agent.sources.freehire import (
    FreehireSource,
    build_search_params,
    parse_search_http,
)
from remote_jobs_agent.sources.http import HttpResponse

FIXTURES = Path(__file__).parent / "fixtures"


def _criteria(**overrides: object):
    payload: dict[str, object] = {
        "version": 1,
        "titles_any": ["backend"],
        "skills_any": ["python", "go", "kubernetes"],
        "skills_all": [],
        "seniority": ["mid", "senior"],
        "remote": {"countries": ["ID"], "regions": ["apac"]},
        "max_age_days": 7,
        "exclude_agencies": True,
        "limit": 20,
    }
    payload.update(overrides)
    return parse_criteria(payload)


def test_build_search_params_uses_safe_documented_filters() -> None:
    params = build_search_params(_criteria(), limit=60)

    assert params["work_mode"] == "remote"
    assert params["source_type"] == "ats"
    assert params["open_within_days"] == "7"
    assert "posted_within_days" not in params
    assert params["countries"] == "ID"
    assert params["regions"] == "apac"
    assert params["seniority"] == "middle,senior"
    assert params["skills"] == "python,go,kubernetes"
    assert "skills_mode" not in params
    assert params["company_type_exclude"] == "agency,outstaff"
    assert params["limit"] == "60"
    assert "q" not in params
    assert "titles_any" not in params


def test_build_search_params_skills_all_uses_and_mode_and_omits_empty() -> None:
    criteria = parse_criteria(
        {
            "version": 1,
            "skills_any": ["python"],
            "skills_all": ["go", "kubernetes"],
        }
    )
    params = build_search_params(criteria, limit=20)
    assert params["skills"] == "go,kubernetes"
    assert params["skills_mode"] == "and"
    assert "open_within_days" not in params
    assert "countries" not in params
    assert "regions" not in params
    assert "seniority" not in params
    assert "company_type_exclude" not in params


@pytest.mark.parametrize("limit", [0, 101, -1])
def test_build_search_params_rejects_out_of_range_limit(limit: int) -> None:
    with pytest.raises(ValueError, match="limit"):
        build_search_params(_criteria(), limit=limit)


def test_fetch_fixture_parses_jobs_and_aggregator_redirect() -> None:
    source = FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json")
    result = source.fetch(_criteria(), limit=2)

    assert result.ok is True
    assert result.source == "freehire"
    assert result.error is None
    assert result.meta["total"] == 25446
    assert result.meta["ignored_params"] is None
    assert result.query["mode"] == "fixture"
    assert result.query["params"]["work_mode"] == "remote"
    assert result.query["params"]["source_type"] == "ats"
    assert len(result.jobs) == 2

    job = result.jobs[0]
    assert job.source == "freehire"
    assert job.source_id == "senior-go-engineer-example-robotics-abc123"
    assert job.id == stable_job_id("freehire", job.source_id)
    assert job.title == "Senior Go Engineer"
    assert job.company == "Example Robotics"
    assert job.location == "Remote, Indonesia"
    assert job.remote_flag is True
    assert job.posted_at == "2026-12-17T09:00:00Z"
    assert job.age_days == 2
    assert job.url is None
    assert job.apply_url == (
        "https://freehire.me/api/v1/go/senior-go-engineer-example-robotics-abc123?src=web"
    )
    assert job.link_kind == "aggregator_redirect"
    assert "aggregator_redirect" in job.flags
    assert any("redirect" in caveat.lower() for caveat in job.caveats)
    assert job.source_type == "ats"
    assert job.skills == ["go", "kubernetes"]
    assert job.seniority == "senior"
    assert job.salary == Salary(min=90000, max=130000, currency="USD", period="year")
    assert job.provenance["reality"]["fake_freshness"] is False
    assert job.provenance["enrichment"]["company_type"] == "product"
    assert "description" not in job.provenance
    assert "requirements" not in job.provenance["enrichment"]

    stale = result.jobs[1]
    assert stale.age_days == 121
    assert stale.provenance["reality"]["fake_freshness"] is True
    assert stale.provenance["enrichment"]["company_type"] == "agency"


def test_fetch_fixture_uses_captured_direct_url_when_apply_url_empty() -> None:
    source = FreehireSource(fixture_path=FIXTURES / "freehire_search_ignored.json")
    result = source.fetch(_criteria(), limit=1)

    assert result.ok is True
    assert "bogus_filter" in " ".join(result.warnings)
    assert result.meta["ignored_params"] == ["bogus_filter"]
    job = result.jobs[0]
    assert job.url == "https://jobs.lever.co/example-global/abc-123"
    assert job.apply_url is None
    assert job.link_kind == "direct_ats"


def test_fixture_fetch_never_calls_transport() -> None:
    def forbidden_transport(*args: object, **kwargs: object) -> HttpResponse:
        raise AssertionError("fixture mode must not touch the network")

    source = FreehireSource(
        fixture_path=FIXTURES / "freehire_search_ok.json",
        transport=forbidden_transport,
    )
    result = source.fetch(_criteria(), limit=2)
    assert result.ok is True


def test_offline_without_fixture_returns_error_without_network() -> None:
    def forbidden_transport(*args: object, **kwargs: object) -> HttpResponse:
        raise AssertionError("offline mode must not touch the network")

    source = FreehireSource(offline=True, transport=forbidden_transport)
    result = source.fetch(_criteria(), limit=2)
    assert result.ok is False
    assert "offline" in (result.error or "").lower()
    assert result.jobs == []


def test_live_path_uses_fake_transport_and_identifies_client() -> None:
    calls: list[dict[str, object]] = []
    body = (FIXTURES / "freehire_search_ok.json").read_text(encoding="utf-8")

    def fake_transport(url: str, *, headers: dict[str, str], timeout: float) -> HttpResponse:
        calls.append({"url": url, "headers": headers, "timeout": timeout})
        return HttpResponse(
            status=200,
            headers={
                "X-RateLimit-Limit": "300",
                "X-RateLimit-Remaining": "299",
                "X-RateLimit-Reset": "60",
            },
            body=body,
            url=url,
        )

    source = FreehireSource(
        transport=fake_transport,
        user_agent="remote-jobs-agent/0.1 test",
        timeout=5,
    )
    result = source.fetch(_criteria(), limit=3)

    assert result.ok is True
    assert len(calls) == 1
    call = calls[0]
    url = str(call["url"])
    assert url.startswith("https://freehire.me/api/v1/jobs/search?")
    assert "work_mode=remote" in url
    assert "source_type=ats" in url
    assert "/go/" not in url
    assert "/data/jobs" not in url
    headers = call["headers"]
    assert isinstance(headers, dict)
    assert "remote-jobs-agent" in headers["User-Agent"]
    assert headers["Accept"] == "application/json"
    assert call["timeout"] == 5
    assert result.rate_limit["limit"] == 300
    assert result.rate_limit["remaining"] == 299
    assert result.rate_limit["reset"] == 60
    assert result.query["mode"] == "live"


def test_live_path_network_error_is_returned_not_raised() -> None:
    def broken_transport(*args: object, **kwargs: object) -> HttpResponse:
        raise URLError("synthetic network failure")

    source = FreehireSource(transport=broken_transport)
    result = source.fetch(_criteria(), limit=2)
    assert result.ok is False
    assert "network_error" in (result.error or "")
    assert result.jobs == []


def test_parse_429_surfaces_retry_after_and_rate_limit() -> None:
    result = parse_search_http(
        429,
        {
            "Retry-After": "60",
            "X-RateLimit-Limit": "300",
            "X-RateLimit-Remaining": "0",
            "X-RateLimit-Reset": "42",
        },
        json.dumps({"error": "rate limit exceeded"}),
    )
    assert result.ok is False
    assert "rate_limited" in (result.error or "")
    assert result.rate_limit == {
        "limit": 300,
        "remaining": 0,
        "reset": 42,
        "retry_after": 60,
    }
    assert result.jobs == []
    assert any("retry-after" in warning.lower() for warning in result.warnings)


def test_parse_http_error_surfaces_error_message() -> None:
    result = parse_search_http(400, {}, json.dumps({"error": "invalid seniority value"}))
    assert result.ok is False
    assert "http_400" in (result.error or "")
    assert "invalid seniority value" in (result.error or "")
    assert result.jobs == []


def test_parse_plain_text_error_does_not_crash() -> None:
    result = parse_search_http(503, {}, "upstream unavailable")
    assert result.ok is False
    assert "http_503" in (result.error or "")
    assert result.jobs == []


def test_parse_invalid_json_and_wrong_shape_return_errors() -> None:
    invalid = parse_search_http(200, {}, "{not json")
    assert invalid.ok is False
    assert "invalid_json" in (invalid.error or "")

    dict_payload = parse_search_http(200, {}, json.dumps({"meta": {}}))
    assert dict_payload.ok is False
    assert "unexpected_response_shape" in (dict_payload.error or "")

    list_payload = parse_search_http(200, {}, json.dumps([]))
    assert list_payload.ok is False
    assert "unexpected_response_shape" in (list_payload.error or "")


def test_parse_skips_malformed_rows_with_warnings() -> None:
    payload = json.loads((FIXTURES / "freehire_search_ok.json").read_text(encoding="utf-8"))
    payload["data"].insert(1, {"title": "Missing slug"})
    payload["data"].append("not-an-object")
    result = parse_search_http(200, {}, json.dumps(payload))

    assert result.ok is True
    assert len(result.jobs) == 2
    assert any("skipped" in warning.lower() for warning in result.warnings)
    assert any("2" in warning for warning in result.warnings)


def test_parse_handles_missing_meta_and_optional_fields() -> None:
    payload = {
        "data": [
            {
                "public_slug": "minimal-example-job-1",
                "title": "Backend Engineer",
                "company": "Example Minimal",
                "source_type": "ats",
                "apply_url": "https://freehire.me/api/v1/go/minimal-example-job-1?src=web",
            }
        ]
    }
    result = parse_search_http(200, {}, json.dumps(payload))
    assert result.ok is True
    job = result.jobs[0]
    assert job.age_days is None
    assert job.posted_at is None
    assert job.remote_flag is None
    assert job.salary is None
    assert job.seniority is None
    assert job.skills == []
    assert job.location is None
    assert result.meta["total"] is None
