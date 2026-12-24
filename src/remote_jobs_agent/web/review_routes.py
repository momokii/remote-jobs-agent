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
from remote_jobs_agent.web.presentation import (
    collect_flags,
    dashboard_next_action,
    flow_context,
)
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


def _run_stats(latest_run: Any, profile_id: str) -> dict[str, Any]:
    if latest_run is None:
        return {}
    for entry in latest_run.profiles:
        if entry.get("profile_id") == profile_id:
            return dict(entry.get("stats") or {})
    return {}


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    services = request.app.state.services
    all_profiles = services.profiles.list_profiles(account.id)
    profiles = all_profiles[:6]
    lanes: list[dict[str, Any]] = []
    for profile in profiles:
        latest_run = services.scan.latest_run_for_profile(account.id, profile.id)
        all_matches = services.scan.latest_matches(account.id, profile.id)
        lanes.append(
            {
                "profile": profile,
                "unread": services.inbox.unread_count(account.id, profile.id),
                "latest_run": latest_run,
                "run_stats": _run_stats(latest_run, profile.id),
                "next_run_at": services.scheduler.next_run_at(account.id, profile.id),
                "matches": all_matches[:3],
                "match_count": len(all_matches),
                "next_action": dashboard_next_action(
                    has_run=latest_run is not None, match_count=len(all_matches)
                ),
            }
        )
    if not profiles:
        current_step = "profile"
    elif all(lane["latest_run"] is None for lane in lanes) or any(
        lane["latest_run"] is None for lane in lanes
    ):
        current_step = "scan"
    else:
        current_step = "triage"
    return render_template(
        request,
        "review/dashboard.html",
        {
            "lanes": lanes,
            "total_profiles": len(all_profiles),
            **flow_context(current_step),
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
    legend_flags = collect_flags(
        [item.flags for item in inbox_page.items]
        + ([selected_job.flags] if selected_job is not None else [])
    )
    return render_template(
        request,
        "review/inbox.html",
        {
            "profile": profile,
            "shelf_profiles": shelf_profiles,
            "latest_run": latest_run,
            "run_stats": _run_stats(latest_run, profile_id),
            "next_run_at": services.scheduler.next_run_at(account.id, profile_id),
            "pagination": inbox_page,
            "items": inbox_page.items,
            "query": query,
            "selected_job": selected_job,
            "legend_flags": legend_flags,
            "has_active_filters": bool(
                query.status != "all"
                or query.freshness != "all"
                or query.link_kind != "all"
                or query.q.strip()
            ),
            "status_values": ("all", *STATUS_VALUES),
            "freshness_values": tuple(sorted(FRESHNESS_VALUES)),
            "link_kinds": ("all", "direct_ats", "aggregator_redirect", "unknown"),
            "sort_fields": sorted(SORT_FIELDS),
            **flow_context(
                "verify" if selected_job is not None else "triage",
                profile_id,
                job_id=selected_job.job.id if selected_job is not None else None,
            ),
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
            **flow_context("verify", profile_id, job_id=job_id),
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
    notice_keys = {
        "save": "review.notice.saved",
        "skip": "review.notice.skipped",
        "needs_user_input": "review.notice.needs_user_input",
        "ready_for_manual_action": "review.notice.ready_for_manual_action",
        "user_reported_applied": "review.notice.applied",
    }
    return redirect(redirect_with_notice(target, notice_keys.get(action, "review.notice.saved")))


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
            f"/profiles/{profile_id}/drafts/{draft.draft_id}", "review.notice.draft_ready"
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
        {
            "profile": profile,
            "draft": draft,
            "item": item,
            **flow_context("verify", profile_id, job_id=draft.job_id),
        },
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
            **flow_context("track", profile_id),
        },
    )
