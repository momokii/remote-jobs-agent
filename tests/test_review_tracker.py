"""Inbox, evidence, drafts, and append-only tracker service tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from remote_jobs_agent.errors import NotFoundError, ValidationError
from remote_jobs_agent.services.inbox import InboxQuery
from remote_jobs_agent.services.llm.schemas import DraftSuggestion
from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource
from remote_jobs_agent.web.pagination import PageQuery

FIXTURES = Path(__file__).parent / "fixtures"
AS_OF = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def _scan_profile(env, owner):
    profile = env.services.profiles.create_profile(
        owner.id,
        name="Backend",
        criteria={
            "version": 2,
            "titles_any": ["backend", "go", "software engineer", "platform engineer"],
            "skills_any": ["go", "python", "kubernetes"],
            "seniority": ["middle", "senior"],
            "remote": {"countries": ["ID"], "regions": ["apac"]},
            "max_age_days": 7,
            "exclude_agencies": True,
            "limit": 10,
        },
    )
    env.services.profiles.set_profile_data(
        owner.id,
        profile.id,
        {
            "full_name": "Example Candidate",
            "email": "example@example.invalid",
            "location": "Example City",
            "timezone": "UTC",
        },
    )
    env.services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json"),
    }
    result = env.services.scan.start_scan(
        owner.id, profile_ids=[profile.id], trigger="manual", now=AS_OF
    )
    assert result.status == "succeeded"
    matches = env.services.scan.latest_matches(owner.id, profile.id)
    assert len(matches) == 1
    return profile, result.run_id, matches[0].job.id


def _query(**overrides) -> InboxQuery:
    defaults = {"page_query": PageQuery()}
    defaults.update(overrides)
    return InboxQuery(**defaults)


def test_inbox_mark_viewed_status_transitions_and_tracker_events(env, owner, member) -> None:
    profile, run_id, job_id = _scan_profile(env, owner)
    inbox = env.services.inbox
    page = inbox.get_inbox(owner.id, profile.id, _query())
    assert page.total == 1
    item = page.items[0]
    assert item.status == "new"
    assert item.unread is True
    assert inbox.unread_count(owner.id, profile.id) == 1

    inbox.mark_viewed(owner.id, profile.id, job_id)
    assert inbox.unread_count(owner.id, profile.id) == 0
    detail = inbox.get_job_detail(owner.id, profile.id, job_id)
    assert detail.item.unread is False

    saved = inbox.change_status(owner.id, profile.id, job_id, action="save")
    assert saved.status == "saved"
    assert inbox.get_job_detail(owner.id, profile.id, job_id).item.status == "saved"

    with pytest.raises(ValidationError):
        inbox.change_status(owner.id, profile.id, job_id, action="user_reported_applied")
    with pytest.raises(ValidationError):
        inbox.change_status(owner.id, profile.id, job_id, action="bogus")
    applied = inbox.change_status(
        owner.id, profile.id, job_id, action="user_reported_applied", confirm_applied=True
    )
    assert applied.status == "user_reported_applied"
    # Same status is idempotent and appends no extra event.
    inbox.change_status(
        owner.id, profile.id, job_id, action="user_reported_applied", confirm_applied=True
    )
    events = inbox.list_tracker_events(owner.id, profile.id, page_query=PageQuery())
    assert events.total == 2
    assert [event.status_after for event in events.items] == [
        "user_reported_applied",
        "saved",
    ]
    filtered = inbox.list_tracker_events(
        owner.id, profile.id, page_query=PageQuery(), status="saved"
    )
    assert filtered.total == 1
    assert filtered.items[0].event_type == "status_changed"

    with pytest.raises(NotFoundError):
        inbox.get_inbox(member.id, profile.id, _query())
    with pytest.raises(NotFoundError):
        inbox.get_job_detail(member.id, profile.id, job_id)
    with pytest.raises(NotFoundError):
        inbox.change_status(member.id, profile.id, job_id, action="save")
    with pytest.raises(NotFoundError):
        inbox.list_tracker_events(member.id, profile.id, page_query=PageQuery())
    assert run_id


def test_draft_missing_inputs_respects_uploaded_resume(env, owner) -> None:
    profile, _run_id, job_id = _scan_profile(env, owner)
    drafts = env.services.drafts
    before = drafts.generate(owner.id, profile.id, job_id)
    assert "CV/resume path" in before.missing_inputs
    env.services.profiles.upload_resume(
        owner.id,
        profile.id,
        filename="resume.pdf",
        content_type="application/pdf",
        data=b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\nExample resume",
    )
    after = drafts.generate(owner.id, profile.id, job_id)
    assert "CV/resume path" not in after.missing_inputs
    was_missing = [line for line in after.content_markdown.splitlines() if "CV/resume path" in line]
    assert was_missing and "provided" in was_missing[0]
    assert (
        "CV/resume path"
        not in drafts.get_draft(owner.id, profile.id, after.draft_id).missing_inputs
    )


def test_inbox_pagination_filters_and_sorting(env, owner) -> None:
    profile, run_id, _job_id = _scan_profile(env, owner)
    now = "2026-12-19T12:00:00Z"
    with env.services.db.transaction(immediate=True) as conn:
        for index in range(1, 31):
            job_id = f"extra-job-{index:02d}"
            conn.execute(
                "INSERT INTO jobs(job_id, source, source_id, title, company, location, "
                "remote_flag, posted_at, age_days, url, apply_url, link_kind, source_type, "
                "skills_json, seniority, salary_json, remote_confidence, caveats_json, "
                "provenance_json, updated_at) VALUES (?, 'freehire', ?, ?, ?, 'Remote', 1, "
                "'2026-12-18T00:00:00Z', ?, NULL, NULL, ?, 'ats', '[]', 'senior', NULL, "
                "'explicit', '[]', '{}', ?)",
                (
                    job_id,
                    job_id,
                    f"Backend Role {index:02d}",
                    f"Company {index % 3}",
                    2 if index % 2 == 0 else 30,
                    "direct_ats" if index % 2 == 0 else "aggregator_redirect",
                    now,
                ),
            )
            conn.execute(
                "INSERT INTO profile_matches(run_id, profile_id, account_id, job_id, rank, "
                "flags_json, matched_skills_json, matched_titles_json, llm_fit, llm_relevance, "
                "llm_summary, created_at) VALUES (?, ?, ?, ?, ?, '[]', '[]', '[]', NULL, NULL, "
                "NULL, ?)",
                (run_id, profile.id, owner.id, job_id, 100 + index, now),
            )
    inbox = env.services.inbox
    first = inbox.get_inbox(owner.id, profile.id, _query(page_query=PageQuery(page=1, per_page=20)))
    assert first.total == 31
    assert len(first.items) == 20
    assert first.has_next is True
    last = inbox.get_inbox(owner.id, profile.id, _query(page_query=PageQuery(page=2, per_page=20)))
    assert len(last.items) == 11
    assert last.has_prev is True

    searched = inbox.get_inbox(owner.id, profile.id, _query(q="Backend Role 01"))
    assert searched.total >= 1
    assert all("backend role 01" in item.job.title.lower() for item in searched.items)
    fresh = inbox.get_inbox(owner.id, profile.id, _query(freshness="fresh"))
    assert fresh.total == 16  # 15 extra + fixture job age 2
    older = inbox.get_inbox(owner.id, profile.id, _query(freshness="older"))
    assert older.total == 15
    direct = inbox.get_inbox(owner.id, profile.id, _query(link_kind="direct_ats"))
    assert direct.total == 15
    sorted_page = inbox.get_inbox(owner.id, profile.id, _query(sort="company", order="asc"))
    companies = [item.job.company.lower() for item in sorted_page.items]
    assert companies == sorted(companies)
    with pytest.raises(ValidationError):
        inbox.get_inbox(owner.id, profile.id, _query(sort="bogus"))
    with pytest.raises(ValidationError):
        inbox.get_inbox(owner.id, profile.id, _query(status="bogus"))


def test_draft_deterministic_llm_encrypted_and_events(env, owner, member) -> None:
    profile, _run_id, job_id = _scan_profile(env, owner)
    drafts = env.services.drafts
    deterministic = drafts.generate(owner.id, profile.id, job_id)
    assert deterministic.generated_by == "deterministic"
    assert deterministic.review_required is True
    assert "DRAFT FOR USER REVIEW ONLY — NOT SUBMITTED." in deterministic.content_markdown
    assert "MISSING — user input required" in deterministic.content_markdown
    assert "Phone" in deterministic.missing_inputs
    with env.services.db.connect() as conn:
        row = conn.execute(
            "SELECT content_ciphertext, generated_by FROM draft_packets WHERE id = ?",
            (deterministic.draft_id,),
        ).fetchone()
        assert row["content_ciphertext"].startswith("v1:")
        assert "DRAFT FOR USER REVIEW ONLY" not in row["content_ciphertext"]
    stored = drafts.get_draft(owner.id, profile.id, deterministic.draft_id)
    assert stored.content_markdown == deterministic.content_markdown
    assert drafts.list_drafts(owner.id, profile.id)
    detail = env.services.inbox.get_job_detail(owner.id, profile.id, job_id)
    assert detail.item.status == "draft_preview"
    with pytest.raises(NotFoundError):
        drafts.get_draft(member.id, profile.id, deterministic.draft_id)
    with pytest.raises(NotFoundError):
        drafts.generate(member.id, profile.id, job_id)

    # LLM suggestion path only with consent, label and fallback-safe.
    env.services.profiles.set_llm_settings(
        owner.id, profile.id, {"enabled": True, "allow_profile_data": True}
    )

    class _StubAgent:
        def suggest_draft(self, account_id, profile_id, *, job):
            assert job.id == job_id
            return DraftSuggestion(
                job_id=job_id,
                cover_letter="Suggested cover letter.",
                professional_summary="Suggested summary.",
                answer_suggestions=(),
                missing_inputs=("work_authorization",),
            )

    env.services.drafts.agent = _StubAgent()  # type: ignore[assignment]
    llm_draft = drafts.generate(owner.id, profile.id, job_id, use_llm=True)
    assert llm_draft.generated_by == "llm"
    assert llm_draft.warning is None
    assert "AI-generated suggestions — review required" in llm_draft.content_markdown
    assert "Suggested cover letter." in llm_draft.content_markdown
    assert "work_authorization" in llm_draft.missing_inputs

    class _BrokenAgent:
        def suggest_draft(self, *args, **kwargs):
            raise RuntimeError("boom")

    env.services.drafts.agent = _BrokenAgent()  # type: ignore[assignment]
    fallback = drafts.generate(owner.id, profile.id, job_id, use_llm=True)
    assert fallback.generated_by == "deterministic"
    assert fallback.warning == "review.draft.llm_unavailable"
    assert drafts.get_draft(owner.id, profile.id, fallback.draft_id).warning == (
        "review.draft.llm_unavailable"
    )
    events = env.services.inbox.list_tracker_events(owner.id, profile.id, page_query=PageQuery())
    assert events.total >= 3
    assert any(event.event_type == "draft_preview" for event in events.items)
    assert "draft_id" in json.loads(json.dumps(events.items[0].metadata))
