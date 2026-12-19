# Tasks / Implementation Plan — remote-jobs-agent V0

**Status:** T1–T7 done (V0 dry-run/read-only implemented); T8 future/blocked.
**Scope:** dry-run/read-only V0 only (see `spec/SPEC-v0.md`). No submissions.
**Verified:** `uv sync --locked`, `uv run pytest` (offline fixtures; live smoke skipped by default),
`uv run ruff check .`, and `uv run remote-jobs-agent --help`.

## T1 — Repo scaffold (DONE in initial commit)

- [x] Git repo, README, AGENTS.md, CONTEXT, architecture, SPEC-v0, research snapshots
- [x] Python 3.12 + uv project metadata, package stub, pytest/ruff config, CI workflow
- [x] `.gitignore` blocks secrets/PII/data; synthetic tests only
- Acceptance: `uv sync && uv run pytest && uv run ruff check .` passes locally

## T2 — Data models + criteria validation (DONE)

- [x] Typed job model, criteria schema, validation errors, normalization helpers
- [x] Unit tests for valid/invalid criteria, missing keys, unknown keys, limits
- Acceptance: malformed criteria fail clearly; schema documented in README/spec; tests pass

## T3 — Freehire adapter (fixture-first) (DONE)

- [x] Request builder for `work_mode=remote`, `source_type=ats`, dates/geo/skills parameters
- [x] Parse `/jobs/search` response shape; preserve `meta`, `ignored_params`, rate-limit/error metadata
- [x] Map public `apply_url` to `aggregator_redirect`; never call `/api/v1/go/` or paid `/data/jobs/*`
- [x] Fixture tests (success, 429, malformed response, ignored params)
- Acceptance: deterministic adapter tests offline; no network in default tests

## T4 — Zeroghostjobs adapter (DONE)

- [x] Parse `jobs.json` metadata/jobs; map direct ATS hosts; identify Hybrid/weak remote caveats
- [x] Fixture from verified schema; handle malformed/missing fields
- Acceptance: all 82-style rows normalize; fixture tests offline

## T5 — Filter, dedupe, rank, and flags (DONE)

- [x] Deterministic criteria filtering (titles/skills/seniority/location/exclusions/age)
- [x] Dedupe key + duplicate provenance; rank order deterministic
- [x] Flags: age unknown/over limit, remote weak/unknown, source not ATS, redirect, duplicate
- Acceptance: well-covered unit tests with synthetic cases; no hidden network

## T6 — Dry-run reports, drafts, and tracker (DONE)

- [x] JSON + Markdown shortlist with source/caveat columns
- [x] Draft packet from synthetic profile; explicit missing-inputs list; no answers invented
- [x] Local append-only JSONL tracker; gitignored path; no PII in fixtures
- Acceptance: CLI dry-run generates outputs; tests assert no submit code paths

## T7 — CLI, docs, optional live smoke (DONE)

- [x] CLI commands per spec (`validate-criteria`, `search`, `preview-draft`)
- [x] Optional manual live read-only smoke doc/flag (not in CI) with rate-limit respect
- [x] Update README/status/plan; no secrets/PII check
- Acceptance: `uv run pytest`, `uv run ruff check .`; manual `--help`; live smoke opt-in only
- Notes: live smoke is opt-in via `REMOTE_JOBS_AGENT_LIVE_SMOKE=1` and documented in `docs/live-smoke.md`; `search --fixture`/`--offline` keep tests offline. Live HTTP smoke was not run as part of default verification.

## T8 — Future phase (BLOCKED — requires user inputs + approval)

- [ ] Collect user criteria + profile/CV; consent/storage policy
- [ ] Decide approved ATS platforms and human approval flow
- [ ] Browser-assisted draft/form preview only after approval; no CAPTCHA bypass
- [ ] Decide if paid freehire plan/API original links are needed
- Blocked on: user criteria/profile; approval design; ToS review
