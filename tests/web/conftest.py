"""Web test fixtures: app + TestClient with optional logged-in owner."""

from __future__ import annotations

import re
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from remote_jobs_agent.web.app import build_services, create_app
from remote_jobs_agent.web.config import Settings


def csrf_from(html: str) -> str:
    match = re.search(r'name="csrf_token" value="([^"]+)"', html)
    assert match is not None, "csrf token not found"
    return match.group(1)


@pytest.fixture
def app_env(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", scheduler_enabled=False)
    services = build_services(settings)
    # Test-only DNS resolver for deterministic example.test hosts.
    services.delivery._resolver = lambda host, port: [(2, 1, 6, "", ("93.184.216.34", port))]
    app = create_app(settings, services=services)
    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        yield SimpleNamespace(settings=settings, services=services, app=app, client=client)


@pytest.fixture
def logged_in(app_env):
    client = app_env.client
    owner = app_env.services.accounts.setup_owner(
        email="owner@example.invalid",
        display_name="Owner",
        password="longpassword123",
        consent_accepted=True,
    )
    page = client.get("/login")
    token = csrf_from(page.text)
    response = client.post(
        "/login",
        data={
            "email": "owner@example.invalid",
            "password": "longpassword123",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    app_env.owner = owner
    return app_env
