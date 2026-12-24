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


def test_accounts_invite_email_error_links_invite_email_field(logged_in) -> None:
    env = logged_in
    page = env.client.get("/accounts")
    token = csrf_from(page.text)
    response = env.client.post(
        "/accounts/invites",
        data={"email": "not-an-email", "role": "member", "csrf_token": token},
    )
    assert response.status_code == 400
    assert 'id="error-invite_email"' in response.text
    assert 'aria-invalid="true"' in response.text
    assert 'aria-describedby="error-invite_email"' in response.text
    assert 'href="#invite_email"' in response.text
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
    assert 'type="checkbox" name="regions"' in dossier.text
    assert 'type="checkbox" name="exclude_sources"' in dossier.text
    assert '<datalist id="regions-list">' not in dossier.text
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


def test_region_source_checkboxes_and_preference_summary(logged_in) -> None:
    from urllib.parse import urlencode

    env = logged_in
    client = env.client
    profile_id = _create_profile(client, "Summary Test")
    dossier = client.get(f"/profiles/{profile_id}")
    token = csrf_from(dossier.text)
    response = client.post(
        f"/profiles/{profile_id}/criteria",
        content=urlencode(
            [
                ("titles_any", "Backend Engineer"),
                ("skills_any", "go, python"),
                ("countries", "ID, SG"),
                ("regions", "apac"),
                ("regions", "eu"),
                ("salary_min", "1000"),
                ("salary_currency", "IDR"),
                ("employment_type", "full_time"),
                ("max_age_days", "14"),
                ("exclude_sources", "aggregator"),
                ("exclude_sources", "social"),
                ("limit", "20"),
                ("csrf_token", token),
            ]
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    saved = env.services.profiles.get_profile(env.owner.id, profile_id)
    assert saved.criteria.remote.regions == ("apac", "eu")
    assert saved.criteria.exclude_sources == ("aggregator", "social")

    dossier = client.get(f"/profiles/{profile_id}")
    assert "Your preferences at a glance" in dossier.text
    assert "Backend Engineer" in dossier.text
    assert "Indonesia (ID)" in dossier.text and "Singapore (SG)" in dossier.text
    assert "Asia-Pacific" in dossier.text and "Europe (EU)" in dossier.text
    assert "1000 IDR" in dossier.text
    assert "Full-time" in dossier.text
    assert "Job board / aggregator" in dossier.text
    assert "Social / community" in dossier.text
    assert dossier.text.count('name="regions"') == 10
    assert dossier.text.count('name="exclude_sources"') == 5
    assert 'aria-label="Change: Job titles"' in dossier.text
    assert 'aria-label="Change: Regions"' in dossier.text
    assert 'href="#titles_any"' in dossier.text
    assert 'href="#regions"' in dossier.text
    assert 'href="#salary_min"' in dossier.text
    assert 'href="#schedule_mode"' in dossier.text
    assert re.search(
        r'value="apac"[^>]*checked', dossier.text
    ) or re.search(r'checked[^>]*value="apac"', dossier.text)
    assert re.search(
        r'value="aggregator"[^>]*checked', dossier.text
    ) or re.search(r'checked[^>]*value="aggregator"', dossier.text)

    token = csrf_from(dossier.text)
    bad = client.post(
        f"/profiles/{profile_id}/criteria",
        content=urlencode(
            [
                ("titles_any", "Backend Engineer"),
                ("countries", "ZZZ"),
                ("regions", "apac"),
                ("regions", "eu"),
                ("exclude_sources", "social"),
                ("limit", "20"),
                ("csrf_token", token),
            ]
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert bad.status_code == 400
    assert 'id="error-countries"' in bad.text
    assert re.search(r'value="apac"[^>]*checked', bad.text) or re.search(
        r'checked[^>]*value="apac"', bad.text
    )
    assert re.search(r'value="social"[^>]*checked', bad.text) or re.search(
        r'checked[^>]*value="social"', bad.text
    )

    client.get(f"/locale/id?next=/profiles/{profile_id}", follow_redirects=False)
    localized = client.get(f"/profiles/{profile_id}")
    assert "Ringkasan preferensi Anda" in localized.text
    assert "Asia-Pasifik" in localized.text
    assert "Eropa (UE)" in localized.text
    assert "Indonesia (ID)" in localized.text
    assert "Singapura (SG)" in localized.text


def test_profile_delete_requires_typed_server_side_confirmation(logged_in) -> None:
    env = logged_in
    client = env.client
    profile_id = _create_profile(client, "Delete Confirm Test")
    dossier = client.get(f"/profiles/{profile_id}")
    assert 'name="confirm_text"' in dossier.text
    assert 'data-confirm="Delete this profile' not in dossier.text
    token = csrf_from(dossier.text)
    missing = client.post(
        f"/profiles/{profile_id}/delete",
        data={"csrf_token": token, "confirm_text": "delete"},
        follow_redirects=False,
    )
    assert missing.status_code == 400
    assert 'id="error-delete_confirm"' in missing.text
    assert 'href="#delete_confirm"' in missing.text
    assert 'aria-invalid="true"' in missing.text
    assert 'aria-describedby="error-delete_confirm"' in missing.text
    assert 'value="delete"' in missing.text
    assert "Type DELETE exactly" in missing.text
    assert env.services.profiles.get_profile(env.owner.id, profile_id) is not None

    token = csrf_from(missing.text)
    spaced = client.post(
        f"/profiles/{profile_id}/delete",
        data={"csrf_token": token, "confirm_text": " DELETE "},
        follow_redirects=False,
    )
    assert spaced.status_code == 400
    assert env.services.profiles.get_profile(env.owner.id, profile_id) is not None

    token = csrf_from(spaced.text)
    deleted = client.post(
        f"/profiles/{profile_id}/delete",
        data={"csrf_token": token, "confirm_text": "DELETE"},
        follow_redirects=False,
    )
    assert deleted.status_code == 303
    assert deleted.headers["location"].startswith("/profiles?notice=profiles.deleted")
    assert client.get(f"/profiles/{profile_id}").status_code == 404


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
    with env.services.db.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE scan_run_profiles SET warnings_json = ? WHERE run_id = ? AND profile_id = ?",
            (json.dumps(["llm_fallback"]), run_id, profile_id),
        )
    detail = client.get(f"/profiles/{profile_id}/digests/{digest.digest_id}")
    assert detail.status_code == 200
    assert "Matches in this digest" in detail.text
    assert "Kept " in detail.text
    assert "AI unavailable or skipped" in detail.text
    assert "Back to results" not in detail.text
    # Structured primary card uses friendly labels and no raw flag codes.
    card = re.search(
        r'<section class="panel" id="digest-matches">\s*<h2>Matches in this digest.*?</section>',
        detail.text,
        re.S,
    )
    assert card is not None
    assert "Age is approximate" in card.group(0)
    assert "Redirect page (freehire)" in card.group(0)
    assert "aggregator_redirect" not in card.group(0)
    assert "age_weak" not in card.group(0)
    assert re.search(
        r'<details class="details-panel">\s*<summary>Show raw text version</summary>',
        detail.text,
    )
    assert "<pre class=\"draft-content\">" in detail.text
    assert "Senior Go Engineer" in detail.text or "Senior Backend Engineer" in detail.text

    # Switch to Indonesian: structured digest and warnings re-render in current locale.
    client.get(
        f"/locale/id?next=/profiles/{profile_id}/digests/{digest.digest_id}",
        follow_redirects=False,
    )
    localized = client.get(f"/profiles/{profile_id}/digests/{digest.digest_id}")
    assert '<html lang="id">' in localized.text
    assert "Lowongan di ringkasan ini" in localized.text
    assert "AI tidak tersedia atau dilewati" in localized.text
    id_card = re.search(
        r'<section class="panel" id="digest-matches">\s*<h2>Lowongan di ringkasan ini.*?</section>',
        localized.text,
        re.S,
    )
    assert id_card is not None
    assert "Umur perkiraan" in id_card.group(0)
    assert "aggregator_redirect" not in id_card.group(0)
    assert "age_weak" not in id_card.group(0)

    with env.services.db.transaction(immediate=True) as conn:
        conn.execute(
            "UPDATE scan_run_profiles SET warnings_json = ? WHERE run_id = ? AND profile_id = ?",
            (json.dumps(["mystery_source_note"]), run_id, profile_id),
        )
    unknown_warning = client.get(f"/profiles/{profile_id}/digests/{digest.digest_id}")
    assert "Ada catatan tambahan dari sumber" in unknown_warning.text
    assert "mystery_source_note" not in unknown_warning.text.split("<pre", 1)[0]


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
    assert '<datalist id="countries-list">' in dossier.text
    assert '<option value="SG">Singapura</option>' in dossier.text
    assert "Asia-Pasifik" in dossier.text
    assert "Ringkasan preferensi Anda" in dossier.text


def test_login_validation_error_uses_linked_summary_and_field_error(app_env) -> None:
    client = app_env.client
    app_env.services.accounts.setup_owner(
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
            "email": "not-an-email",
            "password": "wrongpassword123",
            "csrf_token": token,
        },
    )
    assert response.status_code == 400
    assert "novalidate" in response.text
    assert 'href="#email"' in response.text
    assert 'id="error-email"' in response.text
    assert 'aria-invalid="true"' in response.text
    assert 'aria-describedby="error-email"' in response.text
    assert '<div class="danger-box" role="alert">' not in response.text


def test_unknown_error_details_are_hidden_but_known_keys_localize(app_env) -> None:
    from remote_jobs_agent.web.app import safe_error_detail
    from remote_jobs_agent.web.i18n import get_translator

    client = app_env.client
    missing = client.get("/no-such-page")
    assert missing.status_code == 404
    assert "Page not found" in missing.text
    assert "Not Found" not in missing.text

    missing_json = client.get("/no-such-page", headers={"accept": "application/json"})
    assert missing_json.status_code == 404
    assert "Not Found" not in str(missing_json.json())
    assert (
        missing_json.json()["error"]["message"]
        == "We could not find that page or it is not available to your account."
    )

    translator = get_translator()
    assert safe_error_detail(translator, "en", "raw internal detail: token=abc") is None
    assert (
        safe_error_detail(translator, "en", "locale is not supported")
        == "locale is not supported"
    )

    localized = client.get("/locale/fr")
    assert localized.status_code == 400
    assert "Language is not supported." in localized.text
    client.cookies.set("rja_locale", "id")
    localized_id = client.get("/locale/fr")
    assert localized_id.status_code == 400
    assert "Bahasa tidak didukung." in localized_id.text
    localized_json = client.get(
        "/locale/fr",
        headers={"accept": "application/json", "accept-language": "id-ID,id;q=0.9"},
    )
    assert localized_json.status_code == 400
    assert localized_json.json()["error"]["message"] == "Bahasa tidak didukung."


def test_criteria_import_errors_are_localized_and_linked(logged_in) -> None:
    env = logged_in
    client = env.client
    profile_id = _create_profile(client, "Import Error Test")
    dossier = client.get(f"/profiles/{profile_id}")
    token = csrf_from(dossier.text)
    bad = client.post(
        f"/profiles/{profile_id}/criteria/import",
        data={"csrf_token": token},
        files={
            "criteria_file": (
                "criteria.json",
                b'{"version": 2, "remote": {"countries": ["ZZ"]}}',
                "application/json",
            )
        },
        follow_redirects=False,
    )
    assert bad.status_code == 400
    assert "Use 2-letter country codes from the ISO list" in bad.text
    assert "remote.countries" not in bad.text
    assert 'id="error-countries"' in bad.text
    assert 'href="#countries"' in bad.text
    client.get(f"/locale/id?next=/profiles/{profile_id}", follow_redirects=False)
    dossier = client.get(f"/profiles/{profile_id}")
    token = csrf_from(dossier.text)
    bad_id = client.post(
        f"/profiles/{profile_id}/criteria/import",
        data={"csrf_token": token},
        files={
            "criteria_file": (
                "criteria.json",
                b'{"version": 2, "salary_min": 1000, "salary_currency": "ZZZ"}',
                "application/json",
            )
        },
        follow_redirects=False,
    )
    assert bad_id.status_code == 400
    assert "Gunakan kode mata uang 3 huruf dari daftar ISO" in bad_id.text
    assert "must be a valid ISO" not in bad_id.text
    assert 'id="error-salary_currency"' in bad_id.text
