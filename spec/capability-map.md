# Capability Map: remote-jobs-agent Web App (multi-account, multi-profile)

**Status:** Implemented (2026-12-24). V0 dry-run CLI + local-first web app v1 with
all nine module specs, plus implemented delta specs `spec/SPEC-ui-flow-clarity.md`
(V1.1), `spec/SPEC-ui-polish.md` (V1.2), and `spec/SPEC-followup-hardening.md`
(V1.3), `spec/SPEC-readiness-hardening-v1.4.md` (V1.4), and `spec/SPEC-readiness-hardening-v1.5.md` (V1.5). There is **no submission/V2 path**.
**Basis:** user decisions 2026-12-19 (`docs/plans/web-app-design-engineering-plan-2026-12-19.md`),
V0 dry-run core (`spec/SPEC-v0.md`), source research (`docs/research/remote-jobs-web-app-e2e-2026-12-19.md`),
and current verification (260 passed + 2 skipped offline tests; browser/axe audits 0 violations).

**Scope:** local-first web app, multi-account (`Account → many Profiles`), bilingual
EN/ID, manual/scheduled scans from approved free sources, optional OpenCode Go agent
pinned to `deepseek-v4.1-flash`, review-only drafts (no submit/ATS account/CAPTCHA
bypass/paid API).

| Module id | Responsibility | Depends on |
|---|---|---|
| `foundation` | FastAPI + Uvicorn + Jinja2 + minimal JS app runtime (no HTMX/Node/CDN), `Settings` env config, SQLite migration runner (10 ordered migrations), security headers/CSP/body cap, i18n `en`/`id` with parity, design tokens/CSS primitives, base shell/partials/macros, pagination/error/form helpers, CLI `web`/`maintenance` | — |
| `identity` | Accounts, invites/roles owner/member, Argon2id passwords, server-side sessions/pre-auth, CSRF/Origin/Host checks, login rate limit, `account_id` isolation (cross-account 404), security events | `foundation` |
| `vault` | AES-256-GCM encryption at rest for sensitive fields/files/caches/outbox/configs, wrapped per-account keys via `.master.key` or `RJA_DATA_KEY`, secret lookup, rotation, no secret export | `foundation` |
| `profiles` | Profile CRUD/archive/delete per account; encrypted identity/contact/answer bank/CV (PDF/DOCX/TXT ≤5 MiB); criteria v1/v2 with strict ISO 3166-1/4217 validation, region/source checkbox groups, check-answers summary; LLM opt-in/budgets; schedule/delivery settings; demo seed | `foundation`, `identity`, `vault` |
| `llm-agent` | OpenCode Go provider pinned `deepseek-v4.1-flash` (`x-opencode-session`), structured query planner, advisory match explanations/ranking, review-only draft suggestions, strict schemas/denylist/prompt-injection guards, budget/account-scoped cache/usage, deterministic fallback | `foundation`, `vault`, `profiles` |
| `sources-scan` | Source registry + allowlist/SSRF/timeout/size guard; freehire public `/jobs/search` + zeroghostjobs `jobs.json`; rate limiter/cache/coalescing/request budget; shared fetch + per-profile pipeline v2; scan runs/matches/routes | `foundation`, `profiles`, `llm-agent` |
| `review-tracker` | Home dashboard lanes, paginated/filterable/URL-synced inbox, evidence sheet (flags/caveats/provenance/link honesty), mobile back-to-results, review-only draft packets (deterministic/AI-labelled), append-only tracker with explicit user-reported applied | `foundation`, `vault`, `profiles`, `sources-scan`, `llm-agent` |
| `scheduler-delivery` | Per-profile manual/interval/daily/weekly schedules with IANA timezone, worker thread + DB lock, in-app digests (structured localized view + collapsed raw text), optional SMTP/webhook outbox with encrypted secrets, HMAC/idempotency/retries/backoff, settings/test routes | `foundation`, `vault`, `profiles`, `sources-scan`, `review-tracker` |
| `privacy-data` | Data Inventory scopes, consent status/history/withdrawal, retention bounds/cleanup, password-reauthenticated export ZIP (excludes secrets/caches/other accounts, ≤100 MiB) and account delete, log redaction, safe error pages | `foundation`, `identity`, `vault`, `profiles`, `llm-agent`, `sources-scan`, `review-tracker`, `scheduler-delivery` |

## Build order (as implemented)

```text
foundation
  ├── identity ──┐
  └── vault ─────┴──► profiles ──► llm-agent ──► sources-scan ──► review-tracker ──► scheduler-delivery
                                                                                              │
                                                                                              ▼
                                                                                        privacy-data
```

- After `foundation`, `identity` and `vault` are independent.
- `profiles` consumes both for ownership/isolation + encryption.
- `llm-agent` is built before `sources-scan` so scan can optionally call planner/explainer
  with deterministic fallback when LLM is off/unavailable.
- `privacy-data` integrates inventory/export/delete/retention across all modules.
- No dependency cycles; interfaces are frozen by module specs before implementation.

## Module and delta specs

- `spec/SPEC-foundation.md`
- `spec/SPEC-identity.md`
- `spec/SPEC-vault.md`
- `spec/SPEC-profiles.md`
- `spec/SPEC-llm-agent.md`
- `spec/SPEC-sources-scan.md`
- `spec/SPEC-review-tracker.md`
- `spec/SPEC-scheduler-delivery.md`
- `spec/SPEC-privacy-data.md`
- Implemented deltas: `spec/SPEC-ui-flow-clarity.md` (V1.1), `spec/SPEC-ui-polish.md`
  (V1.2), `spec/SPEC-followup-hardening.md` (V1.3), `spec/SPEC-readiness-hardening-v1.4.md` (V1.4), `spec/SPEC-readiness-hardening-v1.5.md` (V1.5).

## Boundary & interface notes

- All data modules take `account_id` from the session; cross-account access returns
  404 and isolation is covered by tests.
- Sensitive data/resumes/caches/drafts/outbox/configs go through `vault`; provider,
  SMTP, webhook, and API secrets never appear in git/export/logs.
- Every state-changing route requires CSRF + same-origin checks; there is no
  submit/apply endpoint; outbound sources are allowlisted HTTPS read-only.
- `llm-agent` only accepts `deepseek-v4.1-flash`; outputs are schema-validated; the
  deterministic pipeline remains authoritative.
- `review-tracker`/`scheduler-delivery`/`privacy-data` reuse `foundation` primitives
  for i18n, pagination, error/empty states, and security headers.

## Current state vs deferred work

**Implemented:** V0 dry-run CLI, web app v1 modules, UI flow clarity, plain-language
EN/ID polish, validation/accessibility/mobile/digest polish, ISO hardening, typed
profile deletion, safe error pages, Waypoint/PWA branding, offline tests + CI, and
local TLS transport smoke script.

**Deferred/blocked:** real application submission (V2/T8; explicit approval + real
criteria/profile/consent + separate HITL design required), paid freehire original
links, additional public ATS adapters, hosted multi-user, SMTP invite/password
reset, async scan progress, multi-worker scheduler, push/SMS channels. Human
usability/screen-reader/native Indonesian review and live external delivery tests
remain manual follow-ups.
