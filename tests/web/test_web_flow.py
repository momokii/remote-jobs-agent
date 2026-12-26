"""End-to-end web flow tests using fixture adapters (no network)."""

from __future__ import annotations

import io
import re
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource

from .conftest import csrf_from

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"


def test_full_web_flow_from_profile_to_draft_and_privacy(logged_in) -> None:
    env = logged_in
    client = env.client

    # Create profile.
    page = client.get("/profiles/new")
    token = csrf_from(page.text)
    created = client.post(
        "/profiles",
        data={
            "name": "Backend",
            "criteria_json": "",
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    profile_id = created.headers["location"].split("/")[-1].split("?")[0]
    dossier = client.get(f"/profiles/{profile_id}")
    assert dossier.status_code == 200
    assert "Profile" in dossier.text
    assert 'id="identity"' in dossier.text and 'id="criteria"' in dossier.text

    token = csrf_from(dossier.text)
    criteria_response = client.post(
        f"/profiles/{profile_id}/criteria",
        data={
            "titles_any": "backend, go, software engineer, platform engineer",
            "skills_any": "go, python, kubernetes",
            "seniority": "mid, senior",
            "countries": "ID",
            "regions": "apac",
            "max_age_days": "7",
            "limit": "10",
            "exclude_agencies": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert criteria_response.status_code == 303

    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    identity_response = client.post(
        f"/profiles/{profile_id}/identity",
        data={
            "full_name": "Example Candidate",
            "email": "example@example.invalid",
            "phone": "",
            "location": "Example City",
            "timezone": "UTC",
            "links": "",
            "work_authorization": "",
            "salary_expectation": "",
            "earliest_start_date": "",
            "standard_answers": "{}",
            "notes": "",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert identity_response.status_code == 303

    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    llm_response = client.post(
        f"/profiles/{profile_id}/llm",
        data={
            "enabled": "1",
            "allow_profile_data": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert llm_response.status_code == 303
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    schedule_response = client.post(
        f"/profiles/{profile_id}/schedule",
        data={
            "mode": "interval",
            "interval_minutes": "30",
            "timezone": "UTC",
            "enabled": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert schedule_response.status_code == 303
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    delivery_response = client.post(
        f"/profiles/{profile_id}/delivery",
        data={"email_enabled": "1", "webhook_enabled": "1", "csrf_token": token},
        follow_redirects=False,
    )
    assert delivery_response.status_code == 303
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    resume_response = client.post(
        f"/profiles/{profile_id}/resume",
        data={"csrf_token": token},
        files={
            "resume": (
                "resume.pdf",
                b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\nExample resume",
                "application/pdf",
            )
        },
        follow_redirects=False,
    )
    assert resume_response.status_code == 303
    assert "application/pdf" in client.get(f"/profiles/{profile_id}").text

    # Import/export criteria JSON.
    export = client.get(f"/profiles/{profile_id}/criteria/export")
    assert export.status_code == 200
    assert "application/json" in export.headers["content-type"]

    # Scan with fixture adapters.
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
    run_page = client.get(run_url)
    assert run_page.status_code == 200
    assert "Search results" in run_page.text
    assert "Senior Go Engineer" not in run_page.text or "Backend" in run_page.text

    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert "Backend" in dashboard.text

    inbox = client.get(f"/profiles/{profile_id}/inbox")
    assert inbox.status_code == 200
    assert "Senior Go Engineer" in inbox.text
    assert "aggregator_redirect" in inbox.text
    match = re.search(rf"/profiles/{profile_id}/inbox\?job=([a-f0-9]+)", inbox.text)
    assert match is not None
    job_id = match.group(1)

    job_page = client.get(f"/profiles/{profile_id}/inbox?job={job_id}")
    assert job_page.status_code == 200
    assert "Check before applying" in job_page.text
    assert (
        "Redirect page (freehire)" in job_page.text or "freehire redirect" in job_page.text.lower()
    )
    assert "freehire redirect" in job_page.text.lower()
    job_detail = client.get(f"/profiles/{profile_id}/jobs/{job_id}")
    assert job_detail.status_code == 200
    assert "Senior Go Engineer" in job_detail.text

    # Status transition to saved.
    token = csrf_from(job_page.text)
    status_response = client.post(
        f"/profiles/{profile_id}/jobs/{job_id}/status",
        data={
            "action": "save",
            "next": f"/profiles/{profile_id}/inbox?job={job_id}",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert status_response.status_code == 303
    assert "Saved" in client.get(f"/profiles/{profile_id}/jobs/{job_id}").text

    # Draft preview with use_llm falls back to deterministic when no provider configured.
    token = csrf_from(client.get(f"/profiles/{profile_id}/jobs/{job_id}").text)
    draft_response = client.post(
        f"/profiles/{profile_id}/jobs/{job_id}/draft",
        data={"use_llm": "1", "csrf_token": token},
        follow_redirects=False,
    )
    assert draft_response.status_code == 303
    draft_url = draft_response.headers["location"].split("?")[0]
    draft_page = client.get(draft_url)
    assert draft_page.status_code == 200
    assert "DRAFT FOR USER REVIEW ONLY" in draft_page.text
    assert "MISSING" in draft_page.text
    assert (
        "Deterministic draft shown" in draft_page.text
        or "deterministic draft shown" in draft_page.text
    )
    draft_id = draft_url.rsplit("/", 1)[-1]
    download = client.get(f"/profiles/{profile_id}/drafts/{draft_id}/download")
    assert download.status_code == 200
    assert "attachment" in download.headers["content-disposition"]
    assert "DRAFT FOR USER REVIEW ONLY" in download.text

    tracker = client.get(f"/profiles/{profile_id}/tracker")
    assert tracker.status_code == 200
    assert "status_changed" in tracker.text
    assert "draft_preview" in tracker.text

    digests = client.get(f"/profiles/{profile_id}/digests")
    assert digests.status_code == 200
    assert "Senior Go Engineer" in digests.text or "Scan summar" in digests.text
    digest_match = re.search(rf"/profiles/{profile_id}/digests/([a-f0-9-]+)", digests.text)
    if digest_match:
        assert client.get(digest_match.group(0)).status_code == 200

    # Delivery settings configure + test with fake transport.
    env.services.delivery._email_transport = lambda *args: None
    env.services.delivery._webhook_transport = lambda *args: None
    delivery_page = client.get("/settings/delivery")
    assert delivery_page.status_code == 200
    token = csrf_from(delivery_page.text)
    email_config = client.post(
        "/settings/delivery/email",
        data={
            "host": "smtp.example.test",
            "port": "587",
            "security": "starttls",
            "username": "user",
            "password": "supersecretpassword",
            "from_address": "sender@example.test",
            "to_address": "user@example.test",
            "enabled": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert email_config.status_code == 303
    config_page = client.get("/settings/delivery")
    assert "Configured" in config_page.text
    assert "supersecretpassword" not in config_page.text
    token = csrf_from(config_page.text)
    test_send = client.post(
        "/settings/delivery/email/test",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert test_send.status_code == 303
    token = csrf_from(client.get("/settings/delivery").text)
    webhook_config = client.post(
        "/settings/delivery/webhook",
        data={
            "url": "https://hooks.example.test/digest",
            "secret": "webhook-secret-123456",
            "enabled": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert webhook_config.status_code == 303
    token = csrf_from(client.get("/settings/delivery").text)
    toggle = client.post(
        "/settings/delivery/webhook/toggle",
        data={"enabled": "0", "csrf_token": token},
        follow_redirects=False,
    )
    assert toggle.status_code == 303
    assert env.services.delivery.get_channel_status(env.owner.id, "webhook").enabled is False

    # Privacy: inventory page, wrong password 403, export ZIP, retention, consent withdraw.
    privacy_page = client.get("/settings/data-privacy")
    assert privacy_page.status_code == 200
    assert "What we store" in privacy_page.text
    assert "consent_records" in privacy_page.text
    token = csrf_from(privacy_page.text)
    wrong = client.post(
        "/settings/data/export",
        data={"current_password": "wrongpassword", "csrf_token": token},
    )
    assert wrong.status_code == 403
    export_response = client.post(
        "/settings/data/export",
        data={"current_password": "longpassword123", "csrf_token": token},
    )
    assert export_response.status_code == 200
    assert export_response.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(export_response.content)) as zf:
        assert "manifest.json" in zf.namelist()
    token = csrf_from(client.get("/settings/data-privacy").text)
    retention = client.post(
        "/settings/retention",
        data={
            "job_cache_days": "30",
            "llm_cache_days": "7",
            "digest_days": "30",
            "delivery_outbox_days": "30",
            "llm_usage_days": "90",
            "security_log_days": "90",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert retention.status_code == 303
    token = csrf_from(client.get("/settings/data-privacy").text)
    withdraw = client.post(
        "/settings/data/consent/withdraw",
        data={
            "consent_type": "email_delivery",
            "profile_id": profile_id,
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert withdraw.status_code == 303
    assert (
        env.services.profiles.get_profile(env.owner.id, profile_id).delivery["email_enabled"]
        is False
    )

    # Delete profile through UI.
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    deleted = client.post(
        f"/profiles/{profile_id}/delete",
        data={"csrf_token": token, "confirm_text": "DELETE"},
        follow_redirects=False,
    )
    assert deleted.status_code == 303
    assert client.get(f"/profiles/{profile_id}").status_code == 404


def test_profile_pagination_and_inbox_page_bounds(logged_in) -> None:
    env = logged_in
    client = env.client
    for index in range(26):
        env.services.profiles.create_profile(env.owner.id, name=f"Profile {index:02d}")
    response = client.get("/profiles?per_page=20&page=1")
    assert response.status_code == 200
    assert "Profile 00" in response.text
    page2 = client.get("/profiles?per_page=20&page=2")
    assert page2.status_code == 200
    assert "Profile 25" in page2.text
    out_of_range = client.get("/profiles?per_page=20&page=99", follow_redirects=False)
    assert out_of_range.status_code == 303
    assert "page=2" in out_of_range.headers["location"]
    bad = client.get("/profiles?per_page=30")
    assert bad.status_code == 400


def test_member_self_delete_account_route(app_env) -> None:
    env = app_env
    services = env.services
    owner = services.accounts.setup_owner(
        email="owner@example.invalid",
        display_name="Owner",
        password="longpassword123",
        consent_accepted=True,
    )
    invite = services.accounts.create_invite(
        actor=owner, email="member@example.invalid", role="member"
    )
    services.accounts.accept_invite(
        token=invite.token,
        display_name="Member",
        password="memberpassword123",
        consent_accepted=True,
    )
    with TestClient(env.app) as member_client:
        login_page = member_client.get("/login")
        token = csrf_from(login_page.text)
        logged = member_client.post(
            "/login",
            data={
                "email": "member@example.invalid",
                "password": "memberpassword123",
                "csrf_token": token,
            },
            follow_redirects=False,
        )
        assert logged.status_code == 303
        privacy = member_client.get("/settings/data-privacy")
        token = csrf_from(privacy.text)
        deleted = member_client.post(
            "/settings/data/delete-account",
            data={
                "current_password": "memberpassword123",
                "confirm_text": "DELETE",
                "csrf_token": token,
            },
            follow_redirects=False,
        )
        assert deleted.status_code == 303
        assert deleted.headers["location"].startswith("/login")
        assert not member_client.cookies.get("rja_session")
        assert member_client.get("/", follow_redirects=False).status_code == 303


def test_profile_form_validation_preserves_values_and_handles_criteria_errors(logged_in) -> None:
    env = logged_in
    client = env.client
    # Invalid criteria schema on create stays on the form with input preserved.
    page = client.get("/profiles/new")
    token = csrf_from(page.text)
    created = client.post(
        "/profiles",
        data={
            "name": "Schema Test",
            "criteria_json": '{"version": 99, "titles_any": ["go"]}',
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert created.status_code == 400
    assert 'name="criteria_json"' in created.text
    assert "version" in created.text
    assert "Schema Test" in created.text

    token = csrf_from(client.get("/profiles/new").text)
    created = client.post(
        "/profiles",
        data={"name": "Form Test", "criteria_json": "", "consent": "1", "csrf_token": token},
        follow_redirects=False,
    )
    assert created.status_code == 303
    profile_id = created.headers["location"].split("/")[-1].split("?")[0]
    dossier = client.get(f"/profiles/{profile_id}")
    token = csrf_from(dossier.text)
    identity = client.post(
        f"/profiles/{profile_id}/identity",
        data={
            "full_name": "Keep Me",
            "email": "not-an-email",
            "phone": "123",
            "location": "Jakarta",
            "timezone": "UTC",
            "links": "",
            "work_authorization": "",
            "salary_expectation": "",
            "earliest_start_date": "",
            "standard_answers": "{}",
            "notes": "keep notes",
            "csrf_token": token,
        },
    )
    assert identity.status_code == 400
    assert 'value="Keep Me"' in identity.text
    assert 'value="not-an-email"' in identity.text
    assert "data-focus-error" in identity.text
    assert re.search(r'id="email"[^>]*data-focus-error', identity.text) is not None
    assert re.search(r'id="email"[^>]*aria-invalid="true"', identity.text) is not None
    assert 'href="#email"' in identity.text
    assert 'id="error-email"' in identity.text

    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    bad_answers = client.post(
        f"/profiles/{profile_id}/identity",
        data={
            "full_name": "Keep Answers",
            "email": "valid@example.invalid",
            "phone": "",
            "location": "Jakarta",
            "timezone": "UTC",
            "links": "",
            "work_authorization": "",
            "salary_expectation": "",
            "earliest_start_date": "",
            "standard_answers": "{not valid json",
            "notes": "",
            "csrf_token": token,
        },
    )
    assert bad_answers.status_code == 400
    assert "{not valid json" in bad_answers.text
    assert re.search(r'id="standard_answers"[^>]*data-focus-error', bad_answers.text) is not None

    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    criteria = client.post(
        f"/profiles/{profile_id}/criteria",
        data={
            "titles_any": "go-role",
            "countries": "USA",
            "limit": "20",
            "csrf_token": token,
        },
    )
    assert criteria.status_code == 400
    assert 'value="go-role"' in criteria.text
    assert 'value="USA"' in criteria.text
    assert re.search(r'id="countries"[^>]*data-focus-error', criteria.text) is not None
    assert 'href="#countries"' in criteria.text
    assert 'id="error-countries"' in criteria.text

    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    llm = client.post(
        f"/profiles/{profile_id}/llm",
        data={"enabled": "1", "max_calls_per_run": "0", "csrf_token": token},
    )
    assert llm.status_code == 400
    assert 'value="0"' in llm.text
    assert re.search(r'id="max_calls_per_run"[^>]*data-focus-error', llm.text) is not None
    assert 'href="#max_calls_per_run"' in llm.text
    assert 'id="error-max_calls_per_run"' in llm.text

    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    schedule = client.post(
        f"/profiles/{profile_id}/schedule",
        data={
            "mode": "daily",
            "time": "09:00",
            "timezone": "Mars/Base",
            "enabled": "1",
            "csrf_token": token,
        },
    )
    assert schedule.status_code == 400
    assert 'value="Mars/Base"' in schedule.text
    assert re.search(r'id="schedule_timezone"[^>]*data-focus-error', schedule.text) is not None


def test_nontechnical_copy_progressive_ui_and_localized_criteria_errors(logged_in) -> None:
    env = logged_in
    client = env.client
    page = client.get("/profiles/new")
    assert "<details" in page.text  # criteria JSON is tucked away
    token = csrf_from(page.text)
    created = client.post(
        "/profiles",
        data={"name": "Plain UI", "criteria_json": "", "consent": "1", "csrf_token": token},
        follow_redirects=False,
    )
    assert created.status_code == 303
    profile_id = created.headers["location"].split("/")[-1].split("?")[0]
    dossier = client.get(f"/profiles/{profile_id}")
    assert "What you want" in dossier.text
    assert "What is the job title" not in dossier.text
    assert "Advanced: AI limits" in dossier.text
    assert "More about you (optional)" in dossier.text
    assert 'type="checkbox" name="seniority"' in dossier.text
    assert 'type="checkbox" name="employment_type"' in dossier.text
    assert 'id="seniority"' in dossier.text and 'id="employment_type"' in dossier.text
    assert 'value="middle"' in dossier.text and 'value="c_level"' in dossier.text
    assert 'value="fellowship"' in dossier.text
    token = csrf_from(dossier.text)
    from urllib.parse import urlencode

    checked = client.post(
        f"/profiles/{profile_id}/criteria",
        content=urlencode(
            [
                ("titles_any", "engineer"),
                ("seniority", "mid"),
                ("seniority", "senior"),
                ("employment_type", "full_time"),
                ("limit", "20"),
                ("csrf_token", token),
            ]
        ),
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert checked.status_code == 303
    saved_profile = env.services.profiles.get_profile(env.owner.id, profile_id)
    assert set(saved_profile.criteria.seniority) == {"middle", "senior"}
    assert saved_profile.criteria.employment_type == ("full_time",)
    assert 'placeholder="e.g. Backend Engineer, Data Analyst"' in dossier.text
    token = csrf_from(dossier.text)
    bad = client.post(
        f"/profiles/{profile_id}/criteria",
        data={
            "titles_any": "engineer",
            "countries": "USA",
            "limit": "20",
            "csrf_token": token,
        },
    )
    assert bad.status_code == 400
    assert "Use 2-letter country codes" in bad.text
    assert "remote.countries" not in bad.text

    # Inbox controls are simplified: advanced filters and notes are collapsed by default.
    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    token = csrf_from(client.get(f"/profiles/{profile_id}").text)
    services_scan = client.post(
        f"/profiles/{profile_id}/scan", data={"csrf_token": token}, follow_redirects=False
    )
    assert services_scan.status_code == 303
    inbox = client.get(f"/profiles/{profile_id}/inbox")
    assert "More filters" in inbox.text
    assert ">Ascending<" in inbox.text and ">Descending<" in inbox.text
    assert "↑" not in inbox.text
    assert '<details class="panel flag-legend">' in inbox.text
    assert '<details class="panel flag-legend" open>' not in inbox.text
    assert "Why it matched" in inbox.text or "Choose a job to inspect" in inbox.text

    # Draft preview is readable HTML, not a raw Markdown pre block.
    match = __import__("re").search(rf"/profiles/{profile_id}/inbox\?job=([a-f0-9]+)", inbox.text)
    assert match is not None
    job_page = client.get(f"/profiles/{profile_id}/inbox?job={match.group(1)}")
    assert "What to do next" in job_page.text
    assert 'class="btn" href=' in job_page.text
    token = csrf_from(job_page.text)
    saved = client.post(
        f"/profiles/{profile_id}/jobs/{match.group(1)}/status",
        data={"action": "save", "csrf_token": token},
        follow_redirects=False,
    )
    assert saved.status_code == 303
    job_page = client.get(f"/profiles/{profile_id}/inbox?job={match.group(1)}")
    applied_form = __import__("re").search(
        r"After you apply.*?</section>", job_page.text, __import__("re").S
    )
    assert applied_form is not None
    assert "btn-danger" not in applied_form.group(0)
    token = csrf_from(job_page.text)
    draft = client.post(
        f"/profiles/{profile_id}/jobs/{match.group(1)}/draft",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert draft.status_code == 303
    preview = client.get(draft.headers["location"].split("?")[0])
    assert preview.status_code == 200
    assert '<pre class="draft-content">' not in preview.text
    assert "<table>" in preview.text or "<h2>" in preview.text
    assert "What to do next" in preview.text
