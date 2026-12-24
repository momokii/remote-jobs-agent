"""Criteria schema v1/v2 validation tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from remote_jobs_agent.criteria import (
    REGION_ORDER,
    SOURCE_TYPE_ORDER,
    CriteriaError,
    export_criteria_dict,
    parse_criteria,
)
from remote_jobs_agent.iso_codes import ISO_3166_ALPHA2, ISO_4217_CODES


def _v2(base: dict | None = None) -> dict:
    payload = {
        "version": 2,
        "titles_any": ["Backend"],
        "skills_any": ["Go", "Python"],
        "seniority": ["mid"],
        "remote": {"countries": ["id"], "regions": ["apac"]},
        "max_age_days": 7,
        "limit": 20,
        "salary_min": 90000,
        "salary_currency": "usd",
        "employment_type": ["Full_Time", "contract"],
        "exclude_companies": ["Example Bad Co"],
        "exclude_keywords": ["unpaid"],
    }
    if base:
        payload.update(base)
    return payload


def test_v2_fields_normalize_and_roundtrip() -> None:
    criteria = parse_criteria(_v2())
    assert criteria.version == 2
    assert criteria.salary_min == 90000
    assert criteria.salary_currency == "USD"
    assert criteria.employment_type == ("full_time", "contract")
    assert criteria.exclude_companies == ("example bad co",)
    assert criteria.exclude_keywords == ("unpaid",)
    payload = export_criteria_dict(criteria)
    assert payload["version"] == 2
    assert payload["salary_currency"] == "USD"
    roundtrip = parse_criteria(payload)
    assert roundtrip == criteria


def test_v1_rejects_v2_keys_and_v3_rejected() -> None:
    with pytest.raises(CriteriaError) as excinfo:
        parse_criteria({"version": 1, "salary_min": 100})
    assert "unknown top-level keys" in str(excinfo.value)
    assert "salary_min" in str(excinfo.value)
    for bad_version in (0, 3, -1, True, "2"):
        with pytest.raises(CriteriaError):
            parse_criteria({"version": bad_version})


@pytest.mark.parametrize(
    "overrides, fragment",
    [
        ({"salary_min": -1}, "salary_min"),
        ({"salary_min": True}, "salary_min"),
        ({"salary_currency": "US"}, "salary_currency"),
        ({"salary_currency": "USD", "salary_min": None}, "salary_currency"),
        ({"employment_type": ["full_time", "bogus"]}, "employment_type"),
        ({"employment_type": ["invalid"]}, "employment_type"),
        ({"exclude_companies": "bad"}, "exclude_companies"),
        ({"exclude_keywords": [""]}, "exclude_keywords"),
    ],
)
def test_v2_invalid_values_rejected(overrides: dict, fragment: str) -> None:
    with pytest.raises(CriteriaError) as excinfo:
        parse_criteria(_v2(overrides))
    assert fragment in str(excinfo.value)


def test_export_omits_none_optional_fields_and_roundtrips(tmp_path: Path) -> None:
    criteria = parse_criteria({"version": 1, "skills_any": ["go"]})
    payload = export_criteria_dict(criteria)
    assert payload["version"] == 2
    assert "salary_min" not in payload
    assert "salary_currency" not in payload
    assert parse_criteria(payload).skills_any == ("go",)
    path = tmp_path / "criteria.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    assert parse_criteria(json.loads(path.read_text(encoding="utf-8"))) == parse_criteria(payload)


def test_iso_membership_validates_country_and_currency_codes() -> None:
    assert len(ISO_3166_ALPHA2) == 249
    assert len(ISO_4217_CODES) >= 160
    assert {"ID", "SG", "AQ", "US"} <= ISO_3166_ALPHA2
    assert {"USD", "IDR", "CHF", "ZWG", "XCG"} <= ISO_4217_CODES
    for withdrawn_or_non_currency in ("HRK", "SLL", "ZWL", "CUC", "XAU", "XTS", "XXX", "XDR"):
        assert withdrawn_or_non_currency not in ISO_4217_CODES
    for bad_country in ("ZZ", "usa"):
        with pytest.raises(CriteriaError) as country_exc:
            parse_criteria({"version": 2, "remote": {"countries": [bad_country]}})
        assert "countries" in str(country_exc.value)
    for bad_currency in ("ZZZ", "us"):
        with pytest.raises(CriteriaError) as currency_exc:
            parse_criteria({"version": 2, "salary_min": 1000, "salary_currency": bad_currency})
        assert "salary_currency" in str(currency_exc.value)
    parsed = parse_criteria(
        {
            "version": 2,
            "remote": {"countries": [" aq ", "us", "US"]},
            "salary_min": 1000,
            "salary_currency": " chf ",
        }
    )
    assert parsed.remote.countries == ("AQ", "US")
    assert parsed.salary_currency == "CHF"


def test_region_and_source_orders_cover_all_allowed_values() -> None:
    assert set(REGION_ORDER) == {
        "global", "north_america", "latam", "eu", "uk", "mena", "africa", "apac", "cis", "none"
    }
    assert len(REGION_ORDER) == 10
    assert set(SOURCE_TYPE_ORDER) == {"ats", "company", "aggregator", "social", "unknown"}
    assert len(SOURCE_TYPE_ORDER) == 5
