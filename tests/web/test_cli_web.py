"""CLI web/maintenance command tests (no server/network)."""

from __future__ import annotations

from pathlib import Path

import pytest

from remote_jobs_agent.cli import build_parser, main
from remote_jobs_agent.errors import ConfigurationError
from remote_jobs_agent.web.config import Settings


def test_parser_includes_web_and_maintenance() -> None:
    help_text = build_parser().format_help()
    assert "validate-criteria" in help_text
    assert "search" in help_text
    assert "preview-draft" in help_text
    assert "web" in help_text
    assert "maintenance" in help_text


def test_maintenance_once(tmp_path: Path, capsys) -> None:
    data_dir = tmp_path / "data"
    assert main(["maintenance", "--once", "--data-dir", str(data_dir)]) == 0
    output = capsys.readouterr().out
    assert "retention cleanup counts" in output
    assert (data_dir / "app.sqlite3").is_file()


def test_web_invalid_port_returns_configuration_error(tmp_path: Path, capsys) -> None:
    assert main(["web", "--port", "0", "--data-dir", str(tmp_path / "data")]) == 1
    assert "Configuration error" in capsys.readouterr().err


def test_web_starts_app_without_scheduler(tmp_path: Path, monkeypatch, capsys) -> None:
    calls: list[dict] = []

    def fake_run(app, **kwargs):
        calls.append({"app": app, "kwargs": kwargs})
        # Touch one route through the app object's state to verify wiring.
        assert app.state.services.settings.scheduler_enabled is False

    monkeypatch.setattr("uvicorn.run", fake_run)
    code = main(
        [
            "web",
            "--host",
            "127.0.0.1",
            "--port",
            "8765",
            "--data-dir",
            str(tmp_path / "data"),
            "--no-scheduler",
            "--demo",
        ]
    )
    assert code == 0
    assert len(calls) == 1
    assert calls[0]["kwargs"]["host"] == "127.0.0.1"
    assert calls[0]["kwargs"]["port"] == 8765
    assert "--demo needs an existing owner account" in capsys.readouterr().err


def test_settings_from_env_validation(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RJA_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("RJA_PORT", "8787")
    monkeypatch.setenv("RJA_HOST", "localhost")
    monkeypatch.setenv("RJA_ENV", "prod")
    monkeypatch.setenv("RJA_COOKIE_SECURE", "true")
    monkeypatch.setenv("RJA_SCHEDULER_ENABLED", "false")
    monkeypatch.setenv("RJA_TRUSTED_HOSTS", "localhost,127.0.0.1")
    settings = Settings.from_env()
    assert settings.port == 8787
    assert settings.host == "localhost"
    assert settings.env == "prod"
    assert settings.cookie_secure is True
    assert settings.scheduler_enabled is False
    assert settings.trusted_hosts == ("localhost", "127.0.0.1")
    assert settings.trusted_proxies == ("127.0.0.1", "::1")
    monkeypatch.setenv("RJA_TRUSTED_PROXIES", "127.0.0.1,10.0.0.0/8")
    assert Settings.from_env().trusted_proxies == ("127.0.0.1", "10.0.0.0/8")
    monkeypatch.setenv("RJA_TRUSTED_PROXIES", "not-an-ip")
    with pytest.raises(ConfigurationError):
        Settings.from_env()
    monkeypatch.setenv("RJA_TRUSTED_PROXIES", "127.0.0.1,::1")
    monkeypatch.setenv("RJA_ENV", "staging")
    with pytest.raises(ConfigurationError):
        Settings.from_env()
    monkeypatch.setenv("RJA_ENV", "dev")
    monkeypatch.setenv("RJA_PORT", "not-a-port")
    with pytest.raises(ConfigurationError):
        Settings.from_env()
