"""DB-backed login failure throttling."""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta

from remote_jobs_agent.auth.sessions import from_iso, to_iso, utc_now
from remote_jobs_agent.storage.db import Database

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)
LOCKOUT = timedelta(minutes=15)


def email_hash(email: str) -> str:
    return hashlib.sha256(email.strip().lower().encode()).hexdigest()


def throttle_key(email: str, client_host: str | None) -> tuple[str, str]:
    e_hash = email_hash(email)
    host_hash = hashlib.sha256((client_host or "unknown").encode()).hexdigest()
    key_hash = hashlib.sha256(f"{e_hash}|{host_hash}".encode()).hexdigest()
    return key_hash, e_hash


def _locked_until(db: Database, key_hash: str, current: datetime) -> datetime | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT locked_until FROM auth_throttles WHERE key_hash = ?", (key_hash,)
        ).fetchone()
    if row is None or row["locked_until"] is None:
        return None
    locked = from_iso(row["locked_until"])
    return locked if locked > current else None


def _record(db: Database, key_hash: str, email_hash_value: str, current: datetime) -> None:
    with db.transaction(immediate=True) as conn:
        row = conn.execute(
            "SELECT failures, window_started_at, locked_until FROM auth_throttles "
            "WHERE key_hash = ?",
            (key_hash,),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO auth_throttles(key_hash, email_hash, failures, window_started_at, "
                "locked_until) VALUES (?, ?, 1, ?, NULL)",
                (key_hash, email_hash_value, to_iso(current)),
            )
            return
        window_started = from_iso(row["window_started_at"])
        failures = row["failures"]
        if current - window_started > WINDOW:
            failures = 0
            window_started = current
        failures += 1
        locked = to_iso(current + LOCKOUT) if failures >= MAX_FAILURES else None
        conn.execute(
            "UPDATE auth_throttles SET failures = ?, window_started_at = ?, locked_until = ? "
            "WHERE key_hash = ?",
            (failures, to_iso(window_started), locked, key_hash),
        )


def locked_until(
    db: Database, email: str, client_host: str | None, *, now: datetime | None = None
) -> datetime | None:
    current = now or utc_now()
    key, _ = throttle_key(email, client_host)
    return _locked_until(db, key, current)


def record_failure(
    db: Database, email: str, client_host: str | None, *, now: datetime | None = None
) -> None:
    current = now or utc_now()
    key, e_hash = throttle_key(email, client_host)
    _record(db, key, e_hash, current)


def clear_failures(db: Database, email: str, client_host: str | None) -> None:
    key, _ = throttle_key(email, client_host)
    with db.transaction(immediate=True) as conn:
        conn.execute("DELETE FROM auth_throttles WHERE key_hash = ?", (key,))


def action_subject_hash(account_id: str) -> str:
    return hashlib.sha256(f"action:{account_id}".encode()).hexdigest()


def action_throttle_key(action: str, account_id: str) -> str:
    return hashlib.sha256(f"action|{action}|{account_id}".encode()).hexdigest()


def action_locked_until(
    db: Database, action: str, account_id: str, *, now: datetime | None = None
) -> datetime | None:
    current = now or utc_now()
    return _locked_until(db, action_throttle_key(action, account_id), current)


def record_action_failure(
    db: Database, action: str, account_id: str, *, now: datetime | None = None
) -> None:
    current = now or utc_now()
    _record(
        db,
        action_throttle_key(action, account_id),
        action_subject_hash(account_id),
        current,
    )


def clear_action_failures(db: Database, action: str, account_id: str) -> None:
    with db.transaction(immediate=True) as conn:
        conn.execute(
            "DELETE FROM auth_throttles WHERE key_hash = ?",
            (action_throttle_key(action, account_id),),
        )
