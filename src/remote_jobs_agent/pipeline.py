"""Deterministic local filtering, annotation, dedupe, and ranking.

This module never fetches, submits, or mutates its inputs; it only annotates copies.
"""

from __future__ import annotations

import copy
import re
from datetime import UTC, datetime

from remote_jobs_agent.models import (
    Criteria,
    Flag,
    Job,
    PipelineResult,
    add_flag,
)

REMOTE_TERMS_RE = re.compile(
    r"\b(?:remote|remotely|worldwide|anywhere|distributed|work[\s-]+from[\s-]+anywhere)\b",
    re.IGNORECASE,
)
WORLDWIDE_RE = re.compile(
    r"\b(?:worldwide|anywhere|global|work[\s-]+from[\s-]+anywhere)\b",
    re.IGNORECASE,
)
HYBRID_TERMS_RE = re.compile(r"\b(?:hybrid|on-?site|in[- ]office)\b", re.IGNORECASE)
_SENIORITY_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bintern\b", re.IGNORECASE), "intern"),
    (re.compile(r"\bjunior\b|\bjr\.?\b", re.IGNORECASE), "junior"),
    (re.compile(r"\bprincipal\b", re.IGNORECASE), "principal"),
    (re.compile(r"\bstaff\b", re.IGNORECASE), "staff"),
    (re.compile(r"\blead\b", re.IGNORECASE), "lead"),
    (re.compile(r"\bsenior\b|\bsr\.?\b", re.IGNORECASE), "senior"),
    (
        re.compile(
            r"\bhead of\b|\bchief\b|\bcto\b|\bceo\b|\bcfo\b|\bcoo\b|\bvp\b|\bvice president\b",
            re.IGNORECASE,
        ),
        "c_level",
    ),
)
_SENIORITY_ALIASES = {"mid": "middle"}
_AGENCY_COMPANY_TYPES = {"agency", "outstaff"}


def normalize_text(value: str | None) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.strip().lower().split())


def parse_timestamp(value: str | None) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _ensure_utc(value: datetime | None) -> datetime:
    if value is None:
        return datetime.now(UTC)
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _age_from_posted_at(posted_at: str | None, as_of: datetime) -> int | None:
    posted = parse_timestamp(posted_at)
    if posted is None:
        return None
    delta = as_of - posted
    return max(0, int(delta.total_seconds() // 86400))


def _normalize_seniority_value(value: str | None) -> str | None:
    normalized = normalize_text(value)
    if not normalized:
        return None
    return _SENIORITY_ALIASES.get(normalized, normalized)


def infer_seniority(job: Job) -> str | None:
    """Use the source seniority field, falling back to deterministic title tokens."""
    from_source = _normalize_seniority_value(job.seniority)
    if from_source is not None:
        return from_source
    title = normalize_text(job.title)
    for pattern, value in _SENIORITY_PATTERNS:
        if pattern.search(title):
            return value
    return None


def _work_mode(job: Job) -> str:
    value = job.provenance.get("work_mode")
    return normalize_text(value) if isinstance(value, str) else ""


def detect_remote_confidence(job: Job) -> str:
    """Classify remote confidence from explicit text, structured mode, then source flag."""
    work_mode = _work_mode(job)
    location = normalize_text(job.location)
    title = normalize_text(job.title)
    if work_mode in {"hybrid", "onsite"}:
        return "non_remote"
    if location and HYBRID_TERMS_RE.search(location):
        return "non_remote"
    if REMOTE_TERMS_RE.search(location) or REMOTE_TERMS_RE.search(title):
        return "explicit"
    if job.remote_flag is True or work_mode == "remote":
        return "weak"
    if job.remote_flag is False:
        return "non_remote"
    return "unknown"


def _company_type(job: Job) -> str:
    provenance = job.provenance if isinstance(job.provenance, dict) else {}
    enrichment = provenance.get("enrichment")
    if isinstance(enrichment, dict):
        value = enrichment.get("company_type")
        if isinstance(value, str):
            return normalize_text(value)
    value = provenance.get("company_type")
    return normalize_text(value) if isinstance(value, str) else ""


def _provenance_string_list(job: Job, key: str, *, upper: bool = False) -> tuple[str, ...]:
    raw = job.provenance.get(key)
    if not isinstance(raw, list):
        return ()
    values: list[str] = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            normalized = item.strip().upper() if upper else normalize_text(item)
            if normalized and normalized not in values:
                values.append(normalized)
    return tuple(values)


def _geography_decision(job: Job, criteria: Criteria) -> str:
    """Return ok / mismatch / unknown for country, region, and worldwide criteria."""
    remote_criteria = criteria.remote
    countries = _provenance_string_list(job, "countries", upper=True)
    regions = _provenance_string_list(job, "regions")
    text = f"{normalize_text(job.location)} {normalize_text(job.title)}"
    worldwide = bool(WORLDWIDE_RE.search(text)) or "global" in regions

    if remote_criteria.worldwide_only:
        if worldwide:
            return "ok"
        if countries or regions:
            return "mismatch"
        residual = REMOTE_TERMS_RE.sub(" ", normalize_text(job.location))
        residual_words = [
            word
            for word in re.sub(r"[^a-z0-9]+", " ", residual).split()
            if word not in {"work", "from", "anywhere", "worldwide", "remote", "distributed"}
        ]
        if residual_words:
            return "mismatch"
        return "unknown"

    if not remote_criteria.countries and not remote_criteria.regions:
        return "ok"
    if worldwide:
        return "ok"

    matched = False
    known = False
    if remote_criteria.countries and countries:
        known = True
        if set(remote_criteria.countries) & set(countries):
            matched = True
    if remote_criteria.regions and regions:
        known = True
        if set(remote_criteria.regions) & set(regions):
            matched = True
    if matched:
        return "ok"
    if known:
        return "mismatch"
    return "unknown"


def _rank_key(job: Job, criteria: Criteria) -> tuple[int, int, int, int, int, str]:
    age = job.age_days if job.age_days is not None else 10**6
    remote_rank = {"explicit": 0, "weak": 1, "unknown": 2}.get(job.remote_confidence, 3)
    link_rank = {"direct_ats": 0, "aggregator_redirect": 1}.get(job.link_kind, 2)
    job_skills = {normalize_text(skill) for skill in job.skills if normalize_text(skill)}
    criteria_skills = set(criteria.skills_any) | set(criteria.skills_all)
    matched_skills = len(job_skills & criteria_skills)
    title = normalize_text(job.title)
    title_hits = sum(1 for phrase in criteria.titles_any if phrase in title)
    return (age, remote_rank, link_rank, -matched_skills, -title_hits, job.id)


def _dedupe_key(job: Job) -> str:
    company = normalize_text(job.company)
    title = normalize_text(job.title)
    location = normalize_text(job.location)
    if not location:
        location = normalize_text(job.apply_url or job.url or job.source_id)
    return f"{company}|{title}|{location}"


def _annotate_and_filter(job: Job, criteria: Criteria, as_of: datetime) -> bool:
    reasons: list[str] = []

    if job.link_kind == "aggregator_redirect":
        add_flag(job, Flag.AGGREGATOR_REDIRECT)
    elif job.link_kind == "unknown":
        add_flag(job, Flag.LINK_UNKNOWN)

    if job.source_type != "ats":
        add_flag(job, Flag.SOURCE_NOT_ATS)
        reasons.append(Flag.SOURCE_NOT_ATS.value)
    if job.source_type in criteria.exclude_sources:
        add_flag(job, Flag.SOURCE_EXCLUDED)
        reasons.append(Flag.SOURCE_EXCLUDED.value)

    if criteria.exclude_agencies and _company_type(job) in _AGENCY_COMPANY_TYPES:
        add_flag(job, Flag.AGENCY_EXCLUDED)
        reasons.append(Flag.AGENCY_EXCLUDED.value)

    confidence = detect_remote_confidence(job)
    job.remote_confidence = confidence  # type: ignore[assignment]
    if confidence == "weak":
        add_flag(job, Flag.REMOTE_WEAK)
    elif confidence == "unknown":
        add_flag(job, Flag.REMOTE_UNKNOWN)
    elif confidence == "non_remote":
        add_flag(job, Flag.NON_REMOTE)
        reasons.append(Flag.NON_REMOTE.value)

    if confidence != "non_remote":
        geography = _geography_decision(job, criteria)
        if geography == "mismatch":
            add_flag(job, Flag.LOCATION_MISMATCH)
            reasons.append(Flag.LOCATION_MISMATCH.value)
        elif geography == "unknown":
            add_flag(job, Flag.LOCATION_UNKNOWN)

    if job.provenance.get("closed_at"):
        add_flag(job, Flag.CLOSED)
        reasons.append(Flag.CLOSED.value)

    if job.age_days is None and job.posted_at:
        computed = _age_from_posted_at(job.posted_at, as_of)
        if computed is not None:
            job.age_days = computed
    if job.age_days is None:
        add_flag(job, Flag.AGE_UNKNOWN)
    elif criteria.max_age_days is not None and job.age_days > criteria.max_age_days:
        add_flag(job, Flag.AGE_EXCEEDS_LIMIT)
        reasons.append(Flag.AGE_EXCEEDS_LIMIT.value)

    reality = job.provenance.get("reality")
    if isinstance(reality, dict) and reality.get("fake_freshness") is True:
        add_flag(job, Flag.FAKE_FRESHNESS)

    title = normalize_text(job.title)
    for phrase in criteria.titles_exclude:
        if phrase in title:
            add_flag(job, Flag.TITLE_EXCLUDED)
            reasons.append(Flag.TITLE_EXCLUDED.value)
            break
    if criteria.titles_any and not any(phrase in title for phrase in criteria.titles_any):
        add_flag(job, Flag.TITLE_NOT_MATCHED)
        reasons.append(Flag.TITLE_NOT_MATCHED.value)

    job_skills = {normalize_text(skill) for skill in job.skills if normalize_text(skill)}
    if criteria.skills_any and not (job_skills & set(criteria.skills_any)):
        add_flag(job, Flag.SKILL_MISSING)
        reasons.append(Flag.SKILL_MISSING.value)
    if criteria.skills_all and not set(criteria.skills_all).issubset(job_skills):
        add_flag(job, Flag.SKILL_MISSING)
        if Flag.SKILL_MISSING.value not in reasons:
            reasons.append(Flag.SKILL_MISSING.value)

    if criteria.seniority:
        seniority = infer_seniority(job)
        if seniority is None:
            add_flag(job, Flag.SENIORITY_UNKNOWN)
            reasons.append(Flag.SENIORITY_UNKNOWN.value)
        elif seniority not in criteria.seniority:
            add_flag(job, Flag.SENIORITY_MISMATCH)
            reasons.append(Flag.SENIORITY_MISMATCH.value)

    if criteria.salary_min is not None:
        salary = job.salary
        wanted_currency = (criteria.salary_currency or "").upper()
        if salary is None:
            add_flag(job, Flag.SALARY_UNKNOWN)
        else:
            job_currency = (salary.currency or "").upper()
            if wanted_currency and job_currency != wanted_currency:
                add_flag(job, Flag.SALARY_UNKNOWN)
            elif salary.max is not None:
                if salary.max < criteria.salary_min:
                    add_flag(job, Flag.SALARY_BELOW_MIN)
                    reasons.append(Flag.SALARY_BELOW_MIN.value)
            elif salary.min is not None:
                if salary.min < criteria.salary_min:
                    add_flag(job, Flag.SALARY_BELOW_MIN)
                    reasons.append(Flag.SALARY_BELOW_MIN.value)
            else:
                add_flag(job, Flag.SALARY_UNKNOWN)

    if criteria.employment_type:
        provenance = job.provenance if isinstance(job.provenance, dict) else {}
        enrichment = provenance.get("enrichment")
        raw_type = None
        if isinstance(enrichment, dict):
            raw_type = enrichment.get("employment_type")
        if raw_type is None:
            raw_type = provenance.get("employment_type")
        job_type = normalize_text(raw_type) if isinstance(raw_type, str) else ""
        if not job_type:
            add_flag(job, Flag.EMPLOYMENT_TYPE_UNKNOWN)
        elif job_type not in criteria.employment_type:
            add_flag(job, Flag.EMPLOYMENT_TYPE_MISMATCH)
            reasons.append(Flag.EMPLOYMENT_TYPE_MISMATCH.value)

    if criteria.exclude_companies:
        company = normalize_text(job.company)
        if any(company_name in company for company_name in criteria.exclude_companies):
            add_flag(job, Flag.COMPANY_EXCLUDED)
            reasons.append(Flag.COMPANY_EXCLUDED.value)

    if criteria.exclude_keywords:
        haystack = " ".join(
            [
                normalize_text(job.title),
                normalize_text(job.company),
                normalize_text(job.location),
                " ".join(normalize_text(skill) for skill in job.skills),
            ]
        )
        if any(keyword in haystack for keyword in criteria.exclude_keywords):
            add_flag(job, Flag.KEYWORD_EXCLUDED)
            reasons.append(Flag.KEYWORD_EXCLUDED.value)

    return not reasons


def run_pipeline(
    jobs: list[Job],
    criteria: Criteria,
    *,
    as_of: datetime | None = None,
) -> PipelineResult:
    """Annotate, filter, dedupe, rank, and limit jobs deterministically."""
    now = _ensure_utc(as_of)
    working = copy.deepcopy(jobs)
    kept: list[Job] = []
    excluded: list[Job] = []
    for job in working:
        if _annotate_and_filter(job, criteria, now):
            kept.append(job)
        else:
            excluded.append(job)

    kept.sort(key=lambda job: _rank_key(job, criteria))
    unique: list[Job] = []
    duplicates: list[Job] = []
    seen: dict[str, Job] = {}
    for job in kept:
        key = _dedupe_key(job)
        winner = seen.get(key)
        if winner is not None:
            job.duplicate_of = winner.id
            add_flag(job, Flag.DUPLICATE_OF)
            duplicates.append(job)
        else:
            seen[key] = job
            unique.append(job)

    shortlisted = unique[: criteria.limit]
    for job in unique[criteria.limit :]:
        add_flag(job, Flag.LIMIT_EXCEEDED)
        excluded.append(job)

    excluded.sort(key=lambda job: job.id)
    duplicates.sort(key=lambda job: job.id)
    stats = {
        "total": len(working),
        "shortlisted": len(shortlisted),
        "excluded": len(excluded),
        "duplicates": len(duplicates),
    }
    return PipelineResult(
        as_of=now.isoformat().replace("+00:00", "Z"),
        jobs=shortlisted,
        excluded=excluded,
        duplicates=duplicates,
        stats=stats,
    )
