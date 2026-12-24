# Tasks / Implementation Plan — remote-jobs-agent V0

**Status:** T1–T7 (V0 dry-run CLI), Web App v1 (`spec/SPEC-foundation.md` …
`spec/SPEC-privacy-data.md`), and UI flow clarity delta
(`spec/SPEC-ui-flow-clarity.md`) done; T8/V2 real application submission
future/blocked.
**Scope:** dry-run/read-only V0 + local-first multi-account web app; no submissions.
**Verified:** `uv sync --locked`, `uv run pytest` (offline fixtures/fakes; live smoke skipped by
default), `uv run ruff check .`, `uv run remote-jobs-agent --help`, and web route E2E tests.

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

## Web App v1 — Local multi-account web workbench (DONE)

Specs: `spec/capability-map.md` + `spec/SPEC-foundation.md`, `SPEC-identity.md`, `SPEC-vault.md`,
`SPEC-profiles.md`, `SPEC-llm-agent.md`, `SPEC-sources-scan.md`, `SPEC-review-tracker.md`,
`SPEC-scheduler-delivery.md`, `SPEC-privacy-data.md`.

- [x] Foundation: FastAPI/Jinja2 app factory, SQLite migrations, security headers, bilingual
  `en`/`id` i18n, design tokens/CSS, pagination/partials, CLI `web` + `maintenance`
- [x] Identity: owner setup, invite/member roles, Argon2id, server-side sessions, CSRF/Origin,
  throttling, account isolation
- [x] Vault: AES-256-GCM field/file encryption, wrapped per-account keys, encrypted secret store,
  master-key rotation, tamper/wrong-context rejection
- [x] Profiles: Account → many profiles, encrypted profile data/CV, criteria v1/v2,
  schedule/delivery/LLM settings, synthetic `--demo` seed
- [x] LLM agent: OpenCode Go provider pinned `deepseek-v4.1-flash`, structured query planner,
  match insights, review-only draft suggestions, budget/cache/usage, schema/denylist guards
- [x] Sources-scan: freehire + zeroghostjobs allowlist/SSRF guard, rate limit/cache/coalescing,
  per-profile deterministic pipeline v2, run detail/routes
- [x] Review-tracker: dashboard, paginated/filterable inbox, evidence sheet, link-kind honesty,
  encrypted draft packets, append-only tracker, explicit applied-by-user status
- [x] Scheduler-delivery: per-profile cadence/timezone/DST, DB lock, in-app digests, optional
  SMTP/webhook outbox with HMAC/retries, settings routes
- [x] Privacy-data: Data Inventory UI/completeness, consent status/withdraw, re-auth export ZIP
  excluding secrets, cascading delete, retention cleanup, log redaction
- [x] Offline tests with fixtures/fake transports; web flow E2E tests; verification commands pass

## Web App v1.1 — UI flow clarity & flag explanations (DONE)

Spec: `spec/SPEC-ui-flow-clarity.md`; design plan:
`docs/plans/ui-flow-clarity-design-2026-12-20.md`; research:
`docs/research/ui-flow-clarity-2026-12-20.md`; user guide: `docs/user-flow.md`.

- [x] Research note on flow gaps and exact flag semantics (`age_weak`, `remote_weak`,
  `aggregator_redirect`, etc.) with primary repo/accessibility sources
- [x] Delta spec + Dispatch Desk design plan + complete user-flow/flag dictionary docs
- [x] `web/presentation.py`: flag presentation catalog (all `Flag` values + fallback),
  ordered 5-step review route, page flag collection, dashboard next-action selection
- [x] Flow rail rendered on dashboard/dossier/new/inbox/evidence/draft/scan/tracker with
  `aria-current="step"` and contextual hints
- [x] Inbox badge legend, evidence flag explanations, friendly match chips, evidence empty-state
  orientation, scan stats summary, tracker status guide, dashboard contextual next actions
- [x] Bilingual `en`/`id` copy parity; docs check tests; UI-flow integration tests
- [x] `uv run ruff check .` + `uv run pytest` green; no submission path or secrets added

## Brand & logo — Waypoint mark + tab icon (DONE)

Docs: `docs/brand.md`, research: `docs/research/logo-identity-2026-12-21.md`.

- [x] Original Waypoint mark: ink tile + mist route + ochre waypoint; palette from tokens
- [x] Header lockup beside wordmark (`alt=""`, accessible name from text)
- [x] Browser-tab assets: `favicon.svg`, multi-size `favicon.ico`, `favicon-32.png`,
  `apple-touch-icon.png`; wired in `base.html` with CSP-compatible self-hosted paths
- [x] Tests for links/lockup/SVG validity/palette/raster signatures/dimensions/serving
- [x] Docs updated (brand guide, README, architecture, foundation spec, this plan)

## UI/UX gap follow-ups (2026-12-21 DONE)

Research: `docs/research/remaining-gaps-2026-12-21.md`,
`docs/research/e2e-ui-ux-gap-audit-2026-12-21.md`; runbook: `docs/operations.md`.

- [x] Progressive evidence (technical/provenance/LLM details in `<details>`, status help, focus)
- [x] Criteria fieldset groups + translated LLM labels; draft missing-field labels localized
- [x] Inbox zero-match vs filtered-empty separation, unread marker, matches heading focus
- [x] Run detail summary/humanized status/warnings/rate-limit; tracker event labels
- [x] Delivery clarity copy in settings/digests/digest detail/dossier; actions 44px
- [x] Operations runbook (systemd/Tailscale TLS, backup-restore, logs, SMTP/webhook, updates)

## E2E audit P1/P2 follow-ups (2026-12-21 DONE)

Research: `docs/research/e2e-ui-ux-gap-audit-2026-12-21.md`.

- [x] Preserve inbox filters/page/query across evidence/job-detail/status flows (N1)
- [x] Preserve profile form input on validation errors + inline CriteriaError on create (N2)
- [x] Dossier AI configured/not-configured + usage status; docs env-only key path (N3)
- [x] Pending invite list, absolute URL, revoke + Active/Disabled account labels (N4)
- [x] Fix operations restore secret placement + `.gitignore` env defense (N5)
- [x] Scan busy live-region/button label feedback (N6); evidence salary/caveats/date/provenance residual (R1)
- [x] Focus rules for filters/job detail, retention min bounds + translated validation keys (N10/N11/N14)

## Final P2 polish (2026-12-21 DONE)

- [x] Mobile header unsticks <640px; nav/pagination/flow links 44px targets; anchor scroll margins
- [x] Dossier advanced exclusions in `<details>`; profile rename route/form; enable disabled members
- [x] Delivery settings prefill non-secret fields + preserve on error; Enabled/Disabled labels
- [x] Digest run links + page-level flag legend; consent grant/withdraw audit history UI
- [x] Scan error-code translations; system-font stack documented honestly; journald-only log inventory

## Final verification close-out (2026-12-23)

- [x] Real Chromium + axe-core audit (desktop/mobile): 0 violations after contrast fix; evidence recorded `docs/audits/browser-ui-audit-2026-12-23.md`
- [x] Local TLS transport smoke script (`scripts/live_transport_smoke.py`): SMTP STARTTLS + HTTPS webhook HMAC pass
- [x] Forwarded-HTTPS cookie/HSTS integration test (`X-Forwarded-Proto` + `RJA_COOKIE_SECURE`)
- [x] Optional PWA manifest + 192/512 full-bleed maskable icons + tests

## Non-technical UX/plain-language pass (2026-12-24 DONE)

Research: `docs/research/nontechnical-flow-ux-2026-12-23.md`.

- [x] Plain vocabulary across nav, flow rail, headings, statuses, actions, filters, flags;
      Indonesian naturalness pass; ATS defined via "company application page" wording
- [x] Auth language switch + persisted locale on setup/invite/owner creation
- [x] Dossier progressive disclosure + placeholders/examples + schedule mode fields +
      localized corrective criteria errors
- [x] Inbox simplified default filters, labeled direction, collapsed legend, why-matched,
      plain age wording
- [x] Evidence/draft/tracker next-step guidance, primary Open job page, neutral applied
      action, rendered draft HTML, collapsed tracker guide
- [x] Dashboard/run/digest/privacy/delivery plain summaries & progressive technical detail
- [x] Tests + browser/axe re-run clean (`docs/audits/browser-ui-audit-2026-12-23.md`)

## Final error/mobile follow-ups (2026-12-24 DONE)

- [x] Shared error summary partial with field links; field-level errors + aria wiring
- [x] Seniority/employment checkbox groups + repeated-form parsing; localized labels
- [x] Mobile evidence-before-pagination ordering + horizontal dossier nav
- [x] Browser/axe audit clean; tests updated
