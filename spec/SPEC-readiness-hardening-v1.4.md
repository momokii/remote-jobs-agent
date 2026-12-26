# Spec Delta: Readiness Hardening & Auth Error UX — V1.4

Status: implemented (2026-12-26; review-hardened)
Origin specs: `spec/SPEC-foundation.md`, `SPEC-identity.md`, `SPEC-privacy-data.md`,
`SPEC-scheduler-delivery.md`, `SPEC-llm-agent.md`, `SPEC-sources-scan.md`.
Research: `docs/research/remaining-work-review-2026-12-26.md`,
`docs/research/login-error-and-hardening-2026-12-26.md`.

## Objective

Close the feasible non-manual hardening items left after the pre-UAT readiness pass
and fix the user-visible auth error presentation (oversized error card on login).
No new product scope, no submission path, no new runtime dependency.

## New Behavior

1. **Compact auth errors and balanced auth layout.**
   - Login/setup/invite panels are centered (`auth-panel`, max-width 460px).
   - Auth alerts use a compact variant: reduced padding (8px 12px), title 16px,
     concise spacing; urgent error semantics (`role="alert"`, aria wiring) and
     localization remain unchanged. A single generic credentials error stays a
     compact alert rather than a full-width oversized card.
   - Layout/axe verified at desktop and 390px mobile.
2. **Bounded body ceiling (chunked-safe).**
   - Request bodies are buffered up to 6 MiB by ASGI middleware before route parsing;
     missing/chunked `Content-Length` cannot bypass the ceiling. Oversized requests get
     `413` (JSON for `/api`/JSON accept, plain text otherwise) with security headers
     (including HSTS when HTTPS/`cookie_secure`).
   - Existing per-route cap (CV 5 MiB), disconnect replay, DELETE bodies and
     malformed-header handling remain safe.
3. **Re-auth throttles and uniform login timing.**
   - Wrong current-password submissions for export, delete-account, and password
     change are throttled DB-backed per account+action (5 failures/15 min window;
     15 min lock) with `Retry-After`; success clears failures; throttle data is
     deleted with the account.
   - Export/delete routes show localized field-linked rate-limit errors with HTTP
     429; account password change shows localized error.
   - Login performs a dummy Argon2 verification for unknown/disabled accounts to
     reduce timing difference; no account enumeration change in messages.
4. **Data/worker lifecycle hardening.**
   - Account deletion removes `account_keys`/`account_secrets` in the same DB
     transaction as the account row; filesystem deletion failures are logged (no
     silent `ignore_errors=True`); orphan resume cleanup remains and is tested.
   - `RateLimiter` operations are lock-protected for concurrent request threads.
   - `ScanService.start_scan` recovers stale `running` runs older than 1 hour
     (matching the 60-minute lease) and marks a run `failed` if an unexpected exception
     aborts it; scan execution is serialized with a DB lease so concurrent
     manual/scheduled scans do not overlap.
5. **LLM per-run budgets.**
   - `plan_query` accepts `run_id` and counts prior plan/explain usage for that run
     before calling the provider; `explain_matches` counts all run usage.
   - `suggest_draft` enforces the profile budget over a rolling 15-minute action
     window (DB usage), skipping with `budget_exceeded` before provider calls.
   - Fake-provider tests cover pre-call budget skip and accounting.
6. **Ops/CI polish.**
   - Sanitized `docs/operations.md` unit example uses `EnvironmentFile=-...` for
     optional AI env and notes hardening; smoke script cleans its temp dir via
     `atexit` (and ignores cleanup errors).
   - CI actions updated to Node24-capable releases pinned to commit SHAs with
     existing `contents: read` and timeout; docs/test counts/claims updated.

## Success Criteria

- Login error alert DOM/CSS remains accessible (`role=alert`, aria-describedby,
  title+body) and visually compact; auth panels centered; browser/axe 0 violations.
- Chunked/oversized POSTs >6 MiB return 413 before multipart parsing; normal
  requests and CV upload ≤5 MiB still work.
- 5 wrong re-auth attempts lock the action; 6th returns 429/localized; fake-clock
  expiry and success reset work; unknown-email login invokes dummy verify.
- Delete-account removes vault key/secret rows atomically; failure logging path
  tested; orphan resume cleanup tested; stale scan run recovery and scan lease
  contention tested; RateLimiter concurrency test passes.
- LLM plan/explain share per-run call/token budget; draft window budget enforced
  before provider call; tests pass.
- `ruff` clean; full offline suite passes; live source smoke, local TLS smoke and
  browser/axe checks re-run clean; no secrets/PII/submission paths added.

## Boundaries

- Always: preserve server-side validation/authorization, account isolation,
  encryption, localized EN/ID copy, offline default tests; commit per slice.
- Ask first: schema migrations beyond additive helpers, new dependencies, changing
  product scope/LLM model, making repo public/history rewrite.
- Never: auto-submit, store plaintext secrets, bypass guards for tests in prod,
  weaken CSP/CSRF/auth, commit private host data.

## Out of Scope (Deferred)

- DNS-rebinding IP pinning / peer verification for outbound HTTP/SMTP/webhook.
- DOCX/PDF deep content scanning, migration SQL parser/upgrade snapshots.
- `RJA_DATA_KEY` env rotation automation, committed browser/axe CI harness,
  dependency/secret scanners, LICENSE/history rewrite, all human/manual UAT checks,
  and V2/T8 submission workflows.
