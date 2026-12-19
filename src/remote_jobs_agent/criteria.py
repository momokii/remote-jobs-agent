"""Load and validate criteria.json (schema version 1)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from remote_jobs_agent.models import Criteria, RemoteCriteria

ALLOWED_TOP_LEVEL_KEYS = {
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
ALLOWED_REMOTE_KEYS = {"worldwide_only", "countries", "regions"}
SENIORITY_VALUES = {
    "intern",
    "junior",
    "middle",
    "senior",
    "lead",
    "staff",
    "principal",
    "c_level",
}
SENIORITY_ALIASES = {"mid": "middle"}
REGION_VALUES = {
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
}
SOURCE_TYPE_VALUES = {"ats", "company", "aggregator", "social", "unknown"}
_COUNTRY_CODE_RE = re.compile(r"^[A-Za-z]{2}$")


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
                if not isinstance(item, str) or not _COUNTRY_CODE_RE.match(item.strip()):
                    errors.append(
                        f"remote.countries[{index}] must be a 2-letter country code"
                    )
                    continue
                value = _normalize_country(item)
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


def parse_criteria(data: Any) -> Criteria:
    """Validate a decoded criteria object and return normalized Criteria."""
    if not isinstance(data, dict):
        raise CriteriaError(["criteria must be a JSON object"])

    errors: list[str] = []
    unknown = sorted(set(data) - ALLOWED_TOP_LEVEL_KEYS)
    if unknown:
        errors.append(f"unknown top-level keys: {', '.join(unknown)}")

    version_raw = data.get("version")
    version = 1
    if "version" not in data:
        errors.append("version is required")
    elif (
        not isinstance(version_raw, int)
        or isinstance(version_raw, bool)
        or version_raw != 1
    ):
        errors.append(f"version must be 1 (got {version_raw!r})")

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
    if "max_age_days" in data:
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
