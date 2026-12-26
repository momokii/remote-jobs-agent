"""Privacy-data tests: inventory, export, delete, retention, consent, log redaction."""

from __future__ import annotations

import io
import json
import logging
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from remote_jobs_agent.errors import ConflictError, NotFoundError, ValidationError
from remote_jobs_agent.services.privacy import (
    DATA_INVENTORY,
    install_log_redaction,
    redact_sensitive_text,
)
from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource

FIXTURES = Path(__file__).parent / "fixtures"
AS_OF = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def _setup_profile(env, owner):
    profile = env.services.profiles.create_profile(owner.id, name="Backend")
    env.services.profiles.set_profile_data(
        owner.id,
        profile.id,
        {
            "full_name": "Example Candidate",
            "email": "example@example.invalid",
            "standard_answers": {"why_role": "Because examples."},
        },
    )
    env.services.profiles.upload_resume(
        owner.id,
        profile.id,
        filename="resume.pdf",
        content_type="application/pdf",
        data=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\nsecret resume bytes",
    )
    env.services.profiles.set_llm_settings(
        owner.id, profile.id, {"enabled": True, "allow_profile_data": True}
    )
    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    result = env.services.scan.start_scan(
        owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF
    )
    matches = env.services.scan.latest_matches(owner.id, profile.id)
    env.services.drafts.generate(owner.id, profile.id, matches[0].job.id)
    env.services.delivery.on_scan_finished(
        owner.id, profile.id, result.run_id, trigger="manual", now=AS_OF
    )
    env.services.vault.set_secret(owner.id, "llm.opencode_go_api_key", "llm-secret-value")
    return profile, result.run_id


def test_data_inventory_covers_every_table(env) -> None:
    tables = set(env.services.db.table_names())
    inventory_tables = {item for scope in DATA_INVENTORY for item in scope.storage}
    missing = tables - inventory_tables
    assert missing == set(), f"tables missing from data inventory: {missing}"
    ids = {scope.id for scope in DATA_INVENTORY}
    assert {
        "account",
        "profiles",
        "vault",
        "scan_data",
        "llm",
        "review_tracker",
        "scheduler_delivery",
        "privacy",
        "logs",
        "system",
    } <= ids
    assert all(scope.title_key.startswith("privacy.inventory.scope.") for scope in DATA_INVENTORY)


def test_export_zip_contains_user_data_and_excludes_secrets(env, owner, member) -> None:
    profile, _run_id = _setup_profile(env, owner)
    member_profile = env.services.profiles.create_profile(member.id, name="Member Only")
    env.services.profiles.set_profile_data(
        member.id, member_profile.id, {"full_name": "Other Account Person"}
    )
    archive = env.services.export.export_account(owner.id, now=AS_OF)
    assert archive.filename.startswith("rja-export-")
    assert archive.content_bytes.startswith(b"PK")
    with zipfile.ZipFile(io.BytesIO(archive.content_bytes)) as zf:
        names = set(zf.namelist())
        assert {"manifest.json", "account.json", "scan_runs.json", "llm_usage.json"} <= names
        assert f"profiles/{profile.slug}/profile.json" in names
        assert f"profiles/{profile.slug}/resume.pdf" in names
        assert any(name.endswith(".md") for name in names if "/drafts/" in name)
        assert f"profiles/{profile.slug}/tracker.json" in names
        assert f"profiles/{profile.slug}/inbox.json" in names
        assert all("Member Only" not in name for name in names)
        manifest = json.loads(zf.read("manifest.json"))
        assert manifest["account_id"] == owner.id
        assert manifest["counts"]["profiles"] == 1
        profile_payload = json.loads(zf.read(f"profiles/{profile.slug}/profile.json"))
        assert profile_payload["profile_data"]["full_name"] == "Example Candidate"
        assert profile_payload["resumes"][0]["content_type"] == "application/pdf"
        assert "storage_path" not in profile_payload["resumes"][0]
        expected_pdf = (
            b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\nsecret resume bytes"
        )
        assert zf.read(f"profiles/{profile.slug}/resume.pdf") == expected_pdf
        all_text = "".join(
            zf.read(name).decode("utf-8", errors="ignore")
            for name in names
            if not name.endswith(".pdf") and not name.endswith(".zip")
        )
        assert "$argon2id$" not in all_text
        assert "llm-secret-value" not in all_text
        assert "Other Account Person" not in all_text
        assert "session_id" not in all_text.lower()
        raw = archive.content_bytes
        assert b"$argon2id$" not in raw
        assert b"llm-secret-value" not in raw
    with env.services.db.connect() as conn:
        event = conn.execute(
            "SELECT event_type, metadata_json FROM security_events "
            "WHERE account_id = ? AND event_type = 'export_generated'",
            (owner.id,),
        ).fetchone()
        assert event is not None
        assert event["metadata_json"] == "{}"


def test_delete_profile_and_account_with_cascades(env, owner, member) -> None:
    profile, _run_id = _setup_profile(env, member)
    member_profile_dir = env.settings.data_dir / "accounts" / member.id
    assert member_profile_dir.exists()
    env.services.delete.delete_profile(member.id, profile.id)
    assert not (member_profile_dir / "profiles" / profile.id).exists()
    with env.services.db.connect() as conn:
        assert (
            conn.execute(
                "SELECT COUNT(*) AS c FROM profiles WHERE id = ?", (profile.id,)
            ).fetchone()["c"]
            == 0
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) AS c FROM draft_packets WHERE profile_id = ?", (profile.id,)
            ).fetchone()["c"]
            == 0
        )
    with pytest.raises(NotFoundError):
        env.services.delete.delete_profile(member.id, profile.id)

    # Create a fresh member and account data, then delete account.
    invite = env.services.accounts.create_invite(actor=owner, email="member2@example.invalid")
    member2 = env.services.accounts.accept_invite(
        token=invite.token,
        display_name="Member Two",
        password="memberpassword123",
        consent_accepted=True,
    )
    p2, _run = _setup_profile(env, member2)
    del p2
    env.services.delete.delete_account(member2.id)
    assert not (env.settings.data_dir / "accounts" / member2.id).exists()
    with env.services.db.connect() as conn:
        for table in (
            "profiles",
            "scan_runs",
            "scan_fetches",
            "profile_matches",
            "draft_packets",
            "tracker_events",
            "digests",
            "delivery_outbox",
            "llm_usage",
            "llm_cache",
        ):
            count = conn.execute(
                f"SELECT COUNT(*) AS c FROM {table} WHERE account_id = ?", (member2.id,)
            ).fetchone()["c"]
            assert count == 0, table
        assert (
            conn.execute(
                "SELECT COUNT(*) AS c FROM account_keys WHERE account_id = ?", (member2.id,)
            ).fetchone()["c"]
            == 0
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) AS c FROM account_secrets WHERE account_id = ?", (member2.id,)
            ).fetchone()["c"]
            == 0
        )
    # owner intact
    assert env.services.accounts.get_account(owner.id).email == "owner@example.invalid"
    # Last owner with other accounts cannot delete.
    with pytest.raises(ConflictError):
        env.services.delete.delete_account(owner.id)


def test_retention_cleanup_fake_clock(env, owner) -> None:
    profile, run_id = _setup_profile(env, owner)
    now = datetime(2027, 1, 1, tzinfo=UTC)
    old = "2026-10-01T00:00:00Z"
    with env.services.db.transaction(immediate=True) as conn:
        # Expired session and pre-auth
        conn.execute(
            "INSERT INTO sessions(id, account_id, token_hash, csrf_token, created_at, "
            "last_seen_at, expires_at, revoked_at) "
            "VALUES ('s-old', ?, 'th-old', 'c', ?, ?, ?, NULL)",
            (owner.id, old, old, old),
        )
        conn.execute(
            "INSERT INTO pre_auth_sessions(id, token_hash, csrf_token, created_at, expires_at) "
            "VALUES ('p-old', 'pth', 'c', ?, ?)",
            (old, old),
        )
        conn.execute(
            "INSERT INTO security_events(id, account_id, event_type, metadata_json, created_at) "
            "VALUES ('se-old', ?, 'old_event', '{}', ?)",
            (owner.id, old),
        )
        conn.execute(
            "INSERT INTO llm_cache(cache_key, account_id, purpose, response_ciphertext, "
            "created_at, expires_at) VALUES ('cache-old', ?, 'plan', 'v1:x', ?, ?)",
            (owner.id, old, old),
        )
        conn.execute(
            "INSERT INTO source_query_cache(cache_key, source, query_json, response_body, "
            "fetched_at, expires_at) VALUES ('q-old', 'freehire', '{}', '{}', ?, ?)",
            (old, old),
        )
        # Old unreferenced job and old referenced job
        for job_id in ("job-old-free", "job-old-ref"):
            conn.execute(
                "INSERT INTO jobs(job_id, source, source_id, title, company, link_kind, "
                "source_type, updated_at) VALUES (?, 'freehire', ?, 'Old', 'Co', 'unknown', "
                "'ats', ?)",
                (job_id, job_id, old),
            )
        conn.execute(
            "INSERT INTO profile_job_state(profile_id, account_id, job_id, status, unread, "
            "updated_at) VALUES (?, ?, 'job-old-ref', 'new', 1, ?)",
            (profile.id, owner.id, old),
        )
        conn.execute(
            "UPDATE digests SET created_at = ? WHERE profile_id = ? AND run_id = ?",
            (old, profile.id, run_id),
        )
        digest_id = conn.execute(
            "SELECT id FROM digests WHERE profile_id = ? AND run_id = ?",
            (profile.id, run_id),
        ).fetchone()["id"]
        existing_outbox = conn.execute(
            "SELECT id FROM delivery_outbox WHERE profile_id = ? AND run_id = ?",
            (profile.id, run_id),
        ).fetchone()
        if existing_outbox is None:
            conn.execute(
                "INSERT INTO delivery_outbox(id, account_id, profile_id, run_id, digest_id, "
                "channel_kind, payload_ciphertext, status, attempts, created_at) VALUES "
                "('out-old', ?, ?, ?, ?, 'email', 'v1:x', 'sent', 1, ?)",
                (owner.id, profile.id, run_id, digest_id, old),
            )
        else:
            conn.execute(
                "UPDATE delivery_outbox SET created_at = ?, status = 'sent' WHERE id = ?",
                (old, existing_outbox["id"]),
            )
        conn.execute(
            "INSERT INTO llm_usage(id, account_id, profile_id, purpose, model, cached, success, "
            "created_at) VALUES ('use-old', ?, ?, 'plan', 'deepseek-v4.1-flash', 0, 1, ?)",
            (owner.id, profile.id, old),
        )
    env.services.retention.update_settings(
        owner.id,
        {
            "job_cache_days": 1,
            "llm_cache_days": 1,
            "digest_days": 1,
            "delivery_outbox_days": 1,
            "llm_usage_days": 1,
            "security_log_days": 1,
        },
    )
    report = env.services.retention.cleanup(now=now)
    assert report.counts["sessions"] >= 1
    assert report.counts["pre_auth_sessions"] >= 1
    assert report.counts["llm_cache"] >= 1
    assert report.counts["source_query_cache"] >= 1
    assert report.counts["jobs"] >= 1
    assert report.counts["scan_runs"] >= 1
    assert report.counts["profile_matches"] >= 1
    assert report.counts["scan_fetches"] >= 1
    with env.services.db.connect() as conn:
        assert conn.execute("SELECT 1 FROM sessions WHERE id='s-old'").fetchone() is None
        assert conn.execute("SELECT 1 FROM jobs WHERE job_id='job-old-free'").fetchone() is None
        assert conn.execute("SELECT 1 FROM jobs WHERE job_id='job-old-ref'").fetchone() is not None
        assert conn.execute(
            "SELECT 1 FROM scan_runs WHERE account_id = ?", (owner.id,)
        ).fetchone() is None
        assert conn.execute(
            "SELECT 1 FROM scan_run_profiles WHERE account_id = ?", (owner.id,)
        ).fetchone() is None
        assert conn.execute(
            "SELECT 1 FROM scan_fetches WHERE account_id = ?", (owner.id,)
        ).fetchone() is None
        assert conn.execute(
            "SELECT 1 FROM profile_matches WHERE account_id = ?", (owner.id,)
        ).fetchone() is None
        assert conn.execute("SELECT 1 FROM profiles WHERE id = ?", (profile.id,)).fetchone()
        assert conn.execute("SELECT COUNT(*) AS c FROM draft_packets").fetchone()["c"] >= 1
        assert conn.execute("SELECT COUNT(*) AS c FROM tracker_events").fetchone()["c"] >= 1
        assert conn.execute("SELECT 1 FROM llm_usage WHERE id='use-old'").fetchone() is None
        assert conn.execute("SELECT COUNT(*) AS c FROM delivery_outbox").fetchone()["c"] == 0


def test_consent_status_record_and_withdraw(env, owner) -> None:
    profile, _run_id = _setup_profile(env, owner)
    consent = env.services.consent
    status = consent.status(owner.id)
    assert status["terms"] is True
    assert status["llm_profile_data"] is True
    env.services.delivery.configure_channel(
        owner.id,
        "email",
        {
            "host": "smtp.example.test",
            "port": 587,
            "username": "u",
            "password": "p",
            "from_address": "a@example.test",
            "to_address": "b@example.test",
            "security": "starttls",
        },
        enabled=True,
    )
    env.services.profiles.set_delivery(owner.id, profile.id, {"email_enabled": True})
    assert consent.status(owner.id)["email_delivery"] is True
    consent.record(owner.id, "llm_drafting", granted=True, profile_id=profile.id)
    consent.withdraw(owner.id, "llm_profile_data", profile_id=profile.id)
    assert consent.status(owner.id)["llm_profile_data"] is False
    updated = env.services.profiles.get_profile(owner.id, profile.id)
    assert updated.llm_settings["enabled"] is False
    consent.withdraw(owner.id, "email_delivery")
    assert consent.status(owner.id)["email_delivery"] is False
    assert env.services.delivery.get_channel_status(owner.id, "email").enabled is False
    with pytest.raises(ValidationError):
        consent.withdraw(owner.id, "terms")
    with pytest.raises(ValidationError):
        consent.record(owner.id, "bogus", granted=True)
    history = consent.history(owner.id)
    assert any(entry.consent_type == "terms" and entry.granted for entry in history)
    assert any(entry.consent_type == "profile_storage" and entry.granted for entry in history)
    assert any(entry.consent_type == "llm_profile_data" and not entry.granted for entry in history)


def test_log_redaction_filters_secrets(caplog) -> None:
    install_log_redaction()
    logger = logging.getLogger("remote_jobs_agent.test")
    with caplog.at_level(logging.INFO):
        logger.info("login failed password=supersecret token=abc123")
        logger.info("normal message account=example@example.invalid")  # no key=secret pattern
    assert "supersecret" not in caplog.text
    assert "abc123" not in caplog.text
    assert "[REDACTED]" in caplog.text
    assert "Bearer xyz" not in redact_sensitive_text("Authorization: Bearer xyz")
    assert redact_sensitive_text("password=abc token=def") == (
        "password=[REDACTED] token=[REDACTED]"
    )


def test_invite_accept_records_terms_grant_and_withdrawal_records_both_llm_types(env, member):
    history = env.services.consent.history(member.id)
    assert any(entry.consent_type == "terms" and entry.granted for entry in history)
    del history
    profile = env.services.profiles.create_profile(member.id, name="Consent Test")
    env.services.profiles.set_llm_settings(
        member.id, profile.id, {"enabled": True, "allow_profile_data": True}
    )
    env.services.consent.withdraw(member.id, "llm_profile_data", profile_id=profile.id)
    history = env.services.consent.history(member.id)
    revoked_types = {
        entry.consent_type
        for entry in history
        if not entry.granted and entry.profile_id == profile.id
    }
    assert {"llm_profile_data", "llm_drafting"} <= revoked_types


def test_retention_scan_pruning_is_per_account(env, owner, member) -> None:
    _owner_profile, _owner_run = _setup_profile(env, owner)
    member_profile, _member_run = _setup_profile(env, member)
    env.services.retention.update_settings(
        owner.id,
        {
            "job_cache_days": 1,
            "llm_cache_days": 1,
            "digest_days": 1,
            "delivery_outbox_days": 1,
            "llm_usage_days": 1,
            "security_log_days": 1,
        },
    )
    report = env.services.retention.cleanup(now=AS_OF + timedelta(days=10))
    assert report.counts["scan_runs"] >= 1
    with env.services.db.connect() as conn:
        assert (
            conn.execute(
                "SELECT COUNT(*) AS c FROM scan_runs WHERE account_id = ?", (owner.id,)
            ).fetchone()["c"]
            == 0
        )
        assert (
            conn.execute(
                "SELECT COUNT(*) AS c FROM scan_runs WHERE account_id = ?", (member.id,)
            ).fetchone()["c"]
            >= 1
        )
        assert conn.execute("SELECT 1 FROM profiles WHERE id = ?", (member_profile.id,)).fetchone()


def test_retention_keeps_scan_run_metadata_while_digest_is_retained(env, owner) -> None:
    _profile, run_id = _setup_profile(env, owner)
    env.services.retention.update_settings(
        owner.id,
        {
            "job_cache_days": 1,
            "llm_cache_days": 1,
            "digest_days": 365,
            "delivery_outbox_days": 1,
            "llm_usage_days": 1,
            "security_log_days": 1,
        },
    )
    report = env.services.retention.cleanup(now=AS_OF + timedelta(days=10))
    assert report.counts.get("scan_runs", 0) == 0
    with env.services.db.connect() as conn:
        assert conn.execute("SELECT 1 FROM scan_runs WHERE id = ?", (run_id,)).fetchone()
        assert conn.execute(
            "SELECT 1 FROM digests WHERE run_id = ?", (run_id,)
        ).fetchone()
        assert conn.execute(
            "SELECT 1 FROM scan_run_profiles WHERE run_id = ?", (run_id,)
        ).fetchone()
        assert conn.execute(
            "SELECT 1 FROM profile_matches WHERE run_id = ?", (run_id,)
        ).fetchone() is None


def test_retention_orphan_resume_cleanup_and_account_delete_removes_vault_rows(env, owner) -> None:
    profile, _run = _setup_profile(env, owner)
    resume_root = (
        env.settings.data_dir / "accounts" / owner.id / "profiles" / profile.id / "resumes"
    )
    resume_root.mkdir(parents=True, exist_ok=True)
    orphan = resume_root / "orphan-id.enc"
    orphan.write_bytes(b"RJA1orphan")
    report = env.services.retention.cleanup(now=AS_OF + timedelta(days=1))
    assert report.counts["orphan_resume_files"] >= 1
    assert not orphan.exists()
    # Account deletion atomically removes vault key/secret rows, even without vault helper.
    env.services.vault.set_secret(owner.id, "llm.opencode_go_api_key", "secret")
    with env.services.db.connect() as conn:
        assert conn.execute(
            "SELECT 1 FROM account_keys WHERE account_id = ?", (owner.id,)
        ).fetchone()
        assert conn.execute(
            "SELECT 1 FROM account_secrets WHERE account_id = ?", (owner.id,)
        ).fetchone()
    env.services.delete.delete_account(owner.id)
    with env.services.db.connect() as conn:
        assert conn.execute(
            "SELECT 1 FROM account_keys WHERE account_id = ?", (owner.id,)
        ).fetchone() is None
        assert conn.execute(
            "SELECT 1 FROM account_secrets WHERE account_id = ?", (owner.id,)
        ).fetchone() is None


def test_delete_cleanup_failures_are_logged_not_silent(env, owner, caplog, monkeypatch) -> None:
    import shutil

    from remote_jobs_agent.services.privacy import DeleteService

    profile, _run = _setup_profile(env, owner)
    profile_dir = env.settings.data_dir / "accounts" / owner.id / "profiles" / profile.id
    assert profile_dir.exists()

    def failing_rmtree(path, *args, **kwargs):
        raise OSError("filesystem busy")

    monkeypatch.setattr(shutil, "rmtree", failing_rmtree)
    with caplog.at_level("WARNING", logger="remote_jobs_agent.services.privacy"):
        env.services.delete.delete_profile(owner.id, profile.id)
    assert any("failed to remove profile directory" in rec.message for rec in caplog.records)
    # Account deletion logs directory cleanup failure too, while vault rows are gone.
    account_dir = env.settings.data_dir / "accounts" / owner.id
    account_dir.mkdir(parents=True, exist_ok=True)
    caplog.clear()
    with caplog.at_level("WARNING", logger="remote_jobs_agent.services.privacy"):
        DeleteService(env.services.db, env.settings.data_dir).delete_account(owner.id)
    assert any("failed to remove account directory" in rec.message for rec in caplog.records)
    with env.services.db.connect() as conn:
        assert conn.execute("SELECT 1 FROM accounts WHERE id = ?", (owner.id,)).fetchone() is None
        assert (
            conn.execute(
                "SELECT 1 FROM account_keys WHERE account_id = ?", (owner.id,)
            ).fetchone()
            is None
        )


def test_retention_orphan_sweep_keys_secrets_dirs_and_idempotence(env, owner) -> None:
    import os

    from remote_jobs_agent.services.privacy import RetentionService

    probe = env.settings.data_dir / "accounts" / "ghost-account"
    (probe / "profiles" / "ghost-profile").mkdir(parents=True)
    (probe / "profiles" / "ghost-profile" / "keep.txt").write_text("orphan")
    outside = env.settings.data_dir / "outside.txt"
    outside.write_text("keep")
    link = env.settings.data_dir / "accounts" / "outside-link"
    os.symlink(outside, link)
    with env.services.db.transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO account_keys(account_id, wrapped_key, created_at, updated_at) "
            "VALUES ('ghost-account', 'wrapped', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')"
        )
        conn.execute(
            "INSERT INTO account_secrets(account_id, name, value_ciphertext, updated_at) "
            "VALUES ('ghost-account', 'llm.api_key', 'cipher', '2026-01-01T00:00:00Z')"
        )
    orphan_resume = (
        env.settings.data_dir
        / "accounts"
        / owner.id
        / "profiles"
        / "ghost"
        / "resumes"
        / "ghost.enc"
    )
    orphan_resume.parent.mkdir(parents=True)
    orphan_resume.write_bytes(b"orphan")
    report = RetentionService(env.services.db, env.settings.data_dir).cleanup()
    assert report.counts["orphan_account_keys"] == 1
    assert report.counts["orphan_account_secrets"] == 1
    assert report.counts["orphan_account_dirs"] == 1
    assert report.counts["orphan_resume_files"] == 1
    assert not probe.exists()
    assert outside.read_text() == "keep"
    assert link.is_symlink()
    with env.services.db.connect() as conn:
        keys = conn.execute(
            "SELECT 1 FROM account_keys WHERE account_id = 'ghost-account'"
        ).fetchone()
        secrets = conn.execute(
            "SELECT 1 FROM account_secrets WHERE account_id = 'ghost-account'"
        ).fetchone()
        assert keys is None and secrets is None
    second = RetentionService(env.services.db, env.settings.data_dir).cleanup()
    assert "orphan_account_keys" not in second.counts
    assert "orphan_account_secrets" not in second.counts
    assert "orphan_account_dirs" not in second.counts
