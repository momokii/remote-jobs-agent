"""LLM agent tests with fake providers (no network)."""

from __future__ import annotations

import json

import pytest

from remote_jobs_agent.models import Job
from remote_jobs_agent.services.llm import AgentService
from remote_jobs_agent.services.llm.opencode_go import OpenCodeGoProvider
from remote_jobs_agent.services.llm.provider import (
    PINNED_MODEL,
    ChatMessage,
    LLMCompletion,
    LLMConfigError,
    LLMProviderError,
    ProviderHTTPResponse,
)


def _job(job_id: str = "job-1", **overrides) -> Job:
    defaults = {
        "id": job_id,
        "source": "freehire",
        "source_id": f"source-{job_id}",
        "title": "Senior Go Engineer",
        "company": "Example Robotics",
        "location": "Remote, Indonesia",
        "remote_flag": True,
        "posted_at": "2026-12-18T00:00:00Z",
        "age_days": 2,
        "apply_url": "https://freehire.me/api/v1/go/x?src=web",
        "link_kind": "aggregator_redirect",
        "source_type": "ats",
        "skills": ["go", "kubernetes"],
        "seniority": "senior",
        "provenance": {"work_mode": "remote"},
    }
    defaults.update(overrides)
    return Job(**defaults)


class FakeProvider:
    def __init__(self, responses: list[str | Exception] | None = None) -> None:
        self.responses = list(responses or [])
        self.calls: list[dict] = []

    def complete(
        self, *, messages: list[ChatMessage], model: str, max_tokens: int, timeout_s: float = 20.0
    ):
        self.calls.append(
            {
                "messages": messages,
                "model": model,
                "max_tokens": max_tokens,
                "timeout_s": timeout_s,
            }
        )
        if not self.responses:
            raise LLMProviderError("no_response")
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return LLMCompletion(
            content=response,
            model=PINNED_MODEL,
            prompt_tokens=100,
            completion_tokens=50,
        )


def _profile(env, owner, **llm_settings):
    profiles = env.services.profiles
    profile = profiles.create_profile(owner.id, name="Backend")
    profile = profiles.set_profile_data(
        owner.id,
        profile.id,
        {
            "full_name": "Example Candidate",
            "email": "private@example.invalid",
            "phone": "+62-0000",
            "standard_answers": {"why_role": "I build reliable Go services."},
        },
    )
    if llm_settings:
        settings = {
            "enabled": True,
            "allow_profile_data": True,
            "ranking_enabled": False,
            **llm_settings,
        }
        profile = profiles.set_llm_settings(owner.id, profile.id, settings)
    return profile


def test_opencode_provider_model_pin_and_request(env, monkeypatch) -> None:
    with pytest.raises(LLMConfigError):
        OpenCodeGoProvider(base_url="https://api.example.test", api_key="k", model="other-model")
    with pytest.raises(LLMConfigError):
        OpenCodeGoProvider(base_url="http://api.example.test", api_key="k")
    monkeypatch.setenv("RJA_LLM_ALLOW_INSECURE_HTTP", "1")
    local = OpenCodeGoProvider(base_url="http://127.0.0.1:9999/v1", api_key="k")
    assert local.model == PINNED_MODEL
    monkeypatch.delenv("RJA_LLM_ALLOW_INSECURE_HTTP")

    calls: list[dict] = []
    responses = [
        ProviderHTTPResponse(429, {"retry-after": "0"}, "{}"),
        ProviderHTTPResponse(
            200,
            {},
            json.dumps(
                {
                    "choices": [{"message": {"content": '{"ok": true}'}}],
                    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                }
            ),
        ),
    ]

    def transport(url, headers, body, timeout):
        calls.append({"url": url, "headers": headers, "body": body, "timeout": timeout})
        return responses.pop(0)

    provider = OpenCodeGoProvider(
        base_url="https://api.example.test/v1", api_key="secret-key", transport=transport
    )
    completion = provider.complete(
        messages=[ChatMessage(role="user", content="hi")], model=PINNED_MODEL, max_tokens=100
    )
    assert completion.content == '{"ok": true}'
    assert len(calls) == 2
    payload = json.loads(calls[0]["body"].decode())
    assert payload["model"] == PINNED_MODEL
    assert calls[0]["headers"]["Authorization"] == "Bearer secret-key"
    assert calls[0]["headers"]["x-opencode-session"]
    assert calls[0]["headers"]["x-opencode-session"] == calls[1]["headers"]["x-opencode-session"]
    assert calls[0]["url"].endswith("/chat/completions")
    with pytest.raises(LLMConfigError):
        provider.complete(
            messages=[ChatMessage(role="user", content="hi")], model="other", max_tokens=10
        )

    def failing_transport(url, headers, body, timeout):
        return ProviderHTTPResponse(401, {}, "{}")

    provider2 = OpenCodeGoProvider(
        base_url="https://api.example.test/v1", api_key="k", transport=failing_transport
    )
    with pytest.raises(LLMProviderError) as excinfo:
        provider2.complete(
            messages=[ChatMessage(role="user", content="hi")], model=PINNED_MODEL, max_tokens=10
        )
    assert excinfo.value.code == "http_401"
    assert "k" not in str(excinfo.value)


def test_agent_requires_consent_and_returns_none_without_provider(env, owner) -> None:
    profile = _profile(env, owner)  # llm disabled by default
    fake = FakeProvider()
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    assert agent.plan_query(owner.id, profile.id) is None
    assert (
        agent.explain_matches(
            owner.id, profile.id, run_id="r", jobs=[_job()], criteria=profile.criteria
        )
        == {}
    )
    assert agent.suggest_draft(owner.id, profile.id, job=_job()) is None
    assert fake.calls == []

    disabled_agent = AgentService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        provider_factory=lambda _: None,
    )
    assert disabled_agent.is_available(owner.id).available is False


def test_plan_query_valid_cache_and_invalid_output(env, owner) -> None:
    profile = _profile(env, owner, enabled=True, allow_profile_data=False)
    valid_plan = json.dumps(
        {
            "source": "freehire",
            "reason": "targets go roles",
            "filters": {"open_within_days": 7, "skills": ["go"], "regions": ["apac"]},
        }
    )
    fake = FakeProvider(
        [
            valid_plan,
            "not json",
            json.dumps({"source": "freehire", "reason": "", "filters": {"q": "x"}}),
        ]
    )
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    plan = agent.plan_query(owner.id, profile.id)
    assert plan is not None
    assert plan.filters == {"open_within_days": 7, "skills": ["go"], "regions": ["apac"]}
    assert fake.calls[0]["model"] == PINNED_MODEL
    # Cache hit does not call provider again.
    cached = agent.plan_query(owner.id, profile.id)
    assert cached == plan
    assert len(fake.calls) == 1
    with env.services.db.connect() as conn:
        row = conn.execute("SELECT response_ciphertext FROM llm_cache").fetchone()
        assert "reason" not in row["response_ciphertext"]
        assert row["response_ciphertext"].startswith("v1:")

    profile2 = env.services.profiles.create_profile(owner.id, name="Second")
    profile2 = env.services.profiles.import_criteria(
        owner.id, profile2.id, {"version": 2, "limit": 15}
    )
    profile2 = env.services.profiles.set_llm_settings(owner.id, profile2.id, {"enabled": True})
    assert agent.plan_query(owner.id, profile2.id) is None
    profile3 = env.services.profiles.create_profile(owner.id, name="Third")
    profile3 = env.services.profiles.set_llm_settings(owner.id, profile3.id, {"enabled": True})
    # Cache key differs by criteria; invalid q filter is rejected.
    env.services.profiles.import_criteria(owner.id, profile3.id, {"version": 2, "limit": 5})
    assert agent.plan_query(owner.id, profile3.id) is None
    summary = agent.usage_summary(owner.id)
    assert summary.calls >= 3
    assert summary.cached >= 1


def test_explain_matches_and_validation(env, owner) -> None:
    profile = _profile(env, owner, enabled=True)
    job = _job("job-1")
    insight = {
        "insights": [
            {
                "job_id": "job-1",
                "fit": "strong",
                "relevance": 88,
                "summary": "Strong Go fit.",
                "evidence": [{"field": "skills", "detail": "go, kubernetes"}],
            }
        ]
    }
    bad = {"insights": [dict(insight["insights"][0], job_id="unknown")]}
    fake = FakeProvider([json.dumps(insight), json.dumps(bad)])
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    result = agent.explain_matches(
        owner.id, profile.id, run_id="run-1", jobs=[job], criteria=profile.criteria
    )
    assert "job-1" in result
    assert result["job-1"].relevance == 88
    # Cached result does not call provider again.
    again = agent.explain_matches(
        owner.id, profile.id, run_id="run-2", jobs=[job], criteria=profile.criteria
    )
    assert "job-1" in again
    assert len(fake.calls) == 1
    # Different job id breaks cache key; invalid job_id rejected.
    job2 = _job("job-2")
    assert (
        agent.explain_matches(
            owner.id, profile.id, run_id="run-3", jobs=[job2], criteria=profile.criteria
        )
        == {}
    )


def test_suggest_draft_privacy_validation_and_missing_inputs(env, owner) -> None:
    profile = _profile(env, owner, enabled=True, allow_profile_data=True)
    job = _job("job-1")
    valid = {
        "job_id": "job-1",
        "cover_letter": "Example cover letter grounded in provided profile.",
        "professional_summary": "Go engineer.",
        "answer_suggestions": [
            {
                "question": "Why do you want this role?",
                "suggestion": "I build reliable Go services.",
                "source_answer_key": "why_role",
            }
        ],
        "missing_inputs": ["work_authorization"],
    }
    sensitive = {
        "job_id": "job-1",
        "cover_letter": None,
        "professional_summary": None,
        "answer_suggestions": [
            {
                "question": "Are you authorized to work?",
                "suggestion": "Yes",
                "source_answer_key": "why_role",
            }
        ],
        "missing_inputs": [],
    }
    fake = FakeProvider([json.dumps(valid), json.dumps(sensitive)])
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    suggestion = agent.suggest_draft(owner.id, profile.id, job=job)
    assert suggestion is not None
    assert suggestion.review_required is True
    assert suggestion.generated_by == "llm"
    prompt = "\n".join(message.content for message in fake.calls[0]["messages"])
    assert "private@example.invalid" not in prompt
    assert "+62-0000" not in prompt
    assert "Example Candidate" in prompt
    # Sensitive topic is rejected and counted as invalid_output.
    assert agent.suggest_draft(owner.id, profile.id, job=job) is None
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT success, error_code FROM llm_usage WHERE purpose = 'draft' "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row["success"] == 0
    assert row["error_code"] == "invalid_output"


def test_budget_limit_and_provider_error_fallback(env, owner) -> None:
    profile = _profile(env, owner, enabled=True, max_tokens_per_run=1000)
    fake = FakeProvider([LLMProviderError("network_error", retryable=True)])
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    assert agent.plan_query(owner.id, profile.id) is None
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT success, error_code FROM llm_usage WHERE purpose = 'plan' "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row["success"] == 0
    assert row["error_code"] == "network_error"


def test_opencode_provider_retries_transient_network_once() -> None:
    attempts = {"count": 0}

    def transport(url, headers, body, timeout):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise LLMProviderError("network_error", retryable=True)
        return ProviderHTTPResponse(
            200,
            {},
            json.dumps({"choices": [{"message": {"content": "{}"}}]}),
        )

    provider = OpenCodeGoProvider(
        base_url="https://api.example.test/v1", api_key="k", transport=transport
    )
    result = provider.complete(
        messages=[ChatMessage(role="user", content="hi")], model=PINNED_MODEL, max_tokens=10
    )
    assert result.content == "{}"
    assert attempts["count"] == 2


def test_schema_rejects_markdown_fence_and_wrapped_json() -> None:
    from remote_jobs_agent.services.llm.schemas import LLMSchemaError, parse_query_plan

    payload = json.dumps({"source": "freehire", "reason": "ok", "filters": {}})
    with pytest.raises(LLMSchemaError):
        parse_query_plan(f"```json\n{payload}\n```", requested_source="freehire")
    with pytest.raises(LLMSchemaError):
        parse_query_plan("prefix " + payload, requested_source="freehire")


def test_draft_schema_rejects_sensitive_source_key() -> None:
    from remote_jobs_agent.services.llm.schemas import LLMSchemaError, parse_draft_suggestion

    payload = json.dumps(
        {
            "job_id": "job-1",
            "cover_letter": None,
            "professional_summary": None,
            "answer_suggestions": [
                {
                    "question": "Any question",
                    "suggestion": "Yes",
                    "source_answer_key": "work_authorization",
                }
            ],
            "missing_inputs": [],
        }
    )
    with pytest.raises(LLMSchemaError):
        parse_draft_suggestion(payload, job_id="job-1", allowed_answer_keys={"work_authorization"})


def test_plan_query_enforces_per_run_budget_before_provider(env, owner) -> None:
    profile = _profile(env, owner, enabled=True, max_calls_per_run=1)
    valid_plan = json.dumps(
        {"source": "freehire", "reason": "ok", "filters": {"skills": ["go"]}}
    )
    fake = FakeProvider([valid_plan])
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    agent._record_usage(
        account_id=owner.id,
        profile_id=profile.id,
        run_id="run-budget",
        purpose="plan",
        prompt_tokens=100,
        completion_tokens=50,
        cached=False,
        success=True,
    )
    assert agent.plan_query(owner.id, profile.id, run_id="run-budget") is None
    assert fake.calls == []
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT error_code FROM llm_usage WHERE purpose = 'plan' AND success = 0 "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()
    assert row is not None and row["error_code"] == "budget_exceeded"


def test_suggest_draft_enforces_rolling_budget_before_provider(env, owner) -> None:
    from datetime import UTC, datetime, timedelta

    profile = _profile(env, owner, enabled=True, allow_profile_data=True, max_calls_per_run=1)
    valid = json.dumps(
        {
            "job_id": "job-1",
            "cover_letter": "Draft",
            "professional_summary": None,
            "answer_suggestions": [],
            "missing_inputs": [],
        }
    )
    now = [datetime(2026, 12, 26, 9, 0, tzinfo=UTC)]
    fake = FakeProvider([valid, valid])
    agent = AgentService(
        env.services.db,
        env.services.vault,
        env.services.profiles,
        provider_factory=lambda _: fake,
        clock=lambda: now[0],
    )
    first = agent.suggest_draft(owner.id, profile.id, job=_job("job-1"))
    assert first is not None
    second = agent.suggest_draft(owner.id, profile.id, job=_job("job-1"))
    assert second is None
    assert len(fake.calls) == 1
    # Repeated skipped attempts must not extend the rolling window; after 16m it resets.
    now[0] = now[0] + timedelta(minutes=16)
    third = agent.suggest_draft(owner.id, profile.id, job=_job("job-1"))
    assert third is not None
    assert len(fake.calls) == 2


def test_plan_and_explain_share_run_budget(env, owner) -> None:
    profile = _profile(env, owner, enabled=True, max_calls_per_run=1)
    valid_plan = json.dumps(
        {"source": "freehire", "reason": "ok", "filters": {"skills": ["go"]}}
    )
    valid_insight = json.dumps({"insights": []})
    fake = FakeProvider([valid_plan, valid_insight])
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    assert agent.plan_query(owner.id, profile.id, run_id="shared-run") is not None
    assert (
        agent.explain_matches(
            owner.id, profile.id, run_id="shared-run", jobs=[_job()], criteria=profile.criteria
        )
        == {}
    )
    assert len(fake.calls) == 1


def test_budget_usage_counts_over_budget_provider_calls(env, owner) -> None:
    profile = _profile(env, owner, enabled=True, max_calls_per_run=1, max_tokens_per_run=1000)
    fake = FakeProvider(
        [
            json.dumps({"source": "freehire", "reason": "ok", "filters": {"skills": ["go"]}}),
        ]
    )
    agent = AgentService(
        env.services.db, env.services.vault, env.services.profiles, provider_factory=lambda _: fake
    )
    agent._record_usage(
        account_id=owner.id,
        profile_id=profile.id,
        run_id="over",
        purpose="plan",
        prompt_tokens=900,
        completion_tokens=200,
        cached=False,
        success=False,
        error_code="budget_exceeded",
    )
    calls, tokens = agent._usage_totals(owner.id, profile.id, run_id="over")
    assert calls == 1
    assert tokens == 1100
    assert agent.plan_query(owner.id, profile.id, run_id="over") is None
    assert fake.calls == []
