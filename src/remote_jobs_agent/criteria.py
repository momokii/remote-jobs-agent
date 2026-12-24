"""Load and validate criteria.json (schema versions 1 and 2)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from remote_jobs_agent.iso_codes import ISO_3166_ALPHA2, ISO_4217_CODES
from remote_jobs_agent.models import Criteria, RemoteCriteria

ALLOWED_TOP_LEVEL_KEYS_V1 = {
    "version",
    "titles_any",
    "titles_exclude",
    "skills_any",
    "skills_all",
    "seniority",
    "remote",
    "max_age_days",
    "exclude_sources",
    "exclude_agencies",
    "limit",
}
V2_EXTRA_KEYS = {
    "salary_min",
    "salary_currency",
    "employment_type",
    "exclude_companies",
    "exclude_keywords",
}
ALLOWED_TOP_LEVEL_KEYS_V2 = ALLOWED_TOP_LEVEL_KEYS_V1 | V2_EXTRA_KEYS
ALLOWED_REMOTE_KEYS = {"worldwide_only", "countries", "regions"}
SENIORITY_ORDER = (
    "intern",
    "junior",
    "middle",
    "senior",
    "lead",
    "staff",
    "principal",
    "c_level",
)
SENIORITY_VALUES = set(SENIORITY_ORDER)
SENIORITY_ALIASES = {"mid": "middle"}
REGION_ORDER = (
    "global",
    "north_america",
    "latam",
    "eu",
    "uk",
    "mena",
    "africa",
    "apac",
    "cis",
    "none",
)
REGION_VALUES = set(REGION_ORDER)
SOURCE_TYPE_ORDER = ("ats", "company", "aggregator", "social", "unknown")
SOURCE_TYPE_VALUES = set(SOURCE_TYPE_ORDER)
EMPLOYMENT_TYPE_ORDER = (
    "full_time",
    "part_time",
    "contract",
    "internship",
    "fellowship",
    "freelance",
)
EMPLOYMENT_TYPE_VALUES = set(EMPLOYMENT_TYPE_ORDER)


class CriteriaError(ValueError):
    """Raised when criteria JSON fails schema validation."""

    def __init__(self, errors: list[str]) -> None:
        self.errors = list(errors)
        super().__init__("; ".join(self.errors))


def _normalize_phrase(value: str) -> str:
    return " ".join(value.strip().lower().split())


def _parse_string_list(
    data: dict[str, Any],
    key: str,
    errors: list[str],
    *,
    normalizer: Any = _normalize_phrase,
    allowed: set[str] | None = None,
) -> tuple[str, ...]:
    if key not in data:
        return ()
    raw = data[key]
    if not isinstance(raw, list):
        errors.append(f"{key} must be a list of strings")
        return ()
    result: list[str] = []
    seen: set[str] = set()
    for index, item in enumerate(raw):
        if not isinstance(item, str) or not item.strip():
            errors.append(f"{key}[{index}] must be a non-empty string")
            continue
        value = normalizer(item)
        if not value:
            errors.append(f"{key}[{index}] must be a non-empty string")
            continue
        if allowed is not None and value not in allowed:
            errors.append(
                f"{key}[{index}] has unsupported value {item!r} "
                f"(allowed: {', '.join(sorted(allowed))})"
            )
            continue
        if value not in seen:
            seen.add(value)
            result.append(value)
    return tuple(result)


def _normalize_seniority(value: str) -> str:
    normalized = _normalize_phrase(value)
    return SENIORITY_ALIASES.get(normalized, normalized)


def _normalize_country(value: str) -> str:
    return value.strip().upper()


def _validate_remote(data: dict[str, Any], errors: list[str]) -> RemoteCriteria:
    raw = data.get("remote", {})
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        errors.append("remote must be a JSON object")
        return RemoteCriteria()
    unknown = sorted(set(raw) - ALLOWED_REMOTE_KEYS)
    if unknown:
        errors.append(f"unknown remote keys: {', '.join(unknown)}")

    worldwide_raw = raw.get("worldwide_only", False)
    if not isinstance(worldwide_raw, bool):
        errors.append("remote.worldwide_only must be a boolean")
        worldwide_only = False
    else:
        worldwide_only = worldwide_raw

    countries: tuple[str, ...] = ()
    if "countries" in raw:
        raw_countries = raw["countries"]
        if not isinstance(raw_countries, list):
            errors.append("remote.countries must be a list of ISO 3166-1 alpha-2 codes")
        else:
            parsed: list[str] = []
            seen: set[str] = set()
            for index, item in enumerate(raw_countries):
                if not isinstance(item, str) or not item.strip():
                    errors.append(f"remote.countries[{index}] must be a 2-letter country code")
                    continue
                value = _normalize_country(item)
                if value not in ISO_3166_ALPHA2:
                    errors.append(
                        f"remote.countries[{index}] must be a valid ISO 3166-1 alpha-2 country code"
                    )
                    continue
                if value not in seen:
                    seen.add(value)
                    parsed.append(value)
            countries = tuple(parsed)

    regions = _parse_string_list(
        raw,
        "regions",
        errors,
        normalizer=lambda item: _normalize_phrase(item),
        allowed=REGION_VALUES,
    )
    return RemoteCriteria(worldwide_only=worldwide_only, countries=countries, regions=regions)


def _parse_version(data: dict[str, Any], errors: list[str]) -> int:
    if "version" not in data:
        errors.append("version is required")
        return 1
    raw = data["version"]
    if isinstance(raw, bool) or not isinstance(raw, int) or raw not in {1, 2}:
        errors.append(f"version must be 1 or 2 (got {raw!r})")
        return 1
    return raw


def parse_criteria(data: Any) -> Criteria:
    """Validate a decoded criteria object (v1 or v2) and return normalized Criteria."""
    if not isinstance(data, dict):
        raise CriteriaError(["criteria must be a JSON object"])

    errors: list[str] = []
    version = _parse_version(data, errors)
    allowed_keys = ALLOWED_TOP_LEVEL_KEYS_V2 if version == 2 else ALLOWED_TOP_LEVEL_KEYS_V1
    unknown = sorted(set(data) - allowed_keys)
    if unknown:
        errors.append(f"unknown top-level keys: {', '.join(unknown)}")

    titles_any = _parse_string_list(data, "titles_any", errors)
    titles_exclude = _parse_string_list(data, "titles_exclude", errors)
    skills_any = _parse_string_list(data, "skills_any", errors)
    skills_all = _parse_string_list(data, "skills_all", errors)
    seniority = _parse_string_list(
        data,
        "seniority",
        errors,
        normalizer=_normalize_seniority,
        allowed=SENIORITY_VALUES,
    )
    remote = _validate_remote(data, errors)
    exclude_sources = _parse_string_list(
        data,
        "exclude_sources",
        errors,
        allowed=SOURCE_TYPE_VALUES,
    )

    max_age_days: int | None = None
    if "max_age_days" in data and data["max_age_days"] is not None:
        raw_age = data["max_age_days"]
        if isinstance(raw_age, bool) or not isinstance(raw_age, int) or raw_age < 0:
            errors.append("max_age_days must be an integer >= 0")
        else:
            max_age_days = raw_age

    exclude_agencies = data.get("exclude_agencies", False)
    if not isinstance(exclude_agencies, bool):
        errors.append("exclude_agencies must be a boolean")
        exclude_agencies = False

    limit = 20
    if "limit" in data:
        raw_limit = data["limit"]
        if (
            isinstance(raw_limit, bool)
            or not isinstance(raw_limit, int)
            or not 1 <= raw_limit <= 100
        ):
            errors.append("limit must be an integer between 1 and 100")
        else:
            limit = raw_limit

    salary_min: int | None = None
    salary_currency: str | None = None
    employment_type: tuple[str, ...] = ()
    exclude_companies: tuple[str, ...] = ()
    exclude_keywords: tuple[str, ...] = ()
    if version == 2:
        if "salary_min" in data and data["salary_min"] is not None:
            raw_salary = data["salary_min"]
            if isinstance(raw_salary, bool) or not isinstance(raw_salary, int) or raw_salary < 0:
                errors.append("salary_min must be an integer >= 0")
            else:
                salary_min = raw_salary
        if "salary_currency" in data and data["salary_currency"] is not None:
            raw_currency = data["salary_currency"]
            if not isinstance(raw_currency, str) or not raw_currency.strip():
                errors.append("salary_currency must be a 3-letter currency code")
            else:
                currency = raw_currency.strip().upper()
                if currency not in ISO_4217_CODES:
                    errors.append("salary_currency must be a valid ISO 4217 currency code")
                else:
                    salary_currency = currency
        if salary_currency is not None and salary_min is None:
            errors.append("salary_currency requires salary_min")
        employment_type = _parse_string_list(
            data,
            "employment_type",
            errors,
            allowed=EMPLOYMENT_TYPE_VALUES,
        )
        exclude_companies = _parse_string_list(data, "exclude_companies", errors)
        exclude_keywords = _parse_string_list(data, "exclude_keywords", errors)

    if errors:
        raise CriteriaError(errors)

    return Criteria(
        version=version,
        titles_any=titles_any,
        titles_exclude=titles_exclude,
        skills_any=skills_any,
        skills_all=skills_all,
        seniority=seniority,
        remote=remote,
        max_age_days=max_age_days,
        exclude_sources=exclude_sources,
        exclude_agencies=exclude_agencies,
        limit=limit,
        salary_min=salary_min,
        salary_currency=salary_currency,
        employment_type=employment_type,
        exclude_companies=exclude_companies,
        exclude_keywords=exclude_keywords,
    )


def load_criteria(path: str | Path) -> Criteria:
    """Read and validate a criteria JSON file."""
    criteria_path = Path(path)
    try:
        text = criteria_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise CriteriaError([f"cannot read criteria file {criteria_path}: {exc}"]) from exc
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise CriteriaError([f"criteria file is not valid JSON: {exc}"]) from exc
    return parse_criteria(data)


def export_criteria_dict(criteria: Criteria) -> dict[str, Any]:
    payload = criteria.to_dict()
    payload["version"] = 2
    if payload.get("salary_min") is None:
        payload.pop("salary_min", None)
    if payload.get("salary_currency") is None:
        payload.pop("salary_currency", None)
    if payload.get("max_age_days") is None:
        payload.pop("max_age_days", None)
    payload.setdefault("employment_type", [])
    payload.setdefault("exclude_companies", [])
    payload.setdefault("exclude_keywords", [])
    return payload


def criteria_warnings(criteria: Criteria) -> list[str]:
    """Return non-fatal warnings for a validated criteria object."""
    has_positive = bool(
        criteria.titles_any
        or criteria.skills_any
        or criteria.skills_all
        or criteria.seniority
        or criteria.remote.worldwide_only
        or criteria.remote.countries
        or criteria.remote.regions
    )
    if not has_positive:
        return [
            "criteria has no positive filters (titles/skills/seniority/remote); "
            "results may be broad"
        ]
    return []
