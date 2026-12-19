"""T7 tests: CLI commands (validate-criteria, search, preview-draft), offline only."""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import pytest

from remote_jobs_agent.cli import build_parser, main

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
AS_OF = "2026-12-19T12:00:00Z"


def _write_criteria(tmp_path: Path) -> Path:
    criteria = {
        "version": 1,
        "titles_any": ["backend", "software engineer", "platform engineer", "go"],
        "titles_exclude": ["intern", "sales", "recruiter"],
        "skills_any": ["python", "go", "kubernetes"],
        "skills_all": [],
        "seniority": ["mid", "senior"],
        "remote": {"worldwide_only": False, "countries": ["ID"], "regions": ["apac"]},
        "max_age_days": 7,
        "exclude_sources": ["aggregator", "social"],
        "exclude_agencies": True,
        "limit": 20,
    }
    path = tmp_path / "criteria.json"
    path.write_text(json.dumps(criteria), encoding="utf-8")
    return path


def test_parser_lists_v0_commands() -> None:
    help_text = build_parser().format_help()
    assert "validate-criteria" in help_text
    assert "search" in help_text
    assert "preview-draft" in help_text
    assert "no submissions" in help_text


def test_validate_criteria_success_and_warning(tmp_path: Path, capsys) -> None:
    criteria = _write_criteria(tmp_path)
    assert main(["validate-criteria", "--criteria", str(criteria)]) == 0
    output = capsys.readouterr()
    assert "Criteria valid" in output.out
    assert "warning" not in output.out.lower()

    minimal = tmp_path / "minimal.json"
    minimal.write_text(json.dumps({"version": 1}), encoding="utf-8")
    assert main(["validate-criteria", "--criteria", str(minimal)]) == 0
    output = capsys.readouterr()
    assert "warning: criteria has no positive filters" in output.out


def test_validate_criteria_invalid_returns_1_with_clear_error(tmp_path: Path, capsys) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"version": 1, "limit": 500, "bogus": True}), encoding="utf-8")
    assert main(["validate-criteria", "--criteria", str(bad)]) == 1
    captured = capsys.readouterr()
    assert "Criteria error" in captured.err
    assert "limit" in captured.err
    assert "bogus" in captured.err


def test_search_freehire_fixture_writes_outputs_and_tracker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    def forbidden_urlopen(*args: object, **kwargs: object) -> object:
        raise AssertionError("fixture search must not touch the network")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden_urlopen)
    criteria = _write_criteria(tmp_path)
    out_dir = tmp_path / "out"

    code = main(
        [
            "search",
            "--criteria",
            str(criteria),
            "--source",
            "freehire",
            "--fixture",
            str(FIXTURES / "freehire_search_ok.json"),
            "--out",
            str(out_dir),
            "--as-of",
            AS_OF,
        ]
    )

    assert code == 0
    output = capsys.readouterr().out
    assert "source: freehire" in output
    assert "shortlisted: 1" in output
    assert "excluded: 1" in output
    assert "Dry-run only" in output
    assert "nothing was submitted" in output

    json_path = out_dir / "shortlist.json"
    md_path = out_dir / "shortlist.md"
    tracker_path = out_dir / "tracker.jsonl"
    assert json_path.is_file()
    assert md_path.is_file()
    assert tracker_path.is_file()

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["dry_run"] is True
    assert payload["source"] == "freehire"
    assert payload["generated_at"] == AS_OF
    assert len(payload["jobs"]) == 1
    assert payload["query"]["params"]["work_mode"] == "remote"
    assert payload["query"]["params"]["source_type"] == "ats"
    assert payload["query"]["params"]["open_within_days"] == "7"
    # Overfetch factor 3 for limit=20, capped at 100.
    assert payload["query"]["params"]["limit"] == "60"
    assert payload["stats"]["shortlisted"] == 1

    markdown = md_path.read_text(encoding="utf-8")
    assert "freehire.me redirect" in markdown
    assert "No application was submitted" in markdown

    events = [
        json.loads(line)
        for line in tracker_path.read_text(encoding="utf-8").splitlines()
    ]
    assert len(events) == 1
    assert events[0]["event"] == "search"
    assert events[0]["source"] == "freehire"
    assert events[0]["shortlisted"] == 1
    assert events[0]["timestamp"] == AS_OF


def test_search_zeroghostjobs_fixture_then_preview_draft(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    def forbidden_urlopen(*args: object, **kwargs: object) -> object:
        raise AssertionError("fixture workflows must not touch the network")

    monkeypatch.setattr(urllib.request, "urlopen", forbidden_urlopen)
    criteria = tmp_path / "criteria.json"
    criteria.write_text(
        json.dumps(
            {
                "version": 1,
                "max_age_days": 14,
                "exclude_agencies": False,
                "limit": 10,
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    code = main(
        [
            "search",
            "--criteria",
            str(criteria),
            "--source",
            "zeroghostjobs",
            "--fixture",
            str(FIXTURES / "zeroghostjobs_jobs.json"),
            "--out",
            str(out_dir),
            "--as-of",
            AS_OF,
        ]
    )
    assert code == 0
    captured = capsys.readouterr().out
    assert "source: zeroghostjobs" in captured
    payload = json.loads((out_dir / "shortlist.json").read_text(encoding="utf-8"))
    assert payload["source"] == "zeroghostjobs"
    assert len(payload["jobs"]) == 6
    assert any("pilot watchlist" in caveat.lower() for caveat in payload["caveats"])
    job = payload["jobs"][0]

    code = main(
        [
            "preview-draft",
            "--job-id",
            job["id"],
            "--out",
            str(out_dir),
            "--profile",
            str(ROOT / "examples" / "candidate_profile.example.json"),
        ]
    )
    assert code == 0
    draft_output = capsys.readouterr().out
    assert "Draft written" in draft_output
    assert "NOT SUBMITTED" in draft_output

    draft_path = out_dir / f"draft-{job['id']}.md"
    assert draft_path.is_file()
    content = draft_path.read_text(encoding="utf-8")
    assert "Application Draft Packet" in content
    assert "NOT SUBMITTED" in content
    assert "Example Candidate" in content
    assert "No application was submitted" in content

    events = [
        json.loads(line)
        for line in (out_dir / "tracker.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert [event["event"] for event in events] == ["search", "draft_preview"]
    assert events[1]["job_id"] == job["id"]
    assert events[1]["status"] == "draft_for_review"
    assert events[1]["draft_path"] == str(draft_path)


def test_preview_draft_without_profile_and_unknown_job(
    tmp_path: Path, capsys
) -> None:
    criteria = _write_criteria(tmp_path)
    out_dir = tmp_path / "out"
    assert (
        main(
            [
                "search",
                "--criteria",
                str(criteria),
                "--source",
                "freehire",
                "--fixture",
                str(FIXTURES / "freehire_search_ok.json"),
                "--out",
                str(out_dir),
                "--as-of",
                AS_OF,
            ]
        )
        == 0
    )
    capsys.readouterr()
    payload = json.loads((out_dir / "shortlist.json").read_text(encoding="utf-8"))
    job_id = payload["jobs"][0]["id"]

    assert main(["preview-draft", "--job-id", job_id, "--out", str(out_dir)]) == 0
    draft = (out_dir / f"draft-{job_id}.md").read_text(encoding="utf-8")
    assert "No candidate profile was provided." in draft
    assert "MISSING — user input required" in draft

    assert main(["preview-draft", "--job-id", "does-not-exist", "--out", str(out_dir)]) == 1
    captured = capsys.readouterr()
    assert "not found" in captured.err


def test_search_offline_without_fixture_fails_without_writing_outputs(
    tmp_path: Path, capsys
) -> None:
    criteria = _write_criteria(tmp_path)
    out_dir = tmp_path / "out"
    code = main(
        [
            "search",
            "--criteria",
            str(criteria),
            "--source",
            "freehire",
            "--out",
            str(out_dir),
            "--offline",
        ]
    )
    assert code == 1
    captured = capsys.readouterr()
    assert "offline" in captured.err.lower()
    assert not (out_dir / "shortlist.json").exists()
    assert not (out_dir / "tracker.jsonl").exists()


def test_search_missing_fixture_and_bad_as_of_return_1(tmp_path: Path, capsys) -> None:
    criteria = _write_criteria(tmp_path)
    out_dir = tmp_path / "out"
    code = main(
        [
            "search",
            "--criteria",
            str(criteria),
            "--source",
            "freehire",
            "--fixture",
            str(tmp_path / "missing.json"),
            "--out",
            str(out_dir),
        ]
    )
    assert code == 1
    captured = capsys.readouterr()
    assert "fixture_error" in captured.err

    code = main(
        [
            "search",
            "--criteria",
            str(criteria),
            "--source",
            "zeroghostjobs",
            "--fixture",
            str(FIXTURES / "zeroghostjobs_jobs.json"),
            "--out",
            str(out_dir),
            "--as-of",
            "not-a-date",
        ]
    )
    assert code == 1
    captured = capsys.readouterr()
    assert "--as-of" in captured.err


def test_preview_draft_rejects_invalid_profile_json(tmp_path: Path, capsys) -> None:
    criteria = _write_criteria(tmp_path)
    out_dir = tmp_path / "out"
    assert (
        main(
            [
                "search",
                "--criteria",
                str(criteria),
                "--source",
                "freehire",
                "--fixture",
                str(FIXTURES / "freehire_search_ok.json"),
                "--out",
                str(out_dir),
                "--as-of",
                AS_OF,
            ]
        )
        == 0
    )
    capsys.readouterr()
    job_id = json.loads((out_dir / "shortlist.json").read_text(encoding="utf-8"))["jobs"][0][
        "id"
    ]
    bad_profile = tmp_path / "bad_profile.json"
    bad_profile.write_text("[]", encoding="utf-8")
    code = main(
        [
            "preview-draft",
            "--job-id",
            job_id,
            "--out",
            str(out_dir),
            "--profile",
            str(bad_profile),
        ]
    )
    assert code == 1
    captured = capsys.readouterr()
    assert "profile" in captured.err.lower()
