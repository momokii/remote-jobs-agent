"""Profile service: CRUD per account, encrypted profile data, criteria v1/v2, resumes."""

from __future__ import annotations

import hashlib
import io
import json
import logging
import re
import shutil
import uuid
import zipfile
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from remote_jobs_agent.criteria import (
    CriteriaError,
    export_criteria_dict,
    parse_criteria,
)
from remote_jobs_agent.errors import NotFoundError, ValidationError
from remote_jobs_agent.models import Criteria
from remote_jobs_agent.services.accounts import CONSENT_VERSION
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import VaultService

MAX_PROFILE_DATA_BYTES = 64 * 1024
MAX_RESUME_BYTES = 5 * 1024 * 1024
ALLOWED_RESUME_TYPES = {
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "text/plain": ".txt",
}
MAX_DOCX_MEMBERS = 2000
MAX_DOCX_UNCOMPRESSED_BYTES = 25 * 1024 * 1024
_SLUG_RE = re.compile(r"[^a-z0-9]+")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

logger = logging.getLogger(__name__)

PROFILE_DATA_DEFAULTS: dict[str, Any] = {
    "full_name": "",
    "email": "",
    "phone": "",
    "location": "",
    "timezone": "",
    "links": [],
    "work_authorization": "",
    "salary_expectation": "",
    "earliest_start_date": "",
    "standard_answers": {},
    "notes": "",
}
LLM_MAX_TOKENS_PER_CALL_DEFAULT = 3000
LLM_MAX_TOKENS_PER_CALL_MIN = 200
LLM_MAX_TOKENS_PER_CALL_MAX = 4000
LLM_SETTINGS_DEFAULTS: dict[str, Any] = {
    "enabled": False,
    "allow_profile_data": False,
    "ranking_enabled": False,
    "max_tokens_per_call": LLM_MAX_TOKENS_PER_CALL_DEFAULT,
}
DELIVERY_DEFAULTS: dict[str, Any] = {
    "in_app": True,
    "email_enabled": False,
    "webhook_enabled": False,
}


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def slugify(name: str) -> str:
    slug = _SLUG_RE.sub("-", name.strip().lower()).strip("-")
    return slug[:64] or "profile"


def validate_profile_data(raw: Any) -> dict[str, Any]:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValidationError("profile data must be an object")
    data = dict(PROFILE_DATA_DEFAULTS)
    for key in PROFILE_DATA_DEFAULTS:
        if key not in raw:
            continue
        value = raw[key]
        if key == "links":
            if not isinstance(value, list) or len(value) > 5:
                raise ValidationError("links must be a list of at most 5 URLs")
            links: list[str] = []
            for item in value:
                if not isinstance(item, str) or not item.strip():
                    raise ValidationError("links must be non-empty strings")
                if not item.strip().startswith(("http://", "https://")):
                    raise ValidationError("links must start with http:// or https://")
                links.append(item.strip()[:500])
            data[key] = links
        elif key == "standard_answers":
            if not isinstance(value, dict) or len(value) > 50:
                raise ValidationError("standard_answers must be an object with at most 50 entries")
            answers: dict[str, str] = {}
            for answer_key, answer_value in value.items():
                if not isinstance(answer_key, str) or not answer_key.strip():
                    raise ValidationError("standard answer keys must be non-empty strings")
                if not isinstance(answer_value, str) or len(answer_value) > 2000:
                    raise ValidationError("standard answer values must be strings up to 2000 chars")
                answers[answer_key.strip()[:120]] = answer_value
            data[key] = answers
        else:
            if value is None:
                value = ""
            if not isinstance(value, str):
                raise ValidationError(f"{key} must be a string")
            max_length = 4000 if key == "notes" else 500
            if len(value) > max_length:
                raise ValidationError(f"{key} exceeds {max_length} characters")
            data[key] = value.strip() if key != "notes" else value
    email = data["email"]
    if email and not _EMAIL_RE.fullmatch(email):
        raise ValidationError("profile email is invalid")
    if len(json.dumps(data, ensure_ascii=False).encode("utf-8")) > MAX_PROFILE_DATA_BYTES:
        raise ValidationError("profile data is too large")
    return data


def validate_llm_settings(raw: Any) -> dict[str, Any]:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValidationError("llm settings must be an object")
    allowed = {
        "enabled",
        "allow_profile_data",
        "ranking_enabled",
        "max_calls_per_run",
        "max_tokens_per_run",
        "max_tokens_per_call",
    }
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ValidationError(f"unknown llm setting: {', '.join(unknown)}")
    result = dict(LLM_SETTINGS_DEFAULTS)
    for key in ("enabled", "allow_profile_data", "ranking_enabled"):
        if key in raw:
            if not isinstance(raw[key], bool):
                raise ValidationError(f"{key} must be a boolean")
            result[key] = raw[key]
    if result["allow_profile_data"] and not result["enabled"]:
        raise ValidationError("allow_profile_data requires enabled")
    if "max_calls_per_run" in raw:
        value = raw["max_calls_per_run"]
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 50:
            raise ValidationError("max_calls_per_run must be an integer between 1 and 50")
        result["max_calls_per_run"] = value
    if "max_tokens_per_run" in raw:
        value = raw["max_tokens_per_run"]
        if isinstance(value, bool) or not isinstance(value, int) or not 1000 <= value <= 200000:
            raise ValidationError("max_tokens_per_run must be an integer between 1000 and 200000")
        result["max_tokens_per_run"] = value
    if "max_tokens_per_call" in raw:
        value = raw["max_tokens_per_call"]
        if (
            isinstance(value, bool)
            or not isinstance(value, int)
            or not LLM_MAX_TOKENS_PER_CALL_MIN <= value <= LLM_MAX_TOKENS_PER_CALL_MAX
        ):
            raise ValidationError("max_tokens_per_call must be an integer between 200 and 4000")
        result["max_tokens_per_call"] = value
    return result


def validate_timezone(name: str) -> str:
    if not isinstance(name, str) or not name.strip():
        raise ValidationError("timezone is required")
    cleaned = name.strip()
    try:
        ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValidationError("timezone is invalid") from exc
    return cleaned


def validate_schedule_config(raw: Any) -> dict[str, Any]:
    if raw is None:
        raw = {"mode": "manual"}
    if not isinstance(raw, dict):
        raise ValidationError("schedule must be an object")
    mode = raw.get("mode", "manual")
    if mode == "manual":
        if set(raw) - {"mode"}:
            raise ValidationError("manual schedule does not accept extra fields")
        return {"mode": "manual"}
    if mode not in {"interval", "daily", "weekly"}:
        raise ValidationError("schedule mode is invalid")
    allowed = {"mode", "enabled", "timezone"}
    if mode == "interval":
        allowed.add("interval_minutes")
    else:
        allowed.add("time")
    if mode == "weekly":
        allowed.add("weekday")
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ValidationError(f"unknown schedule fields: {', '.join(unknown)}")
    enabled = raw.get("enabled", True)
    if not isinstance(enabled, bool):
        raise ValidationError("schedule enabled must be a boolean")
    result: dict[str, Any] = {
        "mode": mode,
        "enabled": enabled,
        "timezone": validate_timezone(raw.get("timezone", "UTC")),
    }
    if mode == "interval":
        minutes = raw.get("interval_minutes")
        if isinstance(minutes, bool) or not isinstance(minutes, int) or not 15 <= minutes <= 10080:
            raise ValidationError("interval_minutes must be between 15 and 10080")
        result["interval_minutes"] = minutes
    else:
        time_value = raw.get("time")
        if not isinstance(time_value, str) or not re.fullmatch(
            r"([01]\d|2[0-3]):[0-5]\d", time_value
        ):
            raise ValidationError("schedule time must be HH:MM")
        result["time"] = time_value
        if mode == "weekly":
            weekday = raw.get("weekday")
            if isinstance(weekday, bool) or not isinstance(weekday, int) or not 0 <= weekday <= 6:
                raise ValidationError("weekday must be 0..6")
            result["weekday"] = weekday
    return result


def validate_delivery_config(raw: Any) -> dict[str, Any]:
    if raw is None:
        raw = {}
    if not isinstance(raw, dict):
        raise ValidationError("delivery must be an object")
    unknown = sorted(set(raw) - set(DELIVERY_DEFAULTS))
    if unknown:
        raise ValidationError(f"unknown delivery fields: {', '.join(unknown)}")
    result = dict(DELIVERY_DEFAULTS)
    for key in ("in_app", "email_enabled", "webhook_enabled"):
        if key in raw:
            if not isinstance(raw[key], bool):
                raise ValidationError(f"{key} must be a boolean")
            result[key] = raw[key]
    if not result["in_app"]:
        raise ValidationError("in_app delivery must stay enabled")
    return result


@dataclass(frozen=True)
class ProfileSummary:
    id: str
    account_id: str
    name: str
    slug: str
    criteria: Criteria
    llm_settings: dict[str, Any]
    schedule: dict[str, Any]
    delivery: dict[str, Any]
    consent_version: str | None
    created_at: str
    updated_at: str
    archived_at: str | None


@dataclass(frozen=True)
class Profile(ProfileSummary):
    profile_data: dict[str, Any]


@dataclass(frozen=True)
class ResumeInfo:
    id: str
    content_type: str
    size_bytes: int
    sha256: str
    created_at: str


def _row_base(row: Any) -> ProfileSummary:
    criteria = parse_criteria(json.loads(row["criteria_json"]))
    llm_settings = validate_llm_settings(json.loads(row["llm_settings_json"]))
    schedule = validate_schedule_config(json.loads(row["schedule_json"]))
    delivery = validate_delivery_config(json.loads(row["delivery_json"]))
    return ProfileSummary(
        id=row["id"],
        account_id=row["account_id"],
        name=row["name"],
        slug=row["slug"],
        criteria=criteria,
        llm_settings=llm_settings,
        schedule=schedule,
        delivery=delivery,
        consent_version=row["consent_version"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        archived_at=row["archived_at"],
    )


class ProfileService:
    def __init__(self, db: Database, vault: VaultService, data_dir: str | Path) -> None:
        self.db = db
        self.vault = vault
        self.data_dir = Path(data_dir)

    def _get_row(self, account_id: str, profile_id: str) -> Any:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM profiles WHERE id = ? AND account_id = ?",
                (profile_id, account_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("profile not found")
        return row

    def _unique_slug(self, conn: Any, account_id: str, base_slug: str) -> str:
        slug = base_slug
        counter = 2
        while (
            conn.execute(
                "SELECT 1 FROM profiles WHERE account_id = ? AND slug = ?", (account_id, slug)
            ).fetchone()
            is not None
        ):
            slug = f"{base_slug[:56]}-{counter}"
            counter += 1
        return slug

    def list_profiles(
        self, account_id: str, *, include_archived: bool = False
    ) -> list[ProfileSummary]:
        sql = "SELECT * FROM profiles WHERE account_id = ?"
        if not include_archived:
            sql += " AND archived_at IS NULL"
        sql += " ORDER BY created_at, name"
        with self.db.connect() as conn:
            rows = conn.execute(sql, (account_id,)).fetchall()
        return [_row_base(row) for row in rows]

    def get_profile(self, account_id: str, profile_id: str) -> Profile:
        row = self._get_row(account_id, profile_id)
        base = _row_base(row)
        profile_data: dict[str, Any] = {}
        if row["profile_data_ciphertext"]:
            raw = self.vault.decrypt_field(
                account_id, "profile.sensitive", profile_id, row["profile_data_ciphertext"]
            )
            profile_data = validate_profile_data(json.loads(raw))
        else:
            profile_data = dict(PROFILE_DATA_DEFAULTS)
            profile_data["links"] = []
            profile_data["standard_answers"] = {}
        return Profile(**{**base.__dict__, "profile_data": profile_data})

    def create_profile(
        self,
        account_id: str,
        *,
        name: str,
        criteria: Criteria | dict[str, Any] | None = None,
    ) -> Profile:
        cleaned_name = " ".join((name or "").split())
        if not 1 <= len(cleaned_name) <= 80:
            raise ValidationError("profile name must be between 1 and 80 characters")
        if criteria is None:
            parsed = Criteria(version=2)
        elif isinstance(criteria, Criteria):
            parsed = criteria
        else:
            try:
                parsed = parse_criteria(criteria)
            except CriteriaError as exc:
                raise ValidationError(str(exc)) from exc
        profile_id = str(uuid.uuid4())
        now = utc_now_iso()
        base_slug = slugify(cleaned_name)
        criteria_json = json.dumps(export_criteria_dict(parsed), ensure_ascii=False)
        llm_settings = json.dumps(LLM_SETTINGS_DEFAULTS, sort_keys=True)
        schedule = json.dumps({"mode": "manual"}, sort_keys=True)
        delivery = json.dumps(DELIVERY_DEFAULTS, sort_keys=True)
        with self.db.transaction(immediate=True) as conn:
            slug = self._unique_slug(conn, account_id, base_slug)
            conn.execute(
                "INSERT INTO profiles(id, account_id, name, slug, criteria_json, "
                "profile_data_ciphertext, llm_settings_json, schedule_json, delivery_json, "
                "consent_version, created_at, updated_at, archived_at) "
                "VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?, NULL)",
                (
                    profile_id,
                    account_id,
                    cleaned_name,
                    slug,
                    criteria_json,
                    llm_settings,
                    schedule,
                    delivery,
                    CONSENT_VERSION,
                    now,
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO consent_records(id, account_id, profile_id, consent_type, version, "
                "granted, event_at, metadata_json, recorded_at) "
                "VALUES (?, ?, ?, 'profile_storage', ?, 1, ?, "
                '\'{"source":"profile_created"}\', ?)',
                (str(uuid.uuid4()), account_id, profile_id, CONSENT_VERSION, now, now),
            )
        return self.get_profile(account_id, profile_id)

    def update_profile(
        self, account_id: str, profile_id: str, *, name: str | None = None
    ) -> Profile:
        self._get_row(account_id, profile_id)
        if name is None:
            return self.get_profile(account_id, profile_id)
        cleaned = " ".join(name.split())
        if not 1 <= len(cleaned) <= 80:
            raise ValidationError("profile name must be between 1 and 80 characters")
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE profiles SET name = ?, updated_at = ? WHERE id = ? AND account_id = ?",
                (cleaned, utc_now_iso(), profile_id, account_id),
            )
        return self.get_profile(account_id, profile_id)

    def archive_profile(
        self, account_id: str, profile_id: str, *, archived: bool = True
    ) -> Profile:
        self._get_row(account_id, profile_id)
        timestamp = utc_now_iso() if archived else None
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE profiles SET archived_at = ?, updated_at = ? "
                "WHERE id = ? AND account_id = ?",
                (timestamp, utc_now_iso(), profile_id, account_id),
            )
        return self.get_profile(account_id, profile_id)

    def _profile_dir(self, account_id: str, profile_id: str) -> Path:
        root = (self.data_dir / "accounts" / account_id / "profiles" / profile_id).resolve()
        allowed = (self.data_dir / "accounts").resolve()
        if allowed not in root.parents and root != allowed:
            raise ValidationError("invalid profile path")
        return root

    def _safe_data_path(self, relative: str) -> Path | None:
        root = self.data_dir.resolve()
        candidate = (self.data_dir / relative).resolve()
        if candidate == root or root in candidate.parents:
            return candidate
        return None

    def delete_profile(self, account_id: str, profile_id: str) -> None:
        self._get_row(account_id, profile_id)
        profile_dir = self._profile_dir(account_id, profile_id)
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "DELETE FROM profiles WHERE id = ? AND account_id = ?", (profile_id, account_id)
            )
        if profile_dir.exists():
            try:
                shutil.rmtree(profile_dir)
            except OSError:
                logger.warning("failed to remove profile directory", exc_info=True)

    def set_profile_data(
        self, account_id: str, profile_id: str, profile_data: dict[str, Any]
    ) -> Profile:
        self._get_row(account_id, profile_id)
        validated = validate_profile_data(profile_data)
        ciphertext = self.vault.encrypt_field(
            account_id,
            "profile.sensitive",
            profile_id,
            json.dumps(validated, ensure_ascii=False),
        )
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE profiles SET profile_data_ciphertext = ?, updated_at = ? "
                "WHERE id = ? AND account_id = ?",
                (ciphertext, utc_now_iso(), profile_id, account_id),
            )
        return self.get_profile(account_id, profile_id)

    def get_profile_data(self, account_id: str, profile_id: str) -> dict[str, Any]:
        return self.get_profile(account_id, profile_id).profile_data

    def import_criteria(
        self, account_id: str, profile_id: str, payload: dict[str, Any] | str | bytes
    ) -> Profile:
        self._get_row(account_id, profile_id)
        if isinstance(payload, bytes):
            try:
                payload = payload.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationError("criteria file must be UTF-8 JSON") from exc
        if isinstance(payload, str):
            if len(payload.encode("utf-8")) > MAX_PROFILE_DATA_BYTES:
                raise ValidationError("criteria file is too large")
            try:
                payload = json.loads(payload)
            except json.JSONDecodeError as exc:
                raise ValidationError("criteria file is not valid JSON") from exc
        if not isinstance(payload, dict):
            raise ValidationError("criteria must be a JSON object")
        try:
            parsed = parse_criteria(payload)
        except CriteriaError as exc:
            raise ValidationError(str(exc)) from exc
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE profiles SET criteria_json = ?, updated_at = ? "
                "WHERE id = ? AND account_id = ?",
                (
                    json.dumps(export_criteria_dict(parsed), ensure_ascii=False),
                    utc_now_iso(),
                    profile_id,
                    account_id,
                ),
            )
        return self.get_profile(account_id, profile_id)

    def export_criteria(self, account_id: str, profile_id: str) -> dict[str, Any]:
        profile = self.get_profile(account_id, profile_id)
        return export_criteria_dict(profile.criteria)

    def get_resume_info(self, account_id: str, profile_id: str) -> ResumeInfo | None:
        self._get_row(account_id, profile_id)
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT id, content_type, size_bytes, sha256, created_at FROM profile_resumes "
                "WHERE account_id = ? AND profile_id = ? ORDER BY created_at DESC LIMIT 1",
                (account_id, profile_id),
            ).fetchone()
        if row is None:
            return None
        return ResumeInfo(
            id=row["id"],
            content_type=row["content_type"],
            size_bytes=row["size_bytes"],
            sha256=row["sha256"],
            created_at=row["created_at"],
        )

    @staticmethod
    def _validate_resume(content_type: str, data: bytes) -> None:
        if content_type not in ALLOWED_RESUME_TYPES:
            raise ValidationError("resume type is not allowed")
        if not data or len(data) > MAX_RESUME_BYTES:
            raise ValidationError("resume must be between 1 byte and 5 MB")
        if content_type == "application/pdf" and (
            not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]
        ):
            raise ValidationError("resume is not a valid PDF")
        if (
            content_type
            == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        ):
            if not data.startswith(b"PK\x03\x04"):
                raise ValidationError("resume is not a valid DOCX")
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    infos = archive.infolist()
                    if not infos or len(infos) > MAX_DOCX_MEMBERS:
                        raise ValidationError("resume is not a valid DOCX")
                    names: set[str] = set()
                    total_uncompressed = 0
                    for info in infos:
                        if info.flag_bits & 0x1:
                            raise ValidationError("resume is not a valid DOCX")
                        normalized = info.filename.replace("\\", "/")
                        if normalized.startswith("/") or ".." in normalized.split("/"):
                            raise ValidationError("resume is not a valid DOCX")
                        total_uncompressed += max(0, int(info.file_size))
                        if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                            raise ValidationError("resume is not a valid DOCX")
                        names.add(normalized)
                    required = {"[Content_Types].xml", "word/document.xml", "_rels/.rels"}
                    if not required.issubset(names):
                        raise ValidationError("resume is not a valid DOCX")
            except ValidationError:
                raise
            except (zipfile.BadZipFile, zipfile.LargeZipFile, OSError) as exc:
                raise ValidationError("resume is not a valid DOCX") from exc
        if content_type == "text/plain":
            try:
                data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise ValidationError("resume must be UTF-8 text") from exc

    def upload_resume(
        self,
        account_id: str,
        profile_id: str,
        *,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> ResumeInfo:
        del filename
        self._get_row(account_id, profile_id)
        self._validate_resume(content_type, data)
        resume_id = str(uuid.uuid4())
        digest = hashlib.sha256(data).hexdigest()
        encrypted = self.vault.seal_bytes(account_id, "profile.resume", resume_id, data)
        profile_dir = self._profile_dir(account_id, profile_id) / "resumes"
        profile_dir.mkdir(parents=True, exist_ok=True)
        with suppress(OSError):
            profile_dir.chmod(0o700)
        relative_path = (
            Path("accounts") / account_id / "profiles" / profile_id / "resumes" / f"{resume_id}.enc"
        )
        absolute_path = self.data_dir / relative_path
        absolute_path.write_bytes(encrypted)
        with suppress(OSError):
            absolute_path.chmod(0o600)
        now = utc_now_iso()
        old_path: Path | None = None
        try:
            with self.db.transaction(immediate=True) as conn:
                old = conn.execute(
                    "SELECT id, storage_path FROM profile_resumes WHERE profile_id = ?",
                    (profile_id,),
                ).fetchall()
                for old_row in old:
                    candidate = self._safe_data_path(old_row["storage_path"])
                    if candidate is not None:
                        old_path = candidate
                    conn.execute("DELETE FROM profile_resumes WHERE id = ?", (old_row["id"],))
                conn.execute(
                    "INSERT INTO profile_resumes(id, account_id, profile_id, storage_path, "
                    "content_type, size_bytes, sha256, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        resume_id,
                        account_id,
                        profile_id,
                        str(relative_path),
                        content_type,
                        len(data),
                        digest,
                        now,
                    ),
                )
                conn.execute(
                    "UPDATE profiles SET updated_at = ? WHERE id = ? AND account_id = ?",
                    (now, profile_id, account_id),
                )
        except Exception:
            absolute_path.unlink(missing_ok=True)
            raise
        if old_path is not None:
            old_path.unlink(missing_ok=True)
        return ResumeInfo(
            id=resume_id,
            content_type=content_type,
            size_bytes=len(data),
            sha256=digest,
            created_at=now,
        )

    def get_resume_bytes(self, account_id: str, profile_id: str) -> bytes:
        self._get_row(account_id, profile_id)
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT id, storage_path FROM profile_resumes "
                "WHERE account_id = ? AND profile_id = ? ORDER BY created_at DESC LIMIT 1",
                (account_id, profile_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("resume not found")
        path = self._safe_data_path(row["storage_path"])
        if path is None or not path.is_file():
            raise NotFoundError("resume not found")
        return self.vault.open_bytes(account_id, "profile.resume", row["id"], path.read_bytes())

    def delete_resume(self, account_id: str, profile_id: str) -> None:
        self._get_row(account_id, profile_id)
        with self.db.transaction(immediate=True) as conn:
            rows = conn.execute(
                "SELECT id, storage_path FROM profile_resumes WHERE profile_id = ?",
                (profile_id,),
            ).fetchall()
            conn.execute("DELETE FROM profile_resumes WHERE profile_id = ?", (profile_id,))
        for row in rows:
            path = self._safe_data_path(row["storage_path"])
            if path is not None:
                try:
                    path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("failed to remove resume file", exc_info=True)

    def set_llm_settings(
        self, account_id: str, profile_id: str, settings: dict[str, Any]
    ) -> Profile:
        self._get_row(account_id, profile_id)
        validated = validate_llm_settings(settings)
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE profiles SET llm_settings_json = ?, updated_at = ? "
                "WHERE id = ? AND account_id = ?",
                (
                    json.dumps(validated, sort_keys=True),
                    utc_now_iso(),
                    profile_id,
                    account_id,
                ),
            )
        return self.get_profile(account_id, profile_id)

    def set_schedule(self, account_id: str, profile_id: str, schedule: dict[str, Any]) -> Profile:
        self._get_row(account_id, profile_id)
        validated = validate_schedule_config(schedule)
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE profiles SET schedule_json = ?, updated_at = ? "
                "WHERE id = ? AND account_id = ?",
                (
                    json.dumps(validated, sort_keys=True),
                    utc_now_iso(),
                    profile_id,
                    account_id,
                ),
            )
        return self.get_profile(account_id, profile_id)

    def set_delivery(self, account_id: str, profile_id: str, delivery: dict[str, Any]) -> Profile:
        self._get_row(account_id, profile_id)
        validated = validate_delivery_config(delivery)
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE profiles SET delivery_json = ?, updated_at = ? "
                "WHERE id = ? AND account_id = ?",
                (
                    json.dumps(validated, sort_keys=True),
                    utc_now_iso(),
                    profile_id,
                    account_id,
                ),
            )
        return self.get_profile(account_id, profile_id)

    def seed_demo(self, account_id: str) -> list[Profile]:
        existing = self.list_profiles(account_id, include_archived=True)
        demo_names = {"Example Backend Profile", "Example Data Profile"}
        existing_demo = [profile for profile in existing if profile.name in demo_names]
        if existing_demo:
            return existing_demo
        specs = [
            (
                "Example Backend Profile",
                {
                    "version": 2,
                    "titles_any": ["backend", "software engineer"],
                    "skills_any": ["go", "python", "kubernetes"],
                    "seniority": ["middle", "senior"],
                    "remote": {"worldwide_only": False, "countries": ["ID"], "regions": ["apac"]},
                    "max_age_days": 7,
                    "exclude_agencies": True,
                    "limit": 10,
                },
                {
                    "full_name": "Example Candidate",
                    "email": "example.candidate@example.invalid",
                    "location": "Example City",
                    "timezone": "UTC",
                },
            ),
            (
                "Example Data Profile",
                {
                    "version": 2,
                    "titles_any": ["data engineer", "analytics engineer"],
                    "skills_any": ["python", "sql"],
                    "seniority": ["middle"],
                    "remote": {"worldwide_only": False, "countries": [], "regions": ["apac"]},
                    "max_age_days": 14,
                    "limit": 10,
                },
                {
                    "full_name": "Example Candidate",
                    "email": "example.candidate@example.invalid",
                    "location": "Example City",
                    "timezone": "UTC",
                },
            ),
        ]
        created: list[Profile] = []
        for name, criteria_data, profile_data in specs:
            profile = self.create_profile(account_id, name=name, criteria=criteria_data)
            profile = self.set_profile_data(account_id, profile.id, profile_data)
            created.append(profile)
        return created
