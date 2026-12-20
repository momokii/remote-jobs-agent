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


def locked_until(
    db: Database, email: str, client_host: str | None, *, now: datetime | None = None
) -> datetime | None:
    current = now or utc_now()
    key, _ = throttle_key(email, client_host)
    with db.connect() as conn:
        row = conn.execute(
            "SELECT locked_until FROM auth_throttles WHERE key_hash = ?", (key,)
        ).fetchone()
    if row is None or row["locked_until"] is None:
        return None
    locked = from_iso(row["locked_until"])
    return locked if locked > current else None


def record_failure(
    db: Database, email: str, client_host: str | None, *, now: datetime | None = None
) -> None:
    current = now or utc_now()
    key, e_hash = throttle_key(email, client_host)
    with db.transaction(immediate=True) as conn:
        row = conn.execute(
            "SELECT failures, window_started_at, locked_until FROM auth_throttles "
            "WHERE key_hash = ?",
            (key,),
        ).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO auth_throttles(key_hash, email_hash, failures, window_started_at, "
                "locked_until) VALUES (?, ?, 1, ?, NULL)",
                (key, e_hash, to_iso(current)),
            )
            return
        window_started = from_iso(row["window_started_at"])
        failures = row["failures"]
        if current - window_started > WINDOW:
            failures = 0
            window_started = current
        failures += 1
        locked = None
        if failures >= MAX_FAILURES:
            locked = to_iso(current + LOCKOUT)
        conn.execute(
            "UPDATE auth_throttles SET failures = ?, window_started_at = ?, locked_until = ? "
            "WHERE key_hash = ?",
            (failures, to_iso(window_started), locked, key),
        )


def clear_failures(db: Database, email: str, client_host: str | None) -> None:
    key, _ = throttle_key(email, client_host)
    with db.transaction(immediate=True) as conn:
        conn.execute("DELETE FROM auth_throttles WHERE key_hash = ?", (key,))
