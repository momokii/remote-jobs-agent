"""Data inventory, consent, export, deletion, retention, and log redaction."""

from __future__ import annotations

import io
import json
import logging
import re
import shutil
import time
import uuid
import zipfile
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from remote_jobs_agent.auth import throttles
from remote_jobs_agent.errors import ConflictError, NotFoundError, RateLimitError, ValidationError
from remote_jobs_agent.services.delivery import DeliveryService
from remote_jobs_agent.services.profiles import ProfileService
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import VaultService

logger = logging.getLogger(__name__)
CONSENT_VERSION = "2026-12-19"
CONSENT_TYPES = (
    "terms",
    "profile_storage",
    "llm_profile_data",
    "llm_drafting",
    "email_delivery",
    "webhook_delivery",
)
DEFAULT_RETENTION: dict[str, int] = {
    "job_cache_days": 30,
    "llm_cache_days": 7,
    "digest_days": 30,
    "delivery_outbox_days": 30,
    "llm_usage_days": 90,
    "security_log_days": 90,
}
RETENTION_BOUNDS: dict[str, tuple[int, int]] = {
    "job_cache_days": (1, 365),
    "llm_cache_days": (0, 365),
    "digest_days": (1, 365),
    "delivery_outbox_days": (1, 365),
    "llm_usage_days": (1, 365),
    "security_log_days": (1, 365),
}
MAX_EXPORT_BYTES = 100 * 1024 * 1024
EXT_BY_CONTENT_TYPE = {
    "application/pdf": "pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "text/plain": "txt",
}


@dataclass(frozen=True)
class DataScope:
    id: str
    title_key: str
    description_key: str
    storage: tuple[str, ...]
    purpose_key: str
    retention_key: str
    exportable: bool
    deletable: bool
    sensitive: bool


DATA_INVENTORY: tuple[DataScope, ...] = (
    DataScope(
        id="account",
        title_key="privacy.inventory.scope.account",
        description_key="privacy.inventory.scope.account",
        storage=("accounts",),
        purpose_key="privacy.inventory.scope.account",
        retention_key="privacy.retention.until_deleted",
        exportable=True,
        deletable=True,
        sensitive=True,
    ),
    DataScope(
        id="sessions_security",
        title_key="privacy.inventory.scope.sessions_security",
        description_key="privacy.inventory.scope.sessions_security",
        storage=(
            "sessions",
            "pre_auth_sessions",
            "account_invites",
            "auth_throttles",
            "security_events",
        ),
        purpose_key="privacy.inventory.scope.sessions_security",
        retention_key="privacy.retention.sessions",
        exportable=False,
        deletable=True,
        sensitive=True,
    ),
    DataScope(
        id="vault",
        title_key="privacy.inventory.scope.vault",
        description_key="privacy.inventory.scope.vault",
        storage=("account_keys", "account_secrets", "vault_meta", ".master.key"),
        purpose_key="privacy.inventory.scope.vault",
        retention_key="privacy.retention.secrets",
        exportable=False,
        deletable=True,
        sensitive=True,
    ),
    DataScope(
        id="profiles",
        title_key="privacy.inventory.scope.profiles",
        description_key="privacy.inventory.scope.profiles",
        storage=(
            "profiles",
            "profile_resumes",
            "accounts/*/profiles/*/resumes/*.enc",
        ),
        purpose_key="privacy.inventory.scope.profiles",
        retention_key="privacy.retention.until_deleted",
        exportable=True,
        deletable=True,
        sensitive=True,
    ),
    DataScope(
        id="scan_data",
        title_key="privacy.inventory.scope.scan_data",
        description_key="privacy.inventory.scope.scan_data",
        storage=(
            "scan_runs",
            "scan_run_profiles",
            "scan_fetches",
            "jobs",
            "profile_matches",
            "source_query_cache",
        ),
        purpose_key="privacy.inventory.scope.scan_data",
        retention_key="privacy.retention.job_cache_days",
        exportable=True,
        deletable=True,
        sensitive=False,
    ),
    DataScope(
        id="llm",
        title_key="privacy.inventory.scope.llm",
        description_key="privacy.inventory.scope.llm",
        storage=("llm_usage", "llm_cache"),
        purpose_key="privacy.inventory.scope.llm",
        retention_key="privacy.retention.llm_cache_days",
        exportable=True,
        deletable=True,
        sensitive=True,
    ),
    DataScope(
        id="review_tracker",
        title_key="privacy.inventory.scope.review_tracker",
        description_key="privacy.inventory.scope.review_tracker",
        storage=("profile_job_state", "draft_packets", "tracker_events"),
        purpose_key="privacy.inventory.scope.review_tracker",
        retention_key="privacy.retention.until_deleted",
        exportable=True,
        deletable=True,
        sensitive=True,
    ),
    DataScope(
        id="scheduler_delivery",
        title_key="privacy.inventory.scope.scheduler_delivery",
        description_key="privacy.inventory.scope.scheduler_delivery",
        storage=(
            "schedule_state",
            "scheduler_locks",
            "delivery_channels",
            "digests",
            "delivery_outbox",
        ),
        purpose_key="privacy.inventory.scope.scheduler_delivery",
        retention_key="privacy.retention.digest_days",
        exportable=True,
        deletable=True,
        sensitive=True,
    ),
    DataScope(
        id="privacy",
        title_key="privacy.inventory.scope.privacy",
        description_key="privacy.inventory.scope.privacy",
        storage=("consent_records", "retention_settings"),
        purpose_key="privacy.inventory.scope.privacy",
        retention_key="privacy.retention.until_deleted",
        exportable=True,
        deletable=True,
        sensitive=False,
    ),
    DataScope(
        id="logs",
        title_key="privacy.inventory.scope.logs",
        description_key="privacy.inventory.scope.logs",
        storage=("journald (systemd) / stderr",),
        purpose_key="privacy.inventory.scope.logs",
        retention_key="privacy.retention.security_log_days",
        exportable=False,
        deletable=False,
        sensitive=False,
    ),
    DataScope(
        id="system",
        title_key="privacy.inventory.scope.system",
        description_key="privacy.inventory.scope.system",
        storage=("app_meta", "schema_migrations"),
        purpose_key="privacy.inventory.scope.system",
        retention_key="privacy.retention.until_deleted",
        exportable=False,
        deletable=False,
        sensitive=False,
    ),
)

EXPORT_EXCLUDED_TABLES = {
    "sessions",
    "pre_auth_sessions",
    "account_invites",
    "auth_throttles",
    "security_events",
    "account_keys",
    "account_secrets",
    "vault_meta",
    "source_query_cache",
    "llm_cache",
    "scheduler_locks",
}
EXPORT_EXCLUDED_COLUMNS = {"accounts.password_hash", "delivery_channels.config_ciphertext"}


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def get_data_inventory() -> list[DataScope]:
    return list(DATA_INVENTORY)


def validate_retention_settings(raw: Any) -> dict[str, int]:
    if not isinstance(raw, dict):
        raise ValidationError("retention settings must be an object")
    unknown = sorted(set(raw) - set(DEFAULT_RETENTION))
    if unknown:
        raise ValidationError(f"unknown retention field: {', '.join(unknown)}")
    result = dict(DEFAULT_RETENTION)
    for key, value in raw.items():
        low, high = RETENTION_BOUNDS[key]
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValidationError(f"{key} must be between {low} and {high}")
        result[key] = value
    return result


@dataclass(frozen=True)
class RetentionSettings:
    account_id: str
    values: dict[str, int]
    updated_at: str | None


@dataclass(frozen=True)
class ExportArchive:
    filename: str
    content_bytes: bytes
    manifest: dict[str, Any]


@dataclass(frozen=True)
class RetentionReport:
    counts: dict[str, int]


@dataclass(frozen=True)
class ConsentHistoryEntry:
    id: str
    consent_type: str
    profile_id: str | None
    profile_name: str | None
    version: str
    granted: bool
    event_at: str
    metadata: dict[str, Any]


class ConsentService:
    def __init__(
        self,
        db: Database,
        *,
        profiles: ProfileService | None = None,
        delivery: DeliveryService | None = None,
    ) -> None:
        self.db = db
        self.profiles = profiles
        self.delivery = delivery

    def status(self, account_id: str, profile_id: str | None = None) -> dict[str, bool]:
        with self.db.connect() as conn:
            account = conn.execute(
                "SELECT terms_consent_version FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
            if account is None:
                raise NotFoundError("account not found")
            profiles = conn.execute(
                "SELECT id, llm_settings_json, delivery_json, consent_version FROM profiles "
                "WHERE account_id = ? AND archived_at IS NULL",
                (account_id,),
            ).fetchall()
        if profile_id is not None:
            profiles = [row for row in profiles if row["id"] == profile_id]
        llm_enabled = False
        llm_profile = False
        llm_drafting = False
        email_delivery = False
        webhook_delivery = False
        for row in profiles:
            llm = json.loads(row["llm_settings_json"] or "{}")
            llm_enabled = llm_enabled or bool(llm.get("enabled"))
            llm_profile = llm_profile or bool(llm.get("enabled") and llm.get("allow_profile_data"))
            llm_drafting = llm_drafting or bool(llm.get("enabled"))
            delivery = json.loads(row["delivery_json"] or "{}")
            email_delivery = email_delivery or bool(delivery.get("email_enabled"))
            webhook_delivery = webhook_delivery or bool(delivery.get("webhook_enabled"))
        return {
            "terms": bool(account["terms_consent_version"]),
            "profile_storage": bool(profiles),
            "llm_profile_data": llm_profile,
            "llm_drafting": llm_drafting,
            "email_delivery": email_delivery,
            "webhook_delivery": webhook_delivery,
        }

    def record(
        self,
        account_id: str,
        consent_type: str,
        *,
        granted: bool,
        profile_id: str | None = None,
        version: str = CONSENT_VERSION,
        metadata: dict[str, Any] | None = None,
        now: datetime | None = None,
    ) -> None:
        if consent_type not in CONSENT_TYPES:
            raise ValidationError("invalid consent type")
        if not isinstance(granted, bool):
            raise ValidationError("granted must be a boolean")
        current = now or _now()
        timestamp = _iso(current)
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO consent_records(id, account_id, profile_id, consent_type, version, "
                "granted, event_at, metadata_json, recorded_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    str(uuid.uuid4()),
                    account_id,
                    profile_id,
                    consent_type,
                    version,
                    1 if granted else 0,
                    timestamp,
                    json.dumps(metadata or {}, ensure_ascii=False),
                    timestamp,
                ),
            )

    def history(self, account_id: str, *, limit: int = 25) -> list[ConsentHistoryEntry]:
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT cr.id, cr.consent_type, cr.profile_id, p.name AS profile_name, "
                "cr.version, cr.granted, cr.event_at, cr.metadata_json FROM consent_records cr "
                "LEFT JOIN profiles p ON p.id = cr.profile_id "
                "WHERE cr.account_id = ? ORDER BY cr.event_at DESC, cr.id DESC LIMIT ?",
                (account_id, max(1, min(100, limit))),
            ).fetchall()
        return [
            ConsentHistoryEntry(
                id=row["id"],
                consent_type=row["consent_type"],
                profile_id=row["profile_id"],
                profile_name=row["profile_name"],
                version=row["version"],
                granted=bool(row["granted"]),
                event_at=row["event_at"],
                metadata=json.loads(row["metadata_json"] or "{}"),
            )
            for row in rows
        ]

    def withdraw(
        self, account_id: str, consent_type: str, *, profile_id: str | None = None
    ) -> None:
        if consent_type not in CONSENT_TYPES:
            raise ValidationError("invalid consent type")
        if consent_type in {"terms", "profile_storage"}:
            raise ValidationError("delete profile or account to withdraw this consent")
        if self.profiles is None:
            raise ValidationError("profiles service unavailable")
        before = self.status(account_id, profile_id)
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id FROM profiles WHERE account_id = ? AND archived_at IS NULL",
                (account_id,),
            ).fetchall()
        ids = [row["id"] for row in rows]
        if profile_id is not None:
            if profile_id not in ids:
                raise NotFoundError("profile not found")
            ids = [profile_id]
        for pid in ids:
            profile = self.profiles.get_profile(account_id, pid)
            if consent_type in {"llm_profile_data", "llm_drafting"}:
                settings = dict(profile.llm_settings)
                settings["enabled"] = False
                settings["allow_profile_data"] = False
                settings["ranking_enabled"] = False
                self.profiles.set_llm_settings(account_id, pid, settings)
            elif consent_type == "email_delivery":
                delivery = dict(profile.delivery)
                delivery["email_enabled"] = False
                self.profiles.set_delivery(account_id, pid, delivery)
            elif consent_type == "webhook_delivery":
                delivery = dict(profile.delivery)
                delivery["webhook_enabled"] = False
                self.profiles.set_delivery(account_id, pid, delivery)
        if consent_type in {"email_delivery", "webhook_delivery"} and self.delivery is not None:
            kind = "email" if consent_type == "email_delivery" else "webhook"
            with suppress(NotFoundError):
                self.delivery.set_channel_enabled(account_id, kind, False)
        after = self.status(account_id, profile_id)
        recorded: set[str] = set()
        for changed_type in CONSENT_TYPES:
            if changed_type in {"terms", "profile_storage"}:
                continue
            if (changed_type == consent_type or before.get(changed_type)) and after.get(
                changed_type
            ) is False:
                self.record(account_id, changed_type, granted=False, profile_id=profile_id)
                recorded.add(changed_type)
        if consent_type not in recorded:
            self.record(account_id, consent_type, granted=False, profile_id=profile_id)


class ExportService:
    def __init__(
        self,
        db: Database,
        vault: VaultService,
        data_dir: str | Path,
        *,
        app_version: str = "0.1.0",
        clock: Callable[[], float] | None = None,
    ) -> None:
        self.db = db
        self.vault = vault
        self.data_dir = Path(data_dir)
        self.app_version = app_version
        self._clock = clock or time.monotonic
        self._last_export: dict[str, float] = {}

    def _safe_data_path(self, relative: str) -> Path | None:
        root = self.data_dir.resolve()
        candidate = (self.data_dir / relative).resolve()
        if candidate == root or root in candidate.parents:
            return candidate
        return None

    def export_account(self, account_id: str, *, now: datetime | None = None) -> ExportArchive:
        current = now or _now()
        now_ts = self._clock()
        last = self._last_export.get(account_id)
        if last is not None and now_ts - last < 10:
            raise RateLimitError("export rate limit reached", retry_after=10)
        self._last_export[account_id] = now_ts
        with self.db.connect() as conn:
            account = conn.execute(
                "SELECT id, email, display_name, role, locale, terms_consent_version, "
                "terms_consent_at, created_at, updated_at, disabled_at FROM accounts WHERE id = ?",
                (account_id,),
            ).fetchone()
            if account is None:
                raise NotFoundError("account not found")
            consents = conn.execute(
                "SELECT * FROM consent_records WHERE account_id = ? ORDER BY recorded_at",
                (account_id,),
            ).fetchall()
            retention = conn.execute(
                "SELECT * FROM retention_settings WHERE account_id = ?", (account_id,)
            ).fetchone()
            channels = conn.execute(
                "SELECT kind, enabled, updated_at FROM delivery_channels WHERE account_id = ?",
                (account_id,),
            ).fetchall()
            profiles = conn.execute(
                "SELECT * FROM profiles WHERE account_id = ? ORDER BY created_at, id",
                (account_id,),
            ).fetchall()
            resumes = conn.execute(
                "SELECT * FROM profile_resumes WHERE account_id = ? ORDER BY created_at",
                (account_id,),
            ).fetchall()
            drafts = conn.execute(
                "SELECT * FROM draft_packets WHERE account_id = ? ORDER BY created_at",
                (account_id,),
            ).fetchall()
            tracker_events = conn.execute(
                "SELECT * FROM tracker_events WHERE account_id = ? ORDER BY created_at",
                (account_id,),
            ).fetchall()
            job_state = conn.execute(
                "SELECT * FROM profile_job_state WHERE account_id = ? ORDER BY updated_at",
                (account_id,),
            ).fetchall()
            matches = conn.execute(
                "SELECT pm.*, j.title, j.company, j.location, j.link_kind, j.apply_url "
                "FROM profile_matches pm JOIN jobs j ON j.job_id = pm.job_id "
                "WHERE pm.account_id = ? ORDER BY pm.created_at, pm.rank",
                (account_id,),
            ).fetchall()
            digests = conn.execute(
                "SELECT * FROM digests WHERE account_id = ? ORDER BY created_at",
                (account_id,),
            ).fetchall()
            llm_usage = conn.execute(
                "SELECT * FROM llm_usage WHERE account_id = ? ORDER BY created_at",
                (account_id,),
            ).fetchall()
            scan_runs = conn.execute(
                "SELECT * FROM scan_runs WHERE account_id = ? ORDER BY created_at",
                (account_id,),
            ).fetchall()

        def _clean(value: Any) -> Any:
            if isinstance(value, bytes):
                return value.decode("utf-8", errors="replace")
            return value

        manifest = {
            "schema_version": 1,
            "exported_at": _iso(current),
            "account_id": account_id,
            "app_version": self.app_version,
            "inventory": [
                {
                    "id": scope.id,
                    "storage": list(scope.storage),
                    "exportable": scope.exportable,
                    "deletable": scope.deletable,
                    "sensitive": scope.sensitive,
                }
                for scope in DATA_INVENTORY
            ],
            "excluded": {
                "tables": sorted(EXPORT_EXCLUDED_TABLES),
                "columns": sorted(EXPORT_EXCLUDED_COLUMNS),
                "secrets": "not included",
            },
            "counts": {
                "profiles": len(profiles),
                "resumes": len(resumes),
                "drafts": len(drafts),
                "tracker_events": len(tracker_events),
                "matches": len(matches),
                "digests": len(digests),
                "llm_usage": len(llm_usage),
                "scan_runs": len(scan_runs),
            },
        }
        account_payload = {
            "account": dict(account),
            "consent_records": [dict(row) for row in consents],
            "retention_settings": dict(retention)
            if retention is not None
            else dict(DEFAULT_RETENTION),
            "delivery_channels": [
                {
                    "kind": row["kind"],
                    "enabled": bool(row["enabled"]),
                    "updated_at": row["updated_at"],
                }
                for row in channels
            ],
        }
        buffer = io.BytesIO()
        resumes_by_profile: dict[str, list[Any]] = {}
        for row in resumes:
            resumes_by_profile.setdefault(row["profile_id"], []).append(row)
        drafts_by_profile: dict[str, list[Any]] = {}
        for row in drafts:
            drafts_by_profile.setdefault(row["profile_id"], []).append(row)
        events_by_profile: dict[str, list[Any]] = {}
        for row in tracker_events:
            events_by_profile.setdefault(row["profile_id"], []).append(row)
        matches_by_profile: dict[str, list[Any]] = {}
        for row in matches:
            matches_by_profile.setdefault(row["profile_id"], []).append(row)
        state_by_profile: dict[str, list[Any]] = {}
        for row in job_state:
            state_by_profile.setdefault(row["profile_id"], []).append(row)
        digests_by_profile: dict[str, list[Any]] = {}
        for row in digests:
            digests_by_profile.setdefault(row["profile_id"], []).append(row)
        with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("manifest.json", json.dumps(manifest, indent=2, default=_clean))
            archive.writestr("account.json", json.dumps(account_payload, indent=2, default=_clean))
            archive.writestr(
                "scan_runs.json",
                json.dumps([dict(row) for row in scan_runs], indent=2),
            )
            archive.writestr(
                "llm_usage.json",
                json.dumps([dict(row) for row in llm_usage], indent=2),
            )
            for row in profiles:
                slug = row["slug"]
                profile_data: dict[str, Any] = {}
                if row["profile_data_ciphertext"]:
                    decrypted = self.vault.decrypt_field(
                        account_id,
                        "profile.sensitive",
                        row["id"],
                        row["profile_data_ciphertext"],
                    )
                    profile_data = json.loads(decrypted)
                profile_payload = {
                    "id": row["id"],
                    "account_id": row["account_id"],
                    "name": row["name"],
                    "slug": row["slug"],
                    "criteria": json.loads(row["criteria_json"]),
                    "profile_data": profile_data,
                    "llm_settings": json.loads(row["llm_settings_json"]),
                    "schedule": json.loads(row["schedule_json"]),
                    "delivery": json.loads(row["delivery_json"]),
                    "consent_version": row["consent_version"],
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"],
                    "archived_at": row["archived_at"],
                    "resumes": [
                        {
                            "id": resume["id"],
                            "content_type": resume["content_type"],
                            "size_bytes": resume["size_bytes"],
                            "sha256": resume["sha256"],
                            "created_at": resume["created_at"],
                        }
                        for resume in resumes_by_profile.get(row["id"], [])
                    ],
                }
                base = f"profiles/{slug}"
                archive.writestr(f"{base}/profile.json", json.dumps(profile_payload, indent=2))
                for resume in resumes_by_profile.get(row["id"], []):
                    path = self._safe_data_path(resume["storage_path"])
                    if path is None or not path.is_file():
                        continue
                    try:
                        data = self.vault.open_bytes(
                            account_id, "profile.resume", resume["id"], path.read_bytes()
                        )
                    except Exception:
                        continue
                    ext = EXT_BY_CONTENT_TYPE.get(resume["content_type"], "bin")
                    archive.writestr(f"{base}/resume.{ext}", data)
                for draft in drafts_by_profile.get(row["id"], []):
                    content = self.vault.decrypt_field(
                        account_id, "draft.content", draft["id"], draft["content_ciphertext"]
                    )
                    archive.writestr(
                        f"{base}/drafts/{draft['id']}.md",
                        f"<!-- generated_by={draft['generated_by']} "
                        f"review_required={draft['review_required']} "
                        f"created_at={draft['created_at']} -->\n{content}",
                    )
                archive.writestr(
                    f"{base}/tracker.json",
                    json.dumps(
                        [dict(item) for item in events_by_profile.get(row["id"], [])],
                        indent=2,
                    ),
                )
                archive.writestr(
                    f"{base}/inbox.json",
                    json.dumps(
                        {
                            "matches": [
                                dict(item) for item in matches_by_profile.get(row["id"], [])
                            ],
                            "state": [dict(item) for item in state_by_profile.get(row["id"], [])],
                        },
                        indent=2,
                    ),
                )
                archive.writestr(
                    f"{base}/digests.json",
                    json.dumps(
                        [dict(item) for item in digests_by_profile.get(row["id"], [])],
                        indent=2,
                    ),
                )
        content = buffer.getvalue()
        if len(content) > MAX_EXPORT_BYTES:
            raise ValidationError("export exceeds 100 MiB limit")
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO security_events(id, account_id, event_type, metadata_json, "
                "created_at) VALUES (?, ?, 'export_generated', '{}', ?)",
                (str(uuid.uuid4()), account_id, _iso(current)),
            )
        filename = f"rja-export-{current.strftime('%Y%m%dT%H%M%SZ')}.zip"
        return ExportArchive(filename=filename, content_bytes=content, manifest=manifest)


class DeleteService:
    def __init__(self, db: Database, data_dir: str | Path) -> None:
        self.db = db
        self.data_dir = Path(data_dir)

    def delete_profile(self, account_id: str, profile_id: str) -> None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT id FROM profiles WHERE id = ? AND account_id = ?",
                (profile_id, account_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("profile not found")
        profile_dir = (self.data_dir / "accounts" / account_id / "profiles" / profile_id).resolve()
        allowed = (self.data_dir / "accounts").resolve()
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "DELETE FROM profiles WHERE id = ? AND account_id = ?", (profile_id, account_id)
            )
        if profile_dir.exists() and (allowed in profile_dir.parents):
            try:
                shutil.rmtree(profile_dir)
            except OSError:
                logger.warning("failed to remove profile directory", exc_info=True)

    def delete_account(self, account_id: str) -> None:
        with self.db.connect() as conn:
            account = conn.execute(
                "SELECT id, email, role FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
            if account is None:
                raise NotFoundError("account not found")
            if account["role"] == "owner":
                count = conn.execute(
                    "SELECT COUNT(*) AS count FROM accounts WHERE id != ?", (account_id,)
                ).fetchone()["count"]
                if count > 0:
                    raise ConflictError("last owner cannot be deleted while other accounts exist")
        e_hash = throttles.email_hash(account["email"])
        with self.db.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM security_events WHERE account_id = ?", (account_id,))
            conn.execute(
                "DELETE FROM auth_throttles WHERE email_hash IN (?, ?)",
                (e_hash, throttles.action_subject_hash(account_id)),
            )
            # Remove vault keys/secrets atomically with the account row.
            conn.execute("DELETE FROM account_secrets WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM account_keys WHERE account_id = ?", (account_id,))
            conn.execute("DELETE FROM accounts WHERE id = ?", (account_id,))
        accounts_dir = self.data_dir / "accounts" / account_id
        if accounts_dir.exists():
            resolved = accounts_dir.resolve()
            if (self.data_dir / "accounts").resolve() in resolved.parents:
                try:
                    shutil.rmtree(resolved)
                except OSError:
                    logger.warning("failed to remove account directory", exc_info=True)


class RetentionService:
    def __init__(self, db: Database, data_dir: str | Path) -> None:
        self.db = db
        self.data_dir = Path(data_dir)

    def get_settings(self, account_id: str) -> RetentionSettings:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM retention_settings WHERE account_id = ?", (account_id,)
            ).fetchone()
        if row is None:
            return RetentionSettings(
                account_id=account_id, values=dict(DEFAULT_RETENTION), updated_at=None
            )
        values = {key: int(row[key]) for key in DEFAULT_RETENTION}
        return RetentionSettings(account_id=account_id, values=values, updated_at=row["updated_at"])

    def update_settings(self, account_id: str, settings: dict[str, Any]) -> RetentionSettings:
        validated = validate_retention_settings(settings)
        timestamp = _iso(_now())
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                """
                INSERT INTO retention_settings(account_id, job_cache_days, llm_cache_days,
                    digest_days, delivery_outbox_days, llm_usage_days, security_log_days,
                    updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(account_id) DO UPDATE SET
                    job_cache_days = excluded.job_cache_days,
                    llm_cache_days = excluded.llm_cache_days,
                    digest_days = excluded.digest_days,
                    delivery_outbox_days = excluded.delivery_outbox_days,
                    llm_usage_days = excluded.llm_usage_days,
                    security_log_days = excluded.security_log_days,
                    updated_at = excluded.updated_at
                """,
                (
                    account_id,
                    validated["job_cache_days"],
                    validated["llm_cache_days"],
                    validated["digest_days"],
                    validated["delivery_outbox_days"],
                    validated["llm_usage_days"],
                    validated["security_log_days"],
                    timestamp,
                ),
            )
        return RetentionSettings(account_id=account_id, values=validated, updated_at=timestamp)

    def _settings_map(self, conn: Any) -> list[dict[str, Any]]:
        rows = conn.execute("SELECT * FROM accounts").fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            setting = conn.execute(
                "SELECT * FROM retention_settings WHERE account_id = ?", (row["id"],)
            ).fetchone()
            values = dict(DEFAULT_RETENTION)
            if setting is not None:
                values = {key: int(setting[key]) for key in DEFAULT_RETENTION}
            result.append({"account_id": row["id"], **values})
        return result

    def cleanup(self, *, now: datetime | None = None) -> RetentionReport:
        current = now or _now()
        counts: dict[str, int] = {}
        with self.db.transaction(immediate=True) as conn:
            settings_rows = self._settings_map(conn)
            counts["sessions"] = conn.execute(
                "DELETE FROM sessions WHERE expires_at <= ? OR revoked_at IS NOT NULL",
                (_iso(current),),
            ).rowcount
            counts["pre_auth_sessions"] = conn.execute(
                "DELETE FROM pre_auth_sessions WHERE expires_at <= ?", (_iso(current),)
            ).rowcount
            counts["auth_throttles"] = conn.execute(
                "DELETE FROM auth_throttles WHERE window_started_at <= ? AND "
                "(locked_until IS NULL OR locked_until <= ?)",
                (_iso(current - timedelta(hours=24)), _iso(current)),
            ).rowcount
            counts["llm_cache"] = conn.execute(
                "DELETE FROM llm_cache WHERE expires_at <= ?", (_iso(current),)
            ).rowcount
            counts["source_query_cache"] = conn.execute(
                "DELETE FROM source_query_cache WHERE expires_at <= ?", (_iso(current),)
            ).rowcount
            counts["scheduler_locks"] = conn.execute(
                "DELETE FROM scheduler_locks WHERE expires_at <= ?", (_iso(current),)
            ).rowcount
            for row in settings_rows:
                account_id = row["account_id"]
                counts["llm_usage"] = (
                    counts.get("llm_usage", 0)
                    + conn.execute(
                        "DELETE FROM llm_usage WHERE account_id = ? AND created_at < ?",
                        (account_id, _iso(current - timedelta(days=row["llm_usage_days"]))),
                    ).rowcount
                )
                counts["security_events"] = (
                    counts.get("security_events", 0)
                    + conn.execute(
                        "DELETE FROM security_events WHERE account_id = ? AND created_at < ?",
                        (account_id, _iso(current - timedelta(days=row["security_log_days"]))),
                    ).rowcount
                )
                counts["digests"] = (
                    counts.get("digests", 0)
                    + conn.execute(
                        "DELETE FROM digests WHERE account_id = ? AND created_at < ?",
                        (account_id, _iso(current - timedelta(days=row["digest_days"]))),
                    ).rowcount
                )
                counts["delivery_outbox"] = (
                    counts.get("delivery_outbox", 0)
                    + conn.execute(
                        "DELETE FROM delivery_outbox WHERE account_id = ? "
                        "AND status IN ('sent', 'failed') AND created_at < ?",
                        (
                            account_id,
                            _iso(current - timedelta(days=row["delivery_outbox_days"])),
                        ),
                    ).rowcount
                )
                scan_cutoff = _iso(current - timedelta(days=row["job_cache_days"]))
                counts["profile_matches"] = (
                    counts.get("profile_matches", 0)
                    + conn.execute(
                        "DELETE FROM profile_matches WHERE account_id = ? AND run_id IN ("
                        "SELECT id FROM scan_runs WHERE account_id = ? AND created_at < ?)",
                        (account_id, account_id, scan_cutoff),
                    ).rowcount
                )
                counts["scan_fetches"] = (
                    counts.get("scan_fetches", 0)
                    + conn.execute(
                        "DELETE FROM scan_fetches WHERE account_id = ? AND run_id IN ("
                        "SELECT id FROM scan_runs WHERE account_id = ? AND created_at < ?)",
                        (account_id, account_id, scan_cutoff),
                    ).rowcount
                )
                counts["scan_runs"] = (
                    counts.get("scan_runs", 0)
                    + conn.execute(
                        "DELETE FROM scan_runs WHERE account_id = ? AND created_at < ? "
                        "AND NOT EXISTS (SELECT 1 FROM digests d WHERE d.run_id = scan_runs.id) "
                        "AND NOT EXISTS (SELECT 1 FROM delivery_outbox o "
                        "WHERE o.run_id = scan_runs.id)",
                        (account_id, scan_cutoff),
                    ).rowcount
                )
            job_cache_days = (
                min(row["job_cache_days"] for row in settings_rows)
                if settings_rows
                else DEFAULT_RETENTION["job_cache_days"]
            )
            cutoff = _iso(current - timedelta(days=job_cache_days))
            counts["jobs"] = conn.execute(
                "DELETE FROM jobs WHERE updated_at < ? AND NOT EXISTS ("
                "SELECT 1 FROM profile_matches pm WHERE pm.job_id = jobs.job_id) "
                "AND NOT EXISTS (SELECT 1 FROM draft_packets dp WHERE dp.job_id = jobs.job_id) "
                "AND NOT EXISTS (SELECT 1 FROM profile_job_state pjs "
                "WHERE pjs.job_id = jobs.job_id) "
                "AND NOT EXISTS (SELECT 1 FROM tracker_events te "
                "WHERE te.job_id = jobs.job_id)",
                (cutoff,),
            ).rowcount
        counts["orphan_resume_files"] = self._cleanup_orphan_resumes()
        counts.update(self._cleanup_orphan_state())
        return RetentionReport(counts={key: value for key, value in counts.items() if value})

    def _cleanup_orphan_state(self) -> dict[str, int]:
        """Remove vault rows and account directories whose accounts no longer exist."""
        counts = {"orphan_account_keys": 0, "orphan_account_secrets": 0, "orphan_account_dirs": 0}
        with self.db.transaction(immediate=True) as conn:
            counts["orphan_account_keys"] = conn.execute(
                "DELETE FROM account_keys WHERE account_id NOT IN (SELECT id FROM accounts)"
            ).rowcount
            counts["orphan_account_secrets"] = conn.execute(
                "DELETE FROM account_secrets WHERE account_id NOT IN (SELECT id FROM accounts)"
            ).rowcount
            known_accounts = {
                row["id"] for row in conn.execute("SELECT id FROM accounts").fetchall()
            }
        accounts_root = self.data_dir / "accounts"
        if accounts_root.exists() and not accounts_root.is_symlink():
            try:
                root = accounts_root.resolve()
            except OSError:
                root = None
            if root is not None:
                for entry in accounts_root.iterdir():
                    if entry.is_symlink() or not entry.is_dir():
                        continue
                    if entry.name in known_accounts:
                        continue
                    try:
                        resolved = entry.resolve()
                    except OSError:
                        continue
                    if root not in resolved.parents:
                        continue
                    try:
                        shutil.rmtree(resolved)
                    except OSError:
                        logger.warning("failed to remove orphan account directory", exc_info=True)
                        continue
                    counts["orphan_account_dirs"] += 1
        return {key: value for key, value in counts.items() if value}

    def _cleanup_orphan_resumes(self) -> int:
        root = (self.data_dir / "accounts").resolve()
        if not root.exists():
            return 0
        with self.db.connect() as conn:
            known = {row["id"] for row in conn.execute("SELECT id FROM profile_resumes").fetchall()}
        removed = 0
        for path in root.glob("*/profiles/*/resumes/*.enc"):
            try:
                resolved = path.resolve()
            except OSError:
                continue
            if root not in resolved.parents:
                continue
            if path.stem not in known:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("failed to remove orphan resume file", exc_info=True)
                    continue
                removed += 1
        return removed


_SENSITIVE_RE = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization|cookie|set-cookie|csrf|"
    r"session|private_key|master_key|answer_bank|work_authorization|salary_expectation|cv|resume)"
    r"(\s*[:=]\s*)(\S+)"
)
_BEARER_RE = re.compile(r"(?i)Bearer\s+\S+")


def redact_sensitive_text(text: str) -> str:
    redacted = _BEARER_RE.sub("Bearer [REDACTED]", text)
    return _SENSITIVE_RE.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED]", redacted)


class SensitiveDataFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            return True
        redacted = redact_sensitive_text(message)
        if redacted != message:
            record.msg = redacted
            record.args = ()
        return True


def install_log_redaction() -> None:
    target = logging.getLogger("remote_jobs_agent")
    if not any(isinstance(filter_, SensitiveDataFilter) for filter_ in target.filters):
        target.addFilter(SensitiveDataFilter())
    root = logging.getLogger()
    if not any(isinstance(filter_, SensitiveDataFilter) for filter_ in root.filters):
        root.addFilter(SensitiveDataFilter())
    filter_ = SensitiveDataFilter()
    for handler in list(root.handlers):
        if not any(isinstance(item, SensitiveDataFilter) for item in handler.filters):
            handler.addFilter(filter_)
    if not getattr(logging, "_rja_redacting_factory", False):
        original_factory = logging.getLogRecordFactory()

        def redacting_factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
            record = original_factory(*args, **kwargs)
            return filter_.filter(record) and record

        logging.setLogRecordFactory(redacting_factory)  # type: ignore[arg-type]
        logging._rja_redacting_factory = True  # type: ignore[attr-defined]
