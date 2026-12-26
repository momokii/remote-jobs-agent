"""Authentication dependencies and routes."""

from __future__ import annotations

import secrets
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from remote_jobs_agent.auth.sessions import (
    PREAUTH_COOKIE,
    PREAUTH_TTL,
    SESSION_ABSOLUTE_TTL,
    SESSION_COOKIE,
    PreAuth,
    SessionCreated,
    create_pre_auth,
    create_session,
    delete_pre_auth,
    get_pre_auth,
    get_session,
    revoke_session,
)
from remote_jobs_agent.errors import (
    AuthenticationError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ValidationError,
    error_messages,
)
from remote_jobs_agent.services.accounts import Account, InviteCreated
from remote_jobs_agent.web.form_errors import build_error_payload
from remote_jobs_agent.web.i18n import resolve_locale
from remote_jobs_agent.web.request_meta import is_secure_request_scope
from remote_jobs_agent.web.templating import (
    redirect,
    redirect_with_notice,
    render_template,
    safe_next,
)

router = APIRouter()


class RedirectToLogin(Exception):
    def __init__(self, next_path: str = "/") -> None:
        self.next_path = next_path
        super().__init__("login required")


def _client_host(request: Request) -> str:
    return request.client.host if request.client is not None else "unknown"


def _check_origin(request: Request) -> None:
    host = request.headers.get("host", "").lower()
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    fetch_site = request.headers.get("sec-fetch-site")
    if fetch_site and fetch_site.strip().lower() not in {"same-origin", "none"}:
        raise ForbiddenError("invalid origin")
    if origin is not None:
        if origin.strip().lower() == "null":
            raise ForbiddenError("invalid origin")
        parsed = urlsplit(origin)
        if not parsed.netloc or parsed.netloc.lower() != host:
            raise ForbiddenError("invalid origin")
    elif referer:
        parsed = urlsplit(referer)
        if not parsed.netloc or parsed.netloc.lower() != host:
            raise ForbiddenError("invalid origin")


def _is_secure_request(request: Request) -> bool:
    settings = request.app.state.services.settings
    return is_secure_request_scope(
        request.scope,
        cookie_secure=settings.cookie_secure,
        trusted_proxies=settings.trusted_proxies,
    )


def _set_preauth_cookie(response: Response, request: Request, token: str) -> None:
    response.set_cookie(
        key=PREAUTH_COOKIE,
        value=token,
        max_age=int(PREAUTH_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=_is_secure_request(request),
        path="/",
    )


def _clear_preauth_cookie(response: Response) -> None:
    response.delete_cookie(PREAUTH_COOKIE, path="/")


def _set_session_cookie(response: Response, request: Request, created: SessionCreated) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=created.token,
        max_age=int(SESSION_ABSOLUTE_TTL.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=_is_secure_request(request),
        path="/",
    )


def _clear_session_cookie(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")


def _ensure_preauth(request: Request) -> tuple[PreAuth, str, bool]:
    services = request.app.state.services
    token = request.cookies.get(PREAUTH_COOKIE)
    existing = get_pre_auth(services.db, token)
    if existing is not None and token:
        return existing, token, False
    new_token, preauth = create_pre_auth(services.db)
    return preauth, new_token, True


def _validate_preauth(request: Request, csrf_token: str) -> PreAuth:
    _check_origin(request)
    token = request.cookies.get(PREAUTH_COOKIE)
    preauth = get_pre_auth(request.app.state.services.db, token)
    if preauth is None:
        raise ForbiddenError("pre-auth session missing or expired")
    if not csrf_token or not secrets.compare_digest(preauth.csrf_token, csrf_token):
        raise ForbiddenError("invalid csrf token")
    return preauth


def validate_session_csrf(request: Request, csrf_token: str) -> None:
    _check_origin(request)
    session = getattr(request.state, "session", None)
    if session is None:
        raise ForbiddenError("session required")
    if not csrf_token or not secrets.compare_digest(session.csrf_token, csrf_token):
        raise ForbiddenError("invalid csrf token")


def get_current_account(request: Request) -> Account:
    services = request.app.state.services
    token = request.cookies.get(SESSION_COOKIE)
    session = get_session(services.db, token)
    if session is None:
        raise RedirectToLogin(request.url.path)
    try:
        account = services.accounts.get_account(session.account_id)
    except AuthenticationError as exc:
        raise RedirectToLogin(request.url.path) from exc
    if account.disabled_at:
        revoke_session(services.db, session.id)
        raise RedirectToLogin(request.url.path)
    request.state.session = session
    request.state.account = account
    request.state.locale = account.locale
    request.state.csrf_token = session.csrf_token
    return account


def require_owner(account: Account = Depends(get_current_account)) -> Account:
    if account.role != "owner":
        raise ForbiddenError("owner role required")
    return account


def _auth_error_payload(
    messages: list[str],
    *,
    default_field: str,
    email_field: str = "email",
    password_confirm_field: str = "password_confirm",
) -> dict:
    items: list[dict[str, str]] = []
    for message in messages:
        low = message.lower()
        if "email" in low or "account already" in low:
            field = email_field
        elif "display name" in low:
            field = "display_name"
        elif "password" in low:
            field = (
                password_confirm_field
                if "confirm" in low or "match" in low
                else "password"
            )
        elif "consent" in low:
            field = "consent"
        elif "role" in low:
            field = "invite_role"
        else:
            field = default_field
        items.append({"field": field, "message": message})
    return build_error_payload(items)


def _account_error_payload(messages: list[str], *, default_field: str) -> dict:
    items: list[dict[str, str]] = []
    for message in messages:
        low = message.lower()
        if "current password" in low:
            field = "current_password"
        elif "password" in low and ("confirm" in low or "match" in low):
            field = "password_confirm"
        elif "password" in low:
            field = "new_password"
        elif "display name" in low:
            field = "display_name"
        elif "locale" in low:
            field = "locale"
        else:
            field = default_field
        items.append({"field": field, "message": message})
    return build_error_payload(items)


def _render_auth_page(
    request: Request,
    template: str,
    context: dict,
    *,
    status_code: int = 200,
) -> HTMLResponse:
    preauth, token, created = _ensure_preauth(request)
    request.state.csrf_token = preauth.csrf_token
    ctx = {"csrf_token": preauth.csrf_token, **context}
    response = render_template(request, template, ctx, status_code=status_code)
    if created:
        _set_preauth_cookie(response, request, token)
    return response


def _redirect_if_logged_in(request: Request) -> RedirectResponse | None:
    services = request.app.state.services
    session = get_session(services.db, request.cookies.get(SESSION_COOKIE))
    if session is not None:
        return redirect("/")
    return None


@router.get("/locale/{locale}")
def switch_locale(request: Request, locale: str, next: str = "/") -> RedirectResponse:
    if locale not in {"en", "id"}:
        raise ValidationError("locale is not supported")
    services = request.app.state.services
    session = get_session(services.db, request.cookies.get(SESSION_COOKIE))
    if session is not None:
        account = services.accounts.get_account(session.account_id)
        services.accounts.set_locale(actor=account, locale=locale)
    response = redirect(safe_next(next))
    response.set_cookie(
        "rja_locale",
        locale,
        max_age=365 * 24 * 3600,
        httponly=False,
        samesite="lax",
        secure=_is_secure_request(request),
        path="/",
    )
    return response


@router.get("/setup", response_class=HTMLResponse)
def setup_page(request: Request) -> Response:
    existing = _redirect_if_logged_in(request)
    if existing is not None:
        return existing
    services = request.app.state.services
    if services.accounts.has_any_account():
        return redirect("/login")
    return _render_auth_page(request, "auth/setup.html", {"form": {}, "errors": []})


@router.post("/setup", response_class=HTMLResponse)
def setup_submit(
    request: Request,
    email: str = Form(""),
    display_name: str = Form(""),
    password: str = Form(""),
    password_confirm: str = Form(""),
    consent: str | None = Form(None),
    csrf_token: str = Form(""),
) -> Response:
    services = request.app.state.services
    if services.accounts.has_any_account():
        return redirect(redirect_with_notice("/login", "auth.setup.exists"))
    try:
        preauth = _validate_preauth(request, csrf_token)
        if password != password_confirm:
            raise ValidationError("passwords do not match")
        account = services.accounts.setup_owner(
            email=email,
            display_name=display_name,
            password=password,
            consent_accepted=consent is not None,
            locale=resolve_locale(
                account_locale=None,
                cookie_locale=request.cookies.get("rja_locale"),
                accept_language=request.headers.get("accept-language"),
            ),
        )
    except ConflictError:
        return redirect(redirect_with_notice("/login", "auth.setup.exists"))
    except ValidationError as exc:
        messages = error_messages(exc)
        return _render_auth_page(
            request,
            "auth/setup.html",
            {
                "form": {"email": email, "display_name": display_name},
                "errors": messages,
                **_auth_error_payload(messages, default_field="email"),
            },
            status_code=400,
        )
    delete_pre_auth(services.db, preauth.id)
    created = create_session(services.db, account.id)
    response = redirect("/")
    _set_session_cookie(response, request, created)
    _clear_preauth_cookie(response)
    return response


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, next: str = "/") -> Response:
    existing = _redirect_if_logged_in(request)
    if existing is not None:
        return existing
    if not request.app.state.services.accounts.has_any_account():
        return redirect("/setup")
    return _render_auth_page(
        request,
        "auth/login.html",
        {"form": {}, "errors": [], "next": safe_next(next)},
    )


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    next: str = Form("/"),
    csrf_token: str = Form(""),
) -> Response:
    services = request.app.state.services
    try:
        preauth = _validate_preauth(request, csrf_token)
        account = services.accounts.authenticate(
            email=email,
            password=password,
            client_host=_client_host(request),
        )
    except RateLimitError as exc:
        response = _render_auth_page(
            request,
            "auth/login.html",
            {
                "form": {"email": email},
                "errors": ["auth.login.throttled"],
                "error_title": "auth.login.throttled_title",
                "next": safe_next(next),
            },
            status_code=429,
        )
        if exc.retry_after:
            response.headers["Retry-After"] = str(exc.retry_after)
        return response
    except AuthenticationError:
        return _render_auth_page(
            request,
            "auth/login.html",
            {
                "form": {"email": email},
                "errors": ["auth.login.invalid"],
                "error_title": "auth.login.failed_title",
                "next": safe_next(next),
            },
            status_code=401,
        )
    except ValidationError as exc:
        messages = error_messages(exc)
        return _render_auth_page(
            request,
            "auth/login.html",
            {
                "form": {"email": email},
                "errors": messages,
                "next": safe_next(next),
                **_auth_error_payload(
                    messages,
                    default_field="password",
                    email_field="email",
                    password_confirm_field="password",
                ),
            },
            status_code=400,
        )
    delete_pre_auth(services.db, preauth.id)
    created = create_session(services.db, account.id)
    response = redirect(safe_next(next))
    _set_session_cookie(response, request, created)
    _clear_preauth_cookie(response)
    return response


@router.post("/logout")
def logout(
    request: Request,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    session = request.state.session
    revoke_session(services.db, session.id)
    response = redirect(redirect_with_notice("/login", "auth.logout.done"))
    _clear_session_cookie(response)
    return response


@router.get("/invite/{token}", response_class=HTMLResponse)
def invite_page(request: Request, token: str) -> Response:
    services = request.app.state.services
    invite = services.accounts.get_valid_invite(token)
    if invite is None:
        request.state.csrf_token = ""
        return render_template(
            request,
            "errors/error.html",
            {
                "title_key": "error.404.title",
                "message_key": "auth.invite.invalid",
                "status_code": 404,
            },
            status_code=404,
        )
    return _render_auth_page(
        request,
        "auth/invite.html",
        {"invite": invite, "token": token, "form": {}, "errors": []},
    )


@router.post("/invite/{token}", response_class=HTMLResponse)
def invite_submit(
    request: Request,
    token: str,
    display_name: str = Form(""),
    password: str = Form(""),
    password_confirm: str = Form(""),
    consent: str | None = Form(None),
    csrf_token: str = Form(""),
) -> Response:
    services = request.app.state.services
    invite = services.accounts.get_valid_invite(token)
    if invite is None:
        request.state.csrf_token = ""
        return render_template(
            request,
            "errors/error.html",
            {
                "title_key": "error.404.title",
                "message_key": "auth.invite.invalid",
                "status_code": 404,
            },
            status_code=404,
        )
    try:
        preauth = _validate_preauth(request, csrf_token)
        if password != password_confirm:
            raise ValidationError("passwords do not match")
        account = services.accounts.accept_invite(
            token=token,
            display_name=display_name,
            password=password,
            consent_accepted=consent is not None,
            locale=resolve_locale(
                account_locale=None,
                cookie_locale=request.cookies.get("rja_locale"),
                accept_language=request.headers.get("accept-language"),
            ),
        )
    except (ValidationError, ConflictError) as exc:
        return _render_auth_page(
            request,
            "auth/invite.html",
            {
                "invite": invite,
                "token": token,
                "form": {"display_name": display_name},
                "errors": error_messages(exc),
                **_auth_error_payload(
                    error_messages(exc), default_field="display_name", email_field="display_name"
                ),
            },
            status_code=400,
        )
    delete_pre_auth(services.db, preauth.id)
    created = create_session(services.db, account.id)
    response = redirect("/")
    _set_session_cookie(response, request, created)
    _clear_preauth_cookie(response)
    return response


@router.get("/account", response_class=HTMLResponse)
def account_page(
    request: Request,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    return render_template(
        request,
        "auth/account.html",
        {"form": {"display_name": account.display_name, "locale": account.locale}, "errors": []},
    )


@router.post("/account/profile", response_class=HTMLResponse)
def account_profile_submit(
    request: Request,
    display_name: str = Form(""),
    locale: str = Form("en"),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        updated = services.accounts.update_display_name(actor=account, display_name=display_name)
        updated = services.accounts.set_locale(actor=updated, locale=locale)
    except (ValidationError, ForbiddenError) as exc:
        messages = error_messages(exc)
        return render_template(
            request,
            "auth/account.html",
            {
                "form": {"display_name": display_name, "locale": locale},
                "errors": messages,
                **_account_error_payload(messages, default_field="display_name"),
            },
            status_code=400,
        )
    response = redirect(redirect_with_notice("/account", "auth.account.saved"))
    response.set_cookie(
        "rja_locale",
        updated.locale,
        max_age=365 * 24 * 3600,
        httponly=False,
        samesite="lax",
        secure=_is_secure_request(request),
        path="/",
    )
    return response


@router.post("/account/password", response_class=HTMLResponse)
def account_password_submit(
    request: Request,
    current_password: str = Form(""),
    new_password: str = Form(""),
    password_confirm: str = Form(""),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        if new_password != password_confirm:
            raise ValidationError("passwords do not match")
        services.accounts.change_password(
            actor=account,
            current_password=current_password,
            new_password=new_password,
        )
    except (ValidationError, ForbiddenError, RateLimitError) as exc:
        messages = error_messages(exc)
        response = render_template(
            request,
            "auth/account.html",
            {
                "form": {"display_name": account.display_name, "locale": account.locale},
                "errors": messages,
                **_account_error_payload(messages, default_field="current_password"),
            },
            status_code=429 if isinstance(exc, RateLimitError) else 400,
        )
        if isinstance(exc, RateLimitError) and exc.retry_after:
            response.headers["Retry-After"] = str(exc.retry_after)
        return response
    created = create_session(services.db, account.id)
    response = redirect(redirect_with_notice("/account", "auth.account.password_saved"))
    _set_session_cookie(response, request, created)
    return response


def _accounts_context(
    request: Request,
    services,
    actor: Account,
    *,
    errors: list[str] | None = None,
    invite: InviteCreated | None = None,
) -> dict:
    accounts = services.accounts.list_accounts(actor=actor)
    pending = services.accounts.list_pending_invites(actor=actor)
    invite_url = (
        f"{str(request.base_url).rstrip('/')}/invite/{invite.token}" if invite is not None else None
    )
    return {
        "accounts": accounts,
        "pending_invites": pending,
        "errors": errors or [],
        "invite_url": invite_url,
        "invite_email": invite.email if invite is not None else "",
        "invite_role": invite.role if invite is not None else "member",
        "form": {},
    }


@router.get("/accounts", response_class=HTMLResponse)
def accounts_page(
    request: Request,
    account: Account = Depends(require_owner),
) -> HTMLResponse:
    services = request.app.state.services
    return render_template(
        request, "auth/accounts.html", _accounts_context(request, services, account)
    )


@router.post("/accounts/invites", response_class=HTMLResponse)
def accounts_invite_submit(
    request: Request,
    email: str = Form(""),
    role: str = Form("member"),
    csrf_token: str = Form(""),
    account: Account = Depends(require_owner),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        invite = services.accounts.create_invite(actor=account, email=email, role=role)
    except (ValidationError, ConflictError, ForbiddenError) as exc:
        messages = error_messages(exc)
        return render_template(
            request,
            "auth/accounts.html",
            _accounts_context(request, services, account, errors=messages)
            | _auth_error_payload(
                messages, default_field="invite_email", email_field="invite_email"
            ),
            status_code=400,
        )
    return render_template(
        request,
        "auth/accounts.html",
        _accounts_context(request, services, account, invite=invite),
    )


@router.post("/accounts/invites/{invite_id}/revoke", response_class=HTMLResponse)
def accounts_invite_revoke(
    request: Request,
    invite_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(require_owner),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.accounts.revoke_invite(actor=account, invite_id=invite_id)
    except (ValidationError, ConflictError, ForbiddenError, NotFoundError) as exc:
        return render_template(
            request,
            "auth/accounts.html",
            _accounts_context(request, services, account, errors=error_messages(exc)),
            status_code=404 if isinstance(exc, NotFoundError) else 400,
        )
    return redirect(redirect_with_notice("/accounts", "auth.invite.revoked"))


@router.post("/accounts/{account_id}/enable", response_class=HTMLResponse)
def accounts_enable(
    request: Request,
    account_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(require_owner),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.accounts.enable_account(actor=account, account_id=account_id)
    except NotFoundError:
        raise
    except (ValidationError, ConflictError, ForbiddenError) as exc:
        messages = error_messages(exc)
        return render_template(
            request,
            "auth/accounts.html",
            _accounts_context(request, services, account, errors=messages)
            | _auth_error_payload(
                messages, default_field="invite_email", email_field="invite_email"
            ),
            status_code=400,
        )
    return redirect(redirect_with_notice("/accounts", "auth.account.saved"))


@router.post("/accounts/{account_id}/disable", response_class=HTMLResponse)
def accounts_disable(
    request: Request,
    account_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(require_owner),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.accounts.disable_account(actor=account, account_id=account_id)
    except NotFoundError:
        raise
    except (ValidationError, ConflictError, ForbiddenError) as exc:
        return render_template(
            request,
            "auth/accounts.html",
            _accounts_context(request, services, account, errors=error_messages(exc)),
            status_code=409 if isinstance(exc, ConflictError) else 400,
        )
    return redirect(redirect_with_notice("/accounts", "auth.account.saved"))
