# AGENTS.md — remote-jobs-agent

Read these first, in order, before editing:

1. `README.md` (full setup, E2E flow, configuration, testing)
2. `docs/CONTEXT.md` (current context/status)
3. `docs/README.md` (documentation map: current guides vs dated historical snapshots)
4. `docs/architecture.md` (current seams/routes/data/security boundaries)
5. `docs/user-flow.md` (end-to-end flow, statuses, flag dictionary)
6. `spec/SPEC-v0.md` and `spec/SPEC-*.md` (module + delta specs: UI clarity, UI polish, follow-up hardening, readiness hardening V1.4, readiness completion V1.5)
7. `tasks/plan.md` (completed slices, blocked work)
8. `docs/research/remote-jobs-application-source-2026-12-19.md` and `docs/research/remote-jobs-pipeline-readiness-2026-12-19.md` (dated source/readiness snapshots)

## Non-negotiable rules

- **No application submission (V0/V1).** Never submit forms, create ATS accounts, bypass CAPTCHA/OTP,
  or send emails to employers. The pipeline/app may only search, normalize, filter, validate,
  and produce review-only drafts and local records for the user.
- **User approval is mandatory** before any future submit action. Never invent answers, work
  authorization, salary expectations, or legal attestations.
- **No PII or secrets in git (including docs).** Never commit `.env`, CV/resume, contact
  details, application data, API keys, cookies, or host-private deployment paths/IPs.
  Keep local user data in gitignored `profiles/` or `data/`; use placeholders in docs.
- **Respect source terms/robots.** Use freehire only through its documented public JSON API.
  Never crawl `freehire.me/api/v1/go/` (disallowed in robots.txt) or scrape HTML. Keep requests
  within documented limits (300 req/60s guest) and identify the project in User-Agent.
- **Freehire public API limitations:** only `GET /api/v1/jobs/search`; `apply_url` is a
  `freehire.me` redirect, original employer `url`/`source_url` requires a paid plan. Never call
  `/api/v1/go/`, paid `/data/jobs/*`, or scrape HTML; filter `source_type=ats`,
  `work_mode=remote`; never claim every listing is remote/valid. Default limiter 60 req/min
  (`RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE`, clamped 1–300; guest cap 300/60s).
- **Zeroghostjobs is a pilot watchlist:** validate remote status (`isRemote` can be true for
  Hybrid on Ashby) and freshness (`updated_at` issue on Greenhouse); never treat it as sole truth.
- **No zero-risk claims.** Always report sample sizes, caveats, and what was not verified.

## Engineering conventions

- Python 3.12, `uv`, package under `src/remote_jobs_agent/`; keep runtime dependencies minimal
  (stdlib first; add a dependency only with a concrete reason).
- Use TDD where practical: failing fixture-based test → implementation → green → refactor.
- Default tests must not call the network. Mark live read-only smoke tests with an explicit
  opt-in env var and keep them out of default CI.
- Format/lint with `ruff`; run `uv run pytest` and `uv run ruff check .` before claiming done.
- Keep functions/modules focused; typed public functions; deterministic filtering; source
  adapters must be replaceable behind small interfaces.
- Use conventional commits (`feat:`, `fix:`, `test:`, `docs:`, `chore:`); do not commit secrets
  or generated PII data; update `tasks/plan.md` statuses as you complete tasks.
- Keep documentation in sync with code: update `README.md`, `docs/CONTEXT.md`,
  `docs/architecture.md`, `docs/user-flow.md`, `docs/operations.md`, specs/`tasks/plan.md` when
  behavior/commands/interfaces change; keep dated research/plans/audits as historical
  snapshots (banner/index) and never present them as current contracts.
- Validate criteria v1/v2 strictly: embedded ISO 3166-1 alpha-2 countries and ISO 4217
  currencies; regions/sources use the documented checkbox value sets. Profile deletion requires
  exact typed `DELETE` server-side; error responses must not expose unknown raw exception detail.

## Commands

```bash
uv sync --locked
uv run ruff check .
uv run pytest
uv run python scripts/live_transport_smoke.py   # optional local TLS smoke, no external network
uv run python scripts/secret_scan.py            # high-confidence secret/host leak scan
uv run python scripts/secret_scan.py --history  # scan all git history
uv run pip-audit --progress-spinner off         # dependency vulnerability audit
uv run python scripts/backup_restore_drill.py --data-dir <data-dir>  # file-key drill
# browser audit + fresh first-run E2E: see docs/live-smoke.md (Node dev deps only)
```

## Current phase (2026-12-26)

- V0 dry-run CLI + **local web app v1** are fully implemented: multi-account → many profiles,
  encrypted profile data/CV/drafts/caches/configs, strict ISO criteria v1/v2, free-source scan
  with allowlist/SSRF/rate limits/cache, optional OpenCode Go `deepseek-v4.1-flash` agent,
  inbox/evidence/review-only drafts/tracker, per-profile scheduler + in-app digests + optional
  SMTP/webhook delivery, Data & Privacy inventory/consent/export/delete/retention, bilingual
  EN/ID UI, Waypoint/PWA assets, server-side validation/accessibility/mobile polish, safe
  error pages and typed profile-delete confirmation, bounded body ceiling, re-auth
  throttles, scan leases/stale recovery, LLM per-run budgets, compact auth error UX,
  DNS-pinned sources/SMTP/webhooks, trusted-proxy/CSRF/session hardening, migration
  parser/upgrade guard, PDF/DOCX validation, orphan vault/dir sweep, backup/restore
  drill, pip-audit/secret scan/Dependabot, reproducible browser/axe CI; git history
  sanitized to remove pre-sanitization host path/IP; MIT License added and public
  repository recreated from clean history; host systemd unit hardened with supported
  user-manager directives; public README/docs refreshed with Mermaid diagrams, E2E
  matrix, CONTRIBUTING/SECURITY and committed browser E2E (audit.mjs + e2e.mjs).
- Specs implemented: `SPEC-v0.md`, the nine module specs, and deltas `SPEC-ui-flow-clarity.md`,
  `SPEC-ui-polish.md`, `SPEC-followup-hardening.md`, `SPEC-readiness-hardening-v1.4.md`,
  `SPEC-readiness-hardening-v1.5.md`.
- Baseline checks: `ruff` clean; `pytest` offline 263 passed + 2 skipped (live smoke opt-in);
  local TLS transport smoke PASS; browser/axe audits 0 violations (`docs/audits/`);
  secret scan/pip-audit clean; backup/restore drill PASS.
- Real application submission (V2/T8) remains blocked until explicit user approval +
  criteria/profile/consent + separate HITL/legal design. See `tasks/plan.md` and `README.md`.
- Explicitly deferred: browser form automation, submission, ATS account creation/CAPTCHA/OTP
  bypass, paid freehire original links, additional public ATS adapters, hosted multi-user,
  SMTP invite/password reset, async scan progress, multi-worker scheduler, push/SMS delivery.
