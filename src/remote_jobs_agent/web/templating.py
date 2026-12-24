"""Jinja rendering helpers with locale, CSRF, pagination, and safe defaults."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from remote_jobs_agent.web.i18n import locale_tag, resolve_locale
from remote_jobs_agent.web.pagination import page_window
from remote_jobs_agent.web.presentation import (
    error_code_info,
    flag_info,
    missing_field_key,
    present_flags,
    provenance_label,
    render_markdown,
    tracker_event_info,
    warning_info,
)


def has_field_errors(field_errors: dict | None, prefix: str) -> bool:
    return any(str(key).startswith(prefix) for key in (field_errors or {}))


TEMPLATES_DIR = Path(__file__).parent / "templates"
ASSET_VERSION = "1"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def update_query(
    request: Request, *, path: str | None = None, drop: tuple[str, ...] = (), **changes: Any
) -> str:
    params = [
        (key, value)
        for key, value in request.query_params.multi_items()
        if key not in drop and key not in changes
    ]
    for key, value in changes.items():
        if value is not None:
            params.append((key, str(value)))
    target_path = path if path is not None else request.url.path
    query = urlencode(params)
    return f"{target_path}?{query}" if query else target_path


def redirect_with_notice(url: str, notice: str) -> str:
    parts = urlsplit(url)
    params = parse_qsl(parts.query, keep_blank_values=True)
    params = [(key, value) for key, value in params if key != "notice"]
    params.append(("notice", notice))
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(params), parts.fragment))


def safe_next(next_url: str | None) -> str:
    if not next_url:
        return "/"
    if any(char in next_url for char in ("\\", "\r", "\n", "\x00")):
        return "/"
    parsed = urlsplit(next_url)
    if parsed.scheme or parsed.netloc:
        return "/"
    path = parsed.path
    if not path.startswith("/") or path.startswith("//"):
        return "/"
    if path in {"/login", "/logout"} or path.startswith(("/login/", "/logout/")):
        return "/"
    return next_url


def safe_external_url(url: object) -> str | None:
    if not isinstance(url, str):
        return None
    candidate = url.strip()
    if not candidate:
        return None
    parsed = urlsplit(candidate)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    return candidate


def render_template(
    request: Request,
    name: str,
    context: dict[str, Any] | None = None,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> HTMLResponse:
    services = request.app.state.services
    translator = services.translator
    account = getattr(request.state, "account", None)
    cookie_locale = request.cookies.get("rja_locale")
    locale = getattr(request.state, "locale", None) or resolve_locale(
        account_locale=getattr(account, "locale", None),
        cookie_locale=cookie_locale,
        accept_language=request.headers.get("accept-language"),
    )
    request.state.locale = locale
    csrf_token = getattr(request.state, "csrf_token", "")

    def page_url(page: int) -> str:
        return update_query(request, page=page)

    base_context: dict[str, Any] = {
        "locale": locale,
        "locale_tag": locale_tag(locale),
        "safe_external_url": safe_external_url,
        "t": translator.bind(locale),
        "translator": translator,
        "asset_version": ASSET_VERSION,
        "update_query": update_query,
        "error_code_info": error_code_info,
        "has_field_errors": has_field_errors,
        "flag_info": flag_info,
        "missing_field_key": missing_field_key,
        "present_flags": present_flags,
        "provenance_label": provenance_label,
        "render_markdown": render_markdown,
        "tracker_event_info": tracker_event_info,
        "warning_info": warning_info,
        "account": account,
        "csrf_token": csrf_token,
        "current_path": request.url.path,
        "notice": request.query_params.get("notice"),
        "page_url": page_url,
        "page_items": [],
        "request": request,
    }
    if context:
        base_context.update(context)
    pagination = base_context.get("pagination")
    if pagination is not None:
        base_context["page_items"] = page_window(pagination.page, pagination.pages)
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=base_context,
        status_code=status_code,
        headers=headers,
    )


def redirect(url: str, *, status_code: int = 303) -> RedirectResponse:
    return RedirectResponse(url=url, status_code=status_code)
