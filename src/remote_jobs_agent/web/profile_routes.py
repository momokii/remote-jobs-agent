"""Profile dossier and criteria routes."""

from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, Response

from remote_jobs_agent.criteria import (
    EMPLOYMENT_TYPE_ORDER,
    REGION_ORDER,
    SENIORITY_ORDER,
    SOURCE_TYPE_ORDER,
    CriteriaError,
    parse_criteria,
)
from remote_jobs_agent.errors import ValidationError, error_messages
from remote_jobs_agent.models import Criteria
from remote_jobs_agent.services.accounts import Account
from remote_jobs_agent.services.profiles import (
    ALLOWED_RESUME_TYPES,
    LLM_MAX_TOKENS_PER_CALL_MAX,
    LLM_MAX_TOKENS_PER_CALL_MIN,
    MAX_RESUME_BYTES,
    Profile,
)
from remote_jobs_agent.web.auth_routes import get_current_account, validate_session_csrf
from remote_jobs_agent.web.pagination import PageQuery, build_page
from remote_jobs_agent.web.presentation import flow_context
from remote_jobs_agent.web.templating import (
    redirect,
    redirect_with_notice,
    render_template,
    update_query,
)

COMMON_CURRENCIES = ("USD", "EUR", "GBP", "IDR", "SGD", "MYR", "AUD", "CAD", "INR", "JPY", "RUB")
COUNTRY_CODES = (
    "ID", "SG", "MY", "AU", "US", "GB", "CA", "DE", "NL", "IN", "PH", "VN", "TH",
    "JP", "KR", "AE", "SA", "NZ", "IE", "ES", "FR", "PL", "BR", "MX", "ZA", "NG", "KE",
)

router = APIRouter()


def _csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def _form_csv(form: Any, key: str) -> list[str]:
    if hasattr(form, "getlist"):
        values = [str(item) for item in form.getlist(key)]
        if values:
            if len(values) == 1:
                return _csv(values[0])
            return [item.strip() for item in values if item.strip()]
    return _csv(str(form.get(key, "") or ""))


def _criteria_form_values(criteria: Criteria) -> dict[str, Any]:
    return {
        "titles_any": ", ".join(criteria.titles_any),
        "titles_exclude": ", ".join(criteria.titles_exclude),
        "skills_any": ", ".join(criteria.skills_any),
        "skills_all": ", ".join(criteria.skills_all),
        "seniority_values": list(criteria.seniority),
        "countries": ", ".join(criteria.remote.countries),
        "region_values": list(criteria.remote.regions),
        "worldwide_only": criteria.remote.worldwide_only,
        "max_age_days": "" if criteria.max_age_days is None else criteria.max_age_days,
        "limit": criteria.limit,
        "exclude_agencies": criteria.exclude_agencies,
        "salary_min": "" if criteria.salary_min is None else criteria.salary_min,
        "salary_currency": criteria.salary_currency or "",
        "employment_type_values": list(criteria.employment_type),
        "exclude_source_values": list(criteria.exclude_sources),
        "exclude_companies": ", ".join(criteria.exclude_companies),
        "exclude_keywords": ", ".join(criteria.exclude_keywords),
    }


def _parse_int(raw: str, field: str, *, optional: bool = True) -> int | None:
    value = (raw or "").strip()
    if not value:
        if optional:
            return None
        raise ValidationError(f"{field} is required")
    try:
        return int(value)
    except ValueError as exc:
        raise ValidationError(f"{field} must be an integer") from exc


def _build_criteria_from_form(form: Any) -> Criteria:
    payload: dict[str, Any] = {
        "version": 2,
        "titles_any": _form_csv(form, "titles_any"),
        "titles_exclude": _form_csv(form, "titles_exclude"),
        "skills_any": _form_csv(form, "skills_any"),
        "skills_all": _form_csv(form, "skills_all"),
        "seniority": _form_csv(form, "seniority"),
        "exclude_sources": _form_csv(form, "exclude_sources"),
        "remote": {
            "worldwide_only": form.get("worldwide_only") is not None,
            "countries": _form_csv(form, "countries"),
            "regions": _form_csv(form, "regions"),
        },
        "max_age_days": _parse_int(form.get("max_age_days", ""), "max_age_days"),
        "limit": _parse_int(form.get("limit", "20"), "limit", optional=False),
        "exclude_agencies": form.get("exclude_agencies") is not None,
        "employment_type": _form_csv(form, "employment_type"),
        "exclude_companies": _form_csv(form, "exclude_companies"),
        "exclude_keywords": _form_csv(form, "exclude_keywords"),
    }
    salary_min = _parse_int(form.get("salary_min", ""), "salary_min")
    currency = (form.get("salary_currency", "") or "").strip()
    if salary_min is not None:
        payload["salary_min"] = salary_min
    if currency:
        payload["salary_currency"] = currency
    return parse_criteria(payload)


def _parse_profile_data_from_form(form: Any) -> dict[str, Any]:
    answers_raw = (form.get("standard_answers", "") or "").strip()
    answers: dict[str, Any] = {}
    if answers_raw:
        try:
            loaded = json.loads(answers_raw)
        except json.JSONDecodeError as exc:
            raise ValidationError("standard_answers must be valid JSON") from exc
        if not isinstance(loaded, dict):
            raise ValidationError("standard_answers must be a JSON object")
        answers = loaded
    return {
        "full_name": form.get("full_name", ""),
        "email": form.get("email", ""),
        "phone": form.get("phone", ""),
        "location": form.get("location", ""),
        "timezone": form.get("timezone", ""),
        "links": [
            line.strip() for line in (form.get("links", "") or "").splitlines() if line.strip()
        ],
        "work_authorization": form.get("work_authorization", ""),
        "salary_expectation": form.get("salary_expectation", ""),
        "earliest_start_date": form.get("earliest_start_date", ""),
        "standard_answers": answers,
        "notes": form.get("notes", ""),
    }


def _profile_context(services: Any, profile: Profile, **extra: Any) -> dict[str, Any]:
    resume = services.profiles.get_resume_info(profile.account_id, profile.id)
    context = {
        "profile": profile,
        "profile_data": profile.profile_data,
        "standard_answers_text": json.dumps(
            profile.profile_data.get("standard_answers") or {}, indent=2
        ),
        "criteria_form": _criteria_form_values(profile.criteria),
        "seniority_options": SENIORITY_ORDER,
        "employment_options": EMPLOYMENT_TYPE_ORDER,
        "region_options": REGION_ORDER,
        "source_type_options": SOURCE_TYPE_ORDER,
        "currency_options": COMMON_CURRENCIES,
        "country_codes": COUNTRY_CODES,
        "criteria_json": json.dumps(
            services.profiles.export_criteria(profile.account_id, profile.id), indent=2
        ),
        "resume_info": resume,
        "llm_settings": profile.llm_settings,
        "llm_status": services.agent.is_available(profile.account_id),
        "llm_usage": services.agent.usage_summary(profile.account_id, profile.id),
        "llm_tokens_per_call_min": LLM_MAX_TOKENS_PER_CALL_MIN,
        "llm_tokens_per_call_max": LLM_MAX_TOKENS_PER_CALL_MAX,
        "schedule": profile.schedule,
        "next_run_at": services.scheduler.next_run_at(profile.account_id, profile.id),
        "delivery": profile.delivery,
        "errors": [],
        "delete_confirm_value": "",
        **flow_context("profile", profile.id),
    }
    context.update(extra)
    return context


def _criteria_form_preview(form: Any) -> dict[str, Any]:
    return {
        "titles_any": form.get("titles_any", ""),
        "titles_exclude": form.get("titles_exclude", ""),
        "skills_any": form.get("skills_any", ""),
        "skills_all": form.get("skills_all", ""),
        "exclude_source_values": _form_csv(form, "exclude_sources"),
        "countries": form.get("countries", ""),
        "region_values": _form_csv(form, "regions"),
        "worldwide_only": form.get("worldwide_only") is not None,
        "max_age_days": form.get("max_age_days", ""),
        "limit": form.get("limit", "20"),
        "exclude_agencies": form.get("exclude_agencies") is not None,
        "salary_min": form.get("salary_min", ""),
        "salary_currency": form.get("salary_currency", ""),
        "seniority_values": _form_csv(form, "seniority"),
        "employment_type_values": _form_csv(form, "employment_type"),
        "exclude_companies": form.get("exclude_companies", ""),
        "exclude_keywords": form.get("exclude_keywords", ""),
    }


def _profile_data_preview(form: Any) -> dict[str, Any]:
    answers_raw = (form.get("standard_answers", "") or "").strip()
    answers: dict[str, Any] = {}
    if answers_raw:
        try:
            loaded = json.loads(answers_raw)
            if isinstance(loaded, dict):
                answers = loaded
        except json.JSONDecodeError:
            answers = {}
    return {
        "full_name": form.get("full_name", ""),
        "email": form.get("email", ""),
        "phone": form.get("phone", ""),
        "location": form.get("location", ""),
        "timezone": form.get("timezone", ""),
        "links": [
            line.strip() for line in (form.get("links", "") or "").splitlines() if line.strip()
        ],
        "work_authorization": form.get("work_authorization", ""),
        "salary_expectation": form.get("salary_expectation", ""),
        "earliest_start_date": form.get("earliest_start_date", ""),
        "standard_answers": answers,
        "notes": form.get("notes", ""),
    }


def _llm_settings_preview(form: Any) -> dict[str, Any]:
    return {
        "enabled": form.get("enabled") is not None,
        "allow_profile_data": form.get("allow_profile_data") is not None,
        "ranking_enabled": form.get("ranking_enabled") is not None,
        "max_calls_per_run": form.get("max_calls_per_run", ""),
        "max_tokens_per_run": form.get("max_tokens_per_run", ""),
        "max_tokens_per_call": form.get("max_tokens_per_call", ""),
    }


def _schedule_preview(form: Any) -> dict[str, Any]:
    mode = str(form.get("mode", "manual"))
    weekday_raw = str(form.get("weekday", "0"))
    try:
        weekday: Any = int(weekday_raw)
    except ValueError:
        weekday = weekday_raw
    return {
        "mode": mode,
        "enabled": form.get("enabled") is not None,
        "timezone": str(form.get("timezone", "UTC")).strip() or "UTC",
        "interval_minutes": form.get("interval_minutes", ""),
        "time": str(form.get("time", "")).strip(),
        "weekday": weekday,
    }


def _delivery_preview(form: Any) -> dict[str, Any]:
    return {
        "in_app": True,
        "email_enabled": form.get("email_enabled") is not None,
        "webhook_enabled": form.get("webhook_enabled") is not None,
    }


_IDENTITY_FIELDS = (
    "full_name",
    "email",
    "phone",
    "location",
    "timezone",
    "links",
    "work_authorization",
    "salary_expectation",
    "earliest_start_date",
    "standard_answers",
    "notes",
)
_CRITERIA_FIELDS = (
    "titles_any",
    "titles_exclude",
    "skills_any",
    "skills_all",
    "seniority",
    "countries",
    "regions",
    "max_age_days",
    "worldwide_only",
    "salary_min",
    "salary_currency",
    "employment_type",
    "exclude_sources",
    "limit",
    "exclude_companies",
    "exclude_keywords",
    "exclude_agencies",
)


def _localize_criteria_errors(errors: list[str]) -> list[str]:
    localized: list[str] = []
    for error in errors:
        if "countries" in error:
            localized.append("criteria.error.country")
        elif "seniority" in error:
            localized.append("criteria.error.seniority")
        elif "employment_type" in error:
            localized.append("criteria.error.employment_type")
        elif "salary_currency requires salary_min" in error:
            localized.append("criteria.error.currency_requires_min")
        elif "salary_currency" in error:
            localized.append("criteria.error.currency")
        elif "salary_min" in error:
            localized.append("criteria.error.salary_min")
        elif "exclude_sources" in error:
            localized.append("criteria.error.exclude_sources")
        elif "regions" in error:
            localized.append("criteria.error.region")
        elif "max_age_days" in error:
            localized.append("criteria.error.max_age")
        elif "limit" in error:
            localized.append("criteria.error.limit")
        else:
            localized.append(error)
    return localized


def _focus_field_for(section: str, messages: list[str]) -> str:
    text = " ".join(messages).lower()
    if section == "identity":
        if "profile email" in text:
            return "email"
        for field in _IDENTITY_FIELDS:
            if field.replace("_", " ") in text or field in text:
                return field
        return "full_name"
    if section == "criteria":
        if "remote" in text:
            return "countries"
        for field in _CRITERIA_FIELDS:
            if field in text:
                return field
        return "titles_any"
    if section == "llm":
        for field, target in (
            ("max_calls_per_run", "max_calls_per_run"),
            ("max_tokens_per_run", "max_tokens_per_run"),
            ("max_tokens_per_call", "max_tokens_per_call"),
            ("allow_profile_data", "llm_allow_profile_data"),
            ("ranking_enabled", "llm_ranking_enabled"),
            ("enabled", "llm_enabled"),
        ):
            if field in text:
                return target
        return "llm_enabled"
    if section == "schedule":
        for field, target in (
            ("timezone", "schedule_timezone"),
            ("interval", "schedule_interval"),
            ("weekday", "schedule_weekday"),
            ("time", "schedule_time"),
            ("mode", "schedule_mode"),
            ("enabled", "schedule_enabled"),
        ):
            if field in text:
                return target
        return "schedule_mode"
    if section == "delivery":
        return "delivery_email"
    return ""


_CRITERIA_ERROR_FIELDS = {
    "criteria.error.country": "countries",
    "criteria.error.seniority": "seniority",
    "criteria.error.employment_type": "employment_type",
    "criteria.error.currency": "salary_currency",
    "criteria.error.currency_requires_min": "salary_min",
    "criteria.error.salary_min": "salary_min",
    "criteria.error.exclude_sources": "exclude_sources",
    "criteria.error.region": "regions",
    "criteria.error.max_age": "max_age_days",
    "criteria.error.limit": "limit",
}


def _field_errors_for(
    section: str, messages: list[str]
) -> tuple[dict[str, str], list[dict[str, str]]]:
    field_errors: dict[str, str] = {}
    for message in messages:
        field = _CRITERIA_ERROR_FIELDS.get(message) or _focus_field_for(section, [message])
        if field and field not in field_errors:
            field_errors[field] = message
    items = [{"field": field, "message": message} for field, message in field_errors.items()]
    return field_errors, items


def _render_dossier(
    request: Request,
    account: Account,
    profile: Profile,
    *,
    errors: list[str] | None = None,
    status_code: int = 200,
    **overrides: Any,
) -> HTMLResponse:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile.id)
    context = _profile_context(services, profile, errors=errors or [])
    context.update(overrides)
    return render_template(request, "profiles/dossier.html", context, status_code=status_code)


@router.get("/profiles", response_class=HTMLResponse)
def profiles_list(
    request: Request,
    page: str = "1",
    per_page: str = "25",
    archived: str = "0",
    account: Account = Depends(get_current_account),
) -> Response:
    services = request.app.state.services
    try:
        page_query = PageQuery.parse({"page": page, "per_page": per_page})
    except ValidationError as exc:
        return render_template(
            request,
            "profiles/list.html",
            {"profiles": [], "pagination": build_page([], 0, PageQuery()), "errors": [exc.message]},
            status_code=400,
        )
    include_archived = archived == "1"
    profiles = services.profiles.list_profiles(account.id, include_archived=include_archived)
    provisional = build_page([], len(profiles), page_query)
    start = (provisional.page - 1) * page_query.per_page
    page_obj = build_page(profiles[start : start + page_query.per_page], len(profiles), page_query)
    if page_query.page != page_obj.page:
        return redirect(update_query(request, page=page_obj.page))
    return render_template(
        request,
        "profiles/list.html",
        {
            "profiles": page_obj.items,
            "pagination": page_obj,
            "include_archived": include_archived,
            "errors": [],
        },
    )


@router.get("/profiles/new", response_class=HTMLResponse)
def profile_new_page(
    request: Request,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    return render_template(
        request,
        "profiles/new.html",
        {
            "form": {"name": "", "criteria_json": ""},
            "errors": [],
            **flow_context("profile"),
        },
    )


@router.post("/profiles", response_class=HTMLResponse)
def profile_create(
    request: Request,
    name: str = Form(""),
    criteria_json: str = Form(""),
    consent: str | None = Form(None),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    try:
        if consent is None:
            raise ValidationError("consent is required")
        criteria = None
        if criteria_json.strip():
            try:
                criteria = parse_criteria(json.loads(criteria_json))
            except json.JSONDecodeError as exc:
                raise ValidationError("criteria JSON is invalid") from exc
        profile = services.profiles.create_profile(account.id, name=name, criteria=criteria)
    except CriteriaError as exc:
        messages = _localize_criteria_errors(exc.errors)
        return render_template(
            request,
            "profiles/new.html",
            {
                "form": {"name": name, "criteria_json": criteria_json},
                "errors": messages,
                "error_items": [{"field": "criteria_json", "message": messages[0]}],
                "field_errors": {"criteria_json": messages[0]} if messages else {},
                "focus_field": "criteria_json",
            },
            status_code=400,
        )
    except ValidationError as exc:
        messages = error_messages(exc)
        low = " ".join(messages).lower()
        if "consent" in low:
            field = "consent"
        elif "criteria" in low:
            field = "criteria_json"
        else:
            field = "name"
        return render_template(
            request,
            "profiles/new.html",
            {
                "form": {"name": name, "criteria_json": criteria_json},
                "errors": messages,
                "error_items": [{"field": field, "message": message} for message in messages],
                "field_errors": {field: messages[0]} if messages else {},
                "focus_field": field,
            },
            status_code=400,
        )
    return redirect(redirect_with_notice(f"/profiles/{profile.id}", "profiles.created"))


@router.get("/profiles/{profile_id}", response_class=HTMLResponse)
def profile_dossier(
    request: Request,
    profile_id: str,
    account: Account = Depends(get_current_account),
) -> HTMLResponse:
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    return _render_dossier(request, account, profile)


@router.post("/profiles/{profile_id}/rename", response_class=HTMLResponse)
def profile_rename(
    request: Request,
    profile_id: str,
    name: str = Form(""),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    try:
        services.profiles.update_profile(account.id, profile_id, name=name)
    except ValidationError as exc:
        messages = error_messages(exc)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            error_items=[{"field": "profile_name", "message": messages[0]}],
            field_errors={"profile_name": messages[0]} if messages else {},
            focus_field="profile_name",
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.renamed"))


@router.post("/profiles/{profile_id}/identity", response_class=HTMLResponse)
async def profile_identity_update(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    form = await request.form()
    try:
        data = _parse_profile_data_from_form(form)
        services.profiles.set_profile_data(account.id, profile_id, data)
    except ValidationError as exc:
        messages = error_messages(exc)
        field_errors, error_items = _field_errors_for("identity", messages)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            field_errors=field_errors,
            error_items=error_items,
            profile_data=_profile_data_preview(form),
            standard_answers_text=str(form.get("standard_answers", "")),
            error_section="identity",
            focus_field=next(iter(field_errors), "full_name"),
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.saved"))


@router.post("/profiles/{profile_id}/criteria", response_class=HTMLResponse)
async def profile_criteria_update(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    form = await request.form()
    try:
        criteria = _build_criteria_from_form(form)
        services.profiles.import_criteria(account.id, profile_id, criteria.to_dict())
    except CriteriaError as exc:
        messages = _localize_criteria_errors(exc.errors)
        field_errors, error_items = _field_errors_for("criteria", messages)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            field_errors=field_errors,
            error_items=error_items,
            criteria_form=_criteria_form_preview(form),
            error_section="criteria",
            focus_field=next(iter(field_errors), "titles_any"),
        )
    except ValidationError as exc:
        messages = _localize_criteria_errors(error_messages(exc))
        field_errors, error_items = _field_errors_for("criteria", messages)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            field_errors=field_errors,
            error_items=error_items,
            criteria_form=_criteria_form_preview(form),
            error_section="criteria",
            focus_field=next(iter(field_errors), "titles_any"),
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.saved"))


@router.post("/profiles/{profile_id}/criteria/import", response_class=HTMLResponse)
async def profile_criteria_import(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    criteria_file: UploadFile | None = File(None),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    try:
        if criteria_file is None:
            raise ValidationError("criteria file is required")
        data = await criteria_file.read(64 * 1024 + 1)
        if len(data) > 64 * 1024:
            raise ValidationError("criteria file is too large")
        services.profiles.import_criteria(account.id, profile_id, data)
    except ValidationError as exc:
        messages = _localize_criteria_errors(error_messages(exc))
        file_error = any("criteria file" in message.lower() for message in messages)
        if file_error:
            field_errors = {"criteria_file": messages[0]}
            error_items = [{"field": "criteria_file", "message": messages[0]}]
            focus_field = "criteria_file"
        else:
            field_errors, error_items = _field_errors_for("criteria", messages)
            focus_field = next(iter(field_errors), "criteria_file")
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            error_items=error_items,
            field_errors=field_errors,
            focus_field=focus_field,
            error_section="criteria",
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.criteria_imported"))


@router.get("/profiles/{profile_id}/criteria/export")
def profile_criteria_export(
    request: Request,
    profile_id: str,
    account: Account = Depends(get_current_account),
) -> Response:
    services = request.app.state.services
    payload = services.profiles.export_criteria(account.id, profile_id)
    content = json.dumps(payload, indent=2, ensure_ascii=False)
    return Response(
        content=content,
        media_type="application/json",
        headers={
            "Content-Disposition": f'attachment; filename="criteria-{profile_id}.json"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/profiles/{profile_id}/llm", response_class=HTMLResponse)
async def profile_llm_update(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    form = await request.form()
    try:
        settings: dict[str, Any] = {
            "enabled": form.get("enabled") is not None,
            "allow_profile_data": form.get("allow_profile_data") is not None,
            "ranking_enabled": form.get("ranking_enabled") is not None,
        }
        if form.get("max_calls_per_run"):
            settings["max_calls_per_run"] = _parse_int(
                str(form.get("max_calls_per_run")), "max_calls_per_run", optional=False
            )
        if form.get("max_tokens_per_run"):
            settings["max_tokens_per_run"] = _parse_int(
                str(form.get("max_tokens_per_run")), "max_tokens_per_run", optional=False
            )
        if form.get("max_tokens_per_call"):
            settings["max_tokens_per_call"] = _parse_int(
                str(form.get("max_tokens_per_call")), "max_tokens_per_call", optional=False
            )
        before = services.consent.status(account.id, profile_id)
        services.profiles.set_llm_settings(account.id, profile_id, settings)
        after = services.consent.status(account.id, profile_id)
        for consent_type in ("llm_profile_data", "llm_drafting"):
            if before[consent_type] != after[consent_type]:
                services.consent.record(
                    account.id,
                    consent_type,
                    granted=after[consent_type],
                    profile_id=profile_id,
                )
    except ValidationError as exc:
        messages = error_messages(exc)
        field_errors, error_items = _field_errors_for("llm", messages)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            field_errors=field_errors,
            error_items=error_items,
            llm_settings=_llm_settings_preview(form),
            error_section="llm",
            focus_field=next(iter(field_errors), "llm_enabled"),
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.saved"))


@router.post("/profiles/{profile_id}/schedule", response_class=HTMLResponse)
async def profile_schedule_update(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    form = await request.form()
    try:
        mode = str(form.get("mode", "manual"))
        schedule: dict[str, Any] = {"mode": mode}
        if mode != "manual":
            schedule["enabled"] = form.get("enabled") is not None
            schedule["timezone"] = str(form.get("timezone", "UTC")).strip() or "UTC"
            if mode == "interval":
                schedule["interval_minutes"] = _parse_int(
                    str(form.get("interval_minutes", "")), "interval_minutes", optional=False
                )
            else:
                schedule["time"] = str(form.get("time", "")).strip()
                if mode == "weekly":
                    schedule["weekday"] = _parse_int(
                        str(form.get("weekday", "0")), "weekday", optional=False
                    )
        services.profiles.set_schedule(account.id, profile_id, schedule)
        services.scheduler.ensure_schedule_state(account.id, profile_id)
    except ValidationError as exc:
        messages = error_messages(exc)
        field_errors, error_items = _field_errors_for("schedule", messages)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            field_errors=field_errors,
            error_items=error_items,
            schedule=_schedule_preview(form),
            error_section="schedule",
            focus_field=next(iter(field_errors), "schedule_mode"),
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.saved"))


@router.post("/profiles/{profile_id}/delivery", response_class=HTMLResponse)
async def profile_delivery_update(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    form = await request.form()
    try:
        delivery = {
            "in_app": True,
            "email_enabled": form.get("email_enabled") is not None,
            "webhook_enabled": form.get("webhook_enabled") is not None,
        }
        before = services.consent.status(account.id, profile_id)
        services.profiles.set_delivery(account.id, profile_id, delivery)
        after = services.consent.status(account.id, profile_id)
        for consent_type in ("email_delivery", "webhook_delivery"):
            if before[consent_type] != after[consent_type]:
                services.consent.record(
                    account.id,
                    consent_type,
                    granted=after[consent_type],
                    profile_id=profile_id,
                )
    except ValidationError as exc:
        messages = error_messages(exc)
        field_errors, error_items = _field_errors_for("delivery", messages)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            field_errors=field_errors,
            error_items=error_items,
            delivery=_delivery_preview(form),
            error_section="delivery",
            focus_field=next(iter(field_errors), "delivery_email"),
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.saved"))


@router.post("/profiles/{profile_id}/resume", response_class=HTMLResponse)
async def profile_resume_upload(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    resume: UploadFile | None = File(None),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    try:
        if resume is None:
            raise ValidationError("resume file is required")
        content_type = resume.content_type or ""
        if content_type not in ALLOWED_RESUME_TYPES:
            raise ValidationError("resume type is not allowed")
        data = await resume.read(MAX_RESUME_BYTES + 1)
        if len(data) > MAX_RESUME_BYTES:
            raise ValidationError("resume must be at most 5 MB")
        services.profiles.upload_resume(
            account.id,
            profile_id,
            filename=resume.filename or "resume",
            content_type=content_type,
            data=data,
        )
    except ValidationError as exc:
        messages = error_messages(exc)
        return _render_dossier(
            request,
            account,
            profile,
            errors=messages,
            status_code=400,
            error_items=[{"field": "resume", "message": messages[0]}],
            field_errors={"resume": messages[0]} if messages else {},
            focus_field="resume",
        )
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.resume_uploaded"))


@router.post("/profiles/{profile_id}/resume/delete", response_class=HTMLResponse)
def profile_resume_delete(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    services.profiles.get_profile(account.id, profile_id)
    services.profiles.delete_resume(account.id, profile_id)
    return redirect(redirect_with_notice(f"/profiles/{profile_id}", "profiles.resume_deleted"))


@router.post("/profiles/{profile_id}/archive", response_class=HTMLResponse)
def profile_archive(
    request: Request,
    profile_id: str,
    archived: str = Form("1"),
    csrf_token: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    services.profiles.archive_profile(account.id, profile_id, archived=archived != "0")
    return redirect(redirect_with_notice("/profiles", "profiles.archived"))


@router.post("/profiles/{profile_id}/delete", response_class=HTMLResponse)
def profile_delete(
    request: Request,
    profile_id: str,
    csrf_token: str = Form(""),
    confirm_text: str = Form(""),
    account: Account = Depends(get_current_account),
) -> Response:
    validate_session_csrf(request, csrf_token)
    services = request.app.state.services
    profile = services.profiles.get_profile(account.id, profile_id)
    if confirm_text != "DELETE":
        return _render_dossier(
            request,
            account,
            profile,
            errors=["profiles.delete.confirm_mismatch"],
            status_code=400,
            error_items=[
                {"field": "delete_confirm", "message": "profiles.delete.confirm_mismatch"}
            ],
            field_errors={"delete_confirm": "profiles.delete.confirm_mismatch"},
            focus_field="delete_confirm",
            error_section="danger",
            delete_confirm_value=confirm_text,
        )
    services.delete.delete_profile(account.id, profile_id)
    return redirect(redirect_with_notice("/profiles", "profiles.deleted"))
