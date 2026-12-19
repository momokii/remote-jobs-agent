# remote-jobs-agent

Agent-assisted pipeline for **finding** remote jobs that match user-provided criteria and
**preparing** application drafts for human review. It never submits applications or bypasses
ATS protections.

**Status:** V0 scaffold + spec are in place; implementation has not started. Research is
complete and copied under [`docs/research/`](docs/research/).

## What this repo is for

1. Fetch job listings from researched sources (freehire public API, zeroghostjobs `jobs.json`).
2. Normalize and filter them deterministically against explicit user criteria.
3. Deduplicate, flag remote/freshness doubts, and produce a shortlist + evidence.
4. Prepare application drafts for user review; any submission stays a user-approved action.

V0 is a **dry-run/read-only** pipeline. Browser automation and form submission are out of scope
until the user supplies criteria/profile data and explicitly designs an approval workflow.

## Non-goals

- No unattended auto-submit, no invented answers, no CAPTCHA/OTP bypass, no account creation.
- No scraping HTML or crawling `freehire.me/api/v1/go/` (disallowed by `robots.txt`).
- No secrets, CVs, profiles, or personal application data in git.
- No claim that a listing is still open or genuine; every candidate must be verified at the ATS.

## Source decisions (from research)

- **Primary discovery/filter backend:** `strelov1/freehire` public API
  (`https://freehire.me/api/v1`). Keyless guest search: use `work_mode=remote`,
  `source_type=ats`, `posted_within_days`/`open_within_days`, plus region/country/skills
  filters. Rate limit: 300 req/60s guest. Original employer links are only in paid `/data/jobs/*`;
  public `apply_url` is a redirect. `robots.txt` disallows `/api/v1/go/`.
- **Direct-ATS watchlist/pilot:** `zeroghostjobs/daily-remote-tech-jobs` (`jobs.json`, 82 jobs,
  direct Ashby/Greenhouse/Stripe links, daily Actions). New/small and noisy remote flags; validate
  before trusting.
- **Rejected as primary:** `maurobonfietti/remote-jobs` (aggregator wrapper, non-remote rows),
  `Nithur-M/work-from-anywhere` (expired/404, false freshness), `remoteintech/remote-jobs`
  (stale company directory, not jobs), `lukasz-madon/awesome-remote-job` (stale resources).
- **Not yet ready:** user criteria, profile/CV, ATS accounts, consent, browser automation, tracker.

Full evidence and caveats: [`docs/CONTEXT.md`](docs/CONTEXT.md), [`spec/SPEC-v0.md`](spec/SPEC-v0.md),
and the snapshots in [`docs/research/`](docs/research/).

## Repository layout

```text
README.md
AGENTS.md                # repo rules for coding agents
docs/
  CONTEXT.md             # condensed context + links to research snapshots
  architecture.md        # layers, data flow, seams
  research/              # copied research notes (evidence snapshot)
spec/SPEC-v0.md          # V0 scope, interfaces, acceptance criteria
tasks/plan.md            # ordered tasks for the implementation thread
src/remote_jobs_agent/   # Python package (V0 scaffold)
tests/                   # pytest tests (no live network by default)
.github/workflows/ci.yml # CI: pytest + ruff
pyproject.toml
```

## Quick start (after implementation)

Requires Python 3.12 and `uv`.

```bash
uv sync
uv run pytest
uv run ruff check .
```

Live API smoke checks are opt-in/manual only; default tests use fixtures and never submit
applications.

## Open user inputs (required before any application work)

- Criteria: roles/skills, seniority, remote definition, countries/timezones, salary, max age,
  exclusions (agency/hybrid), target volume.
- Profile/CV and answers to common application questions; consent/approval rules.
- Decision on freehire paid plan for original links (optional for V0 dry-run).
