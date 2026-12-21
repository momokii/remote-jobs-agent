"""Manual scan trigger and run detail routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from remote_jobs_agent.errors import ValidationError
from remote_jobs_agent.services.accounts import Account
from remote_jobs_agent.web.auth_routes import get_current_account, validate_session_csrf
from remote_jobs_agent.web.presentation import flow_context
from remote_jobs_agent.web.templating import redirect, redirect_with_notice, render_template

router = APIRouter()


@router.post("/profiles/{profile_id}/scan", response_class=HTMLResponse)
def scan_profile(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> RedirectResponse:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    services.profiles.get_profile(account.id, profile_id)
    result = services.scan.start_scan(account.id, profile_ids=[profile_id], trigger="manual")
    profile_status = result.profile_stats.get(profile_id, {}).get("status")
    if profile_status in {"succeeded", "partial"}:
        services.delivery.on_scan_finished(account.id, profile_id, result.run_id, trigger="manual")
    return redirect(redirect_with_notice(f"/runs/{result.run_id}", "scan.notice.finished"))


@router.post("/profiles/scan-all", response_class=HTMLResponse)
def scan_all_profiles(
    request: Request,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> RedirectResponse:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        result = services.scan.start_scan(account.id, profile_ids=None, trigger="manual")
    except ValidationError as exc:
        raise ValidationError(exc.message) from exc
    for profile_id, stats in result.profile_stats.items():
        if stats.get("status") not in {"succeeded", "partial"}:
            continue
        services.delivery.on_scan_finished(account.id, profile_id, result.run_id, trigger="manual")
    return redirect(redirect_with_notice(f"/runs/{result.run_id}", "scan.notice.finished"))


@router.get("/runs/{run_id}", response_class=HTMLResponse)
def run_detail(
    request: Request,
    run_id: str,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    services = request.app.state.services
    detail = services.scan.get_run(account.id, run_id)
    profile_id = detail.profiles[0]["profile_id"] if detail.profiles else None
    summary = {
        key: sum(int((entry.get("stats") or {}).get(key, 0)) for entry in detail.profiles)
        for key in ("total", "shortlisted", "excluded", "duplicates")
    }
    return render_template(
        request,
        "scan/run_detail.html",
        {"run": detail, "run_summary": summary, **flow_context("scan", profile_id)},
    )
