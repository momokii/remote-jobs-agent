"""Scheduler math/worker and delivery/digest/outbox tests."""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from remote_jobs_agent.errors import NotFoundError, ValidationError
from remote_jobs_agent.services.delivery import DeliveryError, DeliveryService
from remote_jobs_agent.services.scheduler import SchedulerService, compute_next_run
from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.http import HttpResponse
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource
from remote_jobs_agent.web.pagination import PageQuery

FIXTURES = Path(__file__).parent / "fixtures"
AS_OF = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def _profile_with_scan(env, owner):
    profile = env.services.profiles.create_profile(
        owner.id,
        name="Backend",
        criteria={
            "version": 2,
            "titles_any": ["backend", "go", "software engineer", "platform engineer"],
            "skills_any": ["go", "python", "kubernetes"],
            "seniority": ["middle", "senior"],
            "remote": {"countries": ["ID"], "regions": ["apac"]},
            "max_age_days": 7,
            "exclude_agencies": True,
            "limit": 10,
        },
    )
    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    result = env.services.scan.start_scan(
        owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF
    )
    return profile, result.run_id


def test_compute_next_run_modes_timezone_dst() -> None:
    now = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)
    assert compute_next_run({"mode": "manual"}, now) is None
    assert (
        compute_next_run(
            {"mode": "interval", "interval_minutes": 30, "timezone": "UTC", "enabled": False}, now
        )
        is None
    )
    assert compute_next_run(
        {"mode": "interval", "interval_minutes": 30, "timezone": "UTC", "enabled": True}, now
    ) == now + timedelta(minutes=30)
    later = compute_next_run(
        {"mode": "daily", "time": "09:00", "timezone": "UTC", "enabled": True},
        datetime(2026, 12, 19, 8, 0, tzinfo=UTC),
    )
    assert later == datetime(2026, 12, 19, 9, 0, tzinfo=UTC)
    tomorrow = compute_next_run(
        {"mode": "daily", "time": "09:00", "timezone": "UTC", "enabled": True},
        datetime(2026, 12, 19, 10, 0, tzinfo=UTC),
    )
    assert tomorrow == datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    weekly = compute_next_run(
        {
            "mode": "weekly",
            "time": "09:00",
            "weekday": 0,
            "timezone": "UTC",
            "enabled": True,
        },
        datetime(2026, 12, 19, 10, 0, tzinfo=UTC),  # Saturday
    )
    assert weekly == datetime(2026, 12, 21, 9, 0, tzinfo=UTC)  # Monday
    # Timezone conversion: 09:00 Asia/Jakarta = 02:00 UTC.
    jakarta = compute_next_run(
        {"mode": "daily", "time": "09:00", "timezone": "Asia/Jakarta", "enabled": True},
        datetime(2026, 12, 19, 0, 0, tzinfo=UTC),
    )
    assert jakarta == datetime(2026, 12, 19, 2, 0, tzinfo=UTC)
    # DST spring-forward: 02:30 in New York does not exist on 2026-03-08.
    dst_now = datetime(2026, 3, 8, 6, 0, tzinfo=UTC)  # 01:00 local EST
    dst_next = compute_next_run(
        {"mode": "daily", "time": "02:30", "timezone": "America/New_York", "enabled": True},
        dst_now,
    )
    assert dst_next is not None
    local = dst_next.astimezone(ZoneInfo("America/New_York"))
    assert local.date().isoformat() == "2026-03-08"
    assert local.hour == 3 and local.minute == 30
    # Ambiguous fall-back picks fold=0 (first occurrence).
    fall_now = datetime(2026, 11, 1, 4, 0, tzinfo=UTC)  # 00:00 local EDT
    fall_next = compute_next_run(
        {"mode": "daily", "time": "01:30", "timezone": "America/New_York", "enabled": True},
        fall_now,
    )
    assert fall_next == datetime(2026, 11, 1, 5, 30, tzinfo=UTC)


def test_digest_in_app_idempotent_and_isolation(env, owner, member) -> None:
    profile, run_id = _profile_with_scan(env, owner)
    delivery = env.services.delivery
    first = delivery.on_scan_finished(owner.id, profile.id, run_id, trigger="manual", now=AS_OF)
    assert first.enqueued == []
    again = delivery.on_scan_finished(owner.id, profile.id, run_id, trigger="manual", now=AS_OF)
    assert again.digest_id == first.digest_id
    page = delivery.list_digests(owner.id, profile.id, page=PageQuery())
    assert page.total == 1
    digest = delivery.get_digest(owner.id, profile.id, first.digest_id)
    assert "Senior Go Engineer" in digest.content_text
    assert "No application was submitted" in digest.content_text
    with pytest.raises(NotFoundError):
        delivery.list_digests(member.id, profile.id, page=PageQuery())
    with pytest.raises(NotFoundError):
        delivery.get_digest(member.id, profile.id, first.digest_id)


def _public_resolver(host: str, port: int):
    del host
    return [(2, 1, 6, "", ("93.184.216.34", port))]


def test_channel_config_encrypted_and_validation(env, owner) -> None:
    delivery = env.services.delivery
    assert delivery.get_channel_status(owner.id, "email").configured is False
    with pytest.raises(ValidationError):
        delivery.configure_channel(owner.id, "email", {"host": "x"}, enabled=True)
    with pytest.raises(ValidationError):
        delivery.configure_channel(
            owner.id,
            "webhook",
            {"url": "http://example.test/hook", "secret": "x" * 20},
            enabled=True,
        )
    with pytest.raises(ValidationError):
        delivery.configure_channel(
            owner.id,
            "webhook",
            {"url": "https://example.test/hook", "secret": "short"},
            enabled=True,
        )
    email_config = {
        "host": "smtp.example.test",
        "port": 587,
        "username": "user",
        "password": "email-secret-password",
        "from_address": "sender@example.test",
        "to_address": "user@example.test",
        "security": "starttls",
    }
    delivery.configure_channel(owner.id, "email", email_config, enabled=True)
    status = delivery.get_channel_status(owner.id, "email")
    assert status.configured is True and status.enabled is True
    assert "email-secret-password" not in repr(status)
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT config_ciphertext FROM delivery_channels WHERE kind = 'email'"
        ).fetchone()
        assert row["config_ciphertext"].startswith("v1:")
        assert "email-secret-password" not in row["config_ciphertext"]
    # Blank password keeps existing secret on update.
    email_config["password"] = ""
    email_config["port"] = 465
    email_config["security"] = "ssl"
    delivery.configure_channel(owner.id, "email", email_config, enabled=True)
    configured = delivery._get_channel_config(owner.id, "email")
    assert configured is not None
    assert configured[0]["password"] == "email-secret-password"
    assert configured[0]["port"] == 465


def test_scheduled_outbox_delivery_retry_and_signature(env, owner) -> None:
    profile, run_id = _profile_with_scan(env, owner)
    profile = env.services.profiles.set_delivery(
        owner.id, profile.id, {"email_enabled": True, "webhook_enabled": True}
    )
    sent_emails: list[tuple[dict, str, str, str]] = []
    sent_webhooks: list[tuple[dict, bytes, dict]] = []

    def email_transport(config, subject, body, to_address):
        sent_emails.append((config, subject, body, to_address))

    def webhook_transport(config, body_bytes, headers, timeout):
        sent_webhooks.append((config, body_bytes, headers))

    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        email_transport=email_transport,
        webhook_transport=webhook_transport,
        clock=lambda: AS_OF,
        resolver=_public_resolver,
    )
    delivery.configure_channel(
        owner.id,
        "email",
        {
            "host": "smtp.example.test",
            "port": 587,
            "username": "user",
            "password": "secretpass",
            "from_address": "sender@example.test",
            "to_address": "user@example.test",
            "security": "starttls",
        },
        enabled=True,
    )
    webhook_secret = "webhook-secret-123456"
    delivery.configure_channel(
        owner.id,
        "webhook",
        {"url": "https://hooks.example.test/digest", "secret": webhook_secret},
        enabled=True,
    )
    result = delivery.on_scan_finished(owner.id, profile.id, run_id, trigger="schedule", now=AS_OF)
    assert set(result.enqueued) == {"email", "webhook"}
    with env.services.db.connect() as conn:
        rows = conn.execute(
            "SELECT channel_kind, status, attempts FROM delivery_outbox ORDER BY channel_kind"
        ).fetchall()
        assert {row["channel_kind"] for row in rows} == {"email", "webhook"}
        assert all(row["status"] == "pending" and row["attempts"] == 0 for row in rows)
    tick = delivery.process_outbox(now=AS_OF)
    assert tick.sent == 2 and tick.failed == 0
    assert len(sent_emails) == 1
    _config, subject, body, to_address = sent_emails[0]
    assert to_address == "user@example.test"
    assert "Job scan digest" in subject
    assert "No application was submitted" in body
    assert len(sent_webhooks) == 1
    _wconfig, body_bytes, headers = sent_webhooks[0]
    expected = hmac.new(webhook_secret.encode(), body_bytes, hashlib.sha256).hexdigest()
    assert headers["X-RJA-Signature"] == f"sha256={expected}"
    assert headers["X-RJA-Idempotency-Key"] == f"{run_id}:webhook"
    payload = json.loads(body_bytes)
    assert payload["event"] == "digest.created"
    assert "profile_data" not in payload

    with env.services.db.connect() as conn:
        statuses = [
            row["status"] for row in conn.execute("SELECT status FROM delivery_outbox").fetchall()
        ]
    assert statuses == ["sent", "sent"]
    # Running outbox again does nothing.
    assert delivery.process_outbox(now=AS_OF).processed == 0


def test_outbox_failure_retry_backoff_and_max_attempts(env, owner) -> None:
    profile, run_id = _profile_with_scan(env, owner)
    profile = env.services.profiles.set_delivery(owner.id, profile.id, {"webhook_enabled": True})
    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        webhook_transport=lambda *args: (_ for _ in ()).throw(DeliveryError("boom")),
        clock=lambda: AS_OF,
        resolver=_public_resolver,
    )
    delivery.configure_channel(
        owner.id,
        "webhook",
        {"url": "https://hooks.example.test/digest", "secret": "webhook-secret-123456"},
        enabled=True,
    )
    result = delivery.on_scan_finished(owner.id, profile.id, run_id, trigger="schedule", now=AS_OF)
    assert result.enqueued == ["webhook"]
    t0 = AS_OF
    assert delivery.process_outbox(now=t0).failed == 1
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT status, attempts, next_attempt_at, last_error_code FROM delivery_outbox"
        ).fetchone()
    assert row["status"] == "pending" and row["attempts"] == 1
    assert row["last_error_code"] == "boom"
    assert datetime.fromisoformat(row["next_attempt_at"].replace("Z", "+00:00")) == t0 + timedelta(
        seconds=60
    )
    # Not due yet.
    assert delivery.process_outbox(now=t0 + timedelta(seconds=30)).processed == 0
    assert delivery.process_outbox(now=t0 + timedelta(seconds=61)).failed == 1
    assert delivery.process_outbox(now=t0 + timedelta(seconds=61 + 301)).failed == 1
    with env.services.db.connect() as conn:
        row = conn.execute("SELECT status, attempts FROM delivery_outbox").fetchone()
    assert row["status"] == "failed" and row["attempts"] == 3


def test_send_test_rate_limit_and_private_host_block(env, owner) -> None:
    calls: list[str] = []
    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        email_transport=lambda *args: calls.append("email"),
        clock=lambda: AS_OF,
        resolver=_public_resolver,
    )
    delivery.configure_channel(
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
    delivery.send_test(owner.id, "email")
    assert calls == ["email"]
    with pytest.raises(ValidationError):
        delivery.send_test(owner.id, "email")

    def private_resolver(host: str, port: int):
        del host
        return [(2, 1, 6, "", ("127.0.0.1", port))]

    blocked_delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        resolver=private_resolver,
        clock=lambda: AS_OF,
    )
    with pytest.raises(ValidationError):
        blocked_delivery.configure_channel(
            owner.id,
            "webhook",
            {"url": "https://hooks.example.test/digest", "secret": "webhook-secret-123456"},
            enabled=True,
        )
    private_delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        resolver=_public_resolver,
        clock=lambda: AS_OF,
    )
    private_delivery.configure_channel(
        owner.id,
        "webhook",
        {"url": "https://hooks.example.test/digest", "secret": "webhook-secret-123456"},
        enabled=True,
    )
    private_delivery._resolver = private_resolver
    with pytest.raises(DeliveryError) as excinfo:
        private_delivery.send_test(owner.id, "webhook")
    assert excinfo.value.code == "private_host_blocked"


def test_scheduler_due_scan_lock_failure_and_pause(env, owner) -> None:
    profile, _run_id = _profile_with_scan(env, owner)
    profile = env.services.profiles.set_schedule(
        owner.id,
        profile.id,
        {"mode": "interval", "interval_minutes": 30, "timezone": "UTC", "enabled": True},
    )
    base_now = datetime.now(UTC)
    scheduler = SchedulerService(
        env.services.db,
        env.services.profiles,
        env.services.scan,
        env.services.delivery,
        clock=lambda: base_now,
    )
    state = scheduler.ensure_schedule_state(owner.id, profile.id, now=base_now)
    assert state.next_run_at == (base_now + timedelta(minutes=30)).isoformat().replace(
        "+00:00", "Z"
    )
    # Not due yet.
    assert scheduler.run_due_scans(now=base_now).processed_profile_ids == []
    due_now = base_now + timedelta(minutes=31)
    result = scheduler.run_due_scans(now=due_now)
    assert result.processed_profile_ids == [profile.id]
    with env.services.db.connect() as conn:
        state_row = conn.execute(
            "SELECT * FROM schedule_state WHERE profile_id = ?", (profile.id,)
        ).fetchone()
    assert state_row["last_status"] == "succeeded"
    assert state_row["last_run_id"]
    assert datetime.fromisoformat(
        state_row["next_run_at"].replace("Z", "+00:00")
    ) == due_now + timedelta(minutes=30)
    assert env.services.delivery.list_digests(owner.id, profile.id, page=PageQuery()).total >= 1

    # Lock contention skips the tick.
    future = due_now + timedelta(hours=2)
    with env.services.db.transaction(immediate=True) as conn:
        conn.execute(
            "INSERT INTO scheduler_locks(lock_name, owner_id, acquired_at, expires_at) "
            "VALUES ('scheduler:global', 'other', ?, ?)",
            (
                datetime.now(UTC).isoformat().replace("+00:00", "Z"),
                (future + timedelta(hours=1)).isoformat().replace("+00:00", "Z"),
            ),
        )
    locked = scheduler.run_due_scans(now=future)
    assert locked.skipped_locked is True
    with env.services.db.transaction(immediate=True) as conn:
        conn.execute("DELETE FROM scheduler_locks")

    # Pause sets next_run null.
    scheduler.pause_profile(owner.id, profile.id)
    paused_profile = env.services.profiles.get_profile(owner.id, profile.id)
    assert paused_profile.schedule["enabled"] is False
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT next_run_at FROM schedule_state WHERE profile_id = ?", (profile.id,)
        ).fetchone()
    assert row["next_run_at"] is None


def test_scheduler_failure_updates_state_and_continues(env, owner) -> None:
    profile, _run_id = _profile_with_scan(env, owner)
    profile = env.services.profiles.set_schedule(
        owner.id,
        profile.id,
        {"mode": "interval", "interval_minutes": 30, "timezone": "UTC", "enabled": True},
    )
    base_now = datetime.now(UTC)

    class _BrokenScan:
        def start_scan(self, *args, **kwargs):
            raise RuntimeError("scan boom")

    class _StubDelivery:
        def on_scan_finished(self, *args, **kwargs):
            return None

    scheduler = SchedulerService(
        env.services.db,
        env.services.profiles,
        _BrokenScan(),  # type: ignore[arg-type]
        _StubDelivery(),  # type: ignore[arg-type]
        clock=lambda: base_now,
    )
    scheduler.ensure_schedule_state(owner.id, profile.id, now=base_now)
    result = scheduler.run_due_scans(now=base_now + timedelta(minutes=31))
    assert result.processed_profile_ids == [profile.id]
    assert result.errors == [profile.id]
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT last_status, next_run_at FROM schedule_state WHERE profile_id = ?",
            (profile.id,),
        ).fetchone()
    assert row["last_status"] == "failed"
    assert row["next_run_at"] is not None


def test_build_services_reads_allow_private_smtp_knob(monkeypatch, tmp_path) -> None:
    from remote_jobs_agent.web.app import build_services
    from remote_jobs_agent.web.config import Settings

    monkeypatch.setenv("RJA_ALLOW_PRIVATE_SMTP", "1")
    services = build_services(Settings(data_dir=tmp_path / "data", scheduler_enabled=False))
    assert services.delivery._allow_private_smtp is True


def test_smtp_private_override_never_allows_private_webhooks(env, owner) -> None:
    def private_resolver(host: str, port: int):
        del host
        return [(2, 1, 6, "", ("127.0.0.1", port))]

    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        allow_private_smtp=True,
        resolver=private_resolver,
        clock=lambda: AS_OF,
    )
    delivery.configure_channel(
        owner.id,
        "email",
        {
            "host": "localhost",
            "port": 1025,
            "username": "u",
            "password": "p",
            "from_address": "a@example.test",
            "to_address": "b@example.test",
            "security": "starttls",
        },
        enabled=True,
    )
    with pytest.raises(ValidationError):
        delivery.configure_channel(
            owner.id,
            "webhook",
            {"url": "https://hooks.internal.test/digest", "secret": "webhook-secret-123456"},
            enabled=True,
        )


def test_scheduler_skips_disabled_accounts_and_clears_their_next_run(env, owner, member) -> None:
    profile = env.services.profiles.create_profile(member.id, name="Member Scheduled")
    profile = env.services.profiles.set_schedule(
        member.id,
        profile.id,
        {"mode": "interval", "interval_minutes": 30, "timezone": "UTC", "enabled": True},
    )
    base_now = datetime.now(UTC)
    scheduler = SchedulerService(
        env.services.db,
        env.services.profiles,
        env.services.scan,
        env.services.delivery,
        clock=lambda: base_now,
    )
    state = scheduler.ensure_schedule_state(member.id, profile.id, now=base_now)
    assert state.next_run_at is not None
    with env.services.db.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE accounts SET disabled_at = ? WHERE id = ?",
            (base_now.isoformat().replace("+00:00", "Z"), member.id),
        )
    result = scheduler.run_due_scans(now=base_now + timedelta(minutes=31))
    assert profile.id not in result.processed_profile_ids
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT next_run_at FROM schedule_state WHERE profile_id = ?", (profile.id,)
        ).fetchone()
    assert row["next_run_at"] is None


def test_public_host_guard_rejects_empty_resolver(env, owner) -> None:
    def empty_resolver(host: str, port: int):
        return []

    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        resolver=empty_resolver,
        clock=lambda: AS_OF,
    )
    with pytest.raises(ValidationError) as excinfo:
        delivery.configure_channel(
            owner.id,
            "webhook",
            {"url": "https://hooks.example.test/digest", "secret": "x" * 16},
            enabled=True,
        )
    assert "resolved" in str(excinfo.value).lower() or "host" in str(excinfo.value).lower()


def test_scheduler_lock_renewal_uses_current_clock_and_fails_closed(env, owner) -> None:
    profile, _run_id = _profile_with_scan(env, owner)
    profile = env.services.profiles.set_schedule(
        owner.id,
        profile.id,
        {"mode": "interval", "interval_minutes": 30, "timezone": "UTC", "enabled": True},
    )
    now = [datetime.now(UTC)]
    scheduler = SchedulerService(
        env.services.db,
        env.services.profiles,
        env.services.scan,
        env.services.delivery,
        clock=lambda: now[0],
    )
    scheduler.ensure_schedule_state(owner.id, profile.id, now=now[0])
    owner_id = scheduler._acquire_global_lock(now[0])
    assert owner_id is not None
    now[0] = now[0] + timedelta(minutes=45)
    assert scheduler._renew_global_lock(owner_id, now[0] + timedelta(minutes=30)) is True
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT expires_at FROM scheduler_locks WHERE lock_name = 'scheduler:global'"
        ).fetchone()
    assert row is not None
    expires = datetime.fromisoformat(row["expires_at"].replace("Z", "+00:00"))
    assert expires > now[0] + timedelta(hours=1)
    assert scheduler._renew_global_lock("someone-else", now[0]) is False
    scheduler._release_global_lock(owner_id)


def test_delivery_webhook_pins_resolved_ip_and_resolves_once(env, owner, monkeypatch) -> None:
    calls: list[str] = []

    def resolver(host: str, port: int):
        calls.append(host)
        if len(calls) > 2:
            raise AssertionError("send must not resolve the hostname again")
        return [(2, 1, 6, "", ("93.184.216.34", port))]

    captured: dict[str, object] = {}

    def fake_http_request(method, url, **kwargs):
        captured.update({"method": method, "url": url, **kwargs})
        return HttpResponse(status=204, headers={}, body="", url=url)

    monkeypatch.setattr("remote_jobs_agent.services.delivery.http_request", fake_http_request)
    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        resolver=resolver,
        clock=lambda: AS_OF,
    )
    config = {"url": "https://hooks.example.test/digest", "secret": "webhook-secret-123456"}
    delivery.configure_channel(owner.id, "webhook", config, enabled=True)
    calls.clear()
    delivery._webhook_transport(config, b"{}", {"Content-Type": "application/json"}, 5.0)
    assert calls == ["hooks.example.test"]
    assert captured["method"] == "POST"
    assert captured["connect_ips"] == ("93.184.216.34",)
    assert captured["max_bytes"] == 64 * 1024
    assert captured["url"] == config["url"]


@pytest.mark.parametrize("security", ["starttls", "ssl"])
def test_delivery_smtp_pins_resolved_ip_and_resolves_once(
    env, owner, monkeypatch, security
) -> None:
    calls: list[str] = []
    addresses: list[tuple[str, int]] = []

    def resolver(host: str, port: int):
        calls.append(host)
        return [(2, 1, 6, "", ("93.184.216.34", port))]

    def fake_create_connection(address, timeout=None, source_address=None):
        addresses.append(address)
        raise OSError("stop after pinned connect")

    monkeypatch.setattr(
        "remote_jobs_agent.services.delivery.socket.create_connection", fake_create_connection
    )
    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        resolver=resolver,
        clock=lambda: AS_OF,
    )
    config = {
        "host": "smtp.example.test",
        "port": 587,
        "username": "u",
        "password": "p",
        "from_address": "a@example.test",
        "to_address": "b@example.test",
        "security": security,
    }
    with pytest.raises(OSError, match="stop after pinned connect"):
        delivery._default_email_transport(config, "subject", "body", "b@example.test")
    assert calls == ["smtp.example.test"]
    assert addresses == [("93.184.216.34", 587)]


def test_pinned_smtp_ssl_wraps_with_original_hostname(monkeypatch) -> None:
    from remote_jobs_agent.services import delivery as delivery_module

    captured: dict[str, object] = {}

    class FakeSocket:
        def close(self) -> None:
            pass

    def fake_create(address, timeout=None, source_address=None):
        captured["address"] = address
        return FakeSocket()

    class FakeContext:
        def wrap_socket(self, sock, *, server_hostname):
            captured["server_hostname"] = server_hostname
            return sock

    monkeypatch.setattr(delivery_module.socket, "create_connection", fake_create)
    client = object.__new__(delivery_module._PinnedSMTP_SSL)
    client._connect_ip = "93.184.216.34"
    client._host = "smtp.example.test"
    client.context = FakeContext()
    client.source_address = None
    client.debuglevel = 0
    client._get_socket("smtp.example.test", 465, 10)
    assert captured == {
        "address": ("93.184.216.34", 465),
        "server_hostname": "smtp.example.test",
    }


def test_smtp_falls_back_to_second_validated_ip(env, owner, monkeypatch) -> None:
    from remote_jobs_agent.services import delivery as delivery_module

    attempts: list[str] = []

    class FakeClient:
        def __init__(self, host, port, *, connect_ip, timeout, context=None):
            attempts.append(connect_ip)
            if connect_ip.startswith("2001:"):
                raise OSError("ipv6 unreachable")

        def ehlo(self):
            pass

        def starttls(self, **kwargs):
            pass

        def login(self, username, password):
            pass

        def send_message(self, message):
            pass

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def close(self):
            pass

    monkeypatch.setattr(delivery_module, "_PinnedSMTP", FakeClient)
    delivery = DeliveryService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        env.services.scan,
        resolver=lambda host, port: [
            (2, 1, 6, "", ("2001:4860:4860::8888", port)),
            (2, 1, 6, "", ("93.184.216.34", port)),
        ],
        clock=lambda: AS_OF,
    )
    config = {
        "host": "smtp.example.test",
        "port": 587,
        "username": "",
        "password": "p",
        "from_address": "a@example.test",
        "to_address": "b@example.test",
        "security": "starttls",
    }
    delivery._default_email_transport(config, "subject", "body", "b@example.test")
    assert attempts == ["2001:4860:4860::8888", "93.184.216.34"]
