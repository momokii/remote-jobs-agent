# SPEC — remote-jobs-agent V0 (dry-run)

**Status:** Implemented as V0 dry-run/read-only (T2–T7 complete, 2026-12-19); scope remains as
approved at bootstrap. No submission path exists. Real applications remain T8/blocked on user
inputs and explicit approval.
**Non-goal:** any real application submission; V0 is read-only/dry-run only.
**Related:** `docs/CONTEXT.md`, `docs/architecture.md`, `docs/research/*`, `tasks/plan.md`.

> **Current implementation note (2026-12-24):** V0 CLI behavior below remains
> implemented. The web app additionally accepts criteria v2 (strict ISO
> 3166-1/4217 validation), provides the local multi-account workbench, and has no
> submission path. The source adapters map `max_age_days` to `open_within_days`
> and never call freehire `/api/v1/go/` or paid `/data/jobs/*`.

## 1. Objective

Build a deterministic Python CLI/library that helps find remote jobs matching user-provided
criteria and prepares application-review artifacts, using only approved read-only sources.

V0 must:

1. Fetch normalized job records from:
   - **freehire public API** (`GET https://freehire.me/api/v1/jobs/search`) with safe filters
     (`work_mode=remote`, `source_type=ats`, posted/open window, regions/countries/skills where
     supported), respecting rate limit headers and identifying the client.
   - **zeroghostjobs** `jobs.json` (GitHub raw) as a direct-ATS watchlist.
   - Local fixture files for deterministic tests (no network by default).
2. Load and validate explicit criteria from `criteria.json`.
3. Filter/dedupe/rank deterministically; annotate confidence/caveats instead of pretending all
   listings are verified.
4. Produce (a) JSON/Markdown shortlist, (b) application draft packet for user review, and
   (c) append-only local tracker JSONL. No submission, no browser automation, no account handling.

## 2. Users and user stories

- **User:** job seeker who provides criteria and later reviews/prepares applications.
- US-01: I can validate my criteria file and see errors clearly.
- US-02: I can fetch remote jobs from freehire via public API without a token.
- US-03: I can read zeroghostjobs `jobs.json` and see direct ATS links.
- US-04: I can filter jobs by title/skills/location/age and exclude unwanted roles/agencies.
- US-05: I can see deduplicated results with provenance and warning flags.
- US-06: I can get a draft packet per selected job for review; nothing is submitted.
- US-07: I can track draft status locally without committing PII.
- US-08: Tests run fully offline with fixtures.

## 3. Criteria schema (JSON, version 1)

File is user-local (`criteria.json` or `profiles/criteria.json`, gitignored). Example shape:

```json
{
  "version": 1,
  "titles_any": ["backend", "software engineer", "platform engineer"],
  "titles_exclude": ["intern", "sales", "recruiter"],
  "skills_any": ["python", "go", "kubernetes"],
  "skills_all": [],
  "seniority": ["mid", "senior"],
  "remote": {
    "worldwide_only": false,
    "countries": ["ID"],
    "regions": ["apac"]
  },
  "max_age_days": 7,
  "exclude_sources": ["aggregator", "social"],
  "exclude_agencies": true,
  "limit": 20
}
```

Validation rules:

- `version` must be `1` in the V0 schema; the current implementation also accepts
  `version: 2` (see `SPEC-profiles.md` / `SPEC-followup-hardening.md`). Unknown
  top-level keys fail validation with an explicit error, never silently ignored.
- Lists accept missing/empty; at least one positive criterion is recommended but not mandatory
  (warn if empty).
- `max_age_days` integer >= 0; `limit` integer 1–100.
- No free-text criteria are executed as code/queries; only parameterized API filters.

V0 freehire mapping (non-exhaustive; new thread verifies docs against live API):
- `work_mode=remote`, `source_type=ats` always for remote source filtering (unless a future
  explicit config chooses otherwise).
- `posted_within_days`/`open_within_days` from `max_age_days` (prefer `open_within_days` to
  avoid source-restated freshness, or send both and document).
- `regions`, `countries`, `skills`, `seniority` only when non-empty.
- Local post-filter remains authoritative for title/keyword rules and exclusions.

## 4. Domain model (minimum fields)

`Job`:
- `id` (stable local hash or source ID), `source`, `source_id`
- `title`, `company`, `location`, `remote_flag` (source-provided if any)
- `posted_at` (nullable ISO date/time), `age_days` (nullable int)
- `url` (original if provided), `apply_url`, `link_kind` (`direct_ats`, `aggregator_redirect`, `unknown`)
- `source_type` (e.g. `ats`, `aggregator`, `company`, `social`, `unknown`)
- `skills` (list), `seniority` (nullable), `salary` (nullable/structured if available)
- `provenance` (raw source subset necessary for audit; no secrets)

`Flag` / validation annotations:
- `age_unknown`, `age_exceeds_limit`, `remote_weak`, `remote_unknown`, `source_not_ats`,
  `aggregator_redirect`, `duplicate_of`, `title_excluded`, `skill_missing` etc.

## 5. Source adapters

### 5.1 Freehire (`sources/freehire.py`)

- Base URL configurable; default `https://freehire.me/api/v1`.
- Public endpoints only: `/jobs/search` (and optional `/agent/jobs/search` if needed for full
  description; verify docs/fixtures before enabling). Never call `/data/jobs/*` in V0 (paid) and
  never fetch `/api/v1/go/` redirects.
- Identify client in `User-Agent` (e.g. `remote-jobs-agent/0.1`).
- Send only documented filter params; check `meta.ignored_params` and surface them as warnings.
- Respect `X-RateLimit-*`/`Retry-After`; stop/backoff on 429; no aggressive parallel crawling.
- Record `apply_url` as `aggregator_redirect` (public API behavior) and never imply direct link;
  capture `url`/`source_url` only if present (e.g. allowed sources) without fabricating.

### 5.2 Zeroghostjobs (`sources/zeroghostjobs.py`)

- Read from configured raw URL or local path:
  `https://raw.githubusercontent.com/zeroghostjobs/daily-remote-tech-jobs/main/jobs.json`.
- Parse top-level `jobs` list and metadata (`updated_at`, `total_matched`, `max_age_days`).
- Map `apply_url` to direct ATS; verify host is an allowed ATS domain or mark `unknown` if not.
- Preserve caveats: source `age_days` may be based on updated_at (Greenhouse); remote flag may
  include Hybrid; local validation must flag weak/unknown remote unless location/title supports it.

### 5.3 Fixture-first rule

All tests default to local fixtures shaped like real responses; live HTTP smoke is optional and
explicitly enabled, read-only, bounded, and never in CI.

## 6. CLI surface (V0 target)

Names may be refined in implementation, but must preserve dry-run behavior:

```text
remote-jobs-agent validate-criteria --criteria criteria.json
remote-jobs-agent search --criteria criteria.json --source freehire --out out/
remote-jobs-agent search --criteria criteria.json --source zeroghostjobs --out out/
remote-jobs-agent preview-draft --job-id <id> --out out/   # draft only, no submit
```

Outputs:
- `out/shortlist.json` — normalized candidates + flags + provenance + query metadata.
- `out/shortlist.md` — human-readable table with caveats and sources.
- `out/draft-<id>.md` — application review packet (job summary, source link, criteria match,
  missing user inputs; no fabricated answers).
- `out/tracker.jsonl` — append-only local status log (draft/preview/skipped/etc.).

Personal files (`criteria.json`, profile/CV, out data) are gitignored; fixtures synthetic.

## 7. Safety, privacy, and legal constraints

- No submit, no account creation, no CAPTCHA/OTP bypass, no email to employers, no forged answers.
- Never commit `.env`, API keys, CV, profile, application data, or logs; keep user data local.
- Respect freehire robots (`/api/v1/go/` disallowed), API terms/rate limits; no HTML scraping.
- Do not claim listings are open/remote-valid; surface source, timestamps, and verification
  flags; user must verify at ATS.
- Future application phase requires explicit user approval, approved personal data storage, and
  legal/ToS review; out of V0 scope.

## 8. Acceptance criteria for V0

1. `uv sync --locked && uv run pytest` passes with **0 network calls** (tests use fixtures).
2. `uv run ruff check .` passes.
3. Criteria validation rejects malformed files with clear messages and supports the schema above.
4. Freehire adapter parses fixture into `Job`s, preserves provenance/aggregator-redirect flag,
   handles rate-limit/error responses without crashing (tested with fixtures).
5. Zeroghostjobs adapter parses `jobs.json`, marks direct ATS links, preserves caveats.
6. Filter/dedupe/rank are deterministic (same input → same output order/IDs); unit-tested.
7. `search` CLI writes shortlist JSON/MD and tracker JSONL; no network in tests; `--offline`
   or fixture injection available; output contains source caveats.
8. Draft packet generation works from a synthetic profile; never submits or invents answers.
9. README/AGENTS/spec/tasks updated; no secrets/PII in `git status`/diff.

## 9. Explicitly out of scope for V0

- Browser automation, form filling, submission, ATS account creation, CAPTCHA handling.
- Paid freehire API/Data plan, original-link retrieval, self-hosting freehire.
- LLM filtering/ranking, UI, notification service, scheduling daemon.
- Live application of any kind.

## 10. Open questions for user (blocking only future application phase)

1. What are the target roles/skills/seniority/remote definition/countries/timezone/salary/max age?
2. Which profile/CV/answer data may be stored locally and used for drafts?
3. Approval workflow for any future form submission (review format, who clicks submit)?
4. Is a freehire API plan needed for original employer links or is redirect-based review fine?
5. Which ATS platforms/domains should be allowed or excluded?
