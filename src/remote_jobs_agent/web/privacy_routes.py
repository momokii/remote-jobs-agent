"""Data inventory, consent, export, deletion, and retention routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from remote_jobs_agent.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    ValidationError,
    error_messages,
)
from remote_jobs_agent.services.accounts import Account
from remote_jobs_agent.services.privacy import (
    CONSENT_TYPES,
    CONSENT_VERSION,
    DEFAULT_RETENTION,
    RETENTION_BOUNDS,
    get_data_inventory,
)
from remote_jobs_agent.web.auth_routes import get_current_account, validate_session_csrf
from remote_jobs_agent.web.form_errors import build_error_payload
from remote_jobs_agent.web.templating import redirect, redirect_with_notice, render_template

router = APIRouter()


def _privacy_error_payload(messages: list[str]) -> dict:
    items: list[dict[str, str]] = []
    for message in messages:
        field = ""
        if message.startswith("privacy.export."):
            field = "export_password"
        elif message.startswith("privacy.delete."):
            field = "delete_confirm" if "confirm" in message else "delete_password"
        if field:
            items.append({"field": field, "message": message})
    return build_error_payload(items)


def _retention_preview(form: Any) -> dict[str, str]:
    return {key: str(form.get(key, "")).strip() for key in DEFAULT_RETENTION}


def _privacy_context(
    request: Request,
    account: Account,
    *,
    errors: list[str] | None = None,
    status_code: int = 200,
    **extra: object,
) -> HTMLResponse:
    services = request.app.state.services
    context = {
        "inventory": get_data_inventory(),
        "consent_status": services.consent.status(account.id),
        "consent_version": CONSENT_VERSION,
        "consent_history": services.consent.history(account.id),
        "consent_types": [
            item for item in CONSENT_TYPES if item not in {"terms", "profile_storage"}
        ],
        "retention": services.retention.get_settings(account.id).values,
        "retention_keys": list(DEFAULT_RETENTION.keys()),
        "retention_bounds": RETENTION_BOUNDS,
        "profiles": services.profiles.list_profiles(account.id),
        "errors": errors or [],
        **extra,
    }
    return render_template(request, "privacy/data_privacy.html", context, status_code=status_code)


@router.get("/settings/data-privacy", response_class=HTMLResponse)
def data_privacy_page(
    request: Request,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    return _privacy_context(request, account)


@router.post("/settings/retention", response_class=HTMLResponse)
async def retention_update_async(
    request: Request,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    form = await request.form()
    try:
        raw: dict[str, int] = {}
        items: list[dict[str, str]] = []
        for key in DEFAULT_RETENTION:
            value = str(form.get(key, "")).strip()
            if not value:
                items.append(
                    {
                        "field": f"retention_{key}",
                        "message": "privacy.retention.error.required",
                    }
                )
                continue
            try:
                raw[key] = int(value)
            except ValueError:
                items.append(
                    {
                        "field": f"retention_{key}",
                        "message": "privacy.retention.error.integer",
                    }
                )
        if items:
            return _privacy_context(
                request,
                account,
                errors=[item["message"] for item in items],
                status_code=400,
                **build_error_payload(items),
                retention=_retention_preview(form),
            )
        services.retention.update_settings(account.id, raw)
    except ValidationError as exc:
        messages = error_messages(exc)
        items = []
        for message in messages:
            for key in DEFAULT_RETENTION:
                if message.startswith(key):
                    items.append(
                        {"field": f"retention_{key}", "message": "privacy.retention.error.range"}
                    )
                    break
        localized_errors = messages
        if not items:
            localized_errors = ["privacy.error.generic"]
        return _privacy_context(
            request,
            account,
            errors=localized_errors,
            status_code=400,
            **build_error_payload(items),
            retention=_retention_preview(form),
        )
    return redirect(redirect_with_notice("/settings/data-privacy", "privacy.retention.saved"))


@router.post("/settings/data/export")
def export_data(
    request: Request,
    csrf_token: str = Form(""),
    current_password: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.accounts.verify_account_password_for_action(
            account.id, current_password, "export"
        )
    except RateLimitError as exc:
        error_key = "privacy.export.reauth_throttled"
        response = _privacy_context(
            request,
            account,
            errors=[error_key],
            status_code=429,
            **_privacy_error_payload([error_key]),
        )
        if exc.retry_after:
            response.headers["Retry-After"] = str(exc.retry_after)
        return response
    except ValidationError:
        return _privacy_context(
            request,
            account,
            errors=["privacy.export.invalid_password"],
            status_code=403,
            **_privacy_error_payload(["privacy.export.invalid_password"]),
        )
    try:
        archive = services.export.export_account(account.id)
    except RateLimitError:
        return _privacy_context(
            request,
            account,
            errors=["privacy.export.rate_limited"],
            status_code=429,
        )
    return Response(
        content=archive.content_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{archive.filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/settings/data/delete-account")
def delete_account(
    request: Request,
    csrf_token: str = Form(""),
    current_password: str = Form(""),
    confirm_text: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.accounts.verify_account_password_for_action(
            account.id, current_password, "delete_account"
        )
    except RateLimitError as exc:
        error_key = "privacy.delete.reauth_throttled"
        response = _privacy_context(
            request,
            account,
            errors=[error_key],
            status_code=429,
            **_privacy_error_payload([error_key]),
        )
        if exc.retry_after:
            response.headers["Retry-After"] = str(exc.retry_after)
        return response
    except ValidationError:
        return _privacy_context(
            request,
            account,
            errors=["privacy.delete.invalid_password"],
            status_code=403,
            **_privacy_error_payload(["privacy.delete.invalid_password"]),
        )
    if confirm_text.strip() != "DELETE":
        return _privacy_context(
            request,
            account,
            errors=["privacy.delete.confirm_mismatch"],
            status_code=400,
            **_privacy_error_payload(["privacy.delete.confirm_mismatch"]),
        )
    try:
        services.delete.delete_account(account.id)
    except ConflictError:
        return _privacy_context(
            request, account, errors=["privacy.error.last_owner"], status_code=409
        )
    response = redirect(redirect_with_notice("/login", "auth.login.title"))
    response.delete_cookie("rja_session", path="/")
    return response


@router.post("/settings/data/consent/withdraw")
def withdraw_consent(
    request: Request,
    consent_type: str = Form(""),
    profile_id: str = Form(""),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.consent.withdraw(account.id, consent_type, profile_id=profile_id.strip() or None)
    except (ValidationError, NotFoundError, ForbiddenError) as exc:
        return _privacy_context(request, account, errors=error_messages(exc), status_code=400)
    return redirect(redirect_with_notice("/settings/data-privacy", "privacy.consent.withdrawn"))
