"""T2 tests: typed models and criteria validation (offline only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from remote_jobs_agent.criteria import (
    CriteriaError,
    criteria_warnings,
    load_criteria,
    parse_criteria,
)
from remote_jobs_agent.models import (
    Criteria,
    FetchResult,
    Job,
    RemoteCriteria,
    Salary,
    add_flag,
    stable_job_id,
)


def test_parse_criteria_normalizes_and_accepts_mid_alias() -> None:
    criteria = parse_criteria(
        {
            "version": 1,
            "titles_any": ["  Backend  ", "Platform   Engineer"],
            "titles_exclude": ["Intern"],
            "skills_any": ["Python", "GO"],
            "skills_all": ["Kubernetes"],
            "seniority": ["mid", "senior"],
            "remote": {
                "worldwide_only": False,
                "countries": ["id"],
                "regions": ["APAC"],
            },
            "max_age_days": 7,
            "exclude_sources": ["Aggregator", "social"],
            "exclude_agencies": True,
            "limit": 20,
        }
    )

    assert isinstance(criteria, Criteria)
    assert criteria.version == 1
    assert criteria.titles_any == ("backend", "platform engineer")
    assert criteria.titles_exclude == ("intern",)
    assert criteria.skills_any == ("python", "go")
    assert criteria.skills_all == ("kubernetes",)
    assert criteria.seniority == ("middle", "senior")
    assert criteria.remote == RemoteCriteria(
        worldwide_only=False, countries=("ID",), regions=("apac",)
    )
    assert criteria.max_age_days == 7
    assert criteria.exclude_sources == ("aggregator", "social")
    assert criteria.exclude_agencies is True
    assert criteria.limit == 20
    assert criteria.to_dict()["remote"]["countries"] == ["ID"]


def test_parse_criteria_missing_optional_fields_uses_defaults_and_warns() -> None:
    criteria = parse_criteria({"version": 1})

    assert criteria.titles_any == ()
    assert criteria.titles_exclude == ()
    assert criteria.skills_any == ()
    assert criteria.skills_all == ()
    assert criteria.seniority == ()
    assert criteria.remote == RemoteCriteria()
    assert criteria.max_age_days is None
    assert criteria.exclude_sources == ()
    assert criteria.exclude_agencies is False
    assert criteria.limit == 20
    assert criteria.salary_min is None
    assert criteria.salary_currency is None
    assert criteria.employment_type == ()
    assert criteria.exclude_companies == ()
    assert criteria.exclude_keywords == ()
    assert criteria_warnings(criteria) == [
        "criteria has no positive filters (titles/skills/seniority/remote); results may be broad"
    ]


def test_parse_criteria_positive_criteria_has_no_warning() -> None:
    criteria = load_criteria("examples/criteria.example.json")
    assert criteria_warnings(criteria) == []


@pytest.mark.parametrize(
    "payload, expected_fragment",
    [
        ({}, "version"),
        ({"version": 3}, "version"),
        ({"version": True}, "version"),
        ({"version": "1"}, "version"),
        ([], "JSON object"),
    ],
)
def test_parse_criteria_rejects_missing_or_bad_version(
    payload: object, expected_fragment: str
) -> None:
    with pytest.raises(CriteriaError) as excinfo:
        parse_criteria(payload)
    assert expected_fragment in str(excinfo.value)


def test_parse_criteria_rejects_unknown_top_level_and_remote_keys() -> None:
    with pytest.raises(CriteriaError) as excinfo:
        parse_criteria({"version": 1, "unknown_key": 1, "remote": {"bad": True}})
    message = str(excinfo.value)
    assert "unknown_key" in message
    assert "bad" in message


@pytest.mark.parametrize(
    "field, value",
    [
        ("titles_any", "backend"),
        ("titles_any", ["backend", ""]),
        ("skills_any", ["python", 3]),
        ("seniority", ["manager"]),
        ("exclude_sources", ["unknown-source"]),
        ("max_age_days", -1),
        ("max_age_days", 1.5),
        ("max_age_days", True),
        ("max_age_days", "7"),
        ("limit", 0),
        ("limit", 101),
        ("limit", True),
        ("limit", "20"),
        ("exclude_agencies", "yes"),
    ],
)
def test_parse_criteria_rejects_invalid_values(field: str, value: object) -> None:
    payload: dict[str, object] = {"version": 1, field: value}
    with pytest.raises(CriteriaError) as excinfo:
        parse_criteria(payload)
    assert field in str(excinfo.value)


def test_parse_criteria_rejects_bad_remote_values() -> None:
    with pytest.raises(CriteriaError) as excinfo:
        parse_criteria(
            {
                "version": 1,
                "remote": {
                    "worldwide_only": "no",
                    "countries": ["USA"],
                    "regions": ["mars"],
                },
            }
        )
    message = str(excinfo.value)
    assert "worldwide_only" in message
    assert "countries" in message
    assert "regions" in message


def test_load_criteria_handles_missing_and_invalid_json(tmp_path: Path) -> None:
    with pytest.raises(CriteriaError) as excinfo:
        load_criteria(tmp_path / "missing.json")
    assert "cannot read criteria file" in str(excinfo.value)

    bad = tmp_path / "bad.json"
    bad.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(CriteriaError) as excinfo:
        load_criteria(bad)
    assert "not valid JSON" in str(excinfo.value)


def test_load_criteria_from_file(tmp_path: Path) -> None:
    path = tmp_path / "criteria.json"
    path.write_text(json.dumps({"version": 1, "skills_any": ["Go"]}), encoding="utf-8")
    criteria = load_criteria(path)
    assert criteria.skills_any == ("go",)


def test_job_stable_id_and_flag_helpers_are_deterministic() -> None:
    first = stable_job_id("freehire", "senior-go-engineer-acme-1a2b")
    assert first == stable_job_id("freehire", "senior-go-engineer-acme-1a2b")
    assert len(first) == 16
    assert first != stable_job_id("zeroghostjobs", "senior-go-engineer-acme-1a2b")
    assert first != stable_job_id("freehire", "another-job")

    job = Job(
        id=first,
        source="freehire",
        source_id="senior-go-engineer-acme-1a2b",
        title="Senior Go Engineer",
        company="Acme",
    )
    add_flag(job, "remote_weak")
    add_flag(job, "remote_weak")
    add_flag(job, "aggregator_redirect")
    assert job.flags == ["remote_weak", "aggregator_redirect"]
    payload = job.to_dict()
    assert payload["id"] == first
    assert payload["link_kind"] == "unknown"
    assert payload["salary"] is None
    assert payload["flags"] == ["remote_weak", "aggregator_redirect"]


def test_salary_to_dict_omits_missing_fields() -> None:
    salary = Salary(min=90000, max=130000, currency="USD", period="year")
    assert salary.to_dict() == {
        "min": 90000,
        "max": 130000,
        "currency": "USD",
        "period": "year",
    }
    assert Salary(currency="EUR").to_dict() == {"currency": "EUR"}


def test_fetch_result_defaults() -> None:
    result = FetchResult(source="freehire")
    assert result.ok is True
    assert result.jobs == []
    assert result.warnings == []
    assert result.error is None
    assert result.meta == {}
    assert result.rate_limit == {}
    assert result.query == {}
