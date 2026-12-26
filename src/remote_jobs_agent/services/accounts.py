"""Account lifecycle service."""

from __future__ import annotations

import json
import re
import secrets
import threading
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from remote_jobs_agent.auth import passwords, sessions, throttles
from remote_jobs_agent.auth.sessions import from_iso, to_iso, utc_now
from remote_jobs_agent.errors import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)
from remote_jobs_agent.storage.db import Database

CONSENT_VERSION = "2026-12-19"
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
INVITE_TTL = timedelta(days=7)
_AUTH_GUARD = threading.Lock()


@dataclass(frozen=True)
class Account:
    id: str
    email: str
    display_name: str
    role: str
    locale: str
    terms_consent_version: str
    terms_consent_at: str
    disabled_at: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class InviteCreated:
    id: str
    email: str
    role: str
    token: str
    expires_at: str


@dataclass(frozen=True)
class PendingInvite:
    id: str
    email: str
    role: str
    expires_at: str
    created_at: str


def validate_email(email: str) -> str:
    if not isinstance(email, str) or not _EMAIL_RE.fullmatch(email.strip()):
        raise ValidationError("email is invalid")
    return email.strip().lower()


def validate_display_name(name: str) -> str:
    cleaned = " ".join((name or "").split())
    if not 1 <= len(cleaned) <= 80:
        raise ValidationError("display name must be between 1 and 80 characters")
    return cleaned


def validate_locale(locale: str) -> str:
    if locale not in {"en", "id"}:
        raise ValidationError("locale is not supported")
    return locale


def _row_to_account(row) -> Account:  # type: ignore[no-untyped-def]
    return Account(
        id=row["id"],
        email=row["email"],
        display_name=row["display_name"],
        role=row["role"],
        locale=row["locale"],
        terms_consent_version=row["terms_consent_version"],
        terms_consent_at=row["terms_consent_at"],
        disabled_at=row["disabled_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def _security_event(conn, account_id: str | None, event_type: str, metadata: str, now: str) -> None:  # type: ignore[no-untyped-def]
    conn.execute(
        "INSERT INTO security_events(id, account_id, event_type, metadata_json, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (str(uuid.uuid4()), account_id, event_type, metadata, now),
    )


class AccountService:
    def __init__(self, db: Database) -> None:
        self.db = db

    def has_any_account(self) -> bool:
        with self.db.connect() as conn:
            row = conn.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()
        return row is not None

    def get_account(self, account_id: str) -> Account:
        with self.db.connect() as conn:
            row = conn.execute("SELECT * FROM accounts WHERE id = ?", (account_id,)).fetchone()
        if row is None:
            raise AuthenticationError("account not found")
        return _row_to_account(row)

    def verify_account_password(self, account_id: str, password: str) -> bool:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT password_hash FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
        if row is None:
            return False
        return passwords.verify_password(password, row["password_hash"])

    def setup_owner(
        self,
        *,
        email: str,
        display_name: str,
        password: str,
        consent_accepted: bool = False,
        locale: str = "en",
        now: datetime | None = None,
    ) -> Account:
        if not consent_accepted:
            raise ValidationError("consent is required")
        clean_email = validate_email(email)
        clean_name = validate_display_name(display_name)
        clean_locale = validate_locale(locale)
        passwords.validate_password_policy(password)
        password_hash = passwords.hash_password(password)
        current = now or utc_now()
        timestamp = to_iso(current)
        account_id = str(uuid.uuid4())
        with self.db.transaction(immediate=True) as conn:
            exists = conn.execute("SELECT 1 FROM accounts LIMIT 1").fetchone()
            if exists is not None:
                raise ConflictError("owner account already exists")
            conn.execute(
                "INSERT INTO accounts(id, email, display_name, password_hash, role, locale, "
                "terms_consent_version, terms_consent_at, disabled_at, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, 'owner', ?, ?, ?, NULL, ?, ?)",
                (
                    account_id,
                    clean_email,
                    clean_name,
                    password_hash,
                    clean_locale,
                    CONSENT_VERSION,
                    timestamp,
                    timestamp,
                    timestamp,
                ),
            )
            conn.execute(
                "INSERT INTO consent_records(id, account_id, profile_id, consent_type, version, "
                "granted, event_at, metadata_json, recorded_at) "
                "VALUES (?, ?, NULL, 'terms', ?, 1, ?, '{\"source\":\"setup\"}', ?)",
                (str(uuid.uuid4()), account_id, CONSENT_VERSION, timestamp, timestamp),
            )
            _security_event(
                conn,
                account_id,
                "account_created",
                json.dumps({"role": "owner"}),
                timestamp,
            )
        return self.get_account(account_id)

    def authenticate(
        self,
        *,
        email: str,
        password: str,
        client_host: str | None,
        now: datetime | None = None,
    ) -> Account:
        with _AUTH_GUARD:
            return self._authenticate(
                email=email, password=password, client_host=client_host, now=now
            )

    def _authenticate(
        self,
        *,
        email: str,
        password: str,
        client_host: str | None,
        now: datetime | None = None,
    ) -> Account:
        current = now or utc_now()
        clean_email = validate_email(email)
        locked = throttles.locked_until(self.db, clean_email, client_host, now=current)
        if locked is not None:
            retry_after = max(1, int((locked - current).total_seconds()))
            raise RateLimitError("too many failed attempts", retry_after=retry_after)
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM accounts WHERE email = ? COLLATE NOCASE", (clean_email,)
            ).fetchone()
        timestamp = to_iso(current)
        if row is None or row["disabled_at"] is not None:
            passwords.verify_dummy_password(password)
            throttles.record_failure(self.db, clean_email, client_host, now=current)
            raise AuthenticationError("invalid credentials")
        if not passwords.verify_password(password, row["password_hash"]):
            throttles.record_failure(self.db, clean_email, client_host, now=current)
            with self.db.transaction(immediate=True) as conn:
                _security_event(conn, row["id"], "login_failed", "{}", timestamp)
            raise AuthenticationError("invalid credentials")
        throttles.clear_failures(self.db, clean_email, client_host)
        with self.db.transaction(immediate=True) as conn:
            _security_event(conn, row["id"], "login_succeeded", "{}", timestamp)
        return _row_to_account(row)

    def create_invite(
        self,
        *,
        actor: Account,
        email: str,
        role: str = "member",
        now: datetime | None = None,
    ) -> InviteCreated:
        if actor.role != "owner":
            raise ForbiddenError("owner role required")
        if role not in {"member", "owner"}:
            raise ValidationError("role is invalid")
        clean_email = validate_email(email)
        current = now or utc_now()
        expires = current + INVITE_TTL
        token = secrets.token_urlsafe(32)
        invite_id = str(uuid.uuid4())
        with self.db.transaction(immediate=True) as conn:
            existing = conn.execute(
                "SELECT 1 FROM accounts WHERE email = ? COLLATE NOCASE", (clean_email,)
            ).fetchone()
            if existing is not None:
                raise ConflictError("account already exists")
            pending = conn.execute(
                "SELECT 1 FROM account_invites WHERE email = ? COLLATE NOCASE "
                "AND used_at IS NULL AND expires_at > ?",
                (clean_email, to_iso(current)),
            ).fetchone()
            if pending is not None:
                raise ConflictError("invite already pending")
            conn.execute(
                "INSERT INTO account_invites(id, email, role, token_hash, created_by, "
                "expires_at, used_at, created_at) VALUES (?, ?, ?, ?, ?, ?, NULL, ?)",
                (
                    invite_id,
                    clean_email,
                    role,
                    sessions.hash_token(token),
                    actor.id,
                    to_iso(expires),
                    to_iso(current),
                ),
            )
            _security_event(
                conn,
                actor.id,
                "invite_created",
                json.dumps({"role": role}),
                to_iso(current),
            )
        return InviteCreated(
            id=invite_id,
            email=clean_email,
            role=role,
            token=token,
            expires_at=to_iso(expires),
        )

    def list_pending_invites(
        self, *, actor: Account, now: datetime | None = None
    ) -> list[PendingInvite]:
        if actor.role != "owner":
            raise ForbiddenError("owner role required")
        current = now or utc_now()
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT id, email, role, expires_at, created_at FROM account_invites "
                "WHERE used_at IS NULL AND expires_at > ? ORDER BY created_at, id",
                (to_iso(current),),
            ).fetchall()
        return [
            PendingInvite(
                id=row["id"],
                email=row["email"],
                role=row["role"],
                expires_at=row["expires_at"],
                created_at=row["created_at"],
            )
            for row in rows
        ]

    def revoke_invite(self, *, actor: Account, invite_id: str, now: datetime | None = None) -> None:
        if actor.role != "owner":
            raise ForbiddenError("owner role required")
        current = now or utc_now()
        with self.db.transaction(immediate=True) as conn:
            result = conn.execute(
                "DELETE FROM account_invites WHERE id = ? AND used_at IS NULL", (invite_id,)
            )
            if result.rowcount == 0:
                raise NotFoundError("invite not found")
            _security_event(conn, actor.id, "invite_revoked", "{}", to_iso(current))

    def get_valid_invite(self, token: str, *, now: datetime | None = None) -> dict[str, str] | None:
        current = now or utc_now()
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT id, email, role, expires_at, used_at FROM account_invites "
                "WHERE token_hash = ?",
                (sessions.hash_token(token),),
            ).fetchone()
        if row is None or row["used_at"] is not None:
            return None
        if from_iso(row["expires_at"]) <= current:
            return None
        return {"id": row["id"], "email": row["email"], "role": row["role"]}

    def accept_invite(
        self,
        *,
        token: str,
        display_name: str,
        password: str,
        consent_accepted: bool = False,
        locale: str = "en",
        now: datetime | None = None,
    ) -> Account:
        if not consent_accepted:
            raise ValidationError("consent is required")
        clean_name = validate_display_name(display_name)
        clean_locale = validate_locale(locale)
        passwords.validate_password_policy(password)
        password_hash = passwords.hash_password(password)
        current = now or utc_now()
        timestamp = to_iso(current)
        account_id = str(uuid.uuid4())
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT id, email, role, expires_at, used_at FROM account_invites "
                "WHERE token_hash = ?",
                (sessions.hash_token(token),),
            ).fetchone()
            if row is None or row["used_at"] is not None or from_iso(row["expires_at"]) <= current:
                raise ValidationError("invite is invalid or expired")
            existing = conn.execute(
                "SELECT 1 FROM accounts WHERE email = ? COLLATE NOCASE", (row["email"],)
            ).fetchone()
            if existing is not None:
                raise ConflictError("account already exists")
            conn.execute(
                "INSERT INTO accounts(id, email, display_name, password_hash, role, locale, "
                "terms_consent_version, terms_consent_at, disabled_at, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
                (
                    account_id,
                    row["email"],
                    clean_name,
                    password_hash,
                    row["role"],
                    clean_locale,
                    CONSENT_VERSION,
                    timestamp,
                    timestamp,
                    timestamp,
                ),
            )
            conn.execute(
                "INSERT INTO consent_records(id, account_id, profile_id, consent_type, version, "
                "granted, event_at, metadata_json, recorded_at) "
                "VALUES (?, ?, NULL, 'terms', ?, 1, ?, '{\"source\":\"invite\"}', ?)",
                (str(uuid.uuid4()), account_id, CONSENT_VERSION, timestamp, timestamp),
            )
            conn.execute(
                "UPDATE account_invites SET used_at = ? WHERE id = ?",
                (timestamp, row["id"]),
            )
            _security_event(
                conn,
                account_id,
                "account_created",
                json.dumps({"role": row["role"]}),
                timestamp,
            )
        return self.get_account(account_id)

    def verify_account_password_for_action(
        self,
        account_id: str,
        password: str,
        action: str,
        *,
        now: datetime | None = None,
    ) -> None:
        current = now or utc_now()
        with _AUTH_GUARD:
            locked = throttles.action_locked_until(self.db, action, account_id, now=current)
            if locked is not None:
                retry_after = max(1, int((locked - current).total_seconds()))
                raise RateLimitError("auth.reauth_throttled", retry_after=retry_after)
            if not self.verify_account_password(account_id, password):
                throttles.record_action_failure(self.db, action, account_id, now=current)
                raise ValidationError("current password is incorrect")
            throttles.clear_action_failures(self.db, action, account_id)

    def change_password(
        self,
        *,
        actor: Account,
        current_password: str,
        new_password: str,
        now: datetime | None = None,
    ) -> None:
        current = now or utc_now()
        self.verify_account_password_for_action(
            actor.id, current_password, "password_change", now=current
        )
        passwords.validate_password_policy(new_password)
        new_hash = passwords.hash_password(new_password)
        timestamp = to_iso(now or utc_now())
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE accounts SET password_hash = ?, updated_at = ? WHERE id = ?",
                (new_hash, timestamp, actor.id),
            )
            _security_event(conn, actor.id, "password_changed", "{}", timestamp)
        sessions.revoke_all_for_account(self.db, actor.id, now=now)

    def set_locale(self, *, actor: Account, locale: str) -> Account:
        clean = validate_locale(locale)
        timestamp = to_iso(utc_now())
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE accounts SET locale = ?, updated_at = ? WHERE id = ?",
                (clean, timestamp, actor.id),
            )
        return self.get_account(actor.id)

    def update_display_name(self, *, actor: Account, display_name: str) -> Account:
        clean = validate_display_name(display_name)
        timestamp = to_iso(utc_now())
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE accounts SET display_name = ?, updated_at = ? WHERE id = ?",
                (clean, timestamp, actor.id),
            )
        return self.get_account(actor.id)

    def enable_account(
        self, *, actor: Account, account_id: str, now: datetime | None = None
    ) -> None:
        if actor.role != "owner":
            raise ForbiddenError("owner role required")
        current = now or utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute("SELECT id FROM accounts WHERE id = ?", (account_id,)).fetchone()
            if row is None:
                raise NotFoundError("account not found")
            conn.execute(
                "UPDATE accounts SET disabled_at = NULL, updated_at = ? WHERE id = ?",
                (to_iso(current), account_id),
            )
            _security_event(conn, actor.id, "account_enabled", "{}", to_iso(current))

    def list_accounts(self, *, actor: Account) -> list[Account]:
        if actor.role != "owner":
            raise ForbiddenError("owner role required")
        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM accounts ORDER BY created_at, email").fetchall()
        return [_row_to_account(row) for row in rows]

    def disable_account(
        self, *, actor: Account, account_id: str, now: datetime | None = None
    ) -> None:
        if actor.role != "owner":
            raise ForbiddenError("owner role required")
        if actor.id == account_id:
            raise ConflictError("cannot disable your own account")
        current = now or utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT id, role, disabled_at FROM accounts WHERE id = ?", (account_id,)
            ).fetchone()
            if row is None:
                raise NotFoundError("account not found")
            if row["role"] == "owner":
                owners = conn.execute(
                    "SELECT COUNT(*) AS count FROM accounts WHERE role = 'owner' "
                    "AND disabled_at IS NULL"
                ).fetchone()
                if owners["count"] <= 1:
                    raise ConflictError("last owner cannot be disabled")
            conn.execute(
                "UPDATE accounts SET disabled_at = COALESCE(disabled_at, ?), updated_at = ? "
                "WHERE id = ?",
                (to_iso(current), to_iso(current), account_id),
            )
            _security_event(conn, actor.id, "account_disabled", "{}", to_iso(current))
        sessions.revoke_all_for_account(self.db, account_id, now=current)
