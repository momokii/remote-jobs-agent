"""T5 tests: deterministic filter, dedupe, rank, and validation flags."""

from __future__ import annotations

from datetime import UTC, datetime

from remote_jobs_agent.criteria import parse_criteria
from remote_jobs_agent.models import Job, stable_job_id
from remote_jobs_agent.pipeline import run_pipeline

AS_OF = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def _job(**overrides: object) -> Job:
    source = str(overrides.pop("source", "freehire"))
    source_id = str(overrides.pop("source_id", f"job-{overrides.get('title', 'default')}"))
    defaults: dict[str, object] = {
        "id": stable_job_id(source, source_id),
        "source": source,
        "source_id": source_id,
        "title": "Senior Backend Engineer",
        "company": f"Example Co {source_id}",
        "location": "Remote",
        "remote_flag": True,
        "posted_at": "2026-12-18T12:00:00Z",
        "age_days": 1,
        "url": None,
        "apply_url": f"https://freehire.me/api/v1/go/{source_id}?src=web",
        "link_kind": "aggregator_redirect",
        "source_type": "ats",
        "skills": ["go", "kubernetes"],
        "seniority": "senior",
        "provenance": {
            "work_mode": "remote",
            "countries": ["id"],
            "regions": ["apac"],
            "enrichment": {"company_type": "product"},
        },
    }
    defaults.update(overrides)
    return Job(**defaults)  # type: ignore[arg-type]


def _criteria(**overrides: object):
    payload: dict[str, object] = {
        "version": 1,
        "titles_any": ["backend"],
        "titles_exclude": ["intern"],
        "skills_any": ["go"],
        "seniority": ["middle", "senior"],
        "remote": {"countries": ["ID"], "regions": ["apac"]},
        "max_age_days": 7,
        "exclude_sources": ["aggregator", "social"],
        "exclude_agencies": True,
        "limit": 20,
    }
    payload.update(overrides)
    return parse_criteria(payload)


def test_titles_any_and_exclude_filters() -> None:
    keep = _job(source_id="keep", title="Senior Backend Engineer")
    wrong_title = _job(source_id="frontend", title="Frontend Engineer")
    excluded_title = _job(source_id="intern", title="Backend Intern")

    result = run_pipeline([keep, wrong_title, excluded_title], _criteria(), as_of=AS_OF)

    assert [job.id for job in result.jobs] == [keep.id]
    by_id = {job.id: job for job in result.excluded}
    assert "title_not_matched" in by_id[wrong_title.id].flags
    assert "title_excluded" in by_id[excluded_title.id].flags


def test_skills_any_and_skills_all_filters() -> None:
    criteria = _criteria(skills_any=["go", "python"], skills_all=["kubernetes"])
    keep_go = _job(source_id="go-k8s", skills=["go", "kubernetes"])
    keep_python = _job(source_id="py-k8s", skills=["python", "kubernetes"])
    no_all = _job(source_id="go-only", skills=["go"])
    no_skills = _job(source_id="none", skills=[])

    result = run_pipeline([keep_go, keep_python, no_all, no_skills], criteria, as_of=AS_OF)

    assert {job.id for job in result.jobs} == {keep_go.id, keep_python.id}
    by_id = {job.id: job for job in result.excluded}
    assert "skill_missing" in by_id[no_all.id].flags
    assert "skill_missing" in by_id[no_skills.id].flags


def test_seniority_filter_and_title_inference() -> None:
    criteria = _criteria(seniority=["middle", "senior"], titles_any=["backend", "platform"])
    senior = _job(source_id="senior", seniority="senior")
    middle = _job(source_id="middle", seniority="mid")
    junior = _job(source_id="junior", seniority="junior")
    inferred = _job(
        source_id="inferred",
        title="Senior Platform Engineer",
        seniority=None,
    )
    unknown = _job(
        source_id="unknown",
        title="Backend Engineer",
        seniority=None,
    )

    result = run_pipeline(
        [senior, middle, junior, inferred, unknown], criteria, as_of=AS_OF
    )

    assert {job.id for job in result.jobs} == {senior.id, middle.id, inferred.id}
    by_id = {job.id: job for job in result.excluded}
    assert "seniority_mismatch" in by_id[junior.id].flags
    assert "seniority_unknown" in by_id[unknown.id].flags


def test_source_and_agency_exclusions() -> None:
    criteria = _criteria(exclude_sources=["aggregator"], exclude_agencies=True)
    ats = _job(source_id="ats")
    aggregator = _job(source_id="agg", source_type="aggregator")
    company_site = _job(source_id="company", source_type="company")
    agency = _job(
        source_id="agency",
        provenance={"work_mode": "remote", "enrichment": {"company_type": "agency"}},
    )
    outstaff = _job(
        source_id="outstaff",
        provenance={"work_mode": "remote", "enrichment": {"company_type": "outstaff"}},
    )

    result = run_pipeline([ats, aggregator, company_site, agency, outstaff], criteria, as_of=AS_OF)

    assert [job.id for job in result.jobs] == [ats.id]
    by_id = {job.id: job for job in result.excluded}
    assert {"source_not_ats", "source_excluded"} <= set(by_id[aggregator.id].flags)
    assert "source_not_ats" in by_id[company_site.id].flags
    assert "agency_excluded" in by_id[agency.id].flags
    assert "agency_excluded" in by_id[outstaff.id].flags


def test_age_filter_computes_from_posted_at_and_flags_unknown_freshness() -> None:
    criteria = _criteria(max_age_days=7)
    fresh = _job(source_id="fresh", age_days=3)
    stale = _job(source_id="stale", age_days=8)
    unknown = _job(source_id="unknown-age", age_days=None, posted_at=None)
    computed = _job(source_id="computed", age_days=None, posted_at="2026-12-18T00:00:00Z")
    computed_stale = _job(
        source_id="computed-stale",
        age_days=None,
        posted_at="2026-12-01T00:00:00Z",
    )
    fake_fresh = _job(
        source_id="fake",
        age_days=2,
        provenance={
            "work_mode": "remote",
            "countries": ["id"],
            "regions": ["apac"],
            "reality": {"fake_freshness": True, "class": "stale"},
            "enrichment": {"company_type": "product"},
        },
    )

    result = run_pipeline(
        [fresh, stale, unknown, computed, computed_stale, fake_fresh],
        criteria,
        as_of=AS_OF,
    )

    by_id = {job.id: job for job in result.jobs}
    assert fresh.id in by_id
    assert unknown.id in by_id
    assert "age_unknown" in by_id[unknown.id].flags
    assert computed.id in by_id
    assert by_id[computed.id].age_days == 1
    assert "fake_freshness" in by_id[fake_fresh.id].flags

    excluded = {job.id: job for job in result.excluded}
    assert "age_exceeds_limit" in excluded[stale.id].flags
    assert "age_exceeds_limit" in excluded[computed_stale.id].flags


def test_remote_confidence_and_link_flags() -> None:
    explicit = _job(source_id="explicit", location="Remote")
    weak = _job(
        source_id="weak",
        location="San Francisco",
        provenance={"work_mode": "remote", "enrichment": {"company_type": "product"}},
    )
    unknown = _job(
        source_id="unknown",
        location=None,
        remote_flag=None,
        provenance={"enrichment": {"company_type": "product"}},
    )
    hybrid = _job(
        source_id="hybrid",
        location="Hybrid - Berlin",
        provenance={"work_mode": "remote", "enrichment": {"company_type": "product"}},
    )
    onsite_mode = _job(
        source_id="onsite",
        location="Remote",
        provenance={"work_mode": "onsite", "enrichment": {"company_type": "product"}},
    )
    direct = _job(
        source_id="direct",
        apply_url="https://job-boards.greenhouse.io/example/jobs/1",
        link_kind="direct_ats",
    )
    unknown_link = _job(
        source_id="unknown-link",
        apply_url="https://aggregator.example.invalid/view/1",
        link_kind="unknown",
    )
    closed = _job(
        source_id="closed",
        provenance={"work_mode": "remote", "closed_at": "2026-12-18T00:00:00Z"},
    )

    result = run_pipeline(
        [explicit, weak, unknown, hybrid, onsite_mode, direct, unknown_link, closed],
        _criteria(),
        as_of=AS_OF,
    )

    kept = {job.id: job for job in result.jobs}
    assert kept[explicit.id].remote_confidence == "explicit"
    assert "remote_weak" not in kept[explicit.id].flags
    assert kept[weak.id].remote_confidence == "weak"
    assert "remote_weak" in kept[weak.id].flags
    assert kept[unknown.id].remote_confidence == "unknown"
    assert "remote_unknown" in kept[unknown.id].flags
    assert kept[direct.id].link_kind == "direct_ats"
    assert "aggregator_redirect" in kept[explicit.id].flags
    assert "link_unknown" in kept[unknown_link.id].flags

    excluded = {job.id: job for job in result.excluded}
    assert "non_remote" in excluded[hybrid.id].flags
    assert "non_remote" in excluded[onsite_mode.id].flags
    assert "closed" in excluded[closed.id].flags


def test_geography_filters_or_match_known_and_flag_unknown() -> None:
    criteria = _criteria(remote={"countries": ["ID"], "regions": ["apac"]})
    by_country = _job(
        source_id="by-country",
        provenance={"work_mode": "remote", "countries": ["id"], "regions": []},
    )
    by_region = _job(
        source_id="by-region",
        provenance={"work_mode": "remote", "countries": ["us"], "regions": ["apac"]},
    )
    mismatch = _job(
        source_id="mismatch",
        provenance={
            "work_mode": "remote",
            "countries": ["us"],
            "regions": ["north_america"],
        },
    )
    unknown = _job(
        source_id="unknown-geo",
        provenance={"work_mode": "remote"},
    )

    result = run_pipeline(
        [by_country, by_region, mismatch, unknown], criteria, as_of=AS_OF
    )

    assert {job.id for job in result.jobs} == {by_country.id, by_region.id, unknown.id}
    kept = {job.id: job for job in result.jobs}
    assert "location_unknown" in kept[unknown.id].flags
    excluded = {job.id: job for job in result.excluded}
    assert "location_mismatch" in excluded[mismatch.id].flags


def test_worldwide_only_filter() -> None:
    criteria = _criteria(remote={"worldwide_only": True, "countries": [], "regions": []})
    worldwide = _job(
        source_id="worldwide",
        location="Remote - Worldwide",
        provenance={"work_mode": "remote", "countries": [], "regions": ["global"]},
    )
    restricted = _job(
        source_id="restricted",
        location="Remote, United Kingdom",
        provenance={"work_mode": "remote", "countries": ["gb"], "regions": ["uk"]},
    )
    bare = _job(
        source_id="bare",
        location="Remote",
        provenance={"work_mode": "remote"},
    )

    result = run_pipeline([worldwide, restricted, bare], criteria, as_of=AS_OF)

    assert {job.id for job in result.jobs} == {worldwide.id, bare.id}
    kept = {job.id: job for job in result.jobs}
    assert "location_unknown" in kept[bare.id].flags
    excluded = {job.id: job for job in result.excluded}
    assert "location_mismatch" in excluded[restricted.id].flags


def test_dedupe_prefers_direct_ats_and_marks_duplicate_of() -> None:
    freehire = _job(
        source_id="freehire-copy",
        source="freehire",
        company="Example Dedupe Co",
        age_days=1,
    )
    direct = _job(
        source_id="direct-copy",
        source="zeroghostjobs",
        company="Example Dedupe Co",
        age_days=1,
        link_kind="direct_ats",
        apply_url="https://job-boards.greenhouse.io/example/jobs/1",
    )

    result = run_pipeline([freehire, direct], _criteria(), as_of=AS_OF)

    assert [job.id for job in result.jobs] == [direct.id]
    assert len(result.duplicates) == 1
    duplicate = result.duplicates[0]
    assert duplicate.id == freehire.id
    assert duplicate.duplicate_of == direct.id
    assert "duplicate_of" in duplicate.flags
    assert result.stats == {
        "total": 2,
        "shortlisted": 1,
        "excluded": 0,
        "duplicates": 1,
    }


def test_order_is_deterministic_regardless_of_input_order_and_limit_applies() -> None:
    criteria = _criteria(limit=2, skills_any=["go"])
    fresher = _job(source_id="fresher", age_days=1, skills=["go"])
    older = _job(source_id="older", age_days=3, skills=["go"])
    weakest = _job(
        source_id="weak",
        age_days=3,
        skills=["go"],
        location="San Francisco",
        provenance={"work_mode": "remote", "enrichment": {"company_type": "product"}},
    )

    forward = run_pipeline([fresher, older, weakest], criteria, as_of=AS_OF)
    reverse = run_pipeline([weakest, older, fresher], criteria, as_of=AS_OF)

    assert [job.id for job in forward.jobs] == [job.id for job in reverse.jobs]
    assert [job.id for job in forward.jobs] == [fresher.id, older.id]
    assert [job.id for job in forward.excluded] == [job.id for job in reverse.excluded]
    by_id = {job.id: job for job in forward.excluded}
    assert "limit_exceeded" in by_id[weakest.id].flags
    assert forward.stats["shortlisted"] == 2


def test_pipeline_does_not_mutate_input_jobs() -> None:
    original = _job(source_id="original")
    original_flags = list(original.flags)
    run_pipeline([original], _criteria(), as_of=AS_OF)
    assert original.flags == original_flags
    assert original.age_days == 1
    assert original.remote_confidence == "unknown"
