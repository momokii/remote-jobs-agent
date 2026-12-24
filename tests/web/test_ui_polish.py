"""Polish acceptance tests: server-side validation, code inputs, mobile back link, digest."""

from __future__ import annotations

import json
import re
from pathlib import Path

from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource

from .conftest import csrf_from

REPO = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
TEMPLATES = REPO / "src" / "remote_jobs_agent" / "web" / "templates"


def _create_profile(client, name: str = "Polish Test", criteria: dict | None = None) -> str:
    page = client.get("/profiles/new")
    token = csrf_from(page.text)
    payload = {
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
    created = client.post(
        "/profiles",
        data={
            "name": name,
            "criteria_json": json.dumps(criteria or payload),
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    return created.headers["location"].split("/")[-1].split("?")[0]


def test_every_post_form_suppresses_native_browser_validation() -> None:
    for template in TEMPLATES.rglob("*.html"):
        text = template.read_text(encoding="utf-8")
        for match in re.finditer(r"<form\b[^>]*\bmethod=\"post\"[^>]*>", text, flags=re.I):
            assert "novalidate" in match.group(0), (template.name, match.group(0))


def test_setup_errors_are_linked_field_level_and_bilingual(app_env) -> None:
    client = app_env.client
    page = client.get("/setup")
    token = csrf_from(page.text)
    mismatch = client.post(
        "/setup",
        data={
            "email": "owner@example.invalid",
            "display_name": "Owner",
            "password": "longpassword123",
            "password_confirm": "differentpassword123",
            "consent": "1",
            "csrf_token": token,
        },
    )
    assert mismatch.status_code == 400
    assert "novalidate" in mismatch.text
    assert 'id="error-password_confirm"' in mismatch.text
    assert 'aria-invalid="true"' in mismatch.text
    assert 'aria-describedby="error-password_confirm"' in mismatch.text
    assert 'href="#password_confirm"' in mismatch.text

    page = client.get("/setup")
    token = csrf_from(page.text)
    invalid = client.post(
        "/setup",
        data={
            "email": "not-an-email",
            "display_name": "Owner",
            "password": "longpassword123",
            "password_confirm": "longpassword123",
            "consent": "1",
            "csrf_token": token,
        },
    )
    assert invalid.status_code == 400
    assert 'id="error-email"' in invalid.text
    assert 'aria-describedby="error-email"' in invalid.text
    assert 'href="#email"' in invalid.text
    assert "Email is invalid." in invalid.text

    # Language switch on an auth page keeps server-side validation usable in Indonesian.
    client.cookies.set("rja_locale", "id")
    page = client.get("/setup")
    token = csrf_from(page.text)
    localized = client.post(
        "/setup",
        data={
            "email": "not-an-email",
            "display_name": "Owner",
            "password": "longpassword123",
            "password_confirm": "longpassword123",
            "consent": "1",
            "csrf_token": token,
        },
    )
    assert localized.status_code == 400
    assert "Email tidak valid." in localized.text
    assert 'id="error-email"' in localized.text


def test_invite_errors_link_existing_fields(logged_in) -> None:
    env = logged_in
    invite = env.services.accounts.create_invite(
        actor=env.owner, email="invitee@example.invalid", role="member"
    )
    page = env.client.get(f"/invite/{invite.token}")
    token = csrf_from(page.text)
    response = env.client.post(
        f"/invite/{invite.token}",
        data={
            "display_name": "",
            "password": "longpassword123",
            "password_confirm": "longpassword123",
            "consent": "1",
            "csrf_token": token,
        },
    )
    assert response.status_code == 400
    assert 'id="error-display_name"' in response.text
    assert 'href="#display_name"' in response.text
    assert 'href="#email"' not in response.text


def test_privacy_and_delivery_field_errors_open_their_details(logged_in) -> None:
    env = logged_in
    client = env.client
    page = client.get("/settings/data-privacy")
    token = csrf_from(page.text)
    retention = client.post(
        "/settings/retention",
        data={
            "csrf_token": token,
            "job_cache_days": "",
            "llm_cache_days": "12",
            "digest_days": "30",
            "delivery_outbox_days": "14",
            "llm_usage_days": "90",
            "security_log_days": "180",
        },
        follow_redirects=False,
    )
    assert retention.status_code == 400
    assert 'value="12"' in retention.text
    assert 'id="error-retention_job_cache_days"' in retention.text
    assert 'aria-describedby="error-retention_job_cache_days"' in retention.text
    assert 'href="#retention_job_cache_days"' in retention.text
    assert "privacy.retention.error.required" not in retention.text
    assert "Enter a number of days." in retention.text
    assert re.search(
        r'<details class="details-panel" open>\s*<summary>Advanced: how long we keep data'
        r'</summary>',
        retention.text,
    )

    page = client.get("/settings/data-privacy")
    token = csrf_from(page.text)
    wrong_export = client.post(
        "/settings/data/export",
        data={"current_password": "wrongpassword", "csrf_token": token},
    )
    assert wrong_export.status_code == 403
    assert 'id="error-export_password"' in wrong_export.text
    assert 'href="#export_password"' in wrong_export.text

    page = client.get("/settings/delivery")
    token = csrf_from(page.text)
    bad_email = client.post(
        "/settings/delivery/email",
        data={
            "host": "smtp.example.test",
            "port": "not-a-port",
            "security": "starttls",
            "username": "keepuser",
            "password": "",
            "from_address": "sender@example.test",
            "to_address": "user@example.test",
            "csrf_token": token,
        },
    )
    assert bad_email.status_code == 400
    assert 'id="error-email_port"' in bad_email.text
    assert 'aria-describedby="error-email_port"' in bad_email.text
    assert 'href="#email_port"' in bad_email.text
    assert 'value="smtp.example.test"' in bad_email.text
    assert re.search(
        r'<details class="details-panel" open>\s*<summary>Set up email alerts</summary>',
        bad_email.text,
    )


def test_profile_inputs_currency_select_datalists_and_field_errors(logged_in) -> None:
    env = logged_in
    client = env.client
    profile_id = _create_profile(client, "Inputs Test")
    dossier = client.get(f"/profiles/{profile_id}")
    assert 'list="countries-list"' in dossier.text
    assert '<datalist id="countries-list">' in dossier.text
    assert '<datalist id="regions-list">' in dossier.text
    assert '<select id="salary_currency" name="salary_currency"' in dossier.text
    assert "Mata uang" not in dossier.text  # EN default

    token = csrf_from(dossier.text)
    invalid = client.post(
        f"/profiles/{profile_id}/criteria",
        data={
            "titles_any": "engineer",
            "skills_any": "",
            "skills_all": "",
            "seniority": [],
            "countries": "ZZZ",
            "regions": "",
            "worldwide_only": "",
            "max_age_days": "30",
            "limit": "20",
            "salary_min": "1000",
            "salary_currency": "ZZ",
            "employment_type": [],
            "exclude_agencies": "1",
            "exclude_companies": "",
            "exclude_keywords": "",
            "csrf_token": token,
        },
    )
    assert invalid.status_code == 400
    assert 'id="error-salary_currency"' in invalid.text
    assert 'id="error-countries"' in invalid.text
    assert "<select id=\"salary_currency\"" in invalid.text
    assert "ZZ" in invalid.text


def test_profile_new_consent_error_links_consent_field(logged_in) -> None:
    page = logged_in.client.get("/profiles/new")
    token = csrf_from(page.text)
    response = logged_in.client.post(
        "/profiles",
        data={"name": "Consent Test", "criteria_json": "", "csrf_token": token},
    )
    assert response.status_code == 400
    assert 'id="error-consent"' in response.text
    assert 'href="#consent"' in response.text


def test_mobile_back_link_and_structured_localized_digest(logged_in) -> None:
    env = logged_in
    client = env.client
    profile_id = _create_profile(client, "Digest Test")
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
    run_url = scan.headers["location"].split("?")[0]
    run_id = run_url.rsplit("/", 1)[-1]
    inbox = client.get(f"/profiles/{profile_id}/inbox?status=new&per_page=20")
    assert inbox.status_code == 200
    assert 'id="matches-list"' in inbox.text
    job_match = re.search(r"job=([a-f0-9]+)", inbox.text)
    assert job_match is not None
    evidence_link = re.search(
        rf'href="([^"]*?/profiles/{profile_id}/inbox\?[^"]*?job={job_match.group(1)}[^"]*)"',
        inbox.text,
    )
    assert evidence_link is not None
    selected_url = evidence_link.group(1).replace("&amp;", "&")
    evidence = client.get(selected_url)
    assert evidence.status_code == 200
    assert 'class="back-to-results"' in evidence.text
    assert "per_page=20" in evidence.text
    assert "status=new" in evidence.text
    assert "#matches-list" in evidence.text

    digest = env.services.delivery.on_scan_finished(
        env.owner.id, profile_id, run_id, trigger="manual"
    )
    detail = client.get(f"/profiles/{profile_id}/digests/{digest.digest_id}")
    assert detail.status_code == 200
    assert "Matches in this digest" in detail.text
    assert "Kept " in detail.text
    assert "Back to results" not in detail.text
    # Structured flags are readable labels, not only raw codes; raw text stays collapsed.
    assert "Age is approximate" in detail.text or "Remote" in detail.text
    assert "<details class=\"details-panel\">" in detail.text
    assert "<pre class=\"draft-content\">" in detail.text
    # Match title from fixture appears in structured list and flags render via legend.
    assert "Senior Go Engineer" in detail.text or "Senior Backend Engineer" in detail.text
    assert detail.text.count('class="tag"') >= 1


def test_indonesian_inputs_placeholders_and_plain_language(logged_in) -> None:
    client = logged_in.client
    profile_id = _create_profile(client, "Profil Indonesia")
    client.get(f"/locale/id?next=/profiles/{profile_id}", follow_redirects=False)
    dossier = client.get(f"/profiles/{profile_id}")
    assert '<html lang="id">' in dossier.text
    assert "Mata uang (opsional)" in dossier.text
    assert 'placeholder="mis. Backend Engineer, Data Analyst"' in dossier.text
    assert 'placeholder="mis. ID, SG"' in dossier.text
    assert "e.g." not in dossier.text
    assert "Negara tempat Anda bisa bekerja" in dossier.text
    assert "Wilayah (opsional)" in dossier.text
