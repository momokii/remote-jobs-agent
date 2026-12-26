"""Digest creation and configurable email/webhook delivery."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import json
import logging
import re
import smtplib
import socket
import ssl
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from typing import Any
from urllib.parse import urlsplit

from remote_jobs_agent.errors import AppError, NotFoundError, ValidationError
from remote_jobs_agent.services.profiles import ProfileService
from remote_jobs_agent.services.scan import ScanService
from remote_jobs_agent.sources.http import http_request
from remote_jobs_agent.storage.db import Database
from remote_jobs_agent.vault import VaultService
from remote_jobs_agent.web.pagination import Page, PageQuery, build_page, clamp_page

logger = logging.getLogger(__name__)
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_BACKOFF_SECONDS = (60, 300)
MAX_SEND_ATTEMPTS = 3
TEST_RATE_SECONDS = 60
MAX_WEBHOOK_RESPONSE_BYTES = 64 * 1024


class DeliveryError(AppError):
    def __init__(self, code: str) -> None:
        self.code = code
        super().__init__(code, code=code)


@dataclass(frozen=True)
class ChannelStatus:
    kind: str
    configured: bool
    enabled: bool
    updated_at: str | None


@dataclass(frozen=True)
class DigestResult:
    digest_id: str
    run_id: str
    profile_id: str
    enqueued: list[str]


@dataclass(frozen=True)
class DigestSummary:
    id: str
    profile_id: str
    run_id: str
    trigger: str
    created_at: str


@dataclass(frozen=True)
class DigestMatch:
    title: str
    company: str
    location: str | None
    age_days: int | None
    flags: tuple[str, ...]
    link_kind: str | None


@dataclass(frozen=True)
class DigestDetail:
    id: str
    profile_id: str
    run_id: str
    trigger: str
    created_at: str
    content_text: str
    legend_flags: tuple[str, ...] = ()
    legend_link_kinds: tuple[str, ...] = ()
    matches: tuple[DigestMatch, ...] = ()
    stats: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class OutboxTickResult:
    processed: int
    sent: int
    failed: int


_DIGEST_LINK_KIND_LABELS = {
    "direct_ats": "Direct ATS",
    "aggregator_redirect": "freehire redirect",
    "unknown": "Unverified link",
}
_DIGEST_COPY = {
    "en": {
        "title": "Scan digest",
        "run": "Run",
        "shortlisted": "Shortlisted",
        "excluded": "Excluded",
        "duplicates": "Duplicates",
        "warnings": "Warnings",
        "matches": "Matches",
        "no_matches": "No matches in this run.",
        "sources": "Sources",
        "disclaimer": (
            "No application was submitted. Verify every listing at the ATS before applying."
        ),
    },
    "id": {
        "title": "Digest scan",
        "run": "Run",
        "shortlisted": "Shortlist",
        "excluded": "Dikecualikan",
        "duplicates": "Duplikat",
        "warnings": "Peringatan",
        "matches": "Match",
        "no_matches": "Tidak ada match di run ini.",
        "sources": "Sumber",
        "disclaimer": (
            "Tidak ada lamaran yang dikirim. Verifikasi setiap lowongan di ATS sebelum melamar."
        ),
    },
}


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


def _default_resolver(host: str, port: int) -> list[tuple[object, ...]]:
    return socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)


def _resolve_public_ips(
    host: str,
    *,
    port: int,
    resolver: Callable[..., list[tuple[object, ...]]],
    allow_private: bool,
) -> tuple[str, ...]:
    """Resolve once, validate every address, and return pinned connection IPs."""
    try:
        infos = resolver(host, port)
    except OSError as exc:
        raise DeliveryError("host_unresolvable") from exc
    if not infos:
        raise DeliveryError("host_unresolvable")
    saw_address = False
    ips: list[str] = []
    for info in infos:
        sockaddr = info[4] if isinstance(info, tuple) and len(info) >= 5 else None
        if not isinstance(sockaddr, tuple) or not sockaddr:
            continue
        saw_address = True
        try:
            ip = ipaddress.ip_address(str(sockaddr[0]))
        except ValueError as exc:
            raise DeliveryError("invalid_host_address") from exc
        if not allow_private and not ip.is_global:
            raise DeliveryError("private_host_blocked")
        ips.append(str(ip))
    if not saw_address or not ips:
        raise DeliveryError("host_unresolvable")
    return tuple(ips)


def _assert_public_host(
    host: str,
    *,
    port: int,
    resolver: Callable[..., list[tuple[object, ...]]],
    allow_private: bool,
) -> None:
    _resolve_public_ips(host, port=port, resolver=resolver, allow_private=allow_private)


class _PinnedSMTP(smtplib.SMTP):
    """SMTP connection pinned to a pre-validated IP with original EHLO/TLS host."""

    def __init__(self, host: str = "", port: int = 0, *, connect_ip: str, **kwargs: Any) -> None:
        self._connect_ip = connect_ip
        super().__init__(host, port, **kwargs)

    def _get_socket(self, host: str, port: int, timeout: float | None) -> socket.socket:
        if timeout is not None and not timeout:
            raise ValueError("Non-blocking socket (timeout=0) is not supported")
        if self.debuglevel > 0:
            self._print_debug("connect: to", (self._connect_ip, port), self.source_address)
        return socket.create_connection((self._connect_ip, port), timeout, self.source_address)


class _PinnedSMTP_SSL(smtplib.SMTP_SSL):
    def __init__(self, host: str = "", port: int = 0, *, connect_ip: str, **kwargs: Any) -> None:
        self._connect_ip = connect_ip
        super().__init__(host, port, **kwargs)

    def _get_socket(self, host: str, port: int, timeout: float | None) -> socket.socket:
        if timeout is not None and not timeout:
            raise ValueError("Non-blocking socket (timeout=0) is not supported")
        if self.debuglevel > 0:
            self._print_debug("connect: to", (self._connect_ip, port))
        raw = socket.create_connection((self._connect_ip, port), timeout, self.source_address)
        try:
            return self.context.wrap_socket(raw, server_hostname=self._host)
        except Exception:
            raw.close()
            raise


def _validate_email(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _EMAIL_RE.fullmatch(value.strip()):
        raise ValidationError(f"{field} must be a valid email")
    return value.strip()


def _validate_channel_config(kind: str, config: Any) -> dict[str, Any]:
    if not isinstance(config, dict):
        raise ValidationError("channel config must be an object")
    if kind == "email":
        allowed = {
            "host",
            "port",
            "username",
            "password",
            "from_address",
            "to_address",
            "security",
        }
        if set(config) != allowed:
            raise ValidationError("email channel config fields are invalid")
        host = config.get("host")
        if not isinstance(host, str) or not host.strip():
            raise ValidationError("email host is required")
        port = config.get("port")
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            raise ValidationError("email port is invalid")
        security = config.get("security")
        if security not in {"starttls", "ssl"}:
            raise ValidationError("email security must be starttls or ssl")
        password = config.get("password")
        if not isinstance(password, str):
            raise ValidationError("email password must be a string")
        username = config.get("username", "")
        if not isinstance(username, str):
            raise ValidationError("email username must be a string")
        return {
            "host": host.strip(),
            "port": port,
            "username": username.strip(),
            "password": password,
            "from_address": _validate_email(config.get("from_address"), "from_address"),
            "to_address": _validate_email(config.get("to_address"), "to_address"),
            "security": security,
        }
    if kind == "webhook":
        if set(config) != {"url", "secret"}:
            raise ValidationError("webhook channel config fields are invalid")
        url = config.get("url")
        if not isinstance(url, str) or not url.strip().startswith("https://"):
            raise ValidationError("webhook URL must be https")
        parsed = urlsplit(url.strip())
        if not parsed.netloc or parsed.hostname in {"localhost", "127.0.0.1", "::1"}:
            raise ValidationError("webhook URL host is not allowed")
        if parsed.username or parsed.password:
            raise ValidationError("webhook URL must not include credentials")
        secret = config.get("secret")
        if not isinstance(secret, str) or len(secret) < 16:
            raise ValidationError("webhook secret must be at least 16 characters")
        return {"url": url.strip(), "secret": secret}
    raise ValidationError("unsupported channel kind")


class DeliveryService:
    def __init__(
        self,
        db: Database,
        vault: VaultService,
        profiles: ProfileService,
        scan: ScanService,
        *,
        email_transport: Callable[[dict[str, Any], str, str, str], None] | None = None,
        webhook_transport: Callable[[dict[str, Any], bytes, dict[str, str], float], None]
        | None = None,
        clock: Callable[[], datetime] | None = None,
        allow_private_smtp: bool = False,
        resolver: Callable[..., list[tuple[object, ...]]] = _default_resolver,
    ) -> None:
        self.db = db
        self.vault = vault
        self.profiles = profiles
        self.scan = scan
        self.clock = clock or _now
        self._email_transport = email_transport or self._default_email_transport
        self._webhook_transport = webhook_transport or self._default_webhook_transport
        self._allow_private_smtp = allow_private_smtp
        self._resolver = resolver
        self._last_test: dict[tuple[str, str], float] = {}

    def _resolve_host_ips(
        self, host: str, *, port: int, allow_private: bool
    ) -> tuple[str, ...]:
        return _resolve_public_ips(
            host, port=port, resolver=self._resolver, allow_private=allow_private
        )

    def _channel_record_id(self, account_id: str, kind: str) -> str:
        return f"{account_id}:{kind}"

    def _get_channel_config(self, account_id: str, kind: str) -> tuple[dict[str, Any], bool] | None:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT enabled, config_ciphertext FROM delivery_channels "
                "WHERE account_id = ? AND kind = ?",
                (account_id, kind),
            ).fetchone()
        if row is None:
            return None
        config = json.loads(
            self.vault.decrypt_field(
                account_id,
                "delivery.channel",
                self._channel_record_id(account_id, kind),
                row["config_ciphertext"],
            )
        )
        return config, bool(row["enabled"])

    def get_channel_status(self, account_id: str, kind: str) -> ChannelStatus:
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT enabled, config_ciphertext, updated_at FROM delivery_channels "
                "WHERE account_id = ? AND kind = ?",
                (account_id, kind),
            ).fetchone()
        if row is None:
            return ChannelStatus(kind=kind, configured=False, enabled=False, updated_at=None)
        return ChannelStatus(
            kind=kind,
            configured=bool(row["config_ciphertext"]),
            enabled=bool(row["enabled"]),
            updated_at=row["updated_at"],
        )

    def get_channel_public_config(self, account_id: str, kind: str) -> dict[str, Any]:
        if kind not in {"email", "webhook"}:
            return {}
        existing = self._get_channel_config(account_id, kind)
        if existing is None:
            return {}
        config, _enabled = existing
        if kind == "email":
            return {
                key: config.get(key)
                for key in (
                    "host",
                    "port",
                    "username",
                    "from_address",
                    "to_address",
                    "security",
                )
                if key in config
            }
        return {"url": config.get("url", "")}

    def configure_channel(
        self, account_id: str, kind: str, config: dict[str, Any], *, enabled: bool
    ) -> None:
        if not isinstance(enabled, bool):
            raise ValidationError("enabled must be a boolean")
        existing = self._get_channel_config(account_id, kind)
        merged = dict(config)
        if existing is not None:
            old_config, _old_enabled = existing
            if kind == "email" and not merged.get("password"):
                merged["password"] = old_config.get("password", "")
            if kind == "webhook" and not merged.get("secret"):
                merged["secret"] = old_config.get("secret", "")
        if kind == "email" and not merged.get("password"):
            raise ValidationError("email password is required")
        validated = _validate_channel_config(kind, merged)
        try:
            if kind == "email":
                self._resolve_host_ips(
                    validated["host"],
                    port=validated["port"],
                    allow_private=self._allow_private_smtp,
                )
            else:
                parsed = urlsplit(validated["url"])
                self._resolve_host_ips(
                    parsed.hostname or "",
                    port=parsed.port or 443,
                    allow_private=False,
                )
        except DeliveryError as exc:
            message = {
                "private_host_blocked": "private host is not allowed",
                "host_unresolvable": "host cannot be resolved",
                "invalid_host_address": "invalid host address",
            }.get(exc.code, "invalid host")
            raise ValidationError(message) from exc
        ciphertext = self.vault.encrypt_field(
            account_id,
            "delivery.channel",
            self._channel_record_id(account_id, kind),
            json.dumps(validated, sort_keys=True),
        )
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO delivery_channels(account_id, kind, enabled, config_ciphertext, "
                "updated_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(account_id, kind) DO UPDATE SET enabled = excluded.enabled, "
                "config_ciphertext = excluded.config_ciphertext, updated_at = excluded.updated_at",
                (account_id, kind, 1 if enabled else 0, ciphertext, _iso(self.clock())),
            )

    def set_channel_enabled(self, account_id: str, kind: str, enabled: bool) -> None:
        if kind not in {"email", "webhook"}:
            raise ValidationError("unsupported channel kind")
        if not isinstance(enabled, bool):
            raise ValidationError("enabled must be a boolean")
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT 1 FROM delivery_channels WHERE account_id = ? AND kind = ?",
                (account_id, kind),
            ).fetchone()
            if row is None:
                raise NotFoundError("delivery channel not configured")
            conn.execute(
                "UPDATE delivery_channels SET enabled = ?, updated_at = ? "
                "WHERE account_id = ? AND kind = ?",
                (1 if enabled else 0, _iso(self.clock()), account_id, kind),
            )

    def _digest_content(
        self, account_id: str, profile_id: str, run_id: str
    ) -> tuple[str, dict[str, Any], list[dict[str, Any]]]:
        with self.db.connect() as conn:
            profile = conn.execute(
                "SELECT p.name, a.locale FROM profiles p "
                "JOIN accounts a ON a.id = p.account_id "
                "WHERE p.id = ? AND p.account_id = ?",
                (profile_id, account_id),
            ).fetchone()
            if profile is None:
                raise NotFoundError("profile not found")
            run_profile = conn.execute(
                "SELECT stats_json, warnings_json, status FROM scan_run_profiles "
                "WHERE run_id = ? AND profile_id = ? AND account_id = ?",
                (run_id, profile_id, account_id),
            ).fetchone()
            if run_profile is None:
                raise NotFoundError("scan run profile not found")
            if run_profile["status"] not in {"succeeded", "partial"}:
                raise ValidationError("cannot create digest for an unsuccessful scan")
            rows = conn.execute(
                "SELECT pm.rank, pm.flags_json, j.title, j.company, j.location, j.age_days, "
                "j.link_kind FROM profile_matches pm JOIN jobs j ON j.job_id = pm.job_id "
                "WHERE pm.run_id = ? AND pm.profile_id = ? AND pm.account_id = ? "
                "ORDER BY pm.rank LIMIT 10",
                (run_id, profile_id, account_id),
            ).fetchall()
            fetches = conn.execute(
                "SELECT source, status, warnings_json, error_code FROM scan_fetches "
                "WHERE run_id = ? AND account_id = ? ORDER BY source",
                (run_id, account_id),
            ).fetchall()
        stats = json.loads(run_profile["stats_json"] or "{}")
        warnings = json.loads(run_profile["warnings_json"] or "[]")
        copy = _DIGEST_COPY.get(profile["locale"] or "en", _DIGEST_COPY["en"])
        matches: list[dict[str, Any]] = []
        lines = [
            f"# {copy['title']} — {profile['name']}",
            "",
            f"{copy['run']}: {run_id}",
            "",
            f"{copy['shortlisted']}: {stats.get('shortlisted', 0)} · "
            f"{copy['excluded']}: {stats.get('excluded', 0)} · "
            f"{copy['duplicates']}: {stats.get('duplicates', 0)}",
            "",
        ]
        if warnings:
            lines.extend([f"## {copy['warnings']}", ""])
            lines.extend(f"- {warning}" for warning in warnings)
            lines.append("")
        if rows:
            lines.extend([f"## {copy['matches']}", ""])
            for row in rows:
                match = {
                    "title": row["title"],
                    "company": row["company"],
                    "location": row["location"],
                    "age_days": row["age_days"],
                    "flags": json.loads(row["flags_json"] or "[]"),
                    "link_kind": row["link_kind"],
                }
                matches.append(match)
                age = row["age_days"] if row["age_days"] is not None else "unknown"
                link_label = _DIGEST_LINK_KIND_LABELS.get(
                    row["link_kind"], _DIGEST_LINK_KIND_LABELS["unknown"]
                )
                lines.append(
                    f"- {row['title']} @ {row['company']} "
                    f"({row['location'] or 'unknown location'}, age {age}d) "
                    f"[{link_label}] flags: {', '.join(match['flags']) or 'none'}"
                )
            lines.append("")
        else:
            lines.extend([copy["no_matches"], ""])
        if fetches:
            lines.extend([f"## {copy['sources']}", ""])
            for fetch in fetches:
                warning_list = json.loads(fetch["warnings_json"] or "[]")
                lines.append(
                    f"- {fetch['source']}: {fetch['status']}"
                    + (f" ({fetch['error_code']})" if fetch["error_code"] else "")
                    + (f" — {'; '.join(warning_list)}" if warning_list else "")
                )
            lines.append("")
        lines.extend(
            [
                copy["disclaimer"],
                "",
            ]
        )
        return "\n".join(lines), stats, matches

    def on_scan_finished(
        self,
        account_id: str,
        profile_id: str,
        run_id: str,
        *,
        trigger: str,
        now: datetime | None = None,
    ) -> DigestResult:
        if trigger not in {"manual", "schedule"}:
            raise ValidationError("invalid trigger")
        current = now or self.clock()
        profile = self.profiles.get_profile(account_id, profile_id)
        with self.db.connect() as conn:
            existing = conn.execute(
                "SELECT id FROM digests WHERE profile_id = ? AND run_id = ?",
                (profile_id, run_id),
            ).fetchone()
            existing_enqueued = (
                [
                    row["channel_kind"]
                    for row in conn.execute(
                        "SELECT channel_kind FROM delivery_outbox "
                        "WHERE profile_id = ? AND run_id = ?",
                        (profile_id, run_id),
                    ).fetchall()
                ]
                if existing is not None
                else []
            )
        if existing is not None:
            return DigestResult(
                digest_id=existing["id"],
                run_id=run_id,
                profile_id=profile_id,
                enqueued=existing_enqueued,
            )
        content, stats, matches = self._digest_content(account_id, profile_id, run_id)
        digest_id = str(uuid.uuid4())
        created_at = _iso(current)
        enqueued: list[str] = []
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO digests(id, account_id, profile_id, run_id, trigger, content_text, "
                "created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (digest_id, account_id, profile_id, run_id, trigger, content, created_at),
            )
        if trigger == "schedule":
            channels: list[str] = []
            if profile.delivery.get("email_enabled"):
                channels.append("email")
            if profile.delivery.get("webhook_enabled"):
                channels.append("webhook")
            for kind in channels:
                channel = self._get_channel_config(account_id, kind)
                if channel is None or not channel[1]:
                    continue
                config, _enabled = channel
                if kind == "email":
                    payload: dict[str, Any] = {
                        "subject": f"Job scan digest — {profile.name}",
                        "body": content,
                        "to_address": config["to_address"],
                    }
                else:
                    payload = {
                        "body": {
                            "event": "digest.created",
                            "digest_id": digest_id,
                            "profile_id": profile_id,
                            "run_id": run_id,
                            "generated_at": created_at,
                            "stats": stats,
                            "matches": matches,
                        }
                    }
                payload_ciphertext = self.vault.encrypt_field(
                    account_id,
                    "delivery.payload",
                    digest_id + ":" + kind,
                    json.dumps(payload, ensure_ascii=False),
                )
                outbox_id = str(uuid.uuid4())
                with self.db.transaction(immediate=True) as conn:
                    inserted = conn.execute(
                        "INSERT OR IGNORE INTO delivery_outbox(id, account_id, profile_id, run_id, "
                        "digest_id, channel_kind, payload_ciphertext, status, attempts, "
                        "next_attempt_at, last_error_code, created_at, sent_at) "
                        "VALUES (?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?, NULL, ?, NULL)",
                        (
                            outbox_id,
                            account_id,
                            profile_id,
                            run_id,
                            digest_id,
                            kind,
                            payload_ciphertext,
                            created_at,
                            created_at,
                        ),
                    ).rowcount
                if inserted:
                    enqueued.append(kind)
        return DigestResult(
            digest_id=digest_id, run_id=run_id, profile_id=profile_id, enqueued=enqueued
        )

    def list_digests(
        self, account_id: str, profile_id: str, *, page: PageQuery
    ) -> Page[DigestSummary]:
        self.profiles.get_profile(account_id, profile_id)
        with self.db.connect() as conn:
            total = conn.execute(
                "SELECT COUNT(*) AS count FROM digests WHERE account_id = ? AND profile_id = ?",
                (account_id, profile_id),
            ).fetchone()["count"]
            effective, _ = clamp_page(page, total)
            rows = conn.execute(
                "SELECT id, profile_id, run_id, trigger, created_at FROM digests "
                "WHERE account_id = ? AND profile_id = ? "
                "ORDER BY created_at DESC, id DESC LIMIT ? OFFSET ?",
                (
                    account_id,
                    profile_id,
                    effective.per_page,
                    (effective.page - 1) * effective.per_page,
                ),
            ).fetchall()
        items = [
            DigestSummary(
                id=row["id"],
                profile_id=row["profile_id"],
                run_id=row["run_id"],
                trigger=row["trigger"],
                created_at=row["created_at"],
            )
            for row in rows
        ]
        return build_page(items, total, page)

    def get_digest(self, account_id: str, profile_id: str, digest_id: str) -> DigestDetail:
        self.profiles.get_profile(account_id, profile_id)
        with self.db.connect() as conn:
            row = conn.execute(
                "SELECT * FROM digests WHERE id = ? AND account_id = ? AND profile_id = ?",
                (digest_id, account_id, profile_id),
            ).fetchone()
        if row is None:
            raise NotFoundError("digest not found")
        with self.db.connect() as conn:
            match_rows = conn.execute(
                "SELECT pm.flags_json, j.title, j.company, j.location, j.age_days, j.link_kind "
                "FROM profile_matches pm "
                "JOIN jobs j ON j.job_id = pm.job_id "
                "WHERE pm.run_id = ? AND pm.profile_id = ? AND pm.account_id = ? "
                "ORDER BY pm.rank LIMIT 10",
                (row["run_id"], profile_id, account_id),
            ).fetchall()
            run_profile = conn.execute(
                "SELECT stats_json, warnings_json FROM scan_run_profiles "
                "WHERE run_id = ? AND profile_id = ? AND account_id = ?",
                (row["run_id"], profile_id, account_id),
            ).fetchone()
        legend_flags: list[str] = []
        legend_link_kinds: list[str] = []
        matches: list[DigestMatch] = []
        for match_row in match_rows:
            flags = json.loads(match_row["flags_json"] or "[]")
            for flag in flags:
                if flag not in legend_flags:
                    legend_flags.append(flag)
            link_kind = match_row["link_kind"]
            if link_kind and link_kind not in legend_link_kinds:
                legend_link_kinds.append(link_kind)
            matches.append(
                DigestMatch(
                    title=match_row["title"],
                    company=match_row["company"],
                    location=match_row["location"],
                    age_days=match_row["age_days"],
                    flags=tuple(flags),
                    link_kind=link_kind,
                )
            )
        stats = json.loads((run_profile["stats_json"] if run_profile else None) or "{}")
        warnings = json.loads((run_profile["warnings_json"] if run_profile else None) or "[]")
        return DigestDetail(
            id=row["id"],
            profile_id=row["profile_id"],
            run_id=row["run_id"],
            trigger=row["trigger"],
            created_at=row["created_at"],
            content_text=row["content_text"],
            legend_flags=tuple(legend_flags),
            legend_link_kinds=tuple(legend_link_kinds),
            matches=tuple(matches),
            stats=stats,
            warnings=tuple(str(item) for item in warnings),
        )

    def send_test(self, account_id: str, kind: str) -> None:
        channel = self._get_channel_config(account_id, kind)
        if channel is None:
            raise ValidationError("channel is not configured")
        config, _enabled = channel
        now_ts = self.clock().timestamp()
        key = (account_id, kind)
        last = self._last_test.get(key)
        if last is not None and now_ts - last < TEST_RATE_SECONDS:
            raise ValidationError("test rate limit reached")
        self._last_test[key] = now_ts
        try:
            if kind == "email":
                self._email_transport(
                    config,
                    "remote-jobs-agent test message",
                    "This is a test digest from your local remote-jobs-agent app.",
                    config["to_address"],
                )
            else:
                body = {"event": "digest.test", "test": True}
                body_bytes = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
                headers = self._webhook_headers(config, body_bytes, "test")
                self._webhook_transport(config, body_bytes, headers, 10.0)
        except DeliveryError:
            raise
        except Exception as exc:
            raise DeliveryError("test_send_failed") from exc

    @staticmethod
    def _webhook_headers(
        config: dict[str, Any], body_bytes: bytes, idempotency_key: str
    ) -> dict[str, str]:
        signature = hmac.new(config["secret"].encode(), body_bytes, hashlib.sha256).hexdigest()
        return {
            "Content-Type": "application/json",
            "X-RJA-Event": "digest.created" if idempotency_key != "test" else "digest.test",
            "X-RJA-Signature": f"sha256={signature}",
            "X-RJA-Idempotency-Key": idempotency_key,
        }

    def _default_email_transport(
        self, config: dict[str, Any], subject: str, body: str, to_address: str
    ) -> None:
        ips = self._resolve_host_ips(
            config["host"], port=config["port"], allow_private=self._allow_private_smtp
        )
        message = EmailMessage()
        message["Subject"] = subject
        message["From"] = config["from_address"]
        message["To"] = to_address
        message.set_content(body)
        context = ssl.create_default_context()
        last_error: OSError | None = None
        client: smtplib.SMTP | None = None
        for ip in ips:
            if config["security"] == "ssl":
                try:
                    client = _PinnedSMTP_SSL(
                        config["host"],
                        config["port"],
                        connect_ip=ip,
                        timeout=10,
                        context=context,
                    )
                    break
                except OSError as exc:
                    last_error = exc
                    continue
            candidate: smtplib.SMTP | None = None
            try:
                candidate = _PinnedSMTP(
                    config["host"], config["port"], connect_ip=ip, timeout=10
                )
                candidate.ehlo()
                candidate.starttls(context=context)
                candidate.ehlo()
            except OSError as exc:
                last_error = exc
                if candidate is not None:
                    candidate.close()
                continue
            client = candidate
            break
        if client is None:
            raise OSError(str(last_error or "SMTP connection failed")) from last_error
        with client:
            if config["username"]:
                client.login(config["username"], config["password"])
            client.send_message(message)

    def _default_webhook_transport(
        self, config: dict[str, Any], body_bytes: bytes, headers: dict[str, str], timeout: float
    ) -> None:
        parsed = urlsplit(config["url"])
        if parsed.scheme != "https" or not parsed.hostname:
            raise DeliveryError("invalid_webhook_url")
        ips = self._resolve_host_ips(
            parsed.hostname or "", port=parsed.port or 443, allow_private=False
        )
        try:
            response = http_request(
                "POST",
                config["url"],
                body=body_bytes,
                headers=headers,
                timeout=timeout,
                connect_ips=ips,
                max_bytes=MAX_WEBHOOK_RESPONSE_BYTES,
            )
        except (TimeoutError, OSError) as exc:
            raise DeliveryError("webhook_network_error") from exc
        if not 200 <= response.status < 300:
            raise DeliveryError(f"webhook_http_{response.status}")

    def process_outbox(self, *, now: datetime | None = None, limit: int = 20) -> OutboxTickResult:
        current = now or self.clock()
        with self.db.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM delivery_outbox WHERE status = 'pending' "
                "AND (next_attempt_at IS NULL OR next_attempt_at <= ?) "
                "ORDER BY created_at, id LIMIT ?",
                (_iso(current), max(1, limit)),
            ).fetchall()
        processed = 0
        sent = 0
        failed = 0
        for row in rows:
            outbox_id = row["id"]
            with self.db.transaction(immediate=True) as conn:
                fresh = conn.execute(
                    "SELECT * FROM delivery_outbox WHERE id = ? AND status = 'pending'",
                    (outbox_id,),
                ).fetchone()
                if fresh is None:
                    continue
                due = _parse_iso(fresh["next_attempt_at"])
                if due is not None and due > current:
                    continue
                attempts = int(fresh["attempts"]) + 1
                conn.execute(
                    "UPDATE delivery_outbox SET attempts = ?, next_attempt_at = ? WHERE id = ?",
                    (attempts, _iso(current + timedelta(minutes=10)), outbox_id),
                )
                attempt_number = attempts
                channel_kind = fresh["channel_kind"]
                account_id = fresh["account_id"]
                run_id = fresh["run_id"]
                payload_ciphertext = fresh["payload_ciphertext"]
            processed += 1
            try:
                channel = self._get_channel_config(account_id, channel_kind)
                if channel is None or not channel[1]:
                    raise DeliveryError("channel_unavailable")
                config, _enabled = channel
                payload = json.loads(
                    self.vault.decrypt_field(
                        account_id,
                        "delivery.payload",
                        f"{row['digest_id']}:{channel_kind}",
                        payload_ciphertext,
                    )
                )
                if channel_kind == "email":
                    if not payload.get("to_address"):
                        payload["to_address"] = config["to_address"]
                    self._email_transport(
                        config,
                        str(payload.get("subject", "Job scan digest")),
                        str(payload.get("body", "")),
                        str(payload["to_address"]),
                    )
                else:
                    body_bytes = json.dumps(
                        payload.get("body", {}), sort_keys=True, separators=(",", ":")
                    ).encode()
                    headers = self._webhook_headers(config, body_bytes, f"{run_id}:{channel_kind}")
                    self._webhook_transport(config, body_bytes, headers, 10.0)
            except Exception as exc:
                code = getattr(exc, "code", None) or "send_failed"
                failed += 1
                with self.db.transaction(immediate=True) as conn:
                    if attempt_number >= MAX_SEND_ATTEMPTS:
                        conn.execute(
                            "UPDATE delivery_outbox SET status = 'failed', "
                            "next_attempt_at = NULL, last_error_code = ? WHERE id = ?",
                            (str(code)[:80], outbox_id),
                        )
                    else:
                        backoff = _BACKOFF_SECONDS[
                            min(attempt_number - 1, len(_BACKOFF_SECONDS) - 1)
                        ]
                        conn.execute(
                            "UPDATE delivery_outbox SET status = 'pending', "
                            "next_attempt_at = ?, last_error_code = ? WHERE id = ?",
                            (_iso(current + timedelta(seconds=backoff)), str(code)[:80], outbox_id),
                        )
                continue
            sent += 1
            with self.db.transaction(immediate=True) as conn:
                conn.execute(
                    "UPDATE delivery_outbox SET status = 'sent', sent_at = ?, "
                    "next_attempt_at = NULL, last_error_code = NULL WHERE id = ?",
                    (_iso(current), outbox_id),
                )
        return OutboxTickResult(processed=processed, sent=sent, failed=failed)
