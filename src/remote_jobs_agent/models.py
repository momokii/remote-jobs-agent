"""Typed domain models for the V0 dry-run pipeline (no HTTP or IO here)."""

from __future__ import annotations

import copy
import hashlib
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

LinkKind = Literal["direct_ats", "aggregator_redirect", "unknown"]
RemoteConfidence = Literal["explicit", "weak", "unknown", "non_remote"]


class Flag(StrEnum):
    """Validation annotations attached to normalized jobs."""

    AGE_UNKNOWN = "age_unknown"
    AGE_EXCEEDS_LIMIT = "age_exceeds_limit"
    AGE_WEAK = "age_weak"
    FAKE_FRESHNESS = "fake_freshness"
    REMOTE_WEAK = "remote_weak"
    REMOTE_UNKNOWN = "remote_unknown"
    NON_REMOTE = "non_remote"
    SOURCE_NOT_ATS = "source_not_ats"
    SOURCE_EXCLUDED = "source_excluded"
    AGGREGATOR_REDIRECT = "aggregator_redirect"
    LINK_UNKNOWN = "link_unknown"
    DUPLICATE_OF = "duplicate_of"
    TITLE_EXCLUDED = "title_excluded"
    TITLE_NOT_MATCHED = "title_not_matched"
    SKILL_MISSING = "skill_missing"
    SENIORITY_MISMATCH = "seniority_mismatch"
    SENIORITY_UNKNOWN = "seniority_unknown"
    AGENCY_EXCLUDED = "agency_excluded"
    LOCATION_MISMATCH = "location_mismatch"
    LOCATION_UNKNOWN = "location_unknown"
    CLOSED = "closed"
    LIMIT_EXCEEDED = "limit_exceeded"
    SALARY_UNKNOWN = "salary_unknown"
    SALARY_BELOW_MIN = "salary_below_min"
    EMPLOYMENT_TYPE_MISMATCH = "employment_type_mismatch"
    EMPLOYMENT_TYPE_UNKNOWN = "employment_type_unknown"
    COMPANY_EXCLUDED = "company_excluded"
    KEYWORD_EXCLUDED = "keyword_excluded"


def stable_job_id(source: str, source_id: str) -> str:
    """Return a deterministic, filename-safe local ID for a source record."""
    digest = hashlib.sha256(f"{source}:{source_id}".encode()).hexdigest()
    return digest[:16]


@dataclass(frozen=True)
class RemoteCriteria:
    worldwide_only: bool = False
    countries: tuple[str, ...] = ()
    regions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Criteria:
    version: int = 1
    titles_any: tuple[str, ...] = ()
    titles_exclude: tuple[str, ...] = ()
    skills_any: tuple[str, ...] = ()
    skills_all: tuple[str, ...] = ()
    seniority: tuple[str, ...] = ()
    remote: RemoteCriteria = field(default_factory=RemoteCriteria)
    max_age_days: int | None = None
    exclude_sources: tuple[str, ...] = ()
    exclude_agencies: bool = False
    limit: int = 20
    salary_min: int | None = None
    salary_currency: str | None = None
    employment_type: tuple[str, ...] = ()
    exclude_companies: tuple[str, ...] = ()
    exclude_keywords: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "titles_any": list(self.titles_any),
            "titles_exclude": list(self.titles_exclude),
            "skills_any": list(self.skills_any),
            "skills_all": list(self.skills_all),
            "seniority": list(self.seniority),
            "remote": {
                "worldwide_only": self.remote.worldwide_only,
                "countries": list(self.remote.countries),
                "regions": list(self.remote.regions),
            },
            "max_age_days": self.max_age_days,
            "exclude_sources": list(self.exclude_sources),
            "exclude_agencies": self.exclude_agencies,
            "limit": self.limit,
            "salary_min": self.salary_min,
            "salary_currency": self.salary_currency,
            "employment_type": list(self.employment_type),
            "exclude_companies": list(self.exclude_companies),
            "exclude_keywords": list(self.exclude_keywords),
        }


@dataclass
class Salary:
    min: int | float | None = None
    max: int | float | None = None
    currency: str | None = None
    period: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "min": self.min,
            "max": self.max,
            "currency": self.currency,
            "period": self.period,
        }
        return {key: value for key, value in payload.items() if value is not None}


@dataclass
class Job:
    id: str
    source: str
    source_id: str
    title: str
    company: str
    location: str | None = None
    remote_flag: bool | None = None
    posted_at: str | None = None
    age_days: int | None = None
    url: str | None = None
    apply_url: str | None = None
    link_kind: LinkKind = "unknown"
    source_type: str = "unknown"
    skills: list[str] = field(default_factory=list)
    seniority: str | None = None
    salary: Salary | None = None
    remote_confidence: RemoteConfidence = "unknown"
    flags: list[str] = field(default_factory=list)
    caveats: list[str] = field(default_factory=list)
    duplicate_of: str | None = None
    provenance: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": self.source,
            "source_id": self.source_id,
            "title": self.title,
            "company": self.company,
            "location": self.location,
            "remote_flag": self.remote_flag,
            "posted_at": self.posted_at,
            "age_days": self.age_days,
            "url": self.url,
            "apply_url": self.apply_url,
            "link_kind": self.link_kind,
            "source_type": self.source_type,
            "skills": list(self.skills),
            "seniority": self.seniority,
            "salary": self.salary.to_dict() if self.salary is not None else None,
            "remote_confidence": self.remote_confidence,
            "flags": list(self.flags),
            "caveats": list(self.caveats),
            "duplicate_of": self.duplicate_of,
            "provenance": copy.deepcopy(self.provenance),
        }


def add_flag(job: Job, flag: Flag | str) -> None:
    """Append a flag once, preserving deterministic insertion order."""
    value = flag.value if isinstance(flag, Flag) else str(flag)
    if value not in job.flags:
        job.flags.append(value)


def add_caveat(job: Job, caveat: str) -> None:
    if caveat and caveat not in job.caveats:
        job.caveats.append(caveat)


@dataclass
class FetchResult:
    source: str
    ok: bool = True
    jobs: list[Job] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    rate_limit: dict[str, Any] = field(default_factory=dict)
    query: dict[str, Any] = field(default_factory=dict)
    raw_body: str | None = None


@dataclass
class PipelineResult:
    as_of: str
    jobs: list[Job] = field(default_factory=list)
    excluded: list[Job] = field(default_factory=list)
    duplicates: list[Job] = field(default_factory=list)
    stats: dict[str, int] = field(default_factory=dict)
