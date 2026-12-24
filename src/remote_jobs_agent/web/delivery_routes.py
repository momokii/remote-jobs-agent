"""Digest pages and delivery channel configuration routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, Response

from remote_jobs_agent.errors import AppError, ValidationError, error_messages
from remote_jobs_agent.services.accounts import Account
from remote_jobs_agent.services.delivery import DeliveryError
from remote_jobs_agent.web.auth_routes import get_current_account, validate_session_csrf
from remote_jobs_agent.web.pagination import PageQuery
from remote_jobs_agent.web.templating import (
    redirect,
    redirect_with_notice,
    render_template,
    update_query,
)

router = APIRouter()


@router.get("/profiles/{profile_id}/digests", response_class=HTMLResponse)
def digests_page(
    request: Request,
    profile_id: str,
    account: Account = Depends(get_current_account),
) -> Response:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    page_query = PageQuery.parse(request.query_params)
    page = services.delivery.list_digests(account.id, profile_id, page=page_query)
    if page_query.page != page.page:
        return redirect(update_query(request, page=page.page))
    return render_template(
        request,
        "delivery/digests.html",
        {"profile": profile, "pagination": page, "digests": page.items},
    )


@router.get("/profiles/{profile_id}/digests/{digest_id}", response_class=HTMLResponse)
def digest_detail(
    request: Request,
    profile_id: str,
    digest_id: str,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    digest = services.delivery.get_digest(account.id, profile_id, digest_id)
    return render_template(
        request,
        "delivery/digest_detail.html",
        {
            "profile": profile,
            "digest": digest,
            "legend_flags": list(digest.legend_flags),
            "legend_link_kinds": list(digest.legend_link_kinds),
        },
    )


def _delivery_error_payload(kind: str, messages: list[str]) -> dict:
    items: list[dict[str, str]] = []
    for message in messages:
        low = message.lower()
        if kind == "email":
            if "port" in low:
                field = "email_port"
            elif "password" in low:
                field = "email_password"
            elif "username" in low:
                field = "email_username"
            elif "from" in low:
                field = "email_from"
            elif "to" in low or "recipient" in low:
                field = "email_to"
            elif "security" in low or "starttls" in low or "ssl" in low:
                field = "email_security"
            else:
                field = "email_host"
        else:
            field = "webhook_secret" if "secret" in low else "webhook_url"
        items.append({"field": field, "message": message})
    field_errors: dict[str, str] = {}
    for item in items:
        field_errors.setdefault(item["field"], item["message"])
    return {
        "error_items": items,
        "field_errors": field_errors,
        "focus_field": items[0]["field"] if items else "",
    }


def _delivery_context(
    request: Request,
    account: Account,
    errors: list[str] | None = None,
    *,
    email_form: dict | None = None,
    webhook_form: dict | None = None,
    **extra: object,
) -> dict:
    services = request.app.state.services
    email_config = services.delivery.get_channel_public_config(account.id, "email")
    webhook_config = services.delivery.get_channel_public_config(account.id, "webhook")
    if email_form is not None:
        email_config = {**email_config, **email_form}
    if webhook_form is not None:
        webhook_config = {**webhook_config, **webhook_form}
    return {
        "email_status": services.delivery.get_channel_status(account.id, "email"),
        "webhook_status": services.delivery.get_channel_status(account.id, "webhook"),
        "email_config": email_config,
        "webhook_config": webhook_config,
        "errors": errors or [],
        **extra,
    }


@router.get("/settings/delivery", response_class=HTMLResponse)
def delivery_settings(
    request: Request,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    return render_template(
        request, "delivery/delivery_settings.html", _delivery_context(request, account)
    )


@router.post("/settings/delivery/email", response_class=HTMLResponse)
async def configure_email_channel(
    request: Request,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    form = await request.form()
    try:
        try:
            port = int(str(form.get("port", "587")))
        except ValueError as exc:
            raise ValidationError("email port is invalid") from exc
        config = {
            "host": str(form.get("host", "")),
            "port": port,
            "username": str(form.get("username", "")),
            "password": str(form.get("password", "")),
            "from_address": str(form.get("from_address", "")),
            "to_address": str(form.get("to_address", "")),
            "security": str(form.get("security", "starttls")),
        }
        services.delivery.configure_channel(
            account.id, "email", config, enabled=form.get("enabled") is not None
        )
    except ValidationError as exc:
        return render_template(
            request,
            "delivery/delivery_settings.html",
            _delivery_context(
                request,
                account,
                errors=error_messages(exc),
                **_delivery_error_payload("email", error_messages(exc)),
                email_form={
                    "host": str(form.get("host", "")),
                    "port": str(form.get("port", "587")),
                    "username": str(form.get("username", "")),
                    "from_address": str(form.get("from_address", "")),
                    "to_address": str(form.get("to_address", "")),
                    "security": str(form.get("security", "starttls")),
                    "enabled": form.get("enabled") is not None,
                },
            ),
            status_code=400,
        )
    return redirect(redirect_with_notice("/settings/delivery", "delivery.saved"))


@router.post("/settings/delivery/webhook", response_class=HTMLResponse)
async def configure_webhook_channel(
    request: Request,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    form = await request.form()
    try:
        config = {
            "url": str(form.get("url", "")),
            "secret": str(form.get("secret", "")),
        }
        services.delivery.configure_channel(
            account.id, "webhook", config, enabled=form.get("enabled") is not None
        )
    except ValidationError as exc:
        return render_template(
            request,
            "delivery/delivery_settings.html",
            _delivery_context(
                request,
                account,
                errors=error_messages(exc),
                **_delivery_error_payload("webhook", error_messages(exc)),
                webhook_form={
                    "url": str(form.get("url", "")),
                    "enabled": form.get("enabled") is not None,
                },
            ),
            status_code=400,
        )
    return redirect(redirect_with_notice("/settings/delivery", "delivery.saved"))


@router.post("/settings/delivery/{kind}/toggle", response_class=HTMLResponse)
def toggle_delivery_channel(
    request: Request,
    kind: str,
    enabled: str = Form("0"),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.delivery.set_channel_enabled(account.id, kind, enabled == "1")
    except AppError:
        return render_template(
            request,
            "delivery/delivery_settings.html",
            _delivery_context(request, account, errors=["delivery.channel_not_configured"]),
            status_code=400,
        )
    return redirect(redirect_with_notice("/settings/delivery", "delivery.saved"))


@router.post("/settings/delivery/{kind}/test", response_class=HTMLResponse)
def test_delivery_channel(
    request: Request,
    kind: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        services.delivery.send_test(account.id, kind)
    except ValidationError as exc:
        return render_template(
            request,
            "delivery/delivery_settings.html",
            _delivery_context(request, account, errors=error_messages(exc)),
            status_code=400,
        )
    except DeliveryError:
        return render_template(
            request,
            "delivery/delivery_settings.html",
            _delivery_context(request, account, errors=["delivery.test_failed"]),
            status_code=400,
        )
    return redirect(redirect_with_notice("/settings/delivery", "delivery.test_sent"))
