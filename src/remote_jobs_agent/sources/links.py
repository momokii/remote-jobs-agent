"""Classify apply URLs without fetching them."""

from __future__ import annotations

from urllib.parse import urlsplit

from remote_jobs_agent.models import LinkKind

FREEHIRE_HOSTS = {"freehire.me", "www.freehire.me"}
ATS_HOSTS = {
    "jobs.ashbyhq.com",
    "api.ashbyhq.com",
    "job-boards.greenhouse.io",
    "boards.greenhouse.io",
    "job-boards.eu.greenhouse.io",
    "boards-api.greenhouse.io",
    "jobs.lever.co",
    "api.lever.co",
    "jobs.smartrecruiters.com",
    "api.smartrecruiters.com",
}


def classify_apply_url(url: str | None) -> LinkKind:
    """Return direct_ats / aggregator_redirect / unknown for an apply URL."""
    if not url or not url.strip():
        return "unknown"
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return "unknown"
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return "unknown"
    host = (parts.hostname or "").lower()
    path = parts.path or ""
    if host in FREEHIRE_HOSTS and path.startswith("/api/v1/go/"):
        return "aggregator_redirect"
    if host in ATS_HOSTS or host.endswith(".myworkdayjobs.com"):
        return "direct_ats"
    if (
        host in {"stripe.com", "www.stripe.com"}
        and path.startswith("/jobs/")
        and "gh_jid" in parts.query
    ):
        return "direct_ats"
    return "unknown"
