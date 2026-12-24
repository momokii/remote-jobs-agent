"""Presentation helpers for the Dispatch Desk review flow.

Keeps the user-facing language for pipeline flags and the end-to-end review
route in one place so templates, routes, and documentation stay aligned.
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from markupsafe import Markup

from remote_jobs_agent.models import Flag


@dataclass(frozen=True)
class FlagPresentation:
    label_key: str
    help_key: str


FLAG_PRESENTATION: dict[str, FlagPresentation] = {
    Flag.AGE_UNKNOWN.value: FlagPresentation(
        "review.flag.age_unknown.label", "review.flag.age_unknown.help"
    ),
    Flag.AGE_EXCEEDS_LIMIT.value: FlagPresentation(
        "review.flag.age_exceeds_limit.label", "review.flag.age_exceeds_limit.help"
    ),
    Flag.AGE_WEAK.value: FlagPresentation(
        "review.flag.age_weak.label", "review.flag.age_weak.help"
    ),
    Flag.FAKE_FRESHNESS.value: FlagPresentation(
        "review.flag.fake_freshness.label", "review.flag.fake_freshness.help"
    ),
    Flag.REMOTE_WEAK.value: FlagPresentation(
        "review.flag.remote_weak.label", "review.flag.remote_weak.help"
    ),
    Flag.REMOTE_UNKNOWN.value: FlagPresentation(
        "review.flag.remote_unknown.label", "review.flag.remote_unknown.help"
    ),
    Flag.NON_REMOTE.value: FlagPresentation(
        "review.flag.non_remote.label", "review.flag.non_remote.help"
    ),
    Flag.SOURCE_NOT_ATS.value: FlagPresentation(
        "review.flag.source_not_ats.label", "review.flag.source_not_ats.help"
    ),
    Flag.SOURCE_EXCLUDED.value: FlagPresentation(
        "review.flag.source_excluded.label", "review.flag.source_excluded.help"
    ),
    Flag.AGGREGATOR_REDIRECT.value: FlagPresentation(
        "review.flag.aggregator_redirect.label", "review.flag.aggregator_redirect.help"
    ),
    Flag.LINK_UNKNOWN.value: FlagPresentation(
        "review.flag.link_unknown.label", "review.flag.link_unknown.help"
    ),
    Flag.DUPLICATE_OF.value: FlagPresentation(
        "review.flag.duplicate_of.label", "review.flag.duplicate_of.help"
    ),
    Flag.TITLE_EXCLUDED.value: FlagPresentation(
        "review.flag.title_excluded.label", "review.flag.title_excluded.help"
    ),
    Flag.TITLE_NOT_MATCHED.value: FlagPresentation(
        "review.flag.title_not_matched.label", "review.flag.title_not_matched.help"
    ),
    Flag.SKILL_MISSING.value: FlagPresentation(
        "review.flag.skill_missing.label", "review.flag.skill_missing.help"
    ),
    Flag.SENIORITY_MISMATCH.value: FlagPresentation(
        "review.flag.seniority_mismatch.label", "review.flag.seniority_mismatch.help"
    ),
    Flag.SENIORITY_UNKNOWN.value: FlagPresentation(
        "review.flag.seniority_unknown.label", "review.flag.seniority_unknown.help"
    ),
    Flag.AGENCY_EXCLUDED.value: FlagPresentation(
        "review.flag.agency_excluded.label", "review.flag.agency_excluded.help"
    ),
    Flag.LOCATION_MISMATCH.value: FlagPresentation(
        "review.flag.location_mismatch.label", "review.flag.location_mismatch.help"
    ),
    Flag.LOCATION_UNKNOWN.value: FlagPresentation(
        "review.flag.location_unknown.label", "review.flag.location_unknown.help"
    ),
    Flag.CLOSED.value: FlagPresentation("review.flag.closed.label", "review.flag.closed.help"),
    Flag.LIMIT_EXCEEDED.value: FlagPresentation(
        "review.flag.limit_exceeded.label", "review.flag.limit_exceeded.help"
    ),
    Flag.SALARY_UNKNOWN.value: FlagPresentation(
        "review.flag.salary_unknown.label", "review.flag.salary_unknown.help"
    ),
    Flag.SALARY_BELOW_MIN.value: FlagPresentation(
        "review.flag.salary_below_min.label", "review.flag.salary_below_min.help"
    ),
    Flag.EMPLOYMENT_TYPE_MISMATCH.value: FlagPresentation(
        "review.flag.employment_type_mismatch.label",
        "review.flag.employment_type_mismatch.help",
    ),
    Flag.EMPLOYMENT_TYPE_UNKNOWN.value: FlagPresentation(
        "review.flag.employment_type_unknown.label",
        "review.flag.employment_type_unknown.help",
    ),
    Flag.COMPANY_EXCLUDED.value: FlagPresentation(
        "review.flag.company_excluded.label", "review.flag.company_excluded.help"
    ),
    Flag.KEYWORD_EXCLUDED.value: FlagPresentation(
        "review.flag.keyword_excluded.label", "review.flag.keyword_excluded.help"
    ),
}
FALLBACK_FLAG_PRESENTATION = FlagPresentation("review.flag.other.label", "review.flag.other.help")


def flag_info(flag: str) -> dict[str, str]:
    """Return presentation keys and raw code for one pipeline flag."""
    info = FLAG_PRESENTATION.get(flag, FALLBACK_FLAG_PRESENTATION)
    return {
        "code": flag,
        "label_key": info.label_key,
        "help_key": info.help_key,
    }


def present_flags(flags: Iterable[str]) -> list[dict[str, str]]:
    """Return presentation dictionaries in deterministic input order."""
    seen: set[str] = set()
    items: list[dict[str, str]] = []
    for flag in flags:
        if flag in seen:
            continue
        seen.add(flag)
        items.append(flag_info(flag))
    return items


@dataclass(frozen=True)
class FlowStep:
    id: str
    label_key: str
    hint_key: str


FLOW_STEPS: tuple[FlowStep, ...] = (
    FlowStep("profile", "flow.step.profile", "flow.step.profile.hint"),
    FlowStep("scan", "flow.step.scan", "flow.step.scan.hint"),
    FlowStep("triage", "flow.step.triage", "flow.step.triage.hint"),
    FlowStep("verify", "flow.step.verify", "flow.step.verify.hint"),
    FlowStep("track", "flow.step.track", "flow.step.track.hint"),
)


def _step_href(step_id: str, profile_id: str | None, *, job_id: str | None = None) -> str:
    if profile_id is None:
        if step_id == "profile":
            return "/profiles/new"
        return "/profiles"
    if step_id == "profile":
        return f"/profiles/{profile_id}"
    if step_id == "scan":
        return f"/profiles/{profile_id}#top-scan"
    if step_id == "triage":
        return f"/profiles/{profile_id}/inbox"
    if step_id == "verify":
        suffix = f"?job={job_id}" if job_id else ""
        return f"/profiles/{profile_id}/inbox{suffix}"
    if step_id == "track":
        return f"/profiles/{profile_id}/tracker"
    return "/"


def flow_context(
    current: str,
    profile_id: str | None = None,
    *,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Build the ordered desk route rendered by ``partials/flow_rail.html``."""
    ids = [step.id for step in FLOW_STEPS]
    if current not in ids:
        current = ids[0]
    current_index = ids.index(current)
    steps: list[dict[str, Any]] = []
    for index, step in enumerate(FLOW_STEPS):
        if index < current_index:
            state = "done"
        elif index == current_index:
            state = "current"
        else:
            state = "upcoming"
        steps.append(
            {
                "id": step.id,
                "number": index + 1,
                "label_key": step.label_key,
                "hint_key": step.hint_key,
                "state": state,
                "href": _step_href(step.id, profile_id, job_id=job_id),
            }
        )
    return {
        "flow_steps": steps,
        "flow_current": FLOW_STEPS[current_index],
        "flow_hint_key": FLOW_STEPS[current_index].hint_key,
    }


def collect_flags(flags_groups: Iterable[Iterable[str]]) -> list[str]:
    """Collect unique flag codes in deterministic order for page-level legends."""
    seen: set[str] = set()
    collected: list[str] = []
    for group in flags_groups:
        for flag in group:
            if flag not in seen:
                seen.add(flag)
                collected.append(flag)
    return collected


def dashboard_next_action(*, has_run: bool, match_count: int) -> dict[str, object]:
    """Choose the most useful primary action for a dashboard profile lane."""
    if not has_run:
        return {
            "kind": "scan",
            "label_key": "review.dashboard.next.first_scan",
            "hint_key": "review.dashboard.next.first_scan_hint",
        }
    if match_count > 0:
        return {
            "kind": "inbox",
            "label_key": "review.dashboard.next.review_matches",
            "count": match_count,
            "hint_key": "review.dashboard.next.review_matches_hint",
        }
    return {
        "kind": "profile",
        "label_key": "review.dashboard.next.adjust_criteria",
        "hint_key": "review.dashboard.next.adjust_criteria_hint",
    }


WARNING_TRANSLATIONS: dict[str, str] = {
    "request_budget_exceeded": "scan.warning.request_budget_exceeded",
    "freehire request budget exceeded for this run": "scan.warning.request_budget_exceeded",
    "freehire rate limited; retry later": "scan.warning.rate_limited",
    "freehire fetch failed": "scan.warning.freehire_failed",
    "zeroghostjobs fetch failed": "scan.warning.zeroghostjobs_failed",
    "llm_fallback": "scan.llm_fallback",
    "zeroghostjobs is a pilot watchlist; validate remote status and freshness at the ATS.": (
        "scan.warning.zeroghostjobs_pilot"
    ),
}
TRACKER_EVENT_TRANSLATIONS: dict[str, str] = {
    "status_changed": "tracker.event_type.status_changed",
    "draft_preview": "tracker.event_type.draft_preview",
}
MISSING_FIELD_TRANSLATIONS: dict[str, str] = {
    "Full name": "review.missing_field.full_name",
    "Email": "review.missing_field.email",
    "Phone": "review.missing_field.phone",
    "Location": "review.missing_field.location",
    "Timezone": "review.missing_field.timezone",
    "CV/resume path": "review.missing_field.resume_path",
    "Work authorization": "review.missing_field.work_authorization",
    "Salary expectation": "review.missing_field.salary_expectation",
    "Earliest start date": "review.missing_field.earliest_start_date",
    "Links / portfolio URLs": "review.missing_field.links",
    "Portfolio/LinkedIn URL": "review.missing_field.portfolio_url",
    "Standard application answers": "review.missing_field.standard_answers",
}


def warning_info(text: str) -> dict[str, str]:
    """Return a translation key for known warning codes, else the raw text."""
    key = WARNING_TRANSLATIONS.get(text)
    return {"raw": text, "key": key or ""}


def tracker_event_info(event_type: str) -> dict[str, str]:
    key = TRACKER_EVENT_TRANSLATIONS.get(event_type)
    return {"raw": event_type, "key": key or ""}


def missing_field_key(field: str) -> str:
    return MISSING_FIELD_TRANSLATIONS.get(field, "")


PROVENANCE_LABELS: dict[str, str] = {
    "company": "review.provenance.company",
    "title": "review.provenance.title",
    "location": "review.provenance.location",
    "ats": "review.provenance.ats",
    "age_days": "review.provenance.age_days",
    "apply_url": "review.provenance.apply_url",
    "work_mode": "review.provenance.work_mode",
    "source": "review.provenance.source",
    "source_type": "review.provenance.source_type",
    "reality": "review.provenance.reality",
    "countries": "review.provenance.countries",
    "regions": "review.provenance.regions",
    "enrichment": "review.provenance.enrichment",
    "employment_type": "review.provenance.employment_type",
    "company_type": "review.provenance.company_type",
    "closed_at": "review.provenance.closed_at",
}


def provenance_label(key: str) -> str:
    return PROVENANCE_LABELS.get(key, "")


ERROR_CODE_TRANSLATIONS: dict[str, str] = {
    "scan_incomplete": "scan.error_code.scan_incomplete",
    "request_budget_exceeded": "scan.error_code.request_budget_exceeded",
    "rate_limited": "scan.error_code.rate_limited",
    "fetch_exception": "scan.error_code.fetch_exception",
}


def error_code_info(code: str | None) -> dict[str, str]:
    raw = code or ""
    return {"raw": raw, "key": ERROR_CODE_TRANSLATIONS.get(raw, "")}


def _inline_markdown(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", escaped)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    return escaped


def render_markdown(text: str) -> Markup:
    """Render the small Markdown subset used by draft packets safely (escaped)."""
    lines = text.splitlines()
    blocks: list[str] = []
    paragraph: list[str] = []
    list_items: list[str] = []
    table_lines: list[str] = []

    def flush_paragraph() -> None:
        if paragraph:
            blocks.append("<p>" + _inline_markdown(" ".join(paragraph)) + "</p>")
            paragraph.clear()

    def flush_list() -> None:
        if list_items:
            blocks.append(
                "<ul>"
                + "".join(f"<li>{_inline_markdown(item)}</li>" for item in list_items)
                + "</ul>"
            )
            list_items.clear()

    def flush_table() -> None:
        if not table_lines:
            return
        rows = [
            [cell.strip() for cell in line.strip().strip("|").split("|")]
            for line in table_lines
            if not re.fullmatch(r"\s*\|?[\s:|-]+\|?\s*", line)
        ]
        table_lines.clear()
        if not rows:
            return
        header = "".join(f"<th>{_inline_markdown(cell)}</th>" for cell in rows[0])
        body = "".join(
            "<tr>" + "".join(f"<td>{_inline_markdown(cell)}</td>" for cell in row) + "</tr>"
            for row in rows[1:]
        )
        blocks.append(
            '<div class="table-wrap"><table><thead><tr>'
            + header
            + "</tr></thead><tbody>"
            + body
            + "</tbody></table></div>"
        )

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|"):
            flush_paragraph()
            flush_list()
            table_lines.append(stripped)
            continue
        flush_table()
        if not stripped:
            flush_paragraph()
            flush_list()
            continue
        if stripped.startswith("#"):
            flush_paragraph()
            flush_list()
            level = min(4, len(stripped) - len(stripped.lstrip("#")))
            blocks.append(
                f"<h{level + 1}>{_inline_markdown(stripped.lstrip('#').strip())}</h{level + 1}>"
            )
            continue
        if stripped.startswith(">"):
            flush_paragraph()
            flush_list()
            blocks.append(
                f"<blockquote>{_inline_markdown(stripped.lstrip('>').strip())}</blockquote>"
            )
            continue
        if stripped.startswith("- "):
            flush_paragraph()
            list_items.append(stripped[2:])
            continue
        flush_list()
        paragraph.append(stripped)
    flush_table()
    flush_paragraph()
    flush_list()
    return Markup("".join(blocks))
