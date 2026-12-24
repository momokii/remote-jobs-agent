"""Data inventory, consent, export, deletion, and retention routes."""

from __future__ import annotations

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
        elif message.endswith(" is required") or " must be " in message:
            for key in (
                "job_cache_days",
                "llm_cache_days",
                "digest_days",
                "delivery_outbox_days",
                "llm_usage_days",
                "security_log_days",
            ):
                if message.startswith(key):
                    field = f"retention_{key}"
                    break
        if field:
            items.append({"field": field, "message": message})
    field_errors: dict[str, str] = {}
    for item in items:
        field_errors.setdefault(item["field"], item["message"])
    return {
        "error_items": items,
        "field_errors": field_errors,
        "focus_field": items[0]["field"] if items else "",
    }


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
        field_errors: dict[str, str] = {}
        items: list[dict[str, str]] = []
        for key in DEFAULT_RETENTION:
            value = str(form.get(key, "")).strip()
            if not value:
                field_errors[f"retention_{key}"] = "privacy.retention.error.required"
                items.append(
                    {"field": f"retention_{key}", "message": "privacy.retention.error.required"}
                )
                continue
            try:
                raw[key] = int(value)
            except ValueError:
                field_errors[f"retention_{key}"] = "privacy.retention.error.integer"
                items.append(
                    {"field": f"retention_{key}", "message": "privacy.retention.error.integer"}
                )
        retention_preview = {
            key: str(form.get(key, "")).strip() for key in DEFAULT_RETENTION
        }
        if items:
            messages = [item["message"] for item in items]
            return _privacy_context(
                request,
                account,
                errors=messages,
                status_code=400,
                error_items=items,
                field_errors=field_errors,
                focus_field=items[0]["field"],
                retention=retention_preview,
            )
        services.retention.update_settings(account.id, raw)
    except ValidationError as exc:
        messages = error_messages(exc)
        items = []
        field_errors = {}
        for message in messages:
            for key in DEFAULT_RETENTION:
                if message.startswith(key):
                    items.append(
                        {"field": f"retention_{key}", "message": "privacy.retention.error.range"}
                    )
                    field_errors.setdefault(f"retention_{key}", "privacy.retention.error.range")
                    break
        if not items:
            items = [{"field": "", "message": "privacy.error.generic"}]
        return _privacy_context(
            request,
            account,
            errors=messages,
            status_code=400,
            error_items=[item for item in items if item["field"]],
            field_errors=field_errors,
            focus_field=next((item["field"] for item in items if item["field"]), ""),
            retention={
                key: str(form.get(key, "")).strip() for key in DEFAULT_RETENTION
            },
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
    if not services.accounts.verify_account_password(account.id, current_password):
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
    if not services.accounts.verify_account_password(account.id, current_password):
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
