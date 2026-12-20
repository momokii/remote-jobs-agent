"""Server-side sessions and pre-auth CSRF sessions."""

from __future__ import annotations

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from remote_jobs_agent.storage.db import Database

SESSION_COOKIE = "rja_session"
PREAUTH_COOKIE = "rja_preauth"
PREAUTH_TTL = timedelta(minutes=30)
SESSION_IDLE_TTL = timedelta(hours=12)
SESSION_ABSOLUTE_TTL = timedelta(days=7)
TOUCH_INTERVAL = timedelta(minutes=5)


def utc_now() -> datetime:
    return datetime.now(UTC)


def to_iso(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def from_iso(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


@dataclass(frozen=True)
class PreAuth:
    id: str
    csrf_token: str
    expires_at: datetime


@dataclass(frozen=True)
class SessionCreated:
    id: str
    token: str
    csrf_token: str
    expires_at: datetime


@dataclass(frozen=True)
class SessionRecord:
    id: str
    account_id: str
    csrf_token: str
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


def create_pre_auth(db: Database, *, now: datetime | None = None) -> tuple[str, PreAuth]:
    current = now or utc_now()
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    session_id = str(uuid.uuid4())
    expires = current + PREAUTH_TTL
    with db.transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO pre_auth_sessions(id, token_hash, csrf_token, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (session_id, hash_token(token), csrf, to_iso(current), to_iso(expires)),
        )
    return token, PreAuth(id=session_id, csrf_token=csrf, expires_at=expires)


def get_pre_auth(db: Database, token: str | None, *, now: datetime | None = None) -> PreAuth | None:
    if not token:
        return None
    current = now or utc_now()
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, csrf_token, expires_at FROM pre_auth_sessions WHERE token_hash = ?",
            (hash_token(token),),
        ).fetchone()
        if row is None:
            return None
        expires = from_iso(row["expires_at"])
        if expires <= current:
            conn.execute("DELETE FROM pre_auth_sessions WHERE id = ?", (row["id"],))
            return None
        return PreAuth(id=row["id"], csrf_token=row["csrf_token"], expires_at=expires)


def delete_pre_auth(db: Database, pre_auth_id: str) -> None:
    with db.transaction(immediate=True) as conn:
        conn.execute("DELETE FROM pre_auth_sessions WHERE id = ?", (pre_auth_id,))


def create_session(db: Database, account_id: str, *, now: datetime | None = None) -> SessionCreated:
    current = now or utc_now()
    token = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    session_id = str(uuid.uuid4())
    expires = current + SESSION_ABSOLUTE_TTL
    with db.transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO sessions(id, account_id, token_hash, csrf_token, created_at, "
            "last_seen_at, expires_at, revoked_at) VALUES (?, ?, ?, ?, ?, ?, ?, NULL)",
            (
                session_id,
                account_id,
                hash_token(token),
                csrf,
                to_iso(current),
                to_iso(current),
                to_iso(expires),
            ),
        )
    return SessionCreated(id=session_id, token=token, csrf_token=csrf, expires_at=expires)


def get_session(
    db: Database, token: str | None, *, now: datetime | None = None
) -> SessionRecord | None:
    if not token:
        return None
    current = now or utc_now()
    token_hash = hash_token(token)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT id, account_id, csrf_token, created_at, last_seen_at, expires_at, revoked_at "
            "FROM sessions WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
    if row is None or row["revoked_at"] is not None:
        return None
    expires = from_iso(row["expires_at"])
    last_seen = from_iso(row["last_seen_at"])
    if expires <= current or last_seen + SESSION_IDLE_TTL <= current:
        revoke_session(db, row["id"])
        return None
    if current - last_seen >= TOUCH_INTERVAL:
        with db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE sessions SET last_seen_at = ? WHERE id = ?",
                (to_iso(current), row["id"]),
            )
    return SessionRecord(
        id=row["id"],
        account_id=row["account_id"],
        csrf_token=row["csrf_token"],
        created_at=from_iso(row["created_at"]),
        last_seen_at=last_seen,
        expires_at=expires,
    )


def revoke_session(db: Database, session_id: str, *, now: datetime | None = None) -> None:
    current = now or utc_now()
    with db.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE id = ? AND revoked_at IS NULL",
            (to_iso(current), session_id),
        )


def revoke_all_for_account(db: Database, account_id: str, *, now: datetime | None = None) -> None:
    current = now or utc_now()
    with db.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE sessions SET revoked_at = ? WHERE account_id = ? AND revoked_at IS NULL",
            (to_iso(current), account_id),
        )
