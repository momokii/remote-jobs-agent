"""Runtime settings for the local web app."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from remote_jobs_agent.errors import ConfigurationError


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    data_dir: Path = field(default_factory=lambda: Path("data"))
    host: str = "127.0.0.1"
    port: int = 8765
    env: Literal["dev", "prod"] = "dev"
    trusted_hosts: tuple[str, ...] = ("127.0.0.1", "localhost", "testserver")
    cookie_secure: bool = False
    trusted_proxies: tuple[str, ...] = ("127.0.0.1", "::1")
    scheduler_enabled: bool = True
    scheduler_poll_seconds: float = 30.0
    db_path: Path | None = None
    app_version: str = "0.1.0"

    def __post_init__(self) -> None:
        object.__setattr__(self, "data_dir", Path(self.data_dir))
        if not 1 <= int(self.port) <= 65535:
            raise ConfigurationError("port must be between 1 and 65535")
        if self.env not in {"dev", "prod"}:
            raise ConfigurationError("env must be dev or prod")
        if self.scheduler_poll_seconds <= 0:
            raise ConfigurationError("scheduler_poll_seconds must be positive")
        from remote_jobs_agent.web.request_meta import validate_trusted_proxy_entries

        validate_trusted_proxy_entries(self.trusted_proxies)

    @property
    def database_path(self) -> Path:
        return Path(self.db_path) if self.db_path is not None else self.data_dir / "app.sqlite3"

    @classmethod
    def from_env(cls) -> Settings:
        raw_hosts = os.environ.get("RJA_TRUSTED_HOSTS")
        trusted = (
            tuple(host.strip() for host in raw_hosts.split(",") if host.strip())
            if raw_hosts
            else ("127.0.0.1", "localhost", "testserver")
        )
        raw_proxies = os.environ.get("RJA_TRUSTED_PROXIES", "127.0.0.1,::1")
        trusted_proxies = tuple(
            entry.strip() for entry in raw_proxies.split(",") if entry.strip()
        )
        raw_env = os.environ.get("RJA_ENV", "dev").strip().lower()
        if raw_env not in {"dev", "prod"}:
            raise ConfigurationError("RJA_ENV must be dev or prod")
        try:
            port = int(os.environ.get("RJA_PORT", "8765"))
        except ValueError as exc:
            raise ConfigurationError("RJA_PORT must be an integer") from exc
        try:
            poll = float(os.environ.get("RJA_SCHEDULER_POLL_SECONDS", "30"))
        except ValueError as exc:
            raise ConfigurationError("RJA_SCHEDULER_POLL_SECONDS must be a number") from exc
        return cls(
            data_dir=Path(os.environ.get("RJA_DATA_DIR", "data")),
            host=os.environ.get("RJA_HOST", "127.0.0.1"),
            port=port,
            env=raw_env,  # type: ignore[arg-type]
            trusted_hosts=trusted,
            cookie_secure=_env_bool("RJA_COOKIE_SECURE", False),
            trusted_proxies=trusted_proxies,
            scheduler_enabled=_env_bool("RJA_SCHEDULER_ENABLED", True),
            scheduler_poll_seconds=poll,
        )
