"""Shared test fixtures (offline, temp data dir)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from remote_jobs_agent.web.app import build_services
from remote_jobs_agent.web.config import Settings


@pytest.fixture
def env(tmp_path):
    settings = Settings(data_dir=tmp_path / "data", scheduler_enabled=False)
    services = build_services(settings)
    return SimpleNamespace(settings=settings, services=services, tmp_path=tmp_path)


@pytest.fixture
def owner(env):
    return env.services.accounts.setup_owner(
        email="owner@example.invalid",
        display_name="Owner",
        password="longpassword123",
        consent_accepted=True,
    )


@pytest.fixture
def member(env, owner):
    invite = env.services.accounts.create_invite(
        actor=owner, email="member@example.invalid", role="member"
    )
    return env.services.accounts.accept_invite(
        token=invite.token,
        display_name="Member",
        password="memberpassword123",
        consent_accepted=True,
    )
