"""CLI for the V0 dry-run pipeline: validate criteria, search, preview drafts.

No command submits applications, creates accounts, or bypasses CAPTCHA/OTP.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from remote_jobs_agent import __version__
from remote_jobs_agent.criteria import (
    CriteriaError,
    criteria_warnings,
    load_criteria,
)
from remote_jobs_agent.models import Criteria
from remote_jobs_agent.pipeline import run_pipeline
from remote_jobs_agent.report import write_draft_packet, write_shortlist
from remote_jobs_agent.sources.freehire import FreehireSource
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource
from remote_jobs_agent.tracker import append_tracker_event


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="remote-jobs-agent",
        description="Dry-run remote job sourcing and application drafts (no submissions).",
    )
    parser.add_argument("--version", action="version", version=f"remote-jobs-agent {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    validate = subparsers.add_parser(
        "validate-criteria",
        help="Validate a criteria.json file (schema version 1).",
    )
    validate.add_argument("--criteria", required=True, help="Path to criteria JSON file.")

    search = subparsers.add_parser(
        "search",
        help="Fetch, filter, dedupe, and write a dry-run shortlist.",
    )
    search.add_argument("--criteria", required=True, help="Path to criteria JSON file.")
    search.add_argument(
        "--source",
        required=True,
        choices=["freehire", "zeroghostjobs"],
        help="Read-only source adapter to use.",
    )
    search.add_argument("--out", default="out", help="Output directory (gitignored data).")
    search.add_argument(
        "--fixture",
        default=None,
        help="Local JSON fixture; when set, no network call is made.",
    )
    search.add_argument(
        "--offline",
        action="store_true",
        help="Refuse network access; requires --fixture.",
    )
    search.add_argument(
        "--as-of",
        default=None,
        help="Optional ISO-8601 timestamp for deterministic age checks/ranking.",
    )

    draft = subparsers.add_parser(
        "preview-draft",
        help="Write an application review packet (draft only; never submits).",
    )
    draft.add_argument("--job-id", required=True, help="Job ID from out/shortlist.json.")
    draft.add_argument("--out", default="out", help="Directory containing shortlist.json.")
    draft.add_argument(
        "--profile",
        default=None,
        help="Optional local candidate profile JSON (synthetic example in examples/).",
    )
    return parser


def _parse_as_of(raw: str | None) -> datetime | None:
    if raw is None:
        return None
    try:
        parsed = datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("--as-of must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _print_criteria_warnings(warnings: list[str]) -> None:
    for warning in warnings:
        print(f"warning: {warning}")


def _load_criteria_or_report(path: str) -> Criteria | None:
    try:
        return load_criteria(path)
    except CriteriaError as exc:
        print(f"Criteria error: {exc}", file=sys.stderr)
        return None


def _cmd_validate_criteria(args: argparse.Namespace) -> int:
    criteria = _load_criteria_or_report(args.criteria)
    if criteria is None:
        return 1
    print(f"Criteria valid: {args.criteria}")
    print(
        "summary: "
        f"titles_any={len(criteria.titles_any)} "
        f"skills_any={len(criteria.skills_any)} "
        f"skills_all={len(criteria.skills_all)} "
        f"seniority={len(criteria.seniority)} "
        f"max_age_days={criteria.max_age_days} "
        f"limit={criteria.limit}"
    )
    _print_criteria_warnings(criteria_warnings(criteria))
    return 0


def _cmd_search(args: argparse.Namespace) -> int:
    criteria = _load_criteria_or_report(args.criteria)
    if criteria is None:
        return 1
    _print_criteria_warnings(criteria_warnings(criteria))
    try:
        as_of = _parse_as_of(args.as_of)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    if args.source == "freehire":
        # One bounded request; overfetch 3x (cap 100) to leave room for local filters.
        request_limit = min(100, criteria.limit * 3)
        source = FreehireSource(fixture_path=args.fixture, offline=args.offline)
        fetch_result = source.fetch(criteria, request_limit)
    else:
        source = ZeroghostjobsSource(fixture_path=args.fixture, offline=args.offline)
        fetch_result = source.fetch(criteria, criteria.limit)

    if not fetch_result.ok:
        print(
            f"Source error ({args.source}): {fetch_result.error or 'unknown error'}",
            file=sys.stderr,
        )
        for warning in fetch_result.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        return 1

    for warning in fetch_result.warnings:
        print(f"warning: {warning}")

    pipeline_result = run_pipeline(fetch_result.jobs, criteria, as_of=as_of)
    out_dir = Path(args.out)
    json_path, md_path, payload = write_shortlist(out_dir, fetch_result, pipeline_result, criteria)
    tracker_path = append_tracker_event(
        out_dir,
        {
            "event": "search",
            "source": fetch_result.source,
            "shortlisted": payload["stats"]["shortlisted"],
            "excluded": payload["stats"]["excluded"],
            "duplicates": payload["stats"]["duplicates"],
        },
        timestamp=pipeline_result.as_of,
    )
    print(f"source: {fetch_result.source}")
    print(f"shortlisted: {payload['stats']['shortlisted']}")
    print(f"excluded: {payload['stats']['excluded']}")
    print(f"duplicates: {payload['stats']['duplicates']}")
    print(f"shortlist_json: {json_path}")
    print(f"shortlist_markdown: {md_path}")
    print(f"tracker: {tracker_path}")
    print("Dry-run only: nothing was submitted; verify every listing at the ATS.")
    return 0


def _cmd_preview_draft(args: argparse.Namespace) -> int:
    out_dir = Path(args.out)
    shortlist_path = out_dir / "shortlist.json"
    if not shortlist_path.is_file():
        print(
            f"error: shortlist not found at {shortlist_path}; run `search` first",
            file=sys.stderr,
        )
        return 1
    try:
        payload = json.loads(shortlist_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"error: cannot read {shortlist_path}: {exc}", file=sys.stderr)
        return 1
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        print(f"error: malformed shortlist at {shortlist_path}", file=sys.stderr)
        return 1

    job = next(
        (
            item
            for item in payload["jobs"]
            if isinstance(item, dict) and item.get("id") == args.job_id
        ),
        None,
    )
    if job is None:
        print(
            f"error: job id {args.job_id!r} not found in {shortlist_path}",
            file=sys.stderr,
        )
        return 1

    profile: dict[str, Any] | None = None
    if args.profile is not None:
        try:
            raw_profile = json.loads(Path(args.profile).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"error: cannot read profile {args.profile}: {exc}", file=sys.stderr)
            return 1
        if not isinstance(raw_profile, dict):
            print("error: profile must be a JSON object", file=sys.stderr)
            return 1
        profile = raw_profile

    criteria_data = payload.get("criteria")
    if not isinstance(criteria_data, dict):
        criteria_data = {}
    raw_caveats = payload.get("caveats")
    caveats = [str(item) for item in raw_caveats] if isinstance(raw_caveats, list) else None

    try:
        draft_path, _content = write_draft_packet(
            out_dir,
            job,
            criteria_data,
            profile,
            caveats=caveats,
        )
    except (OSError, ValueError) as exc:
        print(f"error: cannot write draft packet: {exc}", file=sys.stderr)
        return 1

    tracker_path = append_tracker_event(
        out_dir,
        {
            "event": "draft_preview",
            "job_id": args.job_id,
            "status": "draft_for_review",
            "source": job.get("source"),
            "draft_path": str(draft_path),
        },
    )
    print(f"Draft written: {draft_path}")
    print(f"tracker: {tracker_path}")
    print(
        "Draft preview only: NOT SUBMITTED; no account was created; no answers were invented."
    )
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    raw_args = list(sys.argv[1:] if argv is None else argv)
    if not raw_args:
        parser.print_help()
        return 0
    args = parser.parse_args(raw_args)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "validate-criteria":
        return _cmd_validate_criteria(args)
    if args.command == "search":
        return _cmd_search(args)
    if args.command == "preview-draft":
        return _cmd_preview_draft(args)
    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
