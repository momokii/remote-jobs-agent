# Readiness hardening v1.4 & auth error UX — 2026-12-26

> **Historical snapshot (2026-12-26).** This file records verification as of that
> date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md).

Follow-up to `docs/research/remaining-work-review-2026-12-26.md` and user feedback
that the login error card was visually oversized. Spec:
`spec/SPEC-readiness-hardening-v1.4.md`.

## Implemented

- **Auth error UX:** login/setup/invite cards centered (`auth-panel`, max-width
  460px); auth alerts compact (8px/12px padding, 16px title, 13px body) without
  changing `role="alert"`/`aria-describedby`/title+body wiring. Local Chromium
  measurement on invalid login: panel 460px centered, alert 410×64px, axe 0,
  console errors `[]`; screenshot `/tmp/rja-login-compact.png`. Generic credential
  failures focus the alert container (`#login-error`, tabindex -1) rather than
  falsely marking only the email field; field-validation errors still use the
  linked summary/inline field pattern.
- **Bounded body ceiling (chunked-safe):** `BodySizeLimitMiddleware` buffers bodies
  up to 6 MiB before parsing, rejecting oversized/chunked/inconsistent Content-Length
  POST/PUT/PATCH/DELETE with 413 (JSON or plain), security headers and HSTS when
  secure; disconnect replay is preserved.
- **Re-auth throttles + timing:** DB-backed per-account/action throttles for
  export/delete-account/password-change (5 failures/15 min; 15 min lock;
  Retry-After; localized field errors/429; cleared on success; rows removed on
  account deletion); dummy Argon2 verification for unknown/disabled login emails.
- **Data/worker lifecycle:** account key/secret rows deleted in the same
  transaction as account row; filesystem cleanup failures logged instead of
  `ignore_errors=True`; orphan resume cleanup test; `RateLimiter` thread-safe;
  per-account DB scan lease (60 min), stale `running` run recovery (>1h) and
  failed-run finalization on exceptions.
- **LLM budgets:** plan/explain count all prior usage for the scan run before
  provider calls; draft enforces rolling 15-minute profile action budget; fake
  provider tests prove calls are skipped with `budget_exceeded`.
- **Ops/CI:** smoke script registers `atexit` temp-dir cleanup; sanitized unit example with
  `EnvironmentFile=-` for optional AI env; host unit mode 600 + optional env +
  MemoryMax; CI actions bumped to Node24 releases pinned to full SHAs.
- **Docs/specs:** delta spec, README/CONTEXT/architecture/operations/user-flow,
  module spec notes, tasks plan and research index updated.

## Review hardening follow-ups (same day)

- Body middleware now runs typed ASGI, covers DELETE, preserves disconnect replay,
  adds HSTS on 413 when HTTPS/cookie_secure, and tests security headers.
- Auth guards serialize throttle check/verify/record; dummy hash precomputed at import;
  generic login failure focuses `#login-error` and no longer sets `aria-invalid` on
  both fields for a generic credential error.
- LLM usage totals exclude `budget_exceeded` skip rows so repeated skips do not
  self-extend lock windows; plan/explain share run budget; draft window expiry tested.
- Stale scan threshold matches the 60-minute lease; scan exception finalization
  tested; unused DeleteService.vault dependency removed; docs claims/labels aligned.
- Second review pass: LLM usage excludes only null-token `budget_exceeded` skips
  (completed over-budget calls still count; test added), cleanup-failure warning
  paths tested, body ceiling DELETE/JSON/HSTS tests added, and module specs/AGENTS
  aligned with atomic deletion, 1-hour stale recovery and V1.4 status.

## Fresh verification

```text
uv run ruff check .                 → All checks passed!
uv run pytest -q -o addopts=""      → 234 passed, 2 skipped
Local Playwright login-error check  → panel 460, alert 410×64, axe 0, console []
Service active; /healthz            → {"status":"ok","version":"0.1.0","db":"ok"}
```

Live source smoke (`REMOTE_JOBS_AGENT_LIVE_SMOKE=1`) and local TLS transport smoke
were re-run during this pass; final results are recorded in the task plan/commit
verification. Still deferred: DNS-rebinding IP pinning/peer verification, DOCX/PDF
deep validation, migration parser/upgrade snapshots, dependency/secret audit +
browser CI harness, LICENSE/history rewrite, and all human/manual UAT checks.
