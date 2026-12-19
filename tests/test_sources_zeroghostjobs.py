"""T4 tests: zeroghostjobs jobs.json adapter (fixture-first, no network)."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.error import URLError

from remote_jobs_agent.criteria import parse_criteria
from remote_jobs_agent.models import Flag, stable_job_id
from remote_jobs_agent.sources.http import HttpResponse
from remote_jobs_agent.sources.zeroghostjobs import (
    DEFAULT_RAW_URL,
    ZeroghostjobsSource,
    parse_jobs_json_http,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _criteria():
    return parse_criteria({"version": 1, "skills_any": ["go", "python"]})


def test_fetch_fixture_parses_metadata_jobs_and_skips_malformed() -> None:
    source = ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json")
    result = source.fetch(_criteria(), limit=20)

    assert result.ok is True
    assert result.source == "zeroghostjobs"
    assert result.meta["updated_at"] == "2026-12-18 13:30 UTC"
    assert result.meta["total_matched"] == 399
    assert result.meta["max_age_days"] == 14
    assert result.query["mode"] == "fixture"
    assert len(result.jobs) == 6
    combined_warnings = " ".join(result.warnings)
    assert "399" in combined_warnings
    assert "skipped 2 malformed job row(s)" in combined_warnings
    assert "watchlist" in combined_warnings.lower()

    ashby = result.jobs[0]
    assert ashby.source == "zeroghostjobs"
    assert ashby.source_id == "https://jobs.ashbyhq.com/example-ai/abc123"
    assert ashby.id == stable_job_id("zeroghostjobs", ashby.source_id)
    assert ashby.title == "Senior Backend Engineer"
    assert ashby.company == "Example AI"
    assert ashby.location == "Remote"
    assert ashby.remote_flag is True
    assert ashby.age_days == 1
    assert ashby.posted_at is None
    assert ashby.apply_url == "https://jobs.ashbyhq.com/example-ai/abc123"
    assert ashby.url is None
    assert ashby.link_kind == "direct_ats"
    assert ashby.source_type == "ats"
    assert ashby.skills == []
    assert ashby.seniority is None
    assert ashby.salary is None
    assert ashby.provenance["ats"] == "Ashby"
    assert any("hybrid" in caveat.lower() for caveat in ashby.caveats)
    assert Flag.AGE_WEAK.value not in ashby.flags

    weak_remote = result.jobs[1]
    assert weak_remote.location == "San Francisco"
    assert weak_remote.remote_flag is True
    assert weak_remote.apply_url == "https://jobs.ashbyhq.com/example-ai/hybrid456"

    greenhouse = result.jobs[2]
    assert greenhouse.link_kind == "direct_ats"
    assert "age_weak" in greenhouse.flags
    assert any("updated_at" in caveat for caveat in greenhouse.caveats)

    stripe = result.jobs[3]
    assert stripe.apply_url == "https://stripe.com/jobs/search?gh_jid=67890"
    assert stripe.link_kind == "direct_ats"

    unknown_host = result.jobs[4]
    assert unknown_host.link_kind == "unknown"
    assert "link_unknown" in unknown_host.flags
    assert any("ats" in caveat.lower() for caveat in unknown_host.caveats)

    missing_fields = result.jobs[5]
    assert missing_fields.location is None
    assert missing_fields.age_days is None
    assert "age_unknown" in missing_fields.flags
    assert missing_fields.link_kind == "direct_ats"


def test_fixture_fetch_never_calls_transport() -> None:
    def forbidden_transport(*args: object, **kwargs: object) -> HttpResponse:
        raise AssertionError("fixture mode must not touch the network")

    source = ZeroghostjobsSource(
        fixture_path=FIXTURES / "zeroghostjobs_jobs.json",
        transport=forbidden_transport,
    )
    result = source.fetch(_criteria(), limit=20)
    assert result.ok is True


def test_offline_without_fixture_returns_error_without_network() -> None:
    def forbidden_transport(*args: object, **kwargs: object) -> HttpResponse:
        raise AssertionError("offline mode must not touch the network")

    source = ZeroghostjobsSource(offline=True, transport=forbidden_transport)
    result = source.fetch(_criteria(), limit=20)
    assert result.ok is False
    assert "offline" in (result.error or "").lower()
    assert result.jobs == []


def test_missing_fixture_returns_error() -> None:
    source = ZeroghostjobsSource(fixture_path=FIXTURES / "does-not-exist.json")
    result = source.fetch(_criteria(), limit=20)
    assert result.ok is False
    assert "fixture_error" in (result.error or "")


def test_live_path_uses_fake_transport_and_identifies_client() -> None:
    calls: list[dict[str, object]] = []
    body = (FIXTURES / "zeroghostjobs_jobs.json").read_text(encoding="utf-8")

    def fake_transport(url: str, *, headers: dict[str, str], timeout: float) -> HttpResponse:
        calls.append({"url": url, "headers": headers, "timeout": timeout})
        return HttpResponse(status=200, headers={}, body=body, url=url)

    source = ZeroghostjobsSource(
        transport=fake_transport,
        user_agent="remote-jobs-agent/0.1 test",
        timeout=5,
    )
    result = source.fetch(_criteria(), limit=20)

    assert result.ok is True
    assert len(calls) == 1
    assert calls[0]["url"] == DEFAULT_RAW_URL
    headers = calls[0]["headers"]
    assert isinstance(headers, dict)
    assert "remote-jobs-agent" in headers["User-Agent"]
    assert headers["Accept"] == "application/json"
    assert calls[0]["timeout"] == 5
    assert result.query["mode"] == "live"
    assert result.query["url"] == DEFAULT_RAW_URL


def test_live_path_network_error_is_returned_not_raised() -> None:
    def broken_transport(*args: object, **kwargs: object) -> HttpResponse:
        raise URLError("synthetic network failure")

    source = ZeroghostjobsSource(transport=broken_transport)
    result = source.fetch(_criteria(), limit=20)
    assert result.ok is False
    assert "network_error" in (result.error or "")
    assert result.jobs == []


def test_parse_http_errors_and_malformed_payloads() -> None:
    bad_status = parse_jobs_json_http(503, {}, "upstream unavailable")
    assert bad_status.ok is False
    assert "http_503" in (bad_status.error or "")

    invalid_json = parse_jobs_json_http(200, {}, "{not json")
    assert invalid_json.ok is False
    assert "invalid_json" in (invalid_json.error or "")

    wrong_shape = parse_jobs_json_http(200, {}, json.dumps({"jobs": "nope"}))
    assert wrong_shape.ok is False
    assert "unexpected_response_shape" in (wrong_shape.error or "")

    not_dict = parse_jobs_json_http(200, {}, json.dumps([]))
    assert not_dict.ok is False
    assert "unexpected_response_shape" in (not_dict.error or "")


def test_parse_tolerates_missing_metadata() -> None:
    payload = {
        "jobs": [
            {
                "company": "Example Minimal",
                "title": "Backend Engineer",
                "location": "Remote",
                "ats": "Ashby",
                "age_days": 2,
                "apply_url": "https://jobs.ashbyhq.com/example/one",
            }
        ]
    }
    result = parse_jobs_json_http(200, {}, json.dumps(payload))
    assert result.ok is True
    assert len(result.jobs) == 1
    assert result.meta["updated_at"] is None
    assert result.meta["total_matched"] is None
    assert result.meta["max_age_days"] is None
    assert not any("lists 1 of" in warning for warning in result.warnings)


def test_parse_single_row_without_apply_url_falls_back_to_stable_id() -> None:
    payload = {
        "jobs": [
            {
                "company": "Example No Link",
                "title": "Backend Engineer",
                "location": "Remote",
                "ats": "Ashby",
                "age_days": 1,
            }
        ]
    }
    result = parse_jobs_json_http(200, {}, json.dumps(payload))
    assert result.ok is True
    job = result.jobs[0]
    assert job.apply_url is None
    assert job.link_kind == "unknown"
    assert "link_unknown" in job.flags
    assert job.source_id == "Example No Link|Backend Engineer|Remote"
    assert job.id == stable_job_id("zeroghostjobs", job.source_id)
