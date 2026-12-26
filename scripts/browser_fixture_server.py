"""Synthetic fixture server for local browser/axe audits (never for production).

Run: uv run python scripts/browser_fixture_server.py --port 8891
Creates a temporary data dir with a synthetic owner/profile, scans fixtures,
creates a digest and draft, then serves the app over loopback HTTP only.
"""

from __future__ import annotations

import argparse
import atexit
import shutil
import sys
import tempfile
from pathlib import Path

import uvicorn

REPO = Path(__file__).resolve().parents[1]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from remote_jobs_agent.criteria import parse_criteria  # noqa: E402
from remote_jobs_agent.sources.freehire import FreehireSource  # noqa: E402
from remote_jobs_agent.sources.zeroghostjobs import ZeroghostjobsSource  # noqa: E402
from remote_jobs_agent.web.app import build_services, create_app  # noqa: E402
from remote_jobs_agent.web.config import Settings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8891)
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--keep-data", action="store_true")
    parser.add_argument(
        "--empty",
        action="store_true",
        help="Start with zero accounts/profiles for real-browser first-run E2E.",
    )
    args = parser.parse_args()
    if args.data_dir:
        data_root = Path(args.data_dir)
        data_root.mkdir(parents=True, exist_ok=True)
    else:
        data_root = Path(tempfile.mkdtemp(prefix="rja-browser-"))
        if not args.keep_data:
            atexit.register(lambda: shutil.rmtree(data_root, ignore_errors=True))
    settings = Settings(
        data_dir=data_root / "data",
        host="127.0.0.1",
        port=args.port,
        env="dev",
        trusted_hosts=("127.0.0.1", "localhost"),
        scheduler_enabled=False,
    )
    services = build_services(settings)
    fixtures = REPO / "tests" / "fixtures"
    services.scan.adapters = {
        "freehire": FreehireSource(fixture_path=fixtures / "freehire_search_ok.json"),
        "zeroghostjobs": ZeroghostjobsSource(fixture_path=fixtures / "zeroghostjobs_jobs.json"),
    }
    if args.empty:
        print(f"READY mode=e2e data={data_root} accounts=0", flush=True)
    else:
        owner = services.accounts.setup_owner(
            email="owner-browser@example.invalid",
            display_name="Browser Owner",
            password="longpassword123",
            consent_accepted=True,
        )
        criteria = parse_criteria(
            {
                "version": 2,
                "titles_any": ["engineer", "backend", "software"],
                "skills_any": [],
                "skills_all": [],
                "seniority": [],
                "remote": {"worldwide_only": False, "countries": [], "regions": []},
                "max_age_days": 30,
                "exclude_agencies": False,
                "limit": 20,
            }
        )
        profile = services.profiles.create_profile(
            owner.id, name="Backend Profile", criteria=criteria
        )
        services.profiles.set_profile_data(
            owner.id,
            profile.id,
            {
                "full_name": "Synthetic Candidate",
                "email": "candidate@example.invalid",
                "phone": "",
                "location": "Jakarta",
                "timezone": "Asia/Jakarta",
                "work_authorization": "",
                "salary_expectation": "",
                "earliest_start_date": "",
                "links": [],
                "standard_answers": {},
                "notes": "",
            },
        )
        result = services.scan.start_scan(owner.id, profile_ids=[profile.id], trigger="manual")
        services.delivery.on_scan_finished(owner.id, profile.id, result.run_id, trigger="manual")
        matches = services.scan.latest_matches(owner.id, profile.id)
        if matches:
            services.drafts.generate(owner.id, profile.id, matches[0].job.id)
        print(
            f"READY data={data_root} profile={profile.id} matches={len(matches)} "
            f"run={result.run_id}",
            flush=True,
        )
        print(
            "SYNTHETIC_LOGIN email=owner-browser@example.invalid "
            "password=longpassword123 (loopback-only synthetic fixture; never production)",
            flush=True,
        )
    app = create_app(settings, services=services)
    uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
