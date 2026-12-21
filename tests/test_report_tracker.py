"""T6 tests: dry-run reports, draft packets, and append-only local tracker."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from remote_jobs_agent.criteria import parse_criteria
from remote_jobs_agent.pipeline import run_pipeline
from remote_jobs_agent.report import (
    build_shortlist_payload,
    render_draft_packet,
    render_shortlist_markdown,
    write_draft_packet,
    write_shortlist,
)
from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource
from remote_jobs_agent.tracker import TRACKER_FILENAME, append_tracker_event

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
AS_OF = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)


def _freehire_run():
    criteria_data = json.loads(
        (ROOT / "examples" / "criteria.example.json").read_text(encoding="utf-8")
    )
    criteria_data["titles_any"].append("go")
    criteria = parse_criteria(criteria_data)
    fetch = FreehireSource(fixture_path=FIXTURES / "freehire_search_ok.json").fetch(
        criteria, limit=2
    )
    pipeline_result = run_pipeline(fetch.jobs, criteria, as_of=AS_OF)
    return criteria, fetch, pipeline_result


def _zeroghostjobs_run():
    criteria = parse_criteria({"version": 1, "remote": {"worldwide_only": False}})
    fetch = ZeroghostjobsSource(fixture_path=FIXTURES / "zeroghostjobs_jobs.json").fetch(
        criteria, limit=20
    )
    pipeline_result = run_pipeline(fetch.jobs, criteria, as_of=AS_OF)
    return criteria, fetch, pipeline_result


def test_build_shortlist_payload_preserves_provenance_flags_and_caveats() -> None:
    criteria, fetch, pipeline_result = _freehire_run()
    payload = build_shortlist_payload(fetch, pipeline_result, criteria)

    assert payload["schema_version"] == 1
    assert payload["dry_run"] is True
    assert payload["source"] == "freehire"
    assert payload["generated_at"] == "2026-12-19T12:00:00Z"
    assert payload["criteria"] == criteria.to_dict()
    assert payload["query"]["params"]["work_mode"] == "remote"
    assert payload["source_meta"]["total"] == 25446
    assert payload["stats"] == {
        "total": 2,
        "shortlisted": 1,
        "excluded": 1,
        "duplicates": 0,
    }
    assert len(payload["jobs"]) == 1
    job = payload["jobs"][0]
    assert job["rank"] == 1
    assert job["title"] == "Senior Go Engineer"
    assert "aggregator_redirect" in job["flags"]
    assert job["link_kind"] == "aggregator_redirect"
    assert job["provenance"]["reality"]["age_days"] == 2
    assert any("redirect" in caveat.lower() for caveat in payload["caveats"])
    assert any("Dry-run only" in caveat for caveat in payload["caveats"])
    assert len(payload["excluded"]) == 1
    assert "age_exceeds_limit" in payload["excluded"][0]["flags"]
    assert payload["duplicates"] == []


def test_build_shortlist_payload_zeroghostjobs_includes_watchlist_caveats() -> None:
    criteria, fetch, pipeline_result = _zeroghostjobs_run()
    payload = build_shortlist_payload(fetch, pipeline_result, criteria)

    assert payload["source"] == "zeroghostjobs"
    assert payload["stats"]["shortlisted"] == 6
    caveat_text = " ".join(payload["caveats"]).lower()
    assert "pilot watchlist" in caveat_text
    assert "hybrid" in caveat_text
    assert "updated_at" in caveat_text
    weak = next(job for job in payload["jobs"] if job["title"] == "Technical Program Manager")
    assert "remote_weak" in weak["flags"]
    assert weak["remote_confidence"] == "weak"


def test_render_shortlist_markdown_has_table_caveats_and_no_submission_claim() -> None:
    criteria, fetch, pipeline_result = _freehire_run()
    payload = build_shortlist_payload(fetch, pipeline_result, criteria)
    markdown = render_shortlist_markdown(payload)

    assert markdown.startswith("# Remote Jobs Shortlist (Dry-Run)")
    assert "freehire" in markdown
    assert "Senior Go Engineer" in markdown
    assert "Example Robotics" in markdown
    assert "aggregator_redirect" in markdown
    assert "## Caveats" in markdown
    assert "freehire.me redirect" in markdown
    assert "No application was submitted" in markdown
    assert "## Excluded" in markdown
    assert "age_exceeds_limit" in markdown


def test_write_shortlist_writes_json_and_markdown(tmp_path: Path) -> None:
    criteria, fetch, pipeline_result = _freehire_run()
    json_path, md_path, payload = write_shortlist(
        tmp_path / "out", fetch, pipeline_result, criteria
    )

    assert json_path == tmp_path / "out" / "shortlist.json"
    assert md_path == tmp_path / "out" / "shortlist.md"
    assert json.loads(json_path.read_text(encoding="utf-8")) == payload
    assert md_path.read_text(encoding="utf-8").startswith("# Remote Jobs Shortlist (Dry-Run)")


def test_render_draft_packet_with_synthetic_profile_lists_missing_inputs() -> None:
    criteria, fetch, pipeline_result = _freehire_run()
    payload = build_shortlist_payload(fetch, pipeline_result, criteria)
    job = payload["jobs"][0]
    profile = json.loads(
        (ROOT / "examples" / "candidate_profile.example.json").read_text(encoding="utf-8")
    )
    packet = render_draft_packet(
        job,
        payload["criteria"],
        profile,
        caveats=payload["caveats"],
        generated_at=payload["generated_at"],
    )

    assert "Application Draft Packet" in packet
    assert "NOT SUBMITTED" in packet
    assert "Senior Go Engineer" in packet
    assert "Example Robotics" in packet
    assert "https://freehire.me/api/v1/go/" in packet
    assert "Example Candidate" in packet
    assert "Work authorization" in packet
    assert "Salary expectation" in packet
    assert "MISSING — user input required" in packet
    assert "Criteria match" in packet
    assert "go" in packet
    assert "No application was submitted" in packet
    assert "no answers were invented" in packet.lower()
    # Synthetic profile intentionally leaves these blank; never fabricate them.
    assert "authorized to work" not in packet.lower()
    assert "$" not in packet


def test_render_draft_packet_without_profile_lists_all_missing_fields() -> None:
    criteria, fetch, pipeline_result = _freehire_run()
    payload = build_shortlist_payload(fetch, pipeline_result, criteria)
    packet = render_draft_packet(payload["jobs"][0], payload["criteria"], None)

    assert "No candidate profile was provided." in packet
    for label in (
        "Full name",
        "Email",
        "Phone",
        "CV/resume path",
        "Work authorization",
        "Salary expectation",
    ):
        assert label in packet
    assert packet.count("MISSING — user input required") >= 10


def test_write_draft_packet_writes_safe_filename_and_rejects_bad_id(tmp_path: Path) -> None:
    criteria, fetch, pipeline_result = _freehire_run()
    payload = build_shortlist_payload(fetch, pipeline_result, criteria)
    job = payload["jobs"][0]
    path, content = write_draft_packet(tmp_path / "out", job, payload["criteria"], None)

    assert path == tmp_path / "out" / f"draft-{job['id']}.md"
    assert path.read_text(encoding="utf-8") == content

    with pytest.raises(ValueError, match="invalid job id"):
        write_draft_packet(tmp_path / "out", {**job, "id": "../evil"}, payload["criteria"], None)


def test_tracker_append_is_append_only_jsonl(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    first = append_tracker_event(
        out_dir,
        {"event": "search", "source": "freehire", "shortlisted": 1},
        timestamp="2026-12-19T12:00:00Z",
    )
    second = append_tracker_event(
        out_dir,
        {"event": "draft_preview", "job_id": "abc123", "status": "draft_for_review"},
        timestamp="2026-12-19T12:01:00Z",
    )

    assert first == second == out_dir / TRACKER_FILENAME
    lines = first.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    events = [json.loads(line) for line in lines]
    assert events[0]["event"] == "search"
    assert events[0]["timestamp"] == "2026-12-19T12:00:00Z"
    assert events[1]["event"] == "draft_preview"
    assert events[1]["status"] == "draft_for_review"


def test_tracker_adds_default_timestamp(tmp_path: Path) -> None:
    path = append_tracker_event(tmp_path, {"event": "note"})
    event = json.loads(path.read_text(encoding="utf-8").strip())
    assert event["event"] == "note"
    assert event["timestamp"].endswith("Z")


def test_package_has_no_submission_or_post_code_paths() -> None:
    source_root = ROOT / "src" / "remote_jobs_agent"
    # Internal POST calls exist for the LLM provider and webhook delivery; the
    # application pipeline itself must never contain submission/account-creation paths.
    forbidden = (
        "requests.post",
        "submit_application",
        "auto_apply",
        "create_account",
        "application_submit",
    )
    for path in sorted(source_root.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in text, f"{token!r} found in {path.name}"


def test_gitignore_blocks_local_personal_data() -> None:
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    for entry in (
        ".env",
        "opencode-go.env",
        "service.env",
        "/profiles/",
        "/out/",
        "/data/",
        "/criteria.json",
        "/candidate_profile.json",
    ):
        assert entry in gitignore
    active_lines = [
        line.strip()
        for line in gitignore.splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]
    assert "/profiles/" in active_lines
    assert "profiles/" not in active_lines
    assert (ROOT / "src/remote_jobs_agent/web/templates/profiles/dossier.html").is_file()
