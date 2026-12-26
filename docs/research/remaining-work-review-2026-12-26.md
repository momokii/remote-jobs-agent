# Remaining non-manual work review — remote-jobs-agent (2026-12-26)

> **Historical snapshot (2026-12-26).** This file records research/audit evidence as of
> that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may
> have changed since this snapshot.

**Question:** Besides manual UAT attempts, what work still needs to be done or remains
before this local-first, review-only job-search workbench is ready/done?

**Snapshot:** HEAD `2c4fd2b` (2026-12-26), working tree clean; deployed service active;
remote `main` matches HEAD. Prior evidence: `docs/research/readiness-review-2026-12-24.md`,
`docs/audits/readiness-verification-2026-12-26.md`,
`docs/audits/docs-and-repo-verification-2026-12-24.md`.

**Method / limits:** Inspected current code, tests, specs/docs, `.github/workflows/ci.yml`,
host unit permissions, git remotes, and ran the local checks below. No secrets, PII, or
real user data were printed; no live external writing/delivery was performed. This is a
code/ops readiness review, not a penetration test or legal opinion; primary-source URLs
are listed for the relevant hardening areas.

## 1. Current verified state

- `uv run ruff check .` → All checks passed.
- `uv run pytest -q -o addopts=""` → **218 passed, 2 skipped** (offline default).
- `REMOTE_JOBS_AGENT_LIVE_SMOKE=1 uv run pytest tests/test_live_smoke.py -q` → 2 passed
  (read-only freehire + zeroghostjobs; no `/api/v1/go/` or `/data/jobs/*`).
- `uv run python scripts/live_transport_smoke.py` → `live_transport_smoke: PASS`.
- Deployed login page (Chromium/axe) → 0 violations, EN→ID switch works, no console errors;
  `GET /healthz` → `{"status":"ok","version":"0.1.0","db":"ok"}`; service active.
- GitHub CI on `2c4fd2b` → success (uv sync --locked, ruff, pytest, offline TLS smoke).
- Closed pre-UAT blockers: per-account scan retention cleanup, source safe transport
  defaults + error-body caps + empty/invalid resolver rejection, scheduler disabled-account
  skip + lock renewal/fail-closed, crash-recoverable file-key rotation CLI, DB+vault
  health check, docs/spec alignment.
- Production `data/` already contains an owner/profile (so `/setup` redirects to `/login`);
  a fresh first-run UAT needs a separate `--data-dir` instance.

## 2. Nothing is blocking a controlled manual UAT

No open functional/security blocker was found for a single-user, loopback/Tailnet,
review-only manual UAT. All remaining non-manual items below are hardening/debt or
explicitly deferred product scope; none should be silently claimed as done.

## 3. Should-fix hardening / engineering debt (not manual tests)

### 3.1 Network and input hardening

- **DNS-rebinding peer pinning:** sources validate DNS then `http_get` resolves again
  (`src/remote_jobs_agent/sources/allowlist.py`, `sources/http.py`); SMTP/webhook also
  re-resolve after public-host checks (`services/delivery.py`). Connect to the validated
  IP / verify the actual peer, with tests using a rebinding-style resolver. Source hosts
  are fixed allowlisted domains, so exposure is lower; delivery is user-configured.
- **Streaming request-body ceiling:** `web/headers.py` checks `Content-Length` only
  (6 MiB); a chunked request without that header can bypass it. Enforce a counting ASGI
  receive wrapper or server body limit and test chunked/oversized uploads.
- **Auth/re-auth throttling and CSRF defense-in-depth:** failed current-password attempts
  for export, delete-account, and password change are not throttled; unknown-email login
  skips Argon2 (optional dummy verify). Add per-account/action failure throttles, and
  optionally Fetch Metadata/Origin fallback. `GET /locale/{locale}` and mark-viewed GETs
  are documented non-sensitive exceptions in `spec/SPEC-identity.md`; keep that explicit.
- **Upload validation:** resume checks Content-Type, magic prefix (`%PDF-`, `PK\x03\x04`),
  and UTF-8; deeper DOCX/zip validation is not implemented (files are never parsed or
  executed and are stored encrypted, so risk is low).

### 3.2 Data lifecycle, concurrency, and LLM controls

- **Delete/file failure guarantees:** profile/account deletion uses
  `shutil.rmtree(ignore_errors=True)` (`services/profiles.py:456-464`,
  `services/privacy.py:741-781`); filesystem failures are silent. Account key/secret
  deletion is a separate transaction from account deletion, so a crash can orphan them.
  Surface deletion errors, make vault cleanup atomic/retryable, and test failure paths.
- **Scan/worker lifecycle:** stale `scan_runs.status='running'` has no startup recovery
  after a killed worker; `RateLimiter` is in-memory/non-thread-safe and manual scans have
  no per-account concurrency lock; worker join timeout is 5 s. Add stale-run recovery,
  a scan lock/serialized execution, or explicitly document single-user non-concurrent use.
- **LLM budget:** `explain_matches` enforces per-run calls/tokens; `plan_query` and
  `suggest_draft` check per-call/per-response limits but do not aggregate prior calls in
  the run (`services/llm/service.py:262-588`). Enforce per-run/action budgets if cost
  controls are promised.
- **Migration/test hardening:** `storage/db.py:_split_sql` splits on `;` (fragile for
  triggers/strings); add upgrade-path tests and a guarded parser before future
  migrations. Add explicit unit tests for session idle/absolute expiry, fixation/rotation,
  and broader cross-account routes (some paths are only covered via web flows).

### 3.3 Ops, CI, repository hygiene

- **Host systemd unit:** current unit is mode `664` (group-writable) and minimally
  sandboxed (`ProtectSystem=no`, `ProtectHome=no`, no `MemoryMax`). Review hardening and
  permissions when editing the unit; keep `RJA_COOKIE_SECURE=true` if HTTPS/reverse proxy
  is introduced, and configure proxy headers/forwarded-IP handling for client throttling.
- **Backup/rotation residual:** backup runbook now handles optional env files/fresh
  restore, but the default archive still includes `.master.key`; prefer a tested split-key
  archive/drill script, and rotate env-key mode manually. `scripts/live_transport_smoke.py`
  leaves its temp TLS directory (`/tmp/rja-transport-*`); clean it in `finally`.
- **CLI quirk:** `maintenance --once` accepts `--once` but always runs cleanup once (no
  loop); harmless but document or remove the flag ambiguity.
- **CI supply chain:** actions are pinned to major tags (`checkout@v4`, `setup-uv@v5`) and
  GitHub currently emits a Node 20 deprecation warning; pin to commit SHAs, consider
  dependency/secret scans, and add a reproducible browser/axe job or documented gate.
  CI already runs offline transport smoke; default tests stay offline.
- **Repos/docs/license:** no `LICENSE` file is present (decision needed before
  redistribution). GitHub repo `momokii/remote-jobs-agent` is intentionally **private**
  because one legacy commit still contains a pre-sanitization host path/Tailscale IP;
  making it public requires an explicit history-rewrite/orphan-snapshot decision.

### 3.4 Architecture deepening (optional, not UAT blockers)

Report: `/tmp/architecture-review-1798276368.html`. Candidates: profile edit-form module
(Strong — 13 handlers share validation/preview/focus shape), scan-history read module
(Strong — duplicate latest-run/match SQL across scan/inbox/delivery/review), data lifecycle
module (Worth exploring — duplicate profile delete/path/containment logic), delivery
channel adapters (Worth exploring — email/webhook branch repetition in `delivery.py`).
These are refactors for leverage/locality; do them after UAT or as separate slices.

## 4. Deferred / blocked product scope (needs decision, not just coding)

- Real application submission (V2/T8), browser form automation, ATS account creation,
  CAPTCHA/OTP bypass, employer emailing — blocked pending explicit user approval, real
  criteria/profile/consent, and a separate HITL/legal/ToS design. No code exists.
- Paid freehire original employer links, additional public ATS adapters, hosted
  multi-tenant deployment, SMTP invite/password reset, async scan progress/streaming,
  multi-worker scheduler, push/SMS/Telegram channels. Local password recovery is not
  implemented; losing the password requires backup/DB recovery.

## 5. Manual-only checks (excluded from "non-manual work", but required for sign-off)

Human usability sessions (non-technical job seekers, EN/ID), screen reader (NVDA/VoiceOver)
and WCAG 2.2 manual pass, native Indonesian review, Firefox/Safari/real mobile device,
real external SMTP/HTTPS webhook/TLS delivery, live optional AI draft review, real-host
backup/restore/key-loss drill, fresh first-run flow in a temporary data dir, and a manual
read-only scan from the deployed UI.

## 6. Suggested order after UAT

1. Decide/close high-value hardening: streaming body limit, re-auth throttles, deletion
   error/atomicity, stale scan recovery, LLM per-run budgets, migration upgrade tests.
2. Ops/CI hygiene: systemd hardening, SHA-pinned actions, dependency/secret audit,
   transport-smoke temp cleanup, LICENSE/history decision.
3. Optional architecture deepening (profile edit-form module first; scan history next).
4. Product V2 decisions only when explicitly requested.

## Sources

- Repo evidence: `src/remote_jobs_agent/web/headers.py`, `web/auth_routes.py`,
  `web/privacy_routes.py`, `sources/{allowlist,http,freehire,zeroghostjobs,rate_limit}.py`,
  `services/{profiles,privacy,scheduler,scan,delivery,llm/service}.py`, `storage/db.py`,
  `vault/service.py`, `scripts/live_transport_smoke.py`, `.github/workflows/ci.yml`,
  `docs/audits/readiness-verification-2026-12-26.md`, `docs/audits/*`, `spec/SPEC-*.md`,
  host unit file metadata (no secrets read).
- Primary guidance (as also cited in readiness note): OWASP ASVS/Top 10/cheat sheets
  (SSRF, Session Management, CSRF, File Upload, Authentication, Password Storage,
  Logging); SQLite WAL/backup/corruption docs (`sqlite.org`); FastAPI/Starlette/Uvicorn
  security/proxy deployment docs; systemd `systemd.exec`/`systemd.service`; GitHub Actions
  security hardening; WCAG 2.2 Understanding criteria.
