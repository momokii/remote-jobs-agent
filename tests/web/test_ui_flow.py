"""UI flow clarity: flag dictionary, flow rail, legends, and next steps."""

from __future__ import annotations

import json
import re
from pathlib import Path

from remote_jobs_agent.models import Flag
from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource
from remote_jobs_agent.web.i18n import get_translator
from remote_jobs_agent.web.presentation import (
    FLAG_PRESENTATION,
    FLOW_STEPS,
    dashboard_next_action,
    flag_info,
    flow_context,
)

from .conftest import csrf_from

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_flag_catalog_covers_all_flags_with_bilingual_copy() -> None:
    assert {flag.value for flag in Flag} <= set(FLAG_PRESENTATION)
    translator = get_translator()
    catalogs = {lang: translator.catalog(lang) for lang in ("en", "id")}
    for flag in Flag:
        info = flag_info(flag.value)
        for lang, catalog in catalogs.items():
            assert info["label_key"] in catalog, (lang, flag.value, info["label_key"])
            assert info["help_key"] in catalog, (lang, flag.value, info["help_key"])
    fallback = flag_info("unlisted_future_flag")
    assert fallback["code"] == "unlisted_future_flag"
    for catalog in catalogs.values():
        assert fallback["label_key"] in catalog
        assert fallback["help_key"] in catalog


def test_flow_steps_have_bilingual_copy_and_states() -> None:
    translator = get_translator()
    catalogs = {lang: translator.catalog(lang) for lang in ("en", "id")}
    for step in FLOW_STEPS:
        for catalog in catalogs.values():
            assert step.label_key in catalog
            assert step.hint_key in catalog
    flow = flow_context("verify", "profile-1", job_id="job-1")
    states = {step["id"]: step["state"] for step in flow["flow_steps"]}
    assert states == {
        "profile": "done",
        "scan": "done",
        "triage": "done",
        "verify": "current",
        "track": "upcoming",
    }
    verify = next(step for step in flow["flow_steps"] if step["id"] == "verify")
    assert verify["href"] == "/profiles/profile-1/inbox?job=job-1"
    assert flow["flow_hint_key"] == "flow.step.verify.hint"
    first_run = flow_context("profile")
    assert first_run["flow_steps"][0]["href"] == "/profiles/new"
    assert dashboard_next_action(has_run=False, match_count=0)["label_key"].endswith("first_scan")
    assert dashboard_next_action(has_run=True, match_count=0)["label_key"].endswith(
        "adjust_criteria"
    )
    review = dashboard_next_action(has_run=True, match_count=4)
    assert review["kind"] == "inbox" and review["count"] == 4


def test_dashboard_inbox_evidence_and_tracker_explain_flow_and_flags(logged_in) -> None:
    env = logged_in
    client = env.client
    criteria = {
        "version": 2,
        "titles_any": ["engineer"],
        "skills_any": [],
        "skills_all": [],
        "seniority": [],
        "remote": {"worldwide_only": False, "countries": [], "regions": []},
        "max_age_days": 30,
        "exclude_agencies": False,
        "limit": 20,
    }
    page = client.get("/profiles/new")
    token = csrf_from(page.text)
    created = client.post(
        "/profiles",
        data={
            "name": "Flow Test",
            "criteria_json": json.dumps(criteria),
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    profile_id = created.headers["location"].split("/")[-1].split("?")[0]
    dossier = client.get(f"/profiles/{profile_id}")
    assert "Your review route" in dossier.text
    assert "Set profile" in dossier.text
    assert "What to look for" in dossier.text
    assert "Where &amp; freshness" in dossier.text
    assert "Max AI calls per run" in dossier.text
    assert "Max AI tokens per run" in dossier.text
    assert "AI is not configured" in dossier.text or "AI provider configured" in dossier.text

    dashboard = client.get("/")
    assert "Your review route" in dashboard.text
    assert "Run your first scan" in dashboard.text
    assert "data-scanning-label" in dashboard.text
    assert 'id="scan-status"' in dashboard.text
    assert 'role="status" aria-live="polite"' in dashboard.text

    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    dossier = client.get(f"/profiles/{profile_id}")
    token = csrf_from(dossier.text)
    scan = client.post(
        f"/profiles/{profile_id}/scan",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert scan.status_code == 303

    dashboard = client.get("/")
    assert "Review " in dashboard.text and "matches" in dashboard.text
    assert 'class="brand" href="/"' in dashboard.text

    inbox = client.get(f"/profiles/{profile_id}/inbox")
    assert inbox.status_code == 200
    assert "Your review route" in inbox.text
    assert 'aria-current="step"' in inbox.text
    assert "Triage matches" in inbox.text
    assert "Start with a match" in inbox.text
    assert "What the badges mean" in inbox.text
    assert "Age is approximate" in inbox.text
    assert "last update time" in inbox.text
    assert "age_weak" in inbox.text
    assert "aggregator_redirect" in inbox.text
    assert "data-flag" in inbox.text
    assert "Unread" in inbox.text
    assert "data-page-focus" in inbox.text

    match = re.search(rf"/profiles/{profile_id}/inbox\?job=([a-f0-9]+)", inbox.text)
    assert match is not None
    evidence = client.get(match.group(0))
    assert evidence.status_code == 200
    assert "Verify &amp; draft" in evidence.text
    assert "Review-only" in evidence.text or "review-only" in evidence.text
    assert "flag-code" in evidence.text
    assert "data-evidence-focus" in evidence.text
    assert '<details class="details-panel">' in evidence.text
    assert "Technical details" in evidence.text
    assert "What does this status mean?" in evidence.text
    assert "Not provided" in evidence.text
    assert "?–?" not in evidence.text
    assert "Source caveats (raw)" in evidence.text or "Caveats" in evidence.text
    assert "data-intl-date" in evidence.text
    assert any(
        label in evidence.text
        for label in (
            "Confirmed by listing text",
            "Inferred from source flag",
            "Not confirmed — verify at the ATS",
            "Not remote (hybrid/on-site)",
        )
    )

    token = csrf_from(evidence.text)
    job_id = match.group(1)
    saved = client.post(
        f"/profiles/{profile_id}/jobs/{job_id}/status",
        data={"action": "save", "csrf_token": token},
        follow_redirects=True,
    )
    assert saved.status_code == 200
    assert "Saved for review" in saved.text
    assert "nothing was submitted" in saved.text

    tracker = client.get(f"/profiles/{profile_id}/tracker")
    assert tracker.status_code == 200
    assert "What the statuses mean" in tracker.text
    assert "This app never submits applications" in tracker.text
    assert "Status changed" in tracker.text
    assert "status_changed" in tracker.text

    run = client.get(scan.headers["location"].split("?")[0])
    assert "Scan finished:" in run.text
    assert "Deterministic query" in run.text
    assert "Succeeded" in run.text

    delivery_settings = client.get("/settings/delivery")
    assert "How delivery works" in delivery_settings.text
    assert "never sent to employers" in delivery_settings.text
    digests = client.get(f"/profiles/{profile_id}/digests")
    assert "How delivery works" in digests.text

    js = (
        FIXTURES.parents[1] / "src" / "remote_jobs_agent" / "web" / "static" / "js" / "app.js"
    ).read_text()
    assert "data-evidence-focus" in js
    assert "data-page-focus" in js
    css = (
        FIXTURES.parents[1] / "src" / "remote_jobs_agent" / "web" / "static" / "css" / "app.css"
    ).read_text()
    assert "min-height: 44px" in css


def test_user_flow_docs_cover_every_flag_and_flow_step() -> None:
    repo = Path(__file__).resolve().parents[2]
    doc = (repo / "docs" / "user-flow.md").read_text(encoding="utf-8")
    translator = get_translator()
    catalog_en = translator.catalog("en")
    catalog_id = translator.catalog("id")
    for flag in Flag:
        assert f"`{flag.value}`" in doc
        info = flag_info(flag.value)
        assert catalog_id[info["label_key"]] in doc
        assert catalog_en[info["label_key"]] in doc
    for step in FLOW_STEPS:
        assert catalog_id[step.label_key] in doc
    for heading in ("Alur end-to-end", "Kamus flag", "Arti status", "Keamanan"):
        assert heading in doc
    assert "tidak pernah mengirim lamaran" in doc.lower()


def test_inbox_distinguishes_scan_no_matches_from_filtered_empty(logged_in) -> None:
    env = logged_in
    client = env.client
    criteria = {
        "version": 2,
        "titles_any": ["zzzz-no-such-title"],
        "skills_any": [],
        "skills_all": [],
        "seniority": [],
        "remote": {"worldwide_only": False, "countries": [], "regions": []},
        "max_age_days": 30,
        "exclude_agencies": False,
        "limit": 20,
    }
    page = client.get("/profiles/new")
    token = csrf_from(page.text)
    created = client.post(
        "/profiles",
        data={
            "name": "Empty Test",
            "criteria_json": json.dumps(criteria),
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    profile_id = created.headers["location"].split("/")[-1].split("?")[0]
    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    scan = client.post(
        f"/profiles/{profile_id}/scan",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert scan.status_code == 303
    inbox = client.get(f"/profiles/{profile_id}/inbox")
    assert inbox.status_code == 200
    assert "No matches in this scan" in inbox.text
    assert "Adjust criteria" in inbox.text
    filtered = client.get(f"/profiles/{profile_id}/inbox?q=does-not-exist")
    assert filtered.status_code == 200
    assert "No jobs match these filters" in filtered.text
    assert "Clear" in filtered.text


def test_inbox_preserves_filters_across_evidence_and_status(logged_in) -> None:
    env = logged_in
    client = env.client
    criteria = {
        "version": 2,
        "titles_any": ["engineer"],
        "skills_any": [],
        "skills_all": [],
        "seniority": [],
        "remote": {"worldwide_only": False, "countries": [], "regions": []},
        "max_age_days": 30,
        "exclude_agencies": False,
        "limit": 20,
    }
    page = client.get("/profiles/new")
    token = csrf_from(page.text)
    created = client.post(
        "/profiles",
        data={
            "name": "Filter Test",
            "criteria_json": json.dumps(criteria),
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    profile_id = created.headers["location"].split("/")[-1].split("?")[0]
    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    scan = client.post(
        f"/profiles/{profile_id}/scan",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert scan.status_code == 303
    filtered = client.get(f"/profiles/{profile_id}/inbox?q=engineer&per_page=20&page=1")
    assert filtered.status_code == 200
    link_match = re.search(
        rf'href="([^"]*?/profiles/{profile_id}/inbox\?[^"]*?job=[a-f0-9]+[^"]*)"',
        filtered.text,
    )
    assert link_match is not None
    selected_url = link_match.group(1).replace("&amp;", "&")
    assert "q=engineer" in selected_url
    assert "per_page=20" in selected_url
    evidence = client.get(selected_url)
    assert evidence.status_code == 200
    assert "data-evidence-focus" in evidence.text
    token = csrf_from(evidence.text)
    job_id = re.search(r"job=([a-f0-9]+)", selected_url).group(1)
    next_url = selected_url.split(f"/profiles/{profile_id}/inbox", 1)[1]
    next_url = f"/profiles/{profile_id}/inbox{next_url}"
    saved = client.post(
        f"/profiles/{profile_id}/jobs/{job_id}/status",
        data={"action": "save", "next": next_url, "csrf_token": token},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    location = saved.headers["location"]
    assert "q=engineer" in location
    assert "per_page=20" in location
    assert "page=1" in location
    assert f"job={job_id}" in location


def test_rename_consent_history_delivery_prefill_and_digest_legend(logged_in) -> None:
    env = logged_in
    client = env.client
    page = client.get("/profiles/new")
    token = csrf_from(page.text)
    created = client.post(
        "/profiles",
        data={"name": "Old Name", "criteria_json": "", "consent": "1", "csrf_token": token},
        follow_redirects=False,
    )
    assert created.status_code == 303
    profile_id = created.headers["location"].split("/")[-1].split("?")[0]
    dossier = client.get(f"/profiles/{profile_id}")
    token = csrf_from(dossier.text)
    renamed = client.post(
        f"/profiles/{profile_id}/rename",
        data={"name": "New Name", "csrf_token": token},
        follow_redirects=False,
    )
    assert renamed.status_code == 303
    assert "New Name" in client.get(f"/profiles/{profile_id}").text
    privacy = client.get("/settings/data-privacy")
    assert "Consent version:" in privacy.text
    assert "Consent history" in privacy.text
    assert "New Name" in privacy.text  # profile_storage grant recorded with profile name

    # Delivery settings prefill non-secret fields; invalid submit preserves them.
    env.services.delivery.configure_channel(
        env.owner.id,
        "email",
        {
            "host": "smtp.example.test",
            "port": 587,
            "username": "user",
            "password": "email-secret-password",
            "from_address": "sender@example.test",
            "to_address": "user@example.test",
            "security": "starttls",
        },
        enabled=True,
    )
    settings = client.get("/settings/delivery")
    assert 'value="smtp.example.test"' in settings.text
    assert 'value="user@example.test"' in settings.text
    assert "email-secret-password" not in settings.text
    assert "Disabled" in settings.text or "Enabled" in settings.text
    token = csrf_from(settings.text)
    invalid = client.post(
        "/settings/delivery/email",
        data={
            "host": "smtp.keepme.test",
            "port": "not-a-port",
            "security": "starttls",
            "username": "keepuser",
            "password": "",
            "from_address": "sender@example.test",
            "to_address": "user@example.test",
            "csrf_token": token,
        },
    )
    assert invalid.status_code == 400
    assert 'value="smtp.keepme.test"' in invalid.text
    assert 'value="keepuser"' in invalid.text
    assert "email-secret-password" not in invalid.text

    # Digest detail exposes run link and localized badge legend.
    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    scan = client.post(
        f"/profiles/{profile_id}/scan",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert scan.status_code == 303
    run_url = scan.headers["location"].split("?")[0]
    digests = client.get(f"/profiles/{profile_id}/digests")
    assert run_url in digests.text
    digest_link = re.search(rf"/profiles/{profile_id}/digests/([a-f0-9-]+)", digests.text)
    assert digest_link is not None
    detail = client.get(digest_link.group(0))
    assert "/runs/" in detail.text
    assert "What the badges mean" in detail.text or "No jobs" in detail.text
    assert "Link types in this digest" in detail.text
    assert "Direct ATS" in detail.text or "freehire redirect" in detail.text
