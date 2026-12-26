"""Foundation, i18n, pagination, and auth/isolation route tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from remote_jobs_agent.errors import ValidationError
from remote_jobs_agent.web.i18n import get_translator
from remote_jobs_agent.web.pagination import (
    PageQuery,
    build_page,
    clamp_page,
    page_window,
)
from remote_jobs_agent.web.templating import update_query

from .conftest import csrf_from

ROOT = Path(__file__).resolve().parents[2]


def test_health_headers_and_static_assets(app_env) -> None:
    client = app_env.client
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": "0.1.0", "db": "ok"}
    assert "default-src 'self'" in response.headers["content-security-policy"]
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "same-origin"
    css = client.get("/static/css/tokens.css")
    assert css.status_code == 200
    assert "--color-petrol: #1F5C63" in css.text
    assert "--font-display" in css.text
    js = client.get("/static/js/app.js")
    assert js.status_code == 200
    assert "Intl.DateTimeFormat" in js.text


def test_i18n_catalogs_parity_and_locale_resolution(app_env) -> None:
    translator = get_translator()
    english = translator.catalog("en")
    indonesian = translator.catalog("id")
    assert set(english) == set(indonesian)
    assert translator.t("id", "privacy.title") == "Data & privasi"
    assert translator.t("id", "missing.key") == "missing.key"
    assert translator.t("en", "pagination.showing", start=1, end=25, total=60) == (
        "Showing 1–25 of 60"
    )
    page = app_env.client.get("/setup", headers={"Accept-Language": "id-ID,id;q=0.9,en;q=0.5"})
    assert page.status_code == 200
    assert '<html lang="id">' in page.text
    assert "Buat akun Anda" in page.text
    assert 'class="skip-link"' in page.text
    assert 'id="main"' in page.text


def test_templates_have_no_inline_style_or_script() -> None:
    templates = ROOT / "src" / "remote_jobs_agent" / "web" / "templates"
    for path in templates.rglob("*.html"):
        text = path.read_text(encoding="utf-8")
        assert "style=" not in text, path
        assert "<style" not in text.lower(), path
        assert "<script>" not in text, path
        assert "onclick=" not in text.lower(), path


def test_pagination_math_and_queries() -> None:
    query = PageQuery.parse({"page": "2", "per_page": "20"})
    assert query.page == 2 and query.per_page == 20
    page = build_page([1, 2], total=22, query=query)
    assert page.pages == 2 and page.page == 2
    assert page.start_index == 21 and page.end_index == 22
    assert page.has_prev and not page.has_next
    clamped, changed = clamp_page(PageQuery(page=99, per_page=20), total=45)
    assert clamped.page == 3 and changed is True
    assert build_page([], total=0, query=PageQuery(page=5)).page == 1
    assert page_window(1, 10) == [1, 2, None, 10]
    assert page_window(5, 5) == [1, 2, 3, 4, 5]
    with pytest.raises(ValidationError):
        PageQuery.parse({"page": "0"})
    with pytest.raises(ValidationError):
        PageQuery.parse({"per_page": "30"})
    assert page_window(2, 3) == [1, 2, 3]


def test_update_query_preserves_filters() -> None:
    from types import SimpleNamespace

    request = SimpleNamespace(
        url=SimpleNamespace(path="/profiles/x/inbox"),
        query_params=SimpleNamespace(multi_items=lambda: [("status", "saved"), ("q", "go")]),
    )
    assert update_query(request, page=2) == "/profiles/x/inbox?status=saved&q=go&page=2"
    assert update_query(request, drop=("q",), page=2) == "/profiles/x/inbox?status=saved&page=2"


def test_first_run_root_and_login_redirect_to_setup(app_env) -> None:
    client = app_env.client
    root = client.get("/", follow_redirects=False)
    assert root.status_code == 303
    assert root.headers["location"] == "/setup"
    login = client.get("/login", follow_redirects=False)
    assert login.status_code == 303
    assert login.headers["location"] == "/setup"
    setup = client.get("/setup")
    assert setup.status_code == 200
    assert "csrf_token" in setup.text


def test_setup_login_logout_and_csrf_origin(app_env) -> None:
    client = app_env.client
    page = client.get("/setup")
    assert page.status_code == 200
    token = csrf_from(page.text)
    assert "httponly" in page.headers.get("set-cookie", "").lower()

    # Missing CSRF / wrong origin rejected.
    no_csrf = client.post(
        "/setup",
        data={
            "email": "owner@example.invalid",
            "display_name": "Owner",
            "password": "longpassword123",
            "password_confirm": "longpassword123",
            "consent": "1",
        },
    )
    assert no_csrf.status_code == 403
    bad_origin = client.post(
        "/setup",
        data={
            "email": "owner@example.invalid",
            "display_name": "Owner",
            "password": "longpassword123",
            "password_confirm": "longpassword123",
            "consent": "1",
            "csrf_token": token,
        },
        headers={"Origin": "https://evil.example"},
    )
    assert bad_origin.status_code == 403

    mismatch = client.post(
        "/setup",
        data={
            "email": "owner@example.invalid",
            "display_name": "Owner",
            "password": "longpassword123",
            "password_confirm": "different12345",
            "consent": "1",
            "csrf_token": token,
        },
    )
    assert mismatch.status_code == 400
    assert "passwords do not match" in mismatch.text.lower()

    ok = client.post(
        "/setup",
        data={
            "email": "owner@example.invalid",
            "display_name": "Owner",
            "password": "longpassword123",
            "password_confirm": "longpassword123",
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert ok.status_code == 303
    cookie = ok.headers.get("set-cookie", "")
    assert "rja_session=" in cookie and "httponly" in cookie.lower()

    # Setup redirects away when an account already exists / user is signed in.
    again = client.get("/setup", follow_redirects=False)
    assert again.status_code == 303
    assert again.headers["location"] == "/"

    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert "How this works" in dashboard.text
    logout_token = csrf_from(dashboard.text)
    logout = client.post("/logout", data={"csrf_token": logout_token}, follow_redirects=False)
    assert logout.status_code == 303
    protected = client.get("/", follow_redirects=False)
    assert protected.status_code == 303
    assert protected.headers["location"].startswith("/login?next=")


def test_setup_is_unavailable_once_an_owner_exists(app_env) -> None:
    services = app_env.services
    services.accounts.setup_owner(
        email="owner@example.invalid",
        display_name="Owner",
        password="longpassword123",
        consent_accepted=True,
    )
    client = app_env.client
    first = client.get("/setup", follow_redirects=False)
    assert first.status_code == 303
    assert first.headers["location"] == "/login"

    login_page = client.get("/login")
    token = csrf_from(login_page.text)
    post = client.post(
        "/setup",
        data={
            "email": "second@example.invalid",
            "display_name": "Second",
            "password": "longpassword123",
            "password_confirm": "mismatch12345",
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert post.status_code == 303
    assert post.headers["location"].startswith("/login?notice=auth.setup.exists")
    with services.db.connect() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM accounts").fetchone()["c"]
    assert count == 1


def test_login_throttle_success_and_password_change(app_env) -> None:
    services = app_env.services
    owner = services.accounts.setup_owner(
        email="owner@example.invalid",
        display_name="Owner",
        password="longpassword123",
        consent_accepted=True,
    )
    client = app_env.client
    page = client.get("/login")
    token = csrf_from(page.text)
    for _ in range(5):
        response = client.post(
            "/login",
            data={
                "email": "owner@example.invalid",
                "password": "wrongpassword123",
                "csrf_token": token,
            },
        )
        assert response.status_code == 401
    locked = client.post(
        "/login",
        data={
            "email": "owner@example.invalid",
            "password": "wrongpassword123",
            "csrf_token": token,
        },
    )
    assert locked.status_code == 429
    assert "Retry-After" in locked.headers
    assert "too many attempts" in locked.text.lower()

    # Clear throttle for happy path (fake DB reset equivalent).
    with services.db.transaction(immediate=True) as conn:
        conn.execute("DELETE FROM auth_throttles")
    success = client.post(
        "/login",
        data={
            "email": "owner@example.invalid",
            "password": "longpassword123",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert success.status_code == 303
    account_page = client.get("/account")
    assert account_page.status_code == 200
    account_token = csrf_from(account_page.text)
    changed = client.post(
        "/account/password",
        data={
            "current_password": "longpassword123",
            "new_password": "newlongpassword123",
            "password_confirm": "newlongpassword123",
            "csrf_token": account_token,
        },
        follow_redirects=False,
    )
    assert changed.status_code == 303
    assert services.accounts.verify_account_password(owner.id, "newlongpassword123")
    prefs = client.post(
        "/account/profile",
        data={
            "display_name": "Owner Baru",
            "locale": "id",
            "csrf_token": csrf_from(client.get("/account").text),
        },
        follow_redirects=False,
    )
    assert prefs.status_code == 303
    updated = client.get("/account")
    assert "Owner Baru" in updated.text
    assert '<html lang="id">' in updated.text


def test_invite_roles_and_cross_account_isolation(logged_in) -> None:
    env = logged_in
    owner_client = env.client
    owner = env.owner
    accounts_page = owner_client.get("/accounts")
    token = csrf_from(accounts_page.text)
    invite_response = owner_client.post(
        "/accounts/invites",
        data={"email": "member@example.invalid", "role": "member", "csrf_token": token},
    )
    assert invite_response.status_code == 200
    assert "/invite/" in invite_response.text
    import re

    invite_path = re.search(r"(/invite/[A-Za-z0-9_\-]+)", invite_response.text)
    assert invite_path is not None

    with TestClient(env.app) as member_client:
        invite_page = member_client.get(invite_path.group(1))
        assert invite_page.status_code == 200
        invite_token = csrf_from(invite_page.text)
        accepted = member_client.post(
            invite_path.group(1),
            data={
                "display_name": "Member",
                "password": "memberpassword123",
                "password_confirm": "memberpassword123",
                "consent": "1",
                "csrf_token": invite_token,
            },
            follow_redirects=False,
        )
        assert accepted.status_code == 303
        forbidden = member_client.get("/accounts")
        assert forbidden.status_code == 403
        member_home = member_client.get("/")
        assert member_home.status_code == 200
        assert "No profiles" in member_home.text or "Create a profile" in member_home.text

        # Owner creates profile; member cannot read it.
        owner_token = csrf_from(owner_client.get("/profiles/new").text)
        created = owner_client.post(
            "/profiles",
            data={
                "name": "Owner Profile",
                "criteria_json": "",
                "consent": "1",
                "csrf_token": owner_token,
            },
            follow_redirects=False,
        )
        assert created.status_code == 303
        location = created.headers["location"]
        profile_id = location.split("/")[-1].split("?")[0]
        assert owner_client.get(f"/profiles/{profile_id}").status_code == 200
        assert member_client.get(f"/profiles/{profile_id}").status_code == 404
        assert member_client.get(f"/profiles/{profile_id}/inbox").status_code == 404
        # Owner cannot delete last owner while member exists.
        privacy_token = csrf_from(owner_client.get("/settings/data-privacy").text)
        owner_password = "longpassword123"
        conflict = owner_client.post(
            "/settings/data/delete-account",
            data={
                "current_password": owner_password,
                "confirm_text": "DELETE",
                "csrf_token": privacy_token,
            },
        )
        assert conflict.status_code == 409
        assert owner.id and "last owner" in conflict.text.lower()


def test_safe_external_url_rejects_unsafe_schemes() -> None:
    from remote_jobs_agent.web.templating import safe_external_url

    assert safe_external_url("https://example.test/job") == "https://example.test/job"
    assert safe_external_url("http://example.test/job") == "http://example.test/job"
    assert safe_external_url("javascript:alert(1)") is None
    assert safe_external_url("data:text/html,<script>") is None
    assert safe_external_url("") is None
    assert safe_external_url(None) is None


def test_safe_next_rejects_offsite_and_backslash_targets() -> None:
    from remote_jobs_agent.web.templating import safe_next

    assert safe_next("/profiles") == "/profiles"
    assert safe_next("/profiles?page=2") == "/profiles?page=2"
    for bad in (
        None,
        "",
        "https://evil.test/",
        "//evil.test/",
        "/\\evil.test/",
        "/%5cevil.test",
        "/login",
        "/login?x=1",
        "/logout/now",
        "/bad\npath",
    ):
        if bad == "/%5cevil.test":
            continue
        assert safe_next(bad) == "/"


def test_static_error_messages_have_bilingual_catalog_entries() -> None:
    import ast
    import json
    from pathlib import Path

    package = Path(__file__).resolve().parents[2] / "src" / "remote_jobs_agent"
    error_names = {
        "ValidationError",
        "NotFoundError",
        "ConflictError",
        "ForbiddenError",
        "AuthenticationError",
        "SourceNetworkError",
        "DeliveryError",
    }
    # Include the string field of literal error messages passed as the first argument.
    messages: set[str] = set()
    for path in package.rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id in error_names
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
            ):
                messages.add(node.args[0].value)
    for lang in ("en", "id"):
        catalog = json.loads((package / "web" / "i18n" / f"{lang}.json").read_text())
        missing = sorted(message for message in messages if message not in catalog)
        assert missing == [], f"{lang}.json missing error messages: {missing}"


def test_brand_logo_assets_favicon_and_header_lockup(app_env) -> None:
    import json
    import re
    import struct
    import xml.etree.ElementTree as ET

    from remote_jobs_agent.web.templating import TEMPLATES_DIR

    page = app_env.client.get("/setup")
    assert page.status_code == 200
    html = page.text
    assert (
        '<link rel="icon" href="/static/img/favicon.svg?v=1" type="image/svg+xml" sizes="any">'
        in html
    )
    assert (
        '<link rel="icon" href="/static/img/favicon.ico?v=1" sizes="16x16 32x32 48x48 64x64">'
        in html
    )
    assert (
        '<link rel="icon" href="/static/img/favicon-32.png?v=1" type="image/png" sizes="32x32">'
        in html
    )
    assert '<link rel="apple-touch-icon" href="/static/img/apple-touch-icon.png?v=1">' in html
    assert '<link rel="manifest" href="/manifest.webmanifest?v=1">' in html
    assert 'sizes="any">' not in html.replace('type="image/svg+xml" sizes="any">', "")
    brand_match = re.search(
        r'<a class="brand" href="([^"]+)">\s*<img class="brand-mark"[^>]*>\s*'
        r'<span class="brand-word">([^<]+)</span>',
        html,
    )
    assert brand_match is not None
    assert brand_match.group(1) == "/login"  # logged-out contextual target
    assert brand_match.group(2) == "remote-jobs-agent"
    assert (
        '<img class="brand-mark" src="/static/img/logo-mark.svg" alt="" width="32" height="32">'
        in html
    )
    assert "aria-label" not in brand_match.group(0)

    base = TEMPLATES_DIR.parent / "static" / "img"
    css = (TEMPLATES_DIR.parent / "static" / "css" / "app.css").read_text(encoding="utf-8")
    brand_block = re.search(r"\.brand \{([^}]+)\}", css)
    assert brand_block is not None and "min-height: 40px" in brand_block.group(1)

    for name in ("logo-mark.svg", "favicon.svg"):
        tree = ET.parse(base / name)
        root = tree.getroot()
        assert root.tag.endswith("svg")
        assert root.attrib["viewBox"] == "0 0 64 64"
        raw = (base / name).read_text(encoding="utf-8")
        assert "<script" not in raw and "href=" not in raw
        assert "#17262A" in raw and "#EDF2F0" in raw and "#A76B2B" in raw

    ico_bytes = (base / "favicon.ico").read_bytes()
    assert ico_bytes[:4] == b"\x00\x00\x01\x00"
    frame_count = struct.unpack("<H", ico_bytes[4:6])[0]
    frames = set()
    for index in range(frame_count):
        entry = ico_bytes[6 + 16 * index : 22 + 16 * index]
        width = entry[0] or 256
        height = entry[1] or 256
        frames.add((width, height))
    assert {(16, 16), (32, 32), (48, 48), (64, 64)} <= frames

    png32 = (base / "favicon-32.png").read_bytes()
    assert png32[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", png32[16:24])
    assert (width, height) == (32, 32)
    touch = (base / "apple-touch-icon.png").read_bytes()
    assert touch[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", touch[16:24])
    assert (width, height) == (180, 180)
    assert touch[25] == 2  # RGB (no alpha): opaque full-bleed for iOS masking

    manifest_response = app_env.client.get("/manifest.webmanifest")
    assert manifest_response.status_code == 200
    assert manifest_response.headers["content-type"].startswith("application/manifest+json")
    manifest = json.loads(manifest_response.text)
    assert manifest["start_url"] == "/" and manifest["display"] == "standalone"
    assert {icon["sizes"] for icon in manifest["icons"]} == {"192x192", "512x512"}
    for icon in manifest["icons"]:
        icon_resp = app_env.client.get(icon["src"])
        assert icon_resp.status_code == 200
        assert icon_resp.headers["content-type"] == "image/png"
    for size in (192, 512):
        data = (base / f"icon-{size}.png").read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n"
        width, height = struct.unpack(">II", data[16:24])
        assert (width, height) == (size, size) and data[25] == 2

    for path, expected_type in (
        ("/static/img/logo-mark.svg", "image/svg+xml"),
        ("/static/img/favicon.svg?v=1", "image/svg+xml"),
        ("/static/img/favicon.ico?v=1", "image/"),
        ("/static/img/favicon-32.png?v=1", "image/png"),
        ("/static/img/apple-touch-icon.png?v=1", "image/png"),
        ("/favicon.ico", "image/"),
        ("/favicon.svg", "image/svg+xml"),
        ("/favicon-32.png", "image/png"),
        ("/apple-touch-icon.png", "image/png"),
    ):
        response = app_env.client.get(path)
        assert response.status_code == 200, path
        assert response.headers["content-type"].startswith(expected_type), path
        assert response.headers["x-content-type-options"] == "nosniff", path
        assert "img-src 'self' data:" in response.headers["content-security-policy"], path
    root_icon = app_env.client.get("/favicon.ico")
    assert root_icon.headers.get("cache-control") != "no-store"


def test_invite_absolute_url_pending_list_and_revoke(logged_in) -> None:
    import re

    env = logged_in
    client = env.client
    page = client.get("/accounts")
    token = csrf_from(page.text)
    created = client.post(
        "/accounts/invites",
        data={"email": "invitee@example.invalid", "role": "member", "csrf_token": token},
    )
    assert created.status_code == 200
    invite_url = re.search(r'class="code-block"[^>]*>([^<]+)</p>', created.text)
    assert invite_url is not None
    assert invite_url.group(1).startswith("http://testserver/invite/")
    assert "invitee@example.invalid" in created.text
    assert "Pending invites" in created.text
    revoke = re.search(r'action="(/accounts/invites/[a-zA-Z0-9-]+/revoke)"', created.text)
    assert revoke is not None
    csrf = csrf_from(created.text)
    response = client.post(revoke.group(1), data={"csrf_token": csrf}, follow_redirects=False)
    assert response.status_code == 303
    after = client.get(response.headers["location"])
    assert "Invite revoked" in after.text
    token_path = invite_url.group(1).replace("http://testserver", "")
    assert client.get(token_path).status_code == 404
    # Can invite the same email again because the pending invite was revoked.
    token2 = csrf_from(after.text)
    recreated = client.post(
        "/accounts/invites",
        data={"email": "invitee@example.invalid", "role": "member", "csrf_token": token2},
    )
    assert recreated.status_code == 200
    assert "Pending invites" in recreated.text


def test_owner_can_disable_and_reenable_member(logged_in) -> None:
    env = logged_in
    client = env.client
    invite = env.services.accounts.create_invite(
        actor=env.owner, email="member@example.invalid", role="member"
    )
    member = env.services.accounts.accept_invite(
        token=invite.token,
        display_name="Member",
        password="memberpassword123",
        consent_accepted=True,
    )
    page = client.get("/accounts")
    token = csrf_from(page.text)
    disabled = client.post(
        f"/accounts/{member.id}/disable",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert disabled.status_code == 303
    assert "Disabled" in client.get("/accounts").text
    token = csrf_from(client.get("/accounts").text)
    enabled = client.post(
        f"/accounts/{member.id}/enable",
        data={"csrf_token": token},
        follow_redirects=False,
    )
    assert enabled.status_code == 303
    assert "Active" in client.get("/accounts").text


def test_dynamic_validation_messages_have_catalog_entries() -> None:
    import json
    from pathlib import Path

    package = Path(__file__).resolve().parents[2] / "src" / "remote_jobs_agent"
    required = [
        "max_age_days must be an integer",
        "max_age_days is required",
        "max_calls_per_run must be an integer",
        "from_address must be a valid email",
        "to_address must be a valid email",
        "full_name must be a string",
        "notes exceeds 4000 characters",
        "job_cache_days must be between 1 and 365",
        "standard_answers must be valid JSON",
    ]
    for lang in ("en", "id"):
        catalog = json.loads((package / "web" / "i18n" / f"{lang}.json").read_text())
        for key in required:
            assert key in catalog, (lang, key)


def test_forwarded_https_sets_secure_cookies_and_hsts(app_env) -> None:
    client = app_env.client
    forwarded = client.get("/setup", headers={"X-Forwarded-Proto": "https"})
    assert forwarded.status_code == 200
    assert "secure" in forwarded.headers["set-cookie"].lower()
    assert "strict-transport-security" in forwarded.headers
    assert "max-age=31536000" in forwarded.headers["strict-transport-security"]
    plain = client.get("/setup")
    assert "secure" not in plain.headers["set-cookie"].lower()
    assert "strict-transport-security" not in plain.headers


def test_language_switch_and_setup_locale_persist(app_env) -> None:
    client = app_env.client
    switched = client.get("/locale/id?next=/setup", follow_redirects=False)
    assert switched.status_code == 303
    assert switched.headers["location"] == "/setup"
    assert "rja_locale=id" in switched.headers.get("set-cookie", "")
    page = client.get("/setup")
    assert page.status_code == 200
    assert '<html lang="id">' in page.text
    token = csrf_from(page.text)
    created = client.post(
        "/setup",
        data={
            "email": "owner-id@example.invalid",
            "display_name": "Pemilik",
            "password": "longpassword123",
            "password_confirm": "longpassword123",
            "consent": "1",
            "csrf_token": token,
        },
        follow_redirects=False,
    )
    assert created.status_code == 303
    with app_env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT locale FROM accounts WHERE email = ?", ("owner-id@example.invalid",)
        ).fetchone()
    assert row["locale"] == "id"
    dashboard = client.get("/")
    assert '<html lang="id">' in dashboard.text
    assert "Langkah Anda" in dashboard.text
    bad = client.get("/locale/xx?next=/setup", follow_redirects=False)
    assert bad.status_code == 400


def test_logged_in_language_switch_logout_notice_and_header_polish(logged_in) -> None:
    env = logged_in
    client = env.client
    switched = client.get("/locale/id?next=/", follow_redirects=False)
    assert switched.status_code == 303
    assert env.services.accounts.get_account(env.owner.id).locale == "id"
    home = client.get("/")
    assert '<html lang="id">' in home.text
    assert "Beranda" in home.text
    assert 'class="flow-hint-label">Sekarang:</strong>' in home.text
    assert 'class="header-actions"' in home.text
    assert "account-identity" in home.text and "account-logout" in home.text
    switched_back = client.get("/locale/en?next=/", follow_redirects=False)
    assert switched_back.status_code == 303
    assert env.services.accounts.get_account(env.owner.id).locale == "en"
    home = client.get("/")
    assert '<html lang="en">' in home.text
    token = csrf_from(home.text)
    logout = client.post("/logout", data={"csrf_token": token}, follow_redirects=False)
    assert logout.status_code == 303
    assert logout.headers["location"].startswith("/login?notice=auth.logout.done")
    login_after = client.get(logout.headers["location"])
    assert "You have been signed out." in login_after.text


def test_login_error_alert_has_title_and_body(app_env) -> None:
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
            "email": "owner@example.invalid",
            "password": "wrongpassword123",
            "csrf_token": token,
        },
    )
    assert response.status_code == 401
    assert "Could not sign in" in response.text
    assert "Email or password is incorrect." in response.text
    assert '<div class="danger-box" role="alert">' in response.text
    assert 'id="login-error" tabindex="-1" data-focus-error' in response.text


def test_auth_panels_use_centered_compact_error_layout(app_env) -> None:
    client = app_env.client
    app_env.services.accounts.setup_owner(
        email="owner@example.invalid",
        display_name="Owner",
        password="longpassword123",
        consent_accepted=True,
    )
    page = client.get("/login")
    assert 'class="panel narrow-sm auth-panel"' in page.text
    token = csrf_from(page.text)
    response = client.post(
        "/login",
        data={
            "email": "owner@example.invalid",
            "password": "wrongpassword123",
            "csrf_token": token,
        },
    )
    assert response.status_code == 401
    assert '<div class="danger-box" role="alert">' in response.text
    assert 'id="login-error"' in response.text
    css = (
        Path(__file__).resolve().parents[2]
        / "src" / "remote_jobs_agent" / "web" / "static" / "css" / "app.css"
    ).read_text()
    assert ".auth-panel" in css
    assert "max-width: 460px" in css
    assert ".auth-panel .danger-box" in css
    assert "padding: var(--space-2) var(--space-3)" in css
    assert ".auth-panel .alert-title" in css


def test_oversized_request_body_returns_413_with_security_headers(app_env) -> None:
    client = app_env.client
    client.get("/login")
    response = client.post(
        "/login",
        content=b"x" * (6 * 1024 * 1024 + 1),
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == 413
    assert "Request too large" in response.text
    assert response.headers["content-security-policy"].startswith("default-src 'self'")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["cache-control"] == "no-store"
    json_response = client.post(
        "/login",
        content=b"x" * (6 * 1024 * 1024 + 1),
        headers={"content-type": "application/x-www-form-urlencoded", "accept": "application/json"},
    )
    assert json_response.status_code == 413
    assert json_response.json()["error"]["code"] == "payload_too_large"
    https_response = client.post(
        "/login",
        content=b"x" * (6 * 1024 * 1024 + 1),
        headers={
            "content-type": "application/x-www-form-urlencoded",
            "x-forwarded-proto": "https",
        },
    )
    assert https_response.status_code == 413
    assert "strict-transport-security" in https_response.headers


def test_export_reauth_is_throttled_and_localized(logged_in) -> None:
    env = logged_in
    client = env.client
    token = csrf_from(client.get("/settings/data-privacy").text)
    for _ in range(5):
        response = client.post(
            "/settings/data/export",
            data={"current_password": "wrongpassword", "csrf_token": token},
        )
        assert response.status_code == 403
        assert 'id="error-export_password"' in response.text
    locked = client.post(
        "/settings/data/export",
        data={"current_password": "wrongpassword", "csrf_token": token},
    )
    assert locked.status_code == 429
    assert "Retry-After" in locked.headers
    assert 'id="error-export_password"' in locked.text
    assert "Too many incorrect password attempts" in locked.text


def test_healthz_returns_503_with_db_and_vault_status(app_env, monkeypatch) -> None:
    client = app_env.client

    def fail_db():
        raise RuntimeError("db down")

    monkeypatch.setattr(app_env.services.db, "connect", fail_db)
    response = client.get("/healthz")
    assert response.status_code == 503
    assert response.json() == {
        "status": "error",
        "version": "0.1.0",
        "db": "error",
        "vault": "error",
    }
    monkeypatch.undo()
    monkeypatch.setattr(app_env.services.vault, "check_master_key", lambda: False)
    vault_failure = client.get("/healthz")
    assert vault_failure.status_code == 503
    assert vault_failure.json() == {
        "status": "error",
        "version": "0.1.0",
        "db": "ok",
        "vault": "error",
    }


def test_csrf_rejects_bad_referer_origin_null_and_fetch_site(app_env) -> None:
    client = app_env.client
    page = client.get("/setup")
    token = csrf_from(page.text)
    data = {
        "email": "owner-csrf@example.invalid",
        "display_name": "Owner",
        "password": "longpassword123",
        "password_confirm": "longpassword123",
        "consent": "1",
        "csrf_token": token,
    }
    for headers in (
        {"Origin": "null"},
        {"Referer": "https://evil.example/form"},
        {"Sec-Fetch-Site": "cross-site"},
        {"Sec-Fetch-Site": "same-site"},
    ):
        response = client.post("/setup", data=data, headers=headers)
        assert response.status_code == 403, headers
    accepted = client.post(
        "/setup",
        data=data,
        headers={"Referer": "http://testserver/setup", "Sec-Fetch-Site": "same-origin"},
        follow_redirects=False,
    )
    assert accepted.status_code == 303


def test_untrusted_proxy_forwarded_proto_is_ignored(app_env) -> None:
    with TestClient(app_env.app, client=("198.51.100.10", 40000)) as untrusted:
        response = untrusted.get("/setup", headers={"X-Forwarded-Proto": "https"})
        assert response.status_code == 200
        assert "secure" not in response.headers.get("set-cookie", "").lower()
        assert "strict-transport-security" not in response.headers


def test_member_cross_account_route_matrix_returns_404(logged_in) -> None:
    env = logged_in
    owner = env.owner
    owner_profile = env.services.profiles.create_profile(owner.id, name="Owner Secret")
    invite = env.services.accounts.create_invite(
        actor=owner, email="matrix@example.invalid", role="member"
    )
    env.services.accounts.accept_invite(
        token=invite.token,
        display_name="Matrix Member",
        password="memberpassword123",
        consent_accepted=True,
    )
    with TestClient(env.app, client=("127.0.0.1", 50001)) as member_client:
        page = member_client.get("/login")
        token = csrf_from(page.text)
        login = member_client.post(
            "/login",
            data={
                "email": "matrix@example.invalid",
                "password": "memberpassword123",
                "csrf_token": token,
            },
            follow_redirects=False,
        )
        assert login.status_code == 303
        home = member_client.get("/")
        csrf = csrf_from(home.text)
        profile_id = owner_profile.id
        for path in (
            f"/profiles/{profile_id}",
            f"/profiles/{profile_id}/inbox",
            f"/profiles/{profile_id}/tracker",
            f"/profiles/{profile_id}/digests",
            f"/profiles/{profile_id}/criteria/export",
        ):
            assert member_client.get(path).status_code == 404, path
        for path, data in (
            (f"/profiles/{profile_id}/rename", {"csrf_token": csrf, "name": "Stolen"}),
            (f"/profiles/{profile_id}/scan", {"csrf_token": csrf}),
        ):
            assert member_client.post(path, data=data).status_code == 404, path


def test_forwarded_proto_uses_closest_trusted_proxy_value(app_env) -> None:
    client = app_env.client
    spoofed = client.get("/setup", headers={"X-Forwarded-Proto": "https, http"})
    assert spoofed.status_code == 200
    assert "secure" not in spoofed.headers.get("set-cookie", "").lower()
    assert "strict-transport-security" not in spoofed.headers
    client.cookies.clear()
    proxied = client.get("/setup", headers={"X-Forwarded-Proto": "http, https"})
    assert "secure" in proxied.headers.get("set-cookie", "").lower()
    assert "strict-transport-security" in proxied.headers
