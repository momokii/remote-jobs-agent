# remote-jobs-agent

Agent-assisted pipeline for **finding** remote jobs that match user-provided criteria and
**preparing** application drafts for human review. It never submits applications or bypasses
ATS protections.

**Status:** V0 dry-run/read-only pipeline implemented (T2–T7 in `tasks/plan.md`). Real
application submission (T8) is blocked until the user supplies criteria/profile/consent and
approves a separate human-in-the-loop workflow. Research is complete and copied under
[`docs/research/`](docs/research/).

## What this repo does (V0)

1. Fetches job listings from read-only sources: freehire public API (`/jobs/search`) and
   zeroghostjobs `jobs.json`, or local fixtures for offline tests.
2. Validates explicit user criteria (`criteria.json` schema version 1) with clear errors.
3. Normalizes, filters, deduplicates, ranks, and flags jobs deterministically.
4. Writes a dry-run shortlist (`out/shortlist.json` + `.md`), an application review packet
   (`out/draft-<id>.md`), and an append-only local tracker (`out/tracker.jsonl`).

## Non-goals (V0)

- No unattended auto-submit, no invented answers, no CAPTCHA/OTP bypass, no account creation.
- No scraping HTML or crawling `freehire.me/api/v1/go/` (disallowed by `robots.txt`), and no
  paid freehire `/data/jobs/*` calls.
- No secrets, CVs, profiles, or personal application data in git.
- No claim that a listing is still open or genuine; every candidate must be verified at the ATS.

## Source decisions (from research)

- **Primary discovery/filter backend:** `strelov1/freehire` public API
  (`https://freehire.me/api/v1`). Keyless guest search: requests use `work_mode=remote`,
  `source_type=ats`, `open_within_days` from `max_age_days`, plus region/country/skills/
  seniority filters where supported. Rate limit: 300 req/60s guest. Public `apply_url` is a
  `freehire.me/api/v1/go/...` redirect; original links require a paid plan. Never crawl
  `/api/v1/go/`.
- **Direct-ATS watchlist/pilot:** `zeroghostjobs/daily-remote-tech-jobs` (`jobs.json`, 82 jobs
  at the 2026-12-18 snapshot, direct Ashby/Greenhouse/Stripe links, daily Actions). Small/new
  and noisy remote flags and age semantics; validate before trusting.
- **Rejected as primary:** `maurobonfietti/remote-jobs` (aggregator wrapper, non-remote rows),
  `Nithur-M/work-from-anywhere` (expired/404, false freshness), `remoteintech/remote-jobs`
  (stale company directory, not jobs), `lukasz-madon/awesome-remote-job` (stale resources).

Full evidence and caveats: [`docs/CONTEXT.md`](docs/CONTEXT.md), [`spec/SPEC-v0.md`](spec/SPEC-v0.md),
and [`docs/research/`](docs/research/).

## Quick start

Requires Python 3.12 and `uv`.

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run remote-jobs-agent --help
```

Default tests are fixture-based and make **zero network calls**. Live read-only smoke tests
are opt-in/manual only; see [`docs/live-smoke.md`](docs/live-smoke.md).

## CLI usage

```text
remote-jobs-agent validate-criteria --criteria criteria.json
remote-jobs-agent search --criteria criteria.json --source freehire --out out/
remote-jobs-agent search --criteria criteria.json --source zeroghostjobs --out out/
remote-jobs-agent preview-draft --job-id <id> --out out/ [--profile profiles/candidate_profile.json]
```

Useful options:

- `search --fixture PATH`: parse a local fixture instead of making any HTTP request.
- `search --offline`: refuse network access (requires `--fixture`).
- `search --as-of ISO-8601`: fixed clock for deterministic age checks/ranking.
- `preview-draft --profile PATH`: optional local profile JSON (see synthetic
  `examples/candidate_profile.example.json`). Never submits or invents missing answers.

### Offline fixture walkthrough

```bash
uv run remote-jobs-agent validate-criteria --criteria examples/criteria.example.json
uv run remote-jobs-agent search --criteria examples/criteria.example.json \
  --source freehire --fixture tests/fixtures/freehire_search_ignored.json \
  --out out/ --as-of 2026-12-19T12:00:00Z
uv run remote-jobs-agent preview-draft --job-id <id-from-out/shortlist.json> \
  --out out/ --profile examples/candidate_profile.example.json
```

For a live read-only search, omit `--fixture`/`--offline`; this performs one bounded GET and
respects the freehire guest rate limit. See [`docs/live-smoke.md`](docs/live-smoke.md).

## Criteria schema (`criteria.json`, version 1)

Copy `examples/criteria.example.json` to a local gitignored path (`criteria.json` or
`profiles/criteria.json`) and edit it. Unknown keys fail validation; no criteria text is
executed as code or sent as a free-text query. Missing lists default to empty; missing
`max_age_days` means no age cutoff; `limit` defaults to 20. A warning is printed if no
positive filter is set.

| Key | Type / values | Behavior |
|---|---|---|
| `version` | required, `1` | Other versions rejected. |
| `titles_any` | list of strings | Case-insensitive substring match on title (at least one). Local only. |
| `titles_exclude` | list of strings | Case-insensitive substring match excludes title. Local only. |
| `skills_any` | list of strings | At least one skill must match. Freehire receives `skills=...` (OR). |
| `skills_all` | list of strings | All skills must match. Freehire receives `skills=...&skills_mode=and` when present. |
| `seniority` | list: `intern`, `junior`, `middle`/`mid`, `senior`, `lead`, `staff`, `principal`, `c_level` | Local match with deterministic title fallback; `mid` normalizes to `middle`. Unknown seniority fails when seniority is required. |
| `remote.worldwide_only` | bool | Requires explicit worldwide/anywhere/global evidence; restricted locations excluded. |
| `remote.countries` | list of ISO alpha-2 codes (e.g. `ID`) | Freehire `countries`; local OR geography filter. |
| `remote.regions` | list: `global`, `north_america`, `latam`, `eu`, `uk`, `mena`, `africa`, `apac`, `cis`, `none` | Freehire `regions`; local OR geography filter (geography is OR, not AND). |
| `max_age_days` | integer >= 0 or omitted | Sent as freehire `open_within_days` (not restateable `posted_within_days`) and enforced locally using source age / posted date. |
| `exclude_sources` | list: `ats`, `company`, `aggregator`, `social`, `unknown` | V0 also enforces `source_type=ats` only; non-ATS results are flagged/excluded. |
| `exclude_agencies` | bool | Sends freehire `company_type_exclude=agency,outstaff` and locally excludes `agency`/`outstaff` enrichment values. |
| `limit` | integer 1–100 (default 20) | Final shortlisted result cap. |

V0 freehire behavior: always sends `work_mode=remote` and `source_type=ats`; makes one request
with `limit = min(100, limit * 3)` to leave room for local filtering; surfaces
`meta.ignored_params` and rate-limit headers as warnings/metadata; never calls
`/api/v1/go/`, `/data/jobs/*`, or scrapes HTML.

## Outputs

All output paths are local and gitignored; do not commit them.

- `out/shortlist.json` — normalized jobs (rank, flags, provenance, caveats) plus excluded
  jobs, duplicates, criteria, query metadata, source metadata, rate-limit info, warnings.
- `out/shortlist.md` — human-readable table with caveats, warnings, excluded reasons, and
  verification checklist.
- `out/draft-<id>.md` — review-only application draft packet: job summary, source links,
  criteria match, provided vs `MISSING — user input required` profile fields, and explicit
  non-actions. No answers are invented.
- `out/tracker.jsonl` — append-only local event log (`search`, `draft_preview`, status).
  Contains no secrets; keep local.

## Validation flags (examples)

`age_unknown`, `age_exceeds_limit`, `age_weak`, `fake_freshness`, `remote_weak`,
`remote_unknown`, `non_remote`, `source_not_ats`, `source_excluded`, `aggregator_redirect`,
`link_unknown`, `duplicate_of`, `title_excluded`, `title_not_matched`, `skill_missing`,
`seniority_mismatch`, `seniority_unknown`, `agency_excluded`, `location_mismatch`,
`location_unknown`, `closed`, `limit_exceeded`.

## Repository layout

```text
README.md
AGENTS.md                # repo rules for coding agents
docs/
  CONTEXT.md             # condensed context + links to research snapshots
  architecture.md        # layers, data flow, seams
  live-smoke.md          # manual/opt-in live read-only smoke instructions
  research/              # copied research notes (evidence snapshot)
examples/                # synthetic criteria/profile examples (no PII)
spec/SPEC-v0.md          # V0 scope, interfaces, acceptance criteria
tasks/plan.md            # ordered tasks for the implementation thread
src/remote_jobs_agent/
  models.py              # typed Job/Criteria/FetchResult/Flag models
  criteria.py            # criteria.json v1 loader/validator
  sources/               # read-only freehire + zeroghostjobs adapters
  pipeline.py            # deterministic filter/dedupe/rank/flags
  report.py              # shortlist JSON/MD + draft packet renderer
  tracker.py             # append-only local JSONL tracker
  cli.py                 # CLI commands
tests/
  fixtures/              # synthetic source fixtures
  test_*.py              # offline unit/integration tests (+ opt-in live smoke)
.github/workflows/ci.yml # CI: pytest + ruff
pyproject.toml
```

## Safety and privacy

- `criteria.json`, `candidate_profile.json`, `profiles/`, `out/`, `data/`, CV/resume files,
  and `.env*` are gitignored. Never commit personal data or credentials.
- V0 has no submission path, no browser automation, no account creation, no CAPTCHA/OTP
  handling, no paid API calls, and no LLM calls.
- Always report sample sizes and caveats; never claim listings are verified open/remote or
  that the pipeline is risk-free. Verify every candidate at the ATS.

## Open user inputs (required before any application work)

- Criteria: roles/skills, seniority, remote definition, countries/timezones, salary, max age,
  exclusions (agency/hybrid), target volume.
- Profile/CV and answers to common application questions; consent/approval rules.
- Decision on freehire paid plan for original links (optional for V0 dry-run).
