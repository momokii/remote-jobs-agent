"""Inbox, per-job state, and append-only tracker service."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from remote_jobs_agent.errors import NotFoundError, ValidationError
from remote_jobs_agent.models import Job
from remote_jobs_agent.services.scan import job_from_row
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.web.pagination import Page, PageQuery, build_page, clamp_page

STATUS_VALUES = (
    "new",
    "saved",
    "skipped",
    "needs_user_input",
    "draft_preview",
    "ready_for_manual_action",
    "user_reported_applied",
)
ACTION_TO_STATUS = {
    "save": "saved",
    "skip": "skipped",
    "needs_user_input": "needs_user_input",
    "ready_for_manual_action": "ready_for_manual_action",
    "user_reported_applied": "user_reported_applied",
}
SORT_FIELDS = {"rank", "age", "company", "title"}
FRESHNESS_VALUES = {"all", "fresh", "older", "unknown"}
LINK_KINDS = {"all", "direct_ats", "aggregator_redirect", "unknown"}


def _now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class InboxQuery:
    page_query: PageQuery
    status: str = "all"
    freshness: str = "all"
    link_kind: str = "all"
    q: str = ""
    sort: str = "rank"
    order: str = "asc"

    def validated(self) -> InboxQuery:
        if self.status not in {"all", *STATUS_VALUES}:
            raise ValidationError("status filter is invalid")
        if self.freshness not in FRESHNESS_VALUES:
            raise ValidationError("freshness filter is invalid")
        if self.link_kind not in LINK_KINDS:
            raise ValidationError("link_kind filter is invalid")
        if self.sort not in SORT_FIELDS:
            raise ValidationError("sort is invalid")
        if self.order not in {"asc", "desc"}:
            raise ValidationError("order is invalid")
        if len(self.q) > 100:
            raise ValidationError("search query is too long")
        return self


@dataclass(frozen=True)
class InboxItem:
    job: Job
    rank: int
    run_id: str
    flags: tuple[str, ...]
    matched_skills: tuple[str, ...]
    matched_titles: tuple[str, ...]
    llm_fit: str | None
    llm_relevance: int | None
    llm_summary: str | None
    status: str
    unread: bool


@dataclass(frozen=True)
class JobDetail:
    item: InboxItem
    notes: str | None = None


@dataclass(frozen=True)
class ProfileJobState:
    profile_id: str
    job_id: str
    status: str
    unread: bool
    updated_at: str


@dataclass(frozen=True)
class TrackerEvent:
    id: str
    event_type: str
    status_before: str | None
    status_after: str | None
    job_id: str | None
    job_title: str | None
    job_company: str | None
    created_at: str
    metadata: dict[str, Any]


class InboxService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def _ensure_profile(self, account_id: str, profile_id: str) -> None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM profiles WHERE id = ? AND account_id = ?",
                (profile_id, account_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("profile not found")

    def _latest_run_id(self, account_id: str, profile_id: str) -> str | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT srp.run_id FROM scan_run_profiles srp "
                "JOIN scan_runs sr ON sr.id = srp.run_id "
                "WHERE srp.account_id = ? AND srp.profile_id = ? "
                "AND srp.status IN ('succeeded', 'partial') "
                "ORDER BY sr.started_at DESC, sr.id DESC LIMIT 1",
                (account_id, profile_id),
            ).fetchone()
        return None if row is None else row["run_id"]

    def _match_exists(self, account_id: str, profile_id: str, job_id: str) -> bool:
        run_id = self._latest_run_id(account_id, profile_id)
        if run_id is not None:
            with self.db.connect() as conn:
                row = conn.execute(
                    "SELECT 1 FROM profile_matches WHERE run_id = ? AND profile_id = ? "
                    "AND account_id = ? AND job_id = ?",
                    (run_id, profile_id, account_id, job_id),
                ).fetchone()
            if row is not None:
                return True
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM profile_job_state WHERE profile_id = ? AND account_id = ? "
                "AND job_id = ?",
                (profile_id, account_id, job_id),
            ).fetchone()
        return row is not None

    def get_inbox(self, account_id: str, profile_id: str, query: InboxQuery) -> Page[InboxItem]:
        self._ensure_profile(account_id, profile_id)
        query = query.validated()
        run_id = self._latest_run_id(account_id, profile_id)
        if run_id is None:
            return build_page([], 0, query.page_query)
        base_from = (
            "FROM profile_matches pm JOIN jobs j ON j.job_id = pm.job_id "
            "LEFT JOIN profile_job_state st ON st.profile_id = pm.profile_id "
            "AND st.job_id = pm.job_id "
            "WHERE pm.run_id = ? AND pm.profile_id = ? AND pm.account_id = ?"
        )
        params: list[Any] = [run_id, profile_id, account_id]
        conditions: list[str] = []
        computed_status = "COALESCE(st.status, 'new')"
        if query.status != "all":
            conditions.append(f"{computed_status} = ?")
            params.append(query.status)
        if query.freshness == "fresh":
            conditions.append("j.age_days IS NOT NULL AND j.age_days <= 7")
        elif query.freshness == "older":
            conditions.append("j.age_days IS NOT NULL AND j.age_days > 7")
        elif query.freshness == "unknown":
            conditions.append("j.age_days IS NULL")
        if query.link_kind != "all":
            conditions.append("j.link_kind = ?")
            params.append(query.link_kind)
        if query.q.strip():
            pattern = (
                "%"
                + query.q.strip()
                .lower()
                .replace("\\", "\\\\")
                .replace("%", "\\%")
                .replace("_", "\\_")
                + "%"
            )
            conditions.append(
                "(LOWER(j.title) LIKE ? ESCAPE '\\' OR LOWER(j.company) LIKE ? ESCAPE '\\')"
            )
            params.extend([pattern, pattern])
        where_extra = (" AND " + " AND ".join(conditions)) if conditions else ""
        direction = "DESC" if query.order == "desc" else "ASC"
        if query.sort == "rank":
            order_sql = f"pm.rank {direction}, pm.job_id ASC"
        elif query.sort == "age":
            order_sql = f"j.age_days IS NULL ASC, j.age_days {direction}, pm.job_id ASC"
        elif query.sort == "company":
            order_sql = f"LOWER(j.company) {direction}, pm.job_id ASC"
        else:
            order_sql = f"LOWER(j.title) {direction}, pm.job_id ASC"
        with self.db.connect() as conn:
            count_params = list(params)
            total = conn.execute(
                f"SELECT COUNT(*) AS count {base_from}{where_extra}", count_params
            ).fetchone()["count"]
            effective, _ = clamp_page(query.page_query, total)
            rows = conn.execute(
                "SELECT pm.rank, pm.flags_json, pm.matched_skills_json, pm.matched_titles_json, "
                "pm.llm_fit, pm.llm_relevance, pm.llm_summary, "
                f"{computed_status} AS state_status, COALESCE(st.unread, 1) AS state_unread, j.* "
                f"{base_from}{where_extra} ORDER BY {order_sql} LIMIT ? OFFSET ?",
                [
                    *params,
                    effective.per_page,
                    (effective.page - 1) * effective.per_page,
                ],
            ).fetchall()
        items = [self._row_to_item(row, run_id) for row in rows]
        return build_page(items, total, query.page_query)

    @staticmethod
    def _row_to_item(row: Any, run_id: str) -> InboxItem:
        return InboxItem(
            job=job_from_row(row),
            rank=row["rank"],
            run_id=run_id,
            flags=tuple(json.loads(row["flags_json"] or "[]")),
            matched_skills=tuple(json.loads(row["matched_skills_json"] or "[]")),
            matched_titles=tuple(json.loads(row["matched_titles_json"] or "[]")),
            llm_fit=row["llm_fit"],
            llm_relevance=row["llm_relevance"],
            llm_summary=row["llm_summary"],
            status=row["state_status"],
            unread=bool(row["state_unread"]),
        )

    def get_job_detail(self, account_id: str, profile_id: str, job_id: str) -> JobDetail:
        self._ensure_profile(account_id, profile_id)
        run_id = self._latest_run_id(account_id, profile_id)
        if run_id is None:
            raise NotFoundError("job not found")
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT pm.rank, pm.flags_json, pm.matched_skills_json, pm.matched_titles_json, "
                "pm.llm_fit, pm.llm_relevance, pm.llm_summary, "
                "COALESCE(st.status, 'new') AS state_status, "
                "COALESCE(st.unread, 1) AS state_unread, j.* "
                "FROM profile_matches pm JOIN jobs j ON j.job_id = pm.job_id "
                "LEFT JOIN profile_job_state st ON st.profile_id = pm.profile_id "
                "AND st.job_id = pm.job_id "
                "WHERE pm.run_id = ? AND pm.profile_id = ? AND pm.account_id = ? AND pm.job_id = ?",
                (run_id, profile_id, account_id, job_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("job not found")
        return JobDetail(item=self._row_to_item(row, run_id))

    def mark_viewed(self, account_id: str, profile_id: str, job_id: str) -> None:
        self._ensure_profile(account_id, profile_id)
        if not self._match_exists(account_id, profile_id, job_id):
            raise NotFoundError("job not found")
        now = _now()
        with self.db.transaction(immediate=True) as conn:
            existing = conn.execute(
                "SELECT status FROM profile_job_state WHERE profile_id = ? AND job_id = ?",
                (profile_id, job_id),
            ).fetchone()
            if existing is None:
                conn.execute(
                    "INSERT INTO profile_job_state(profile_id, account_id, job_id, status, "
                    "unread, updated_at) VALUES (?, ?, ?, 'new', 0, ?)",
                    (profile_id, account_id, job_id, now),
                )
            else:
                conn.execute(
                    "UPDATE profile_job_state SET unread = 0, updated_at = ? "
                    "WHERE profile_id = ? AND job_id = ?",
                    (now, profile_id, job_id),
                )

    def change_status(
        self,
        account_id: str,
        profile_id: str,
        job_id: str,
        *,
        action: str,
        confirm_applied: bool = False,
    ) -> ProfileJobState:
        self._ensure_profile(account_id, profile_id)
        if action not in ACTION_TO_STATUS:
            raise ValidationError("status action is invalid")
        new_status = ACTION_TO_STATUS[action]
        if not self._match_exists(account_id, profile_id, job_id):
            raise NotFoundError("job not found")
        now = _now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT status, unread, updated_at FROM profile_job_state "
                "WHERE profile_id = ? AND job_id = ?",
                (profile_id, job_id),
            ).fetchone()
            before = row["status"] if row is not None else "new"
            if row is not None and before == new_status:
                if action == "user_reported_applied" and not confirm_applied:
                    raise ValidationError("confirm_applied is required")
                return ProfileJobState(
                    profile_id=profile_id,
                    job_id=job_id,
                    status=new_status,
                    unread=False,
                    updated_at=row["updated_at"],
                )
            if action == "user_reported_applied":
                if not confirm_applied:
                    raise ValidationError("confirm_applied is required")
                if before not in {"saved", "draft_preview", "ready_for_manual_action"}:
                    raise ValidationError("application can only be recorded from an eligible state")
            conn.execute(
                "INSERT INTO profile_job_state(profile_id, account_id, job_id, status, unread, "
                "updated_at) VALUES (?, ?, ?, ?, 0, ?) "
                "ON CONFLICT(profile_id, job_id) DO UPDATE SET status = excluded.status, "
                "unread = 0, updated_at = excluded.updated_at",
                (profile_id, account_id, job_id, new_status, now),
            )
            conn.execute(
                "INSERT INTO tracker_events(id, account_id, profile_id, job_id, event_type, "
                "status_before, status_after, metadata_json, created_at) "
                "VALUES (?, ?, ?, ?, 'status_changed', ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    account_id,
                    profile_id,
                    job_id,
                    before,
                    new_status,
                    json.dumps({"action": action}),
                    now,
                ),
            )
        return ProfileJobState(
            profile_id=profile_id,
            job_id=job_id,
            status=new_status,
            unread=False,
            updated_at=now,
        )

    def unread_count(self, account_id: str, profile_id: str) -> int:
        self._ensure_profile(account_id, profile_id)
        run_id = self._latest_run_id(account_id, profile_id)
        if run_id is None:
            return 0
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS count FROM profile_matches pm "
                "LEFT JOIN profile_job_state st ON st.profile_id = pm.profile_id "
                "AND st.job_id = pm.job_id "
                "WHERE pm.run_id = ? AND pm.profile_id = ? AND pm.account_id = ? "
                "AND COALESCE(st.unread, 1) = 1",
                (run_id, profile_id, account_id),
            ).fetchone()
        return int(row["count"] or 0)

    def list_tracker_events(
        self,
        account_id: str,
        profile_id: str,
        *,
        page_query: PageQuery,
        status: str = "all",
    ) -> Page[TrackerEvent]:
        self._ensure_profile(account_id, profile_id)
        if status not in {"all", *STATUS_VALUES}:
            raise ValidationError("status filter is invalid")
        where = "WHERE te.account_id = ? AND te.profile_id = ?"
        params: list[Any] = [account_id, profile_id]
        if status != "all":
            where += " AND te.status_after = ?"
            params.append(status)
        with self.db.connect() as conn:
            total = conn.execute(
                f"SELECT COUNT(*) AS count FROM tracker_events te {where}", params
            ).fetchone()["count"]
            effective, _ = clamp_page(page_query, total)
            rows = conn.execute(
                "SELECT te.id, te.event_type, te.status_before, te.status_after, te.job_id, "
                "te.metadata_json, te.created_at, j.title AS job_title, j.company AS job_company "
                f"FROM tracker_events te LEFT JOIN jobs j ON j.job_id = te.job_id {where} "
                "ORDER BY te.created_at DESC, te.id DESC LIMIT ? OFFSET ?",
                [*params, effective.per_page, (effective.page - 1) * effective.per_page],
            ).fetchall()
        items = [
            TrackerEvent(
                id=row["id"],
                event_type=row["event_type"],
                status_before=row["status_before"],
                status_after=row["status_after"],
                job_id=row["job_id"],
                job_title=row["job_title"],
                job_company=row["job_company"],
                created_at=row["created_at"],
                metadata=json.loads(row["metadata_json"] or "{}"),
            )
            for row in rows
        ]
        return build_page(items, total, page_query)
