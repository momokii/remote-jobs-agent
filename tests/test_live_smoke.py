"""Optional manual live read-only smoke tests (skipped unless explicitly opted in).

Run with:
    REMOTE_JOBS_AGENT_LIVE_SMOKE=1 uv run pytest tests/test_live_smoke.py
Never enable this in CI; it performs one bounded GET against each public source,
respects the guest rate limit, and never calls freehire /api/v1/go/ or /data/jobs/*.
"""

from __future__ import annotations

import os

import pytest

from remote_jobs_agent.criteria import parse_criteria
from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource

LIVE_SMOKE = os.environ.get("REMOTE_JOBS_AGENT_LIVE_SMOKE") == "1"

pytestmark = pytest.mark.skipif(
    not LIVE_SMOKE,
    reason="set REMOTE_JOBS_AGENT_LIVE_SMOKE=1 to run manual read-only live smoke tests",
)


def test_live_freehire_read_only_smoke() -> None:
    criteria = parse_criteria(
        {
            "version": 1,
            "skills_any": ["go", "python"],
            "remote": {"countries": ["ID"], "regions": ["apac"]},
            "max_age_days": 7,
            "limit": 1,
        }
    )
    result = FreehireSource(timeout=20).fetch(criteria, limit=1)
    assert result.ok is True, result.error
    assert result.query["mode"] == "live"
    assert result.query["params"]["work_mode"] == "remote"
    assert result.query["params"]["source_type"] == "ats"
    assert "/go/" not in result.query["url"]
    assert "/data/jobs" not in result.query["url"]
    assert len(result.jobs) <= 1


def test_live_zeroghostjobs_read_only_smoke() -> None:
    criteria = parse_criteria({"version": 1})
    result = ZeroghostjobsSource(timeout=20).fetch(criteria, limit=1)
    assert result.ok is True, result.error
    assert result.query["mode"] == "live"
    assert result.jobs
