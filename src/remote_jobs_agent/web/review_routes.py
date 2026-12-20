"""Dispatch board, inbox, evidence, draft preview, and tracker routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from remote_jobs_agent.errors import NotFoundError
from remote_jobs_agent.services.accounts import Account
from remote_jobs_agent.services.inbox import (
    FRESHNESS_VALUES,
    SORT_FIELDS,
    STATUS_VALUES,
    InboxQuery,
)
from remote_jobs_agent.web.auth_routes import get_current_account, validate_session_csrf
from remote_jobs_agent.web.pagination import PageQuery
from remote_jobs_agent.web.templating import (
    redirect,
    redirect_with_notice,
    render_template,
    safe_next,
    update_query,
)

router = APIRouter()


def _parse_page_query(request: Request) -> PageQuery:
    return PageQuery.parse(request.query_params)


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    services = request.app.state.services
    profiles = services.profiles.list_profiles(account.id)[:6]
    lanes: list[dict[str, Any]] = []
    for profile in profiles:
        latest_run = services.scan.latest_run_for_profile(account.id, profile.id)
        matches = services.scan.latest_matches(account.id, profile.id)[:3]
        lanes.append(
            {
                "profile": profile,
                "unread": services.inbox.unread_count(account.id, profile.id),
                "latest_run": latest_run,
                "next_run_at": services.scheduler.next_run_at(account.id, profile.id),
                "matches": matches,
            }
        )
    return render_template(
        request,
        "review/dashboard.html",
        {
            "lanes": lanes,
            "total_profiles": len(services.profiles.list_profiles(account.id)),
        },
    )


@router.get("/profiles/{profile_id}/inbox", response_class=HTMLResponse)
def inbox(
    request: Request,
    profile_id: str,
    account: Account = Depends(get_current_account),
) -> Response:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    params = request.query_params
    page_query = _parse_page_query(request)
    query = InboxQuery(
        page_query=page_query,
        status=params.get("status", "all"),
        freshness=params.get("freshness", "all"),
        link_kind=params.get("link_kind", "all"),
        q=params.get("q", ""),
        sort=params.get("sort", "rank"),
        order=params.get("order", "asc"),
    ).validated()
    inbox_page = services.inbox.get_inbox(account.id, profile_id, query)
    if page_query.page != inbox_page.page:
        return redirect(update_query(request, page=inbox_page.page))
    latest_run = services.scan.latest_run_for_profile(account.id, profile_id)
    selected_job = None
    selected_job_id = params.get("job")
    if selected_job_id:
        try:
            detail = services.inbox.get_job_detail(account.id, profile_id, selected_job_id)
            services.inbox.mark_viewed(account.id, profile_id, selected_job_id)
            selected_job = detail.item
        except NotFoundError:
            selected_job = None
    shelf_profiles = services.profiles.list_profiles(account.id)
    return render_template(
        request,
        "review/inbox.html",
        {
            "profile": profile,
            "shelf_profiles": shelf_profiles,
            "latest_run": latest_run,
            "next_run_at": services.scheduler.next_run_at(account.id, profile_id),
            "pagination": inbox_page,
            "items": inbox_page.items,
            "query": query,
            "selected_job": selected_job,
            "status_values": ("all", *STATUS_VALUES),
            "freshness_values": tuple(sorted(FRESHNESS_VALUES)),
            "link_kinds": ("all", "direct_ats", "aggregator_redirect", "unknown"),
            "sort_fields": sorted(SORT_FIELDS),
        },
    )


@router.get("/profiles/{profile_id}/jobs/{job_id}", response_class=HTMLResponse)
def job_detail(
    request: Request,
    profile_id: str,
    job_id: str,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    detail = services.inbox.get_job_detail(account.id, profile_id, job_id)
    services.inbox.mark_viewed(account.id, profile_id, job_id)
    detail = services.inbox.get_job_detail(account.id, profile_id, job_id)
    return render_template(
        request,
        "review/job_detail.html",
        {
            "profile": profile,
            "item": detail.item,
            "next_url": update_query(request, path=f"/profiles/{profile_id}/inbox", job=job_id),
        },
    )


@router.post("/profiles/{profile_id}/jobs/{job_id}/status", response_class=HTMLResponse)
def job_status_action(
    request: Request,
    profile_id: str,
    job_id: str,
    action: str = Form(""),
    confirm_applied: str | None = Form(None),
    next: str = Form(""),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> RedirectResponse:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    services.profiles.get_profile(account.id, profile_id)
    services.inbox.change_status(
        account.id,
        profile_id,
        job_id,
        action=action,
        confirm_applied=confirm_applied is not None,
    )
    target = safe_next(next) if next else f"/profiles/{profile_id}/inbox"
    return redirect(redirect_with_notice(target, "profiles.saved"))


@router.post("/profiles/{profile_id}/jobs/{job_id}/draft", response_class=HTMLResponse)
def job_draft_action(
    request: Request,
    profile_id: str,
    job_id: str,
    use_llm: str | None = Form(None),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> RedirectResponse:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    services.profiles.get_profile(account.id, profile_id)
    draft = services.drafts.generate(account.id, profile_id, job_id, use_llm=use_llm is not None)
    return redirect(
        redirect_with_notice(
            f"/profiles/{profile_id}/drafts/{draft.draft_id}", "review.draft.title"
        )
    )


@router.get("/profiles/{profile_id}/drafts/{draft_id}", response_class=HTMLResponse)
def draft_preview(
    request: Request,
    profile_id: str,
    draft_id: str,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    draft = services.drafts.get_draft(account.id, profile_id, draft_id)
    try:
        detail = services.inbox.get_job_detail(account.id, profile_id, draft.job_id)
        item = detail.item
    except NotFoundError:
        item = None
    return render_template(
        request,
        "review/draft_preview.html",
        {"profile": profile, "draft": draft, "item": item},
    )


@router.get("/profiles/{profile_id}/drafts/{draft_id}/download")
def draft_download(
    request: Request,
    profile_id: str,
    draft_id: str,
    account: Account = Depends(get_current_account),
) -> Response:
    services = request.app.state.services
    services.profiles.get_profile(account.id, profile_id)
    draft = services.drafts.get_draft(account.id, profile_id, draft_id)
    return Response(
        content=draft.content_markdown,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="draft-{draft.job_id}.md"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/profiles/{profile_id}/tracker", response_class=HTMLResponse)
def tracker_page(
    request: Request,
    profile_id: str,
    account: Account = Depends(get_current_account),
) -> Response:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    page_query = _parse_page_query(request)
    status = request.query_params.get("status", "all")
    events = services.inbox.list_tracker_events(
        account.id, profile_id, page_query=page_query, status=status
    )
    if page_query.page != events.page:
        return redirect(update_query(request, page=events.page))
    return render_template(
        request,
        "review/tracker.html",
        {
            "profile": profile,
            "pagination": events,
            "events": events.items,
            "status": status,
            "status_values": ("all", *STATUS_VALUES),
        },
    )
