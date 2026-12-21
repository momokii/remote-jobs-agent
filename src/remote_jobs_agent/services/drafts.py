"""Review-only draft packet service (deterministic + optional LLM suggestion)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from remote_jobs_agent.errors import NotFoundError, ValidationError
from remote_jobs_agent.report import PROFILE_FIELD_LABELS, render_draft_packet
from remote_jobs_agent.services.llm import AgentService
from remote_jobs_agent.services.llm.schemas import DraftSuggestion
from remote_jobs_agent.services.profiles import Profile, ProfileService
from remote_jobs_agent.services.scan import ScanService
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import VaultService


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class DraftResult:
    draft_id: str
    job_id: str
    generated_by: str
    review_required: bool
    content_markdown: str
    missing_inputs: list[str]
    warning: str | None = None


@dataclass(frozen=True)
class DraftMeta:
    id: str
    job_id: str
    generated_by: str
    review_required: bool
    created_at: str


def _missing_inputs(
    profile_data: dict[str, Any],
    suggestion: DraftSuggestion | None,
    *,
    has_resume: bool = False,
) -> list[str]:
    missing: list[str] = []
    for key, label in PROFILE_FIELD_LABELS.items():
        value = profile_data.get(key)
        if key in {"links", "portfolio_url"} and (
            value is None or (isinstance(value, (str, list, dict)) and len(value) == 0)
        ):
            value = profile_data.get("links") or profile_data.get("portfolio_url")
        empty = value is None or (isinstance(value, str) and not value.strip())
        if isinstance(value, (list, dict)):
            empty = len(value) == 0
        if key == "resume_path":
            empty = not has_resume
        if empty:
            missing.append(label)
    if suggestion is not None:
        missing.extend(item for item in suggestion.missing_inputs if item not in missing)
    return list(dict.fromkeys(missing))


def _format_ai_section(suggestion: DraftSuggestion) -> str:
    lines = [
        "",
        "## AI-generated suggestions — review required",
        "",
        "> These suggestions are advisory, labeled AI-generated, and must be reviewed before use. "
        "No application was submitted.",
        "",
    ]
    if suggestion.professional_summary:
        lines.extend(["### Professional summary", "", suggestion.professional_summary, ""])
    if suggestion.cover_letter:
        lines.extend(["### Cover letter", "", suggestion.cover_letter, ""])
    if suggestion.answer_suggestions:
        lines.extend(["### Suggested answers (non-sensitive only)", ""])
        for answer in suggestion.answer_suggestions:
            source = answer.source_answer_key or "none — review carefully"
            lines.append(f"- **{answer.question}** (source: {source}): {answer.suggestion}")
        lines.append("")
    if suggestion.missing_inputs:
        lines.extend(["### AI-flagged missing inputs", ""])
        lines.extend(f"- {item}" for item in suggestion.missing_inputs)
        lines.append("")
    return "\n".join(lines)


class DraftService:
    def __init__(
        self,
        db: Database,
        vault: VaultService,
        profiles: ProfileService,
        scan: ScanService,
        agent: AgentService | None = None,
    ) -> None:
        self.db = db
        self.vault = vault
        self.profiles = profiles
        self.scan = scan
        self.agent = agent

    def _matched_job(self, account_id: str, profile_id: str, job_id: str):
        for match in self.scan.latest_matches(account_id, profile_id):
            if match.job.id == job_id:
                return match.job
        raise NotFoundError("job not found")

    def _ensure_profile(self, account_id: str, profile_id: str) -> Profile:
        return self.profiles.get_profile(account_id, profile_id)

    def generate(
        self,
        account_id: str,
        profile_id: str,
        job_id: str,
        *,
        use_llm: bool = False,
    ) -> DraftResult:
        profile = self._ensure_profile(account_id, profile_id)
        job = self._matched_job(account_id, profile_id, job_id)
        has_resume = self.profiles.get_resume_info(account_id, profile_id) is not None
        draft_profile_data = dict(profile.profile_data)
        if has_resume:
            draft_profile_data["resume_path"] = "uploaded (encrypted locally)"
        generated_at = _now()
        content = render_draft_packet(
            job.to_dict(),
            profile.criteria.to_dict(),
            draft_profile_data,
            generated_at=generated_at,
        )
        generated_by = "deterministic"
        suggestion: DraftSuggestion | None = None
        warning: str | None = None
        if use_llm:
            if (
                self.agent is None
                or not profile.llm_settings.get("enabled")
                or not profile.llm_settings.get("allow_profile_data")
            ):
                warning = "review.draft.no_llm"
            else:
                try:
                    suggestion = self.agent.suggest_draft(account_id, profile_id, job=job)
                except Exception:
                    suggestion = None
                if suggestion is not None:
                    content = content + "\n" + _format_ai_section(suggestion)
                    generated_by = "llm"
                else:
                    warning = "review.draft.llm_unavailable"
        if len(content.encode("utf-8")) > 64 * 1024:
            raise ValidationError("draft content is too large")
        missing = _missing_inputs(profile.profile_data, suggestion, has_resume=has_resume)
        draft_id = str(uuid.uuid4())
        ciphertext = self.vault.encrypt_field(account_id, "draft.content", draft_id, content)
        created_at = _now()
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO draft_packets(id, account_id, profile_id, job_id, generated_by, "
                "review_required, content_ciphertext, warning_code, created_at) "
                "VALUES (?, ?, ?, ?, ?, 1, ?, ?, ?)",
                (
                    draft_id,
                    account_id,
                    profile_id,
                    job_id,
                    generated_by,
                    ciphertext,
                    warning,
                    created_at,
                ),
            )
            state = conn.execute(
                "SELECT status FROM profile_job_state WHERE profile_id = ? AND job_id = ?",
                (profile_id, job_id),
            ).fetchone()
            if state is None:
                conn.execute(
                    "INSERT INTO profile_job_state(profile_id, account_id, job_id, status, "
                    "unread, updated_at) VALUES (?, ?, ?, 'draft_preview', 0, ?)",
                    (profile_id, account_id, job_id, created_at),
                )
            elif state["status"] not in {"skipped", "user_reported_applied"}:
                conn.execute(
                    "UPDATE profile_job_state SET status = 'draft_preview', unread = 0, "
                    "updated_at = ? WHERE profile_id = ? AND job_id = ?",
                    (created_at, profile_id, job_id),
                )
            conn.execute(
                "INSERT INTO tracker_events(id, account_id, profile_id, job_id, event_type, "
                "status_before, status_after, metadata_json, created_at) "
                "VALUES (?, ?, ?, ?, 'draft_preview', ?, 'draft_preview', ?, ?)",
                (
                    str(uuid.uuid4()),
                    account_id,
                    profile_id,
                    job_id,
                    state["status"] if state is not None else "new",
                    json.dumps({"draft_id": draft_id, "generated_by": generated_by}),
                    created_at,
                ),
            )
        return DraftResult(
            draft_id=draft_id,
            job_id=job_id,
            generated_by=generated_by,
            review_required=True,
            content_markdown=content,
            missing_inputs=missing,
            warning=warning,
        )

    def get_draft(self, account_id: str, profile_id: str, draft_id: str) -> DraftResult:
        self._ensure_profile(account_id, profile_id)
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM draft_packets WHERE id = ? AND account_id = ? AND profile_id = ?",
                (draft_id, account_id, profile_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("draft not found")
        content = self.vault.decrypt_field(
            account_id, "draft.content", draft_id, row["content_ciphertext"]
        )
        profile = self._ensure_profile(account_id, profile_id)
        has_resume = self.profiles.get_resume_info(account_id, profile_id) is not None
        return DraftResult(
            draft_id=draft_id,
            job_id=row["job_id"],
            generated_by=row["generated_by"],
            review_required=bool(row["review_required"]),
            content_markdown=content,
            missing_inputs=_missing_inputs(profile.profile_data, None, has_resume=has_resume),
            warning=row["warning_code"],
        )

    def list_drafts(
        self, account_id: str, profile_id: str, job_id: str | None = None
    ) -> list[DraftMeta]:
        self._ensure_profile(account_id, profile_id)
        sql = (
            "SELECT id, job_id, generated_by, review_required, created_at FROM draft_packets "
            "WHERE account_id = ? AND profile_id = ?"
        )
        params: list[Any] = [account_id, profile_id]
        if job_id is not None:
            sql += " AND job_id = ?"
            params.append(job_id)
        sql += " ORDER BY created_at DESC, id DESC"
        with self.db.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [
            DraftMeta(
                id=row["id"],
                job_id=row["job_id"],
                generated_by=row["generated_by"],
                review_required=bool(row["review_required"]),
                created_at=row["created_at"],
            )
            for row in rows
        ]
