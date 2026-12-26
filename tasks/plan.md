# Tasks / Implementation Plan — remote-jobs-agent

**Status (2026-12-24):** T1–T7 (V0 dry-run CLI), Web App v1
(`spec/SPEC-foundation.md` … `spec/SPEC-privacy-data.md`), UI flow clarity delta
(`spec/SPEC-ui-flow-clarity.md`), UI polish delta (`spec/SPEC-ui-polish.md`), and
follow-up hardening delta (`spec/SPEC-followup-hardening.md`) are implemented.
**T8/V2 real application submission remains blocked/future** pending explicit user
approval + real criteria/profile/consent + separate design/legal review.
**Scope:** read-only/dry-run V0 + local-first multi-account web app; no submissions.
**Verified (latest):** `uv sync --locked`, `uv run ruff check .`, `uv run pytest`
(263 passed, 2 skipped offline; live smoke opt-in skipped by default),
`uv run remote-jobs-agent --help`, local TLS smoke script PASS, headless
Chromium/axe audits 0 violations, service `/healthz` OK. Documentation map:
`docs/README.md`; current guides: `README.md`, `docs/CONTEXT.md`,
`docs/architecture.md`, `docs/user-flow.md`, `docs/operations.md`.

## T1 — Repo scaffold (DONE in initial commit)

- [x] Git repo, README, AGENTS.md, CONTEXT, architecture, SPEC-v0, research snapshots
- [x] Python 3.12 + uv project metadata, package stub, pytest/ruff config, CI workflow (`.github/workflows/ci.yml`: uv sync --locked, ruff, pytest)
- [x] `.gitignore` blocks secrets/PII/data; synthetic tests only
- Acceptance: `uv sync --locked && uv run pytest && uv run ruff check .` passes locally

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

## UI polish & non-technical validation (2026-12-24 DONE)

Spec: `spec/SPEC-ui-polish.md`; research:
`docs/research/ui-polish-validation-i18n-2026-12-24.md`; audit:
`docs/audits/ui-polish-audit-2026-12-24.md`.

- [x] All POST forms `novalidate`; linked error summary + field-level errors
  (`aria-invalid`/`aria-describedby`), auto-open `<details>`, preserved
  non-secret values, localized EN/ID messages
- [x] Country/region datalist/suggestions, currency select + custom value,
  bilingual placeholders, mobile Back-to-results preserving filters
- [x] Structured localized digest stats/matches/warnings with raw text version
  collapsed; shared `DigestMatch`/`DigestDetail`; warning fallback localized
- [x] Auth/account/login/privacy/delivery/dossier/profile field wiring; shared
  `web/form_errors.py` + `partials/form_macros.html`; 404/error raw-detail safety
- [x] Indonesian plain-language consistency pass; browser/axe audit 0 violations

## Follow-up hardening (2026-12-24 DONE)

Spec: `spec/SPEC-followup-hardening.md`; research:
`docs/research/ui-polish-validation-i18n-2026-12-24.md`; audit:
`docs/audits/ui-polish-audit-2026-12-24.md`.

- [x] Strict ISO 3166-1 alpha-2 (249) and current ISO 4217 List One filtered
  currency set (164) validation in criteria v1/v2, import, and source query
  validation; localized errors + linked import errors
- [x] All 10 regions + 5 excluded source types as localized checkbox groups;
  "Your preferences at a glance" summary with labelled Change links that open
  and focus collapsed targets
- [x] Server-side typed `DELETE` profile confirmation (exact match; field error
  preserved on mismatch; no JS-only guard); error pages hide unknown raw detail
  in HTML/JSON and resolve locale correctly
- [x] Review fixes: current SIX ISO list, JSON/import localization, typed
  `Translator`, exact-confirmation test, focusable targets/aria labels, 210
  passed + 2 skipped, browser/axe 0 violations

## Docs & repository publication (2026-12-24 DONE)

- [x] README rewritten as full end-to-end guide; `docs/README.md` index
  separates current guides from dated historical research/plans/audits
- [x] `CONTEXT.md`, `architecture.md`, `operations.md` (host-private values
  replaced with placeholders), `brand.md`, `live-smoke.md`, `user-flow.md`,
  `capability-map.md`, and module specs aligned to implemented code/tests
- [x] Historical dated notes marked as snapshots; task plan updated; CI workflow
  pinned and documented
- [x] New GitHub repository created and `main` pushed (see repo origin; deployment
  env/secrets remain outside git)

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


## Pre-UAT readiness hardening (2026-12-26 DONE)

Research: `docs/research/readiness-review-2026-12-24.md`; verification:
`docs/audits/readiness-verification-2026-12-26.md`.

- [x] B1 retention cleanup now prunes old `profile_matches`/`scan_fetches` and
      `scan_runs` without retained digests/outbox (cascade), removes unreferenced
      jobs, and keeps digest-linked run metadata until digest expiry; fake-clock
      tests assert scan tables/run cleanup.
- [x] B2 live `FreehireSource`/`ZeroghostjobsSource` default to the allowlisted
      SSRF/size-capped transport (covers web, CLI, live smoke); `http_get` caps
      HTTP error bodies; delivery public-host guard rejects empty resolver results.
- [x] B3 scheduler skips disabled accounts and clears their next_run; global lock
      TTL raised to 60 minutes and renewed before each due scan (single worker);
      regression tests added.
- [x] B4 operations runbook handles optional env files, fresh-directory restore,
      SQLite backup API, decrypt verification; new CLI
      `rotate-master-key --data-dir --new-key-file` re-wraps keys, persists
      `.master.key` atomically, verifies; file-key rotation test passes.
- [x] Health check verifies DB + vault key check (503 on failure); `.gitignore`
      hardened for backups/keys/db files; CI runs offline TLS transport smoke.
- [x] Fresh verification: ruff clean; 234 passed + 2 skipped; opt-in live source
      smoke (2 tests) passed; local TLS smoke PASS; isolated backup/restore drill
      decrypted profile data and rejected tampering; deployed login axe 0 and EN/ID
      switch verified. Residual manual checks listed in the audit.


## V1.4 readiness hardening & auth error UX (2026-12-26 DONE)

Spec: `spec/SPEC-readiness-hardening-v1.4.md`; research:
`docs/research/remaining-work-review-2026-12-26.md`,
`docs/research/login-error-and-hardening-2026-12-26.md`; audit:
`docs/audits/readiness-hardening-v1.4-2026-12-26.md`.

- [x] Compact centered auth panels/alerts (login error no longer oversized;
      axe 0 on login-error state; 460px panel, 16px alert title, 8px/12px padding).
- [x] Stream-enforced 6 MiB body ceiling via ASGI BodySizeLimitMiddleware
      (chunked/oversized/missing-length tests + security headers on 413).
- [x] DB-backed per-account/action re-auth throttles for export, delete-account,
      password change (localized 429/field errors/Retry-After; cleanup on account
      delete) + dummy Argon2 verification for unknown/disabled login emails.
- [x] Account key/secret deletion atomic with account row; filesystem cleanup
      failures logged; orphan resume cleanup test; RateLimiter lock-protected;
      per-account scan lease, stale running-run recovery, failed-run finalization.
- [x] LLM per-run/action budgets for plan/explain/draft with fake-provider skip
      tests.
- [x] Smoke script temp cleanup; sanitized systemd example with optional
      `EnvironmentFile=-`; host unit mode 600 + optional env + MemoryMax;
      Actions pinned to Node24 SHAs; docs/specs/audit updated.
- [x] Fresh verification: ruff clean; 234 passed + 2 skipped; browser/axe clean.


## V1.5 readiness completion (2026-12-26 DONE)

Spec: `spec/SPEC-readiness-hardening-v1.5.md`; audit:
`docs/audits/readiness-completion-v1.5-2026-12-26.md`; prior independent review:
`docs/research/remaining-work-review-2026-12-26.md` (historical snapshot).

- [x] DNS pinning for sources, SMTP/SMTP_SSL, and webhooks (resolve/validate once,
      connect validated IP, preserve Host/SNI/cert verification; resolver-switch tests;
      no redirects; live TLS smoke passes).
- [x] CSRF fallback checks (Origin/Referer/Sec-Fetch-Site; null/cross-site rejection),
      `RJA_TRUSTED_PROXIES` IP/CIDR validation and trusted-proxy-only forwarded HTTPS
      for cookies/HSTS/body middleware; session idle/absolute expiry, logout/password
      change revocation, disabled-account and cross-account route matrix tests.
- [x] Migration SQL splitter handles quotes/comments/triggers; newer-schema rejection;
      009→current upgrade test preserving app data; PDF header/EOF + DOCX ZIP member/
      encryption/path/uncompressed-cap validation tests.
- [x] Retention orphan sweep for `account_keys`/`account_secrets`/account dirs
      (symlink-safe, logged, idempotent); healthz DB/vault 503 tests; maintenance
      `--once` single-pass semantics clarified + log redaction.
- [x] Backup/restore drill script/tests (SQLite online backup, fresh restore,
      decrypt, tamper detection, cleanup); operations split key/archive procedure
      and drill command documented.
- [x] Supply chain/CI: pytest upgraded to 9.x for PYSEC-2026-1845; pip-audit and
      secret scan added to dev/CI; Dependabot config; Node24 setup-node pin; browser
      fixture server + Playwright/axe harness (`tools/browser-audit/`, lockfile,
      committed CI job); README docs env `RJA_TRUSTED_PROXIES`; docs/specs aligned.
- [x] Fresh verification: ruff clean; 261 passed + 2 skipped; live source smoke;
      TLS smoke PASS; secret scan PASS; pip-audit clean; npm ci/audit clean;
      browser/axe 0 violations; backup drill tests pass; service healthz OK.

Remaining manual/external: real external SMTP/webhook/TLS, live OpenCode review,
human usability/screen reader/native Indonesian/browser-device matrix, host
backup/key-loss drill with real data, host-specific systemd sandboxing where
supported, and owner license/history decision. Deferred product scope unchanged.


## Repository history sanitization & host hardening (2026-12-26 DONE)

Audit: `docs/audits/history-and-host-hardening-2026-12-26.md`.

- [x] Found old `docs/operations.md` blobs in history (host checkout path/username and
      Tailscale address) despite current-tree sanitization; rewrote all 84 main commits
      with literal placeholders via `git-filter-repo`; current tree hash preserved.
- [x] Removed local stale refs/T3 checkpoints, expired reflogs, ran aggressive GC;
      scanned all rewritten commits and 1,712 objects -> 0 sensitive matches; fsck clean.
- [x] Closed Dependabot PRs, deleted remote branches, force-pushed clean main; added
      `scripts/secret_scan.py --history` + CI fetch-depth 0 guard; test added.
- [x] Hardened host systemd user unit with supported user-manager directives
      (`ProtectSystem=strict`, `ProtectHome=read-only`, ReadWritePaths, Restrict*/
      LockPersonality); omitted `PrivateDevices`/ProtectKernel* rejected with
      `218/CAPABILITIES`; service active and `/healthz` OK.
- [x] Fresh verification: ruff clean; 261 passed + 2 skipped; docs consistency; history
      scan PASS; working-tree scan PASS.
- [x] Final GitHub remote cache/PR purge: deleted and recreated the private
      repository with `delete_repo` authorization, pushed sanitized `main` only;
      old SHA/PR refs return 404/422; fresh clone scan 0 matches; old Dependabot PRs
      removed with repository recreation.

Residual: real external/manual UAT items unchanged. Publication: MIT License added
(2026-12-26); public GitHub repository recreated from sanitized history.


## Public docs, diagrams & browser E2E (2026-12-26 DONE)

Research: `docs/research/readme-e2e-docs-review-2026-12-26.md`; audit:
`docs/audits/public-docs-and-e2e-audit-2026-12-26.md`.

- [x] Real-browser E2E added: `scripts/browser_fixture_server.py --empty` starts from
      zero accounts; `tools/browser-audit/e2e.mjs` covers setup owner, profile,
      criteria, identity, PDF upload, fixture scan, inbox/evidence/save, draft +
      Markdown download, tracker, digest, password-reauthenticated ZIP export,
      EN/ID locale switch, logout, wrong-password alert, correct login; runs in CI
      `browser-audit` job after axe audit.
- [x] README made public-ready: CI/MIT badges + repo/docs/contributing/security
      links, Mermaid architecture + E2E flow diagrams, expanded E2E narrative and
      test matrix, accurate browser-audit scope vs dated audits, updated layout and
      verification/release-gate commands, consolidated status/license/public notes.
- [x] Added `CONTRIBUTING.md` and `SECURITY.md`; linked from README/docs index;
      documented public repo safety/privacy/reporting boundaries.
- [x] `docs/live-smoke.md` documents browser audit + fresh first-run browser E2E;
      `docs/operations.md`, `docs/CONTEXT.md`, `docs/architecture.md`, `AGENTS.md`,
      `docs/README.md`, `spec/capability-map.md` refreshed.
- [x] Docs consistency test checks README diagrams/E2E/public files; fresh
      verification (offline suite 263 passed + 2 skipped, docs consistency, browser
      E2E, axe audit, TLS smoke, secret scans, pip-audit, CI).
