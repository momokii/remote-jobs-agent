"""Source protocol and shared client identity."""

from __future__ import annotations

from typing import Protocol

from remote_jobs_agent import __version__
from remote_jobs_agent.models import Criteria, FetchResult

USER_AGENT = f"remote-jobs-agent/{__version__} (V0 dry-run; read-only; no auto-submit)"


class Source(Protocol):
    name: str

    def fetch(self, criteria: Criteria, limit: int) -> FetchResult:
        """Fetch normalized jobs for the criteria; read-only and bounded."""
        ...
