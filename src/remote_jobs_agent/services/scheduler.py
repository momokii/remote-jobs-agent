"""Configured per-profile scheduler with DB lock anti-overlap."""

from __future__ import annotations

import json
import logging
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from remote_jobs_agent.services.delivery import DeliveryService
from remote_jobs_agent.services.profiles import ProfileService, validate_schedule_config
from remote_jobs_agent.services.scan import ScanService
from remote_jobs_agent.storage.db import Database

logger = logging.getLogger(__name__)
LOCK_TTL_SECONDS = 3600
GLOBAL_LOCK = "scheduler:global"


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _parse_time(value: str) -> time:
    hour, minute = value.split(":")
    return time(int(hour), int(minute))


def _local_candidate(day: date, tz: ZoneInfo, target: time) -> datetime:
    naive = datetime.combine(day, target)
    aware = naive.replace(tzinfo=tz, fold=0)
    return aware.astimezone(UTC)


def compute_next_run(schedule: dict[str, Any], now: datetime) -> datetime | None:
    normalized = validate_schedule_config(schedule)
    current = now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC).astimezone(UTC)
    mode = normalized["mode"]
    if mode == "manual" or not normalized.get("enabled", True):
        return None
    if mode == "interval":
        return current + timedelta(minutes=normalized["interval_minutes"])
    tz = ZoneInfo(normalized["timezone"])
    target = _parse_time(normalized["time"])
    local_now = current.astimezone(tz)
    if mode == "daily":
        for day_offset in range(0, 4):
            day = local_now.date() + timedelta(days=day_offset)
            candidate = _local_candidate(day, tz, target)
            if candidate > current:
                return candidate
        return None
    weekday = normalized["weekday"]
    days_ahead = (weekday - local_now.weekday()) % 7
    for week_offset in range(0, 3):
        day = local_now.date() + timedelta(days=days_ahead + 7 * week_offset)
        candidate = _local_candidate(day, tz, target)
        if candidate > current:
            return candidate
    return None


@dataclass(frozen=True)
class ScheduleState:
    profile_id: str
    account_id: str
    next_run_at: str | None
    last_scheduled_at: str | None
    last_run_id: str | None
    last_status: str | None
    updated_at: str


@dataclass(frozen=True)
class SchedulerTickResult:
    processed_profile_ids: list[str]
    skipped_locked: bool = False
    errors: list[str] = field(default_factory=list)


class SchedulerService:
    def __init__(
        self,
        db: Database,
        profiles: ProfileService,
        scan: ScanService,
        delivery: DeliveryService,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.db = db
        self.profiles = profiles
        self.scan = scan
        self.delivery = delivery
        self.clock = clock or _now

    def _acquire_global_lock(self, now: datetime) -> str | None:
        owner = str(uuid.uuid4())
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT owner_id, expires_at FROM scheduler_locks WHERE lock_name = ?",
                (GLOBAL_LOCK,),
            ).fetchone()
            if row is not None and _parse_iso(row["expires_at"]) > now:  # type: ignore[operator]
                return None
            conn.execute(
                "INSERT INTO scheduler_locks(lock_name, owner_id, acquired_at, expires_at) "
                "VALUES (?, ?, ?, ?) ON CONFLICT(lock_name) DO UPDATE SET "
                "owner_id = excluded.owner_id, acquired_at = excluded.acquired_at, "
                "expires_at = excluded.expires_at",
                (GLOBAL_LOCK, owner, _iso(now), _iso(now + timedelta(seconds=LOCK_TTL_SECONDS))),
            )
        return owner

    def _renew_global_lock(self, owner: str, now: datetime | None = None) -> bool:
        current = now or self.clock()
        with self.db.transaction(immediate=True) as conn:
            result = conn.execute(
                "UPDATE scheduler_locks SET expires_at = ? WHERE lock_name = ? AND owner_id = ?",
                (_iso(current + timedelta(seconds=LOCK_TTL_SECONDS)), GLOBAL_LOCK, owner),
            )
            return result.rowcount > 0

    def _release_global_lock(self, owner: str) -> None:
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "DELETE FROM scheduler_locks WHERE lock_name = ? AND owner_id = ?",
                (GLOBAL_LOCK, owner),
            )

    def _upsert_state(
        self,
        conn: Any,
        *,
        profile_id: str,
        account_id: str,
        next_run_at: str | None,
        last_scheduled_at: str | None = None,
        last_run_id: str | None = None,
        last_status: str | None = None,
        updated_at: str,
        overwrite_last: bool = False,
    ) -> None:
        existing = conn.execute(
            "SELECT * FROM schedule_state WHERE profile_id = ?", (profile_id,)
        ).fetchone()
        if existing is None:
            conn.execute(
                "INSERT INTO schedule_state(profile_id, account_id, next_run_at, "
                "last_scheduled_at, last_run_id, last_status, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    profile_id,
                    account_id,
                    next_run_at,
                    last_scheduled_at,
                    last_run_id,
                    last_status,
                    updated_at,
                ),
            )
            return
        if overwrite_last:
            conn.execute(
                "UPDATE schedule_state SET next_run_at = ?, last_scheduled_at = ?, "
                "last_run_id = ?, last_status = ?, updated_at = ? WHERE profile_id = ?",
                (
                    next_run_at,
                    last_scheduled_at,
                    last_run_id,
                    last_status,
                    updated_at,
                    profile_id,
                ),
            )
        else:
            conn.execute(
                "UPDATE schedule_state SET next_run_at = ?, updated_at = ? WHERE profile_id = ?",
                (next_run_at, updated_at, profile_id),
            )

    def ensure_schedule_state(
        self, account_id: str, profile_id: str, *, now: datetime | None = None
    ) -> ScheduleState:
        current = now or self.clock()
        profile = self.profiles.get_profile(account_id, profile_id)
        next_run = compute_next_run(profile.schedule, current)
        with self.db.transaction(immediate=True) as conn:
            self._upsert_state(
                conn,
                profile_id=profile_id,
                account_id=account_id,
                next_run_at=_iso(next_run) if next_run else None,
                updated_at=_iso(current),
            )
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM schedule_state WHERE profile_id = ?", (profile_id,)
            ).fetchone()
        return ScheduleState(
            profile_id=row["profile_id"],
            account_id=row["account_id"],
            next_run_at=row["next_run_at"],
            last_scheduled_at=row["last_scheduled_at"],
            last_run_id=row["last_run_id"],
            last_status=row["last_status"],
            updated_at=row["updated_at"],
        )

    def next_run_at(
        self, account_id: str, profile_id: str, *, now: datetime | None = None
    ) -> str | None:
        profile = self.profiles.get_profile(account_id, profile_id)
        next_run = compute_next_run(profile.schedule, now or self.clock())
        return _iso(next_run) if next_run else None

    def pause_profile(self, account_id: str, profile_id: str) -> None:
        profile = self.profiles.get_profile(account_id, profile_id)
        schedule = dict(profile.schedule)
        if schedule.get("mode") == "manual":
            return
        schedule["enabled"] = False
        self.profiles.set_schedule(account_id, profile_id, schedule)
        current = self.clock()
        with self.db.transaction(immediate=True) as conn:
            self._upsert_state(
                conn,
                profile_id=profile_id,
                account_id=account_id,
                next_run_at=None,
                updated_at=_iso(current),
            )

    def run_due_scans(self, *, now: datetime | None = None, limit: int = 20) -> SchedulerTickResult:
        current = now or self.clock()
        owner = self._acquire_global_lock(current)
        if owner is None:
            return SchedulerTickResult(processed_profile_ids=[], skipped_locked=True)
        processed: list[str] = []
        errors: list[str] = []
        try:
            current_iso = _iso(current)
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    "UPDATE schedule_state SET next_run_at = NULL, updated_at = ? "
                    "WHERE next_run_at IS NOT NULL AND account_id IN ("
                    "SELECT id FROM accounts WHERE disabled_at IS NOT NULL)",
                    (current_iso,),
                )
                profiles = conn.execute(
                    "SELECT p.*, ss.next_run_at AS state_next_run_at, "
                    "ss.updated_at AS state_updated_at "
                    "FROM profiles p JOIN accounts a ON a.id = p.account_id "
                    "LEFT JOIN schedule_state ss ON ss.profile_id = p.id "
                    "WHERE p.archived_at IS NULL AND a.disabled_at IS NULL "
                    "ORDER BY p.account_id, p.id"
                ).fetchall()
            for row in profiles:
                schedule = validate_schedule_config(json.loads(row["schedule_json"]))
                desired_next = compute_next_run(schedule, current)
                should_initialize = (
                    row["state_next_run_at"] is None and desired_next is not None
                ) or (
                    row["state_updated_at"] is not None
                    and row["updated_at"] > row["state_updated_at"]
                )
                if should_initialize or row["state_updated_at"] is None:
                    with self.db.transaction(immediate=True) as conn:
                        self._upsert_state(
                            conn,
                            profile_id=row["id"],
                            account_id=row["account_id"],
                            next_run_at=_iso(desired_next) if desired_next else None,
                            updated_at=current_iso,
                        )
            with self.db.connect() as conn:
                due_rows = conn.execute(
                    "SELECT p.id, p.account_id, p.schedule_json FROM profiles p "
                    "JOIN accounts a ON a.id = p.account_id "
                    "JOIN schedule_state ss ON ss.profile_id = p.id "
                    "WHERE p.archived_at IS NULL AND a.disabled_at IS NULL "
                    "AND ss.next_run_at IS NOT NULL "
                    "AND ss.next_run_at <= ? ORDER BY ss.next_run_at, p.id LIMIT ?",
                    (current_iso, max(1, limit)),
                ).fetchall()
            for due in due_rows:
                profile_id = due["id"]
                account_id = due["account_id"]
                schedule = validate_schedule_config(json.loads(due["schedule_json"]))
                next_run = compute_next_run(schedule, current)
                try:
                    if not self._renew_global_lock(owner):
                        logger.warning(
                            "scheduler lock lost before profile %s; stopping tick", profile_id
                        )
                        break
                    result = self.scan.start_scan(
                        account_id,
                        profile_ids=[profile_id],
                        trigger="schedule",
                        now=current,
                    )
                    try:
                        if result.status in {"succeeded", "partial"}:
                            self.delivery.on_scan_finished(
                                account_id,
                                profile_id,
                                result.run_id,
                                trigger="schedule",
                                now=current,
                            )
                    except Exception:
                        logger.warning("delivery enqueue failed for profile %s", profile_id)
                    run_id: str | None = result.run_id
                    status = result.status
                except Exception:
                    logger.exception("scheduled scan failed for profile %s", profile_id)
                    run_id = None
                    status = "failed"
                    errors.append(profile_id)
                with self.db.transaction(immediate=True) as conn:
                    self._upsert_state(
                        conn,
                        profile_id=profile_id,
                        account_id=account_id,
                        next_run_at=_iso(next_run) if next_run else None,
                        last_scheduled_at=current_iso,
                        last_run_id=run_id,
                        last_status=status
                        if status in {"succeeded", "partial", "failed"}
                        else "failed",
                        updated_at=current_iso,
                        overwrite_last=True,
                    )
                processed.append(profile_id)
        finally:
            self._release_global_lock(owner)
        return SchedulerTickResult(processed_profile_ids=processed, errors=errors)
