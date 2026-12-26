"""Auth hardening tests: re-auth action throttles and dummy password verification."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from remote_jobs_agent.errors import AuthenticationError, RateLimitError, ValidationError


def test_reauth_action_throttle_locks_expires_and_resets(env, owner) -> None:
    accounts = env.services.accounts
    start = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    for _ in range(5):
        with pytest.raises(ValidationError):
            accounts.verify_account_password_for_action(
                owner.id, "wrongpassword", "export", now=start
            )
    with pytest.raises(RateLimitError) as locked:
        accounts.verify_account_password_for_action(
            owner.id, "longpassword123", "export", now=start + timedelta(minutes=1)
        )
    assert locked.value.retry_after and locked.value.retry_after > 0
    assert locked.value.message == "auth.reauth_throttled"
    # Independent action is not locked by export failures.
    accounts.verify_account_password_for_action(
        owner.id, "longpassword123", "delete_account", now=start
    )
    # After lockout window expiry, correct password succeeds and clears failures.
    accounts.verify_account_password_for_action(
        owner.id, "longpassword123", "export", now=start + timedelta(minutes=16)
    )
    with pytest.raises(ValidationError):
        accounts.verify_account_password_for_action(
            owner.id, "wrongpassword", "export", now=start + timedelta(minutes=16)
        )


def test_password_change_uses_reauth_action_throttle(env, owner) -> None:
    accounts = env.services.accounts
    start = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    for _ in range(5):
        with pytest.raises(ValidationError):
            accounts.change_password(
                actor=owner,
                current_password="wrongpassword",
                new_password="newlongpassword123",
                now=start,
            )
    with pytest.raises(RateLimitError):
        accounts.change_password(
            actor=owner,
            current_password="longpassword123",
            new_password="newlongpassword123",
            now=start + timedelta(minutes=1),
        )


def test_unknown_email_login_runs_dummy_argon2_verify(env, monkeypatch) -> None:
    import remote_jobs_agent.auth.passwords as passwords

    calls: list[int] = []
    original = passwords.verify_password

    def counted(password: str, encoded_hash: str) -> bool:
        calls.append(1)
        return original(password, encoded_hash)

    monkeypatch.setattr(passwords, "verify_password", counted)
    with pytest.raises(AuthenticationError):
        env.services.accounts.authenticate(
            email="nobody@example.invalid", password="somepassword123", client_host="127.0.0.1"
        )
    assert len(calls) == 1


def test_session_expiry_idle_revocation_and_password_change_revokes(env, owner) -> None:
    from datetime import UTC, datetime, timedelta

    from remote_jobs_agent.auth import sessions

    t0 = datetime(2026, 12, 26, 9, 0, tzinfo=UTC)
    created = sessions.create_session(env.services.db, owner.id, now=t0)
    assert sessions.get_session(env.services.db, created.token, now=t0) is not None
    assert (
        sessions.get_session(
            env.services.db,
            created.token,
            now=t0 + sessions.SESSION_IDLE_TTL + timedelta(seconds=1),
        )
        is None
    )
    with env.services.db.connect() as conn:
        row = conn.execute("SELECT revoked_at FROM sessions WHERE id = ?", (created.id,)).fetchone()
        assert row["revoked_at"] is not None

    absolute = sessions.create_session(env.services.db, owner.id, now=t0)
    # Touch keeps idle alive but cannot exceed absolute expiry.
    sessions.get_session(env.services.db, absolute.token, now=t0 + timedelta(hours=11))
    assert (
        sessions.get_session(
            env.services.db,
            absolute.token,
            now=t0 + sessions.SESSION_ABSOLUTE_TTL + timedelta(seconds=1),
        )
        is None
    )

    revoked = sessions.create_session(env.services.db, owner.id, now=t0)
    sessions.revoke_session(env.services.db, revoked.id, now=t0)
    assert sessions.get_session(env.services.db, revoked.token, now=t0) is None

    active = sessions.create_session(env.services.db, owner.id, now=t0)
    env.services.accounts.change_password(
        actor=owner,
        current_password="longpassword123",
        new_password="newlongpassword123",
        now=t0 + timedelta(seconds=1),
    )
    assert sessions.get_session(env.services.db, active.token, now=t0) is None
