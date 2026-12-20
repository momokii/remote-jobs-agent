"""Dry-run JSON/Markdown shortlist and application review packet rendering.

No function here submits an application, creates an account, or invents an answer.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from remote_jobs_agent.models import Criteria, FetchResult, PipelineResult
from remote_jobs_agent.pipeline import normalize_text

SOURCE_CAVEATS: dict[str, list[str]] = {
    "freehire": [
        "Freehire public API hides original employer links: apply_url is a freehire.me "
        "redirect (aggregator_redirect); original url/source_url require a paid plan. "
        "Never crawl /api/v1/go/ (disallowed by robots.txt).",
        "Freehire aggregates third-party listings and does not guarantee a listing is "
        "still open or truly remote. This pipeline requests source_type=ats and "
        "work_mode=remote, but each candidate must be verified at the ATS.",
        "Freshness uses open_within_days plus a local age check; source-restated "
        "posted_at dates can be fake freshness (see the fake_freshness flag).",
    ],
    "zeroghostjobs": [
        "zeroghostjobs is a small pilot watchlist (jobs.json) and is not a sole source "
        "of truth; its feed may list only a subset of matched jobs.",
        "Remote selection is noisy: Ashby isRemote can be true for Hybrid roles; verify "
        "workplaceType and location at the ATS.",
        "Greenhouse age_days may be computed from updated_at rather than "
        "first_published; treat age as weak and verify freshness at the ATS.",
    ],
}
DRY_RUN_CAVEAT = (
    "No application was submitted, no account was created, no CAPTCHA/OTP was bypassed, "
    "and no answers were invented. Dry-run only: verify every listing at the ATS."
)
PROFILE_FIELD_LABELS: dict[str, str] = {
    "full_name": "Full name",
    "email": "Email",
    "phone": "Phone",
    "location": "Location",
    "timezone": "Timezone",
    "resume_path": "CV/resume path",
    "work_authorization": "Work authorization",
    "salary_expectation": "Salary expectation",
    "earliest_start_date": "Earliest start date",
    "links": "Links / portfolio URLs",
    "portfolio_url": "Portfolio/LinkedIn URL",
    "standard_answers": "Standard application answers",
}
_UNIVERSAL_MISSING = (
    "Job liveness and current application form questions (must be verified at the ATS)",
    "ATS account/session if the form requires one (user-managed; V0 never creates accounts)",
    "Legal attestations, privacy/retention consent, and CAPTCHA/OTP (user must handle personally)",
    "Explicit user approval before any future submission (V0 has no submit path)",
)
_SAFE_JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def build_shortlist_payload(
    fetch: FetchResult,
    pipeline_result: PipelineResult,
    criteria: Criteria,
) -> dict[str, Any]:
    """Build the JSON-serializable shortlist payload with caveats and provenance."""
    caveats = [*list(SOURCE_CAVEATS.get(fetch.source, [])), DRY_RUN_CAVEAT]
    jobs: list[dict[str, Any]] = []
    for rank, job in enumerate(pipeline_result.jobs, start=1):
        item = job.to_dict()
        item["rank"] = rank
        jobs.append(item)
    return {
        "schema_version": 1,
        "dry_run": True,
        "source": fetch.source,
        "generated_at": pipeline_result.as_of,
        "criteria": criteria.to_dict(),
        "query": fetch.query,
        "source_meta": fetch.meta,
        "rate_limit": fetch.rate_limit,
        "warnings": list(fetch.warnings),
        "caveats": caveats,
        "stats": dict(pipeline_result.stats),
        "jobs": jobs,
        "excluded": [job.to_dict() for job in pipeline_result.excluded],
        "duplicates": [job.to_dict() for job in pipeline_result.duplicates],
    }


def _escape_md_cell(value: Any) -> str:
    if value is None:
        return "—"
    if isinstance(value, bool):
        text = "yes" if value else "no"
    elif isinstance(value, (list, tuple)):
        text = ", ".join(str(item) for item in value) if value else "—"
    elif isinstance(value, dict):
        text = json.dumps(value, sort_keys=True) if value else "—"
    else:
        text = str(value)
    text = text.replace("\\", "\\\\").replace("|", "\\|")
    text = text.replace("\r", " ").replace("\n", " ").strip()
    return text or "—"


def _format_salary(salary: Any) -> str:
    if not isinstance(salary, dict) or not salary:
        return "not provided"
    low = salary.get("min")
    high = salary.get("max")
    currency = salary.get("currency") or ""
    period = salary.get("period") or ""
    parts: list[str] = []
    if low is not None or high is not None:
        parts.append(f"{low if low is not None else '?'}–{high if high is not None else '?'}")
    if currency:
        parts.append(str(currency))
    text = " ".join(parts)
    if period:
        text = f"{text} per {period}" if text else str(period)
    return text or "not provided"


def render_shortlist_markdown(payload: Mapping[str, Any]) -> str:
    """Render a human-readable shortlist with caveats and excluded reasons."""
    lines: list[str] = [
        "# Remote Jobs Shortlist (Dry-Run)",
        "",
        f"**Source:** {payload.get('source', 'unknown')}",
        f"**Generated:** {payload.get('generated_at', 'unknown')}",
        "**Dry-run:** true — nothing was submitted; verify every listing at the ATS.",
        "",
    ]

    query = payload.get("query") or {}
    params = query.get("params") if isinstance(query, dict) else None
    if params:
        lines.extend(
            [
                "## Query",
                "",
                "```json",
                json.dumps(params, indent=2, sort_keys=True),
                "```",
                "",
            ]
        )

    stats = payload.get("stats") or {}
    if isinstance(stats, dict):
        lines.extend(
            [
                "## Summary",
                "",
                f"- Total fetched: {stats.get('total', 0)}",
                f"- Shortlisted: {stats.get('shortlisted', 0)}",
                f"- Excluded: {stats.get('excluded', 0)}",
                f"- Duplicates: {stats.get('duplicates', 0)}",
                "",
            ]
        )

    warnings = payload.get("warnings") or []
    if warnings:
        lines.extend(["## Warnings", ""])
        lines.extend(f"- {warning}" for warning in warnings)
        lines.append("")

    caveats = payload.get("caveats") or []
    if caveats:
        lines.extend(["## Caveats", ""])
        lines.extend(f"- {caveat}" for caveat in caveats)
        lines.append("")

    jobs = payload.get("jobs") or []
    lines.extend(["## Shortlist", ""])
    if jobs:
        lines.extend(
            [
                (
                    "| # | ID | Title | Company | Location | Age (days) | Remote | Link | "
                    "Flags | Apply URL |"
                ),
                "|---|---|---|---|---|---|---|---|---|---|",
            ]
        )
        for job in jobs:
            row = [
                job.get("rank", ""),
                job.get("id", ""),
                job.get("title", ""),
                job.get("company", ""),
                job.get("location", ""),
                job.get("age_days", "unknown"),
                job.get("remote_confidence", "unknown"),
                job.get("link_kind", "unknown"),
                job.get("flags") or [],
                job.get("apply_url") or job.get("url"),
            ]
            lines.append("| " + " | ".join(_escape_md_cell(cell) for cell in row) + " |")
    else:
        lines.append("No jobs matched the current criteria.")
    lines.append("")

    excluded = payload.get("excluded") or []
    if excluded:
        lines.extend(
            [
                f"## Excluded ({len(excluded)})",
                "",
                "| ID | Title | Company | Flags |",
                "|---|---|---|---|",
            ]
        )
        for job in excluded:
            row = [
                job.get("id", ""),
                job.get("title", ""),
                job.get("company", ""),
                job.get("flags") or [],
            ]
            lines.append("| " + " | ".join(_escape_md_cell(cell) for cell in row) + " |")
        lines.append("")

    duplicates = payload.get("duplicates") or []
    if duplicates:
        lines.extend(
            [
                f"## Duplicates ({len(duplicates)})",
                "",
                "| ID | Duplicate of | Title | Company |",
                "|---|---|---|---|",
            ]
        )
        for job in duplicates:
            row = [
                job.get("id", ""),
                job.get("duplicate_of", ""),
                job.get("title", ""),
                job.get("company", ""),
            ]
            lines.append("| " + " | ".join(_escape_md_cell(cell) for cell in row) + " |")
        lines.append("")

    lines.extend(
        [
            "## Verify before applying",
            "",
            "- [ ] Open the apply/ATS link and confirm the posting is still open.",
            "- [ ] Confirm remote/workplaceType and location eligibility at the ATS.",
            "- [ ] Confirm salary, seniority, and posting date at the ATS.",
            "- [ ] Review the draft packet and complete all missing user inputs yourself.",
            "",
            "No application was submitted; no account was created; no CAPTCHA/OTP was bypassed.",
            "",
        ]
    )
    return "\n".join(lines)


def write_shortlist(
    out_dir: str | Path,
    fetch: FetchResult,
    pipeline_result: PipelineResult,
    criteria: Criteria,
) -> tuple[Path, Path, dict[str, Any]]:
    """Write shortlist.json and shortlist.md to out_dir; return paths and payload."""
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    payload = build_shortlist_payload(fetch, pipeline_result, criteria)
    json_path = out_path / "shortlist.json"
    md_path = out_path / "shortlist.md"
    json_path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    md_path.write_text(render_shortlist_markdown(payload), encoding="utf-8")
    return json_path, md_path, payload


def _is_missing(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, dict)):
        return len(value) == 0
    return False


def _format_profile_value(value: Any) -> str:
    if isinstance(value, (dict, list, tuple)):
        return json.dumps(value, sort_keys=True, ensure_ascii=False)
    return str(value)


def _missing_profile_labels(profile: Mapping[str, Any] | None) -> list[str]:
    profile_dict = profile if isinstance(profile, Mapping) else {}
    return [
        label for key, label in PROFILE_FIELD_LABELS.items() if _is_missing(profile_dict.get(key))
    ]


def render_draft_packet(
    job: Mapping[str, Any],
    criteria: Mapping[str, Any],
    profile: Mapping[str, Any] | None,
    *,
    caveats: list[str] | None = None,
    generated_at: str | None = None,
) -> str:
    """Render a review-only draft packet; never submits or invents answers."""
    source = str(job.get("source") or "unknown")
    caveat_list = list(caveats) if caveats is not None else list(SOURCE_CAVEATS.get(source, []))
    title = str(job.get("title") or "Unknown title")
    company = str(job.get("company") or "Unknown company")
    profile_dict = profile if isinstance(profile, Mapping) else None
    age_value = job.get("age_days")
    age_display = age_value if age_value is not None else "unknown"
    apply_display = job.get("apply_url") or job.get("url") or "not provided"

    lines: list[str] = [
        f"# Application Draft Packet — {title} @ {company}",
        "",
        "> **DRAFT FOR USER REVIEW ONLY — NOT SUBMITTED.**",
        f"> {DRY_RUN_CAVEAT}",
        "",
    ]
    if generated_at:
        lines.extend([f"**Generated:** {generated_at}", ""])

    lines.extend(
        [
            "## Job summary",
            "",
            f"- **Job ID:** `{job.get('id', '')}`",
            f"- **Source:** {source} (`{job.get('source_id', '')}`)",
            f"- **Title:** {title}",
            f"- **Company:** {company}",
            f"- **Location:** {job.get('location') or 'unknown'}",
            f"- **Remote confidence:** {job.get('remote_confidence', 'unknown')}",
            f"- **Link kind:** {job.get('link_kind', 'unknown')}",
            f"- **Apply URL:** {apply_display}",
            f"- **Original URL:** {job.get('url') or 'not provided'}",
            f"- **Posted at:** {job.get('posted_at') or 'unknown'}",
            f"- **Age (days):** {age_display}",
            f"- **Seniority:** {job.get('seniority') or 'unknown'}",
            f"- **Skills:** {', '.join(job.get('skills') or []) or 'not provided'}",
            f"- **Salary:** {_format_salary(job.get('salary'))}",
            f"- **Flags:** {', '.join(job.get('flags') or []) or 'none'}",
            f"- **Caveats:** {'; '.join(job.get('caveats') or []) or 'none'}",
            "",
        ]
    )

    lines.extend(["## Criteria match", ""])
    titles_any = [str(item) for item in criteria.get("titles_any", [])]
    title_norm = normalize_text(title)
    matched_titles = [phrase for phrase in titles_any if phrase in title_norm]
    job_skills = {normalize_text(str(skill)) for skill in job.get("skills") or []}
    wanted_skills = {
        normalize_text(str(item))
        for item in list(criteria.get("skills_any", [])) + list(criteria.get("skills_all", []))
    }
    matched_skills = sorted(job_skills & wanted_skills)
    lines.extend(
        [
            f"- **Titles any:** {', '.join(titles_any) or 'none'}",
            f"- **Matched title phrases:** {', '.join(matched_titles) or 'none'}",
            f"- **Skills any:** {', '.join(criteria.get('skills_any', [])) or 'none'}",
            f"- **Skills all:** {', '.join(criteria.get('skills_all', [])) or 'none'}",
            f"- **Matched skills:** {', '.join(matched_skills) or 'none'}",
            f"- **Seniority:** {', '.join(criteria.get('seniority', [])) or 'none'}",
            f"- **Max age (days):** {criteria.get('max_age_days', 'no limit')}",
            f"- **Excluded sources:** {', '.join(criteria.get('exclude_sources', [])) or 'none'}",
            f"- **Exclude agencies:** {criteria.get('exclude_agencies', False)}",
            "",
            "Local matching is deterministic; re-verify eligibility and requirements at the ATS.",
            "",
        ]
    )

    if caveat_list:
        lines.extend(["## Source caveats", ""])
        lines.extend(f"- {caveat}" for caveat in caveat_list)
        lines.append("")

    lines.extend(["## Candidate profile inputs", ""])
    if profile_dict is None:
        lines.extend(
            [
                "No candidate profile was provided. All fields below require user input.",
                "",
            ]
        )
    lines.extend(
        [
            "| Field | Status | Value |",
            "|---|---|---|",
        ]
    )
    for key, label in PROFILE_FIELD_LABELS.items():
        value = profile_dict.get(key) if profile_dict is not None else None
        if key in {"links", "portfolio_url"} and _is_missing(value):
            value = (
                profile_dict.get("links")
                if profile_dict is not None and key == "portfolio_url"
                else profile_dict.get("portfolio_url")
                if profile_dict is not None
                else None
            )
        if _is_missing(value):
            lines.append(f"| {_escape_md_cell(label)} | MISSING | MISSING — user input required |")
        else:
            lines.append(
                f"| {_escape_md_cell(label)} | provided | "
                f"{_escape_md_cell(_format_profile_value(value))} |"
            )
    lines.append("")
    consent = profile_dict.get("consent") if profile_dict is not None else None
    if consent is None:
        lines.extend(["**Consent flags:** not provided; user must review consent.", ""])
    else:
        lines.extend(
            [
                f"**Consent flags (profile-provided):** "
                f"`{_format_profile_value(consent)}`. Submission consent is not granted by V0.",
                "",
            ]
        )

    missing_labels = _missing_profile_labels(profile_dict)
    lines.extend(["## Missing user inputs", ""])
    for label in missing_labels:
        lines.append(f"- {label}")
    for item in _UNIVERSAL_MISSING:
        lines.append(f"- {item}")
    lines.append("")

    lines.extend(
        [
            "## Before any future submission (human checklist)",
            "",
            "- [ ] Verify the posting is still open at the ATS and matches the criteria.",
            "- [ ] Confirm remote/workplaceType, location, and work authorization eligibility.",
            "- [ ] Review CV/resume, contact data, salary expectations, and all answers yourself.",
            "- [ ] Complete legal attestations, privacy/retention consent, and CAPTCHA/OTP "
            "personally.",
            "- [ ] Explicitly approve any future submission in a separate approved workflow.",
            "",
            "## Explicit non-actions in V0",
            "",
            "- No application was submitted.",
            "- No ATS account was created or signed into.",
            "- No CAPTCHA or OTP was bypassed.",
            "- No answers were invented; missing fields stay marked MISSING.",
            "",
        ]
    )
    return "\n".join(lines)


def write_draft_packet(
    out_dir: str | Path,
    job: Mapping[str, Any],
    criteria: Mapping[str, Any],
    profile: Mapping[str, Any] | None,
    *,
    caveats: list[str] | None = None,
    generated_at: str | None = None,
) -> tuple[Path, str]:
    """Write draft-<job-id>.md under out_dir and return (path, content)."""
    job_id = job.get("id")
    if not isinstance(job_id, str) or not _SAFE_JOB_ID_RE.fullmatch(job_id):
        raise ValueError(f"invalid job id: {job_id!r}")
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    content = render_draft_packet(
        job,
        criteria,
        profile,
        caveats=caveats,
        generated_at=generated_at,
    )
    draft_path = out_path / f"draft-{job_id}.md"
    draft_path.write_text(content, encoding="utf-8")
    return draft_path, content
