# Readiness review before manual UAT — remote-jobs-agent (2026-12-24)

> **Historical snapshot (2026-12-24).** This file records research/audit evidence as of
> that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Question:** What must be true for this local-first, multi-account FastAPI/SQLite
job-search workbench (review-only, no submission) to be ready for a human's manual
end-to-end UAT?

**Snapshot:** HEAD `6ce6a3d` (2026-12-24), working tree clean. I edited no code or secrets,
committed nothing, and wrote only this note. Host-private paths/IPs and secret values are
deliberately omitted below.

**Method / limits:** Read `AGENTS.md`, `README.md`, `docs/CONTEXT.md`,
`docs/architecture.md`, `docs/operations.md`, `docs/user-flow.md`, `docs/live-smoke.md`,
`docs/README.md`, `tasks/plan.md`, `spec/SPEC-*.md`, `docs/research/remote-jobs-application-source-2026-12-19.md`,
`docs/audits/*`, `src/remote_jobs_agent/**`, `tests/**`, `.github/workflows/ci.yml`,
`scripts/live_transport_smoke.py`, and `.gitignore`. Fresh local checks:

- `uv run ruff check .` → **All checks passed!**
- `uv run pytest -o addopts="" -q` → **210 passed, 2 skipped** (offline default; the 2
  skipped are the opt-in live source smoke tests).
- `uv run python scripts/live_transport_smoke.py` → SMTP STARTTLS + HTTPS webhook HMAC
  checks pass; final line `live_transport_smoke: PASS`.
- Local `systemd --user` service: **active**; `/healthz` → `{"status":"ok","version":"0.1.0","db":"ok"}`;
  `/setup` → `303` (an owner already exists, so a fresh first-run UAT needs a separate
  `--data-dir`). `data/` is mode `700`; `app.sqlite3` and `.master.key` are mode `600`;
  service env files are mode `600`. The unit file is mode `664` (group-writable) and has
  `NoNewPrivileges=yes`, `PrivateTmp=yes`, `UMask=0077`, but `ProtectSystem=no`,
  `ProtectHome=no`, `MemoryMax=infinity`; user lingering is enabled. No env-file values
  were read.
- Isolated temp-dir probes (no repo data touched): retention cleanup at +400 days,
  default adapter transports, master-key rotation followed by restart, and scheduler
  behavior after disabling an account. Results are cited in the findings below.

**Not done here:** no live freehire/zeroghostjobs network call, no live OpenCode Go call,
no real SMTP/webhook/TLS delivery, no fresh browser/Playwright/axe run, no screen reader,
no human usability session, no native Indonesian review, no backup/restore drill on real
data, no dependency-audit or secret-scan tool run.

---

## 1. Verdict

**Ready for a controlled, fixture/offline, single-user manual UAT on loopback with
caveats; not ready to sign off full local-first readiness.** The happy path is
implemented and well covered offline: first-run setup, login/logout, multi-account
invites/roles, Argon2id passwords, server-side sessions, CSRF on every POST, account
isolation, AES-256-GCM vault, profile/CV/settings, fixture scans, inbox/evidence/drafts/
tracker, digests/delivery settings, export/delete, bilingual UI, security headers, and
error-detail suppression. The blockers below are real gaps in promises the UI/docs make
(retention, source-safety parity across entry points, disabled-account scheduling, and
backup/restore/key rotation operations). They should be fixed or explicitly descoped
before UAT acceptance, and the manual-only checks in §5 must be scheduled.

---

## 2. Blockers (fix or explicitly descope before UAT sign-off)

### B1. Retention cleanup does not cover the `scan_data` tables the Data Inventory promises to expire

- Data Inventory registers `scan_runs`, `scan_run_profiles`, `scan_fetches`, `jobs`,
  `profile_matches`, and `source_query_cache` under `scan_data` with retention
  `job_cache_days` (`src/remote_jobs_agent/services/privacy.py:130-146`; contract also in
  `spec/SPEC-privacy-data.md:113`). The user-facing guide says retention settings are
  enforced (`docs/user-flow.md:142-150`; `README.md:241-253`).
- `RetentionService.cleanup` (`src/remote_jobs_agent/services/privacy.py:846-922`) deletes
  expired sessions/pre-auth/throttles/LLM cache/source cache/scheduler locks/LLM usage/
  security events/digests/sent-or-failed outbox, and only deletes `jobs` rows that are old
  **and** unreferenced by `profile_matches`, `draft_packets`, `profile_job_state`, or
  `tracker_events` (`:911-920`). It never deletes `scan_runs`, `scan_fetches`,
  `scan_run_profiles`, or `profile_matches`; because matches reference jobs, matched jobs
  also stay forever.
- Verified in an isolated temp DB: after a scan, setting all retention fields to 1 day and
  running `cleanup` at +400 days left `scan_runs=1`, `scan_fetches=2`,
  `scan_run_profiles=1`, `profile_matches=1`, `jobs=1`, `digests=0`. The existing test
  (`tests/test_privacy_data.py:203-303`) only asserts unreferenced jobs are deleted and
  does not assert scan-run/match pruning.
- `spec/SPEC-privacy-data.md:185-194` itself only specifies pruning unreferenced jobs,
  which conflicts with the inventory's `job_cache_days` promise for the whole scope.
- **Must be true for UAT:** either implement bounded retention for scan runs/fetches/
  matches (cascade-aware; decide whether referenced job metadata is kept and document it)
  or narrow the Data Inventory/UI copy and spec to match reality; add a fake-clock test
  and a manual `maintenance --once` check that the UI claim is true.

### B2. CLI and opt-in live smoke bypass the source allowlist/SSRF/size guard; the web guard also has DNS-rebinding and unbounded-error-body gaps

- The web scan path wraps adapters with `make_safe_transport` (`src/remote_jobs_agent/services/scan.py:122-127`),
  but `FreehireSource` and `ZeroghostjobsSource` default to raw `http_get`
  (`src/remote_jobs_agent/sources/freehire.py:412`; `zeroghostjobs.py:224`). The CLI live
  search constructs them without the safe transport (`src/remote_jobs_agent/cli.py:169-172`),
  and the opt-in live smoke does the same (`tests/test_live_smoke.py:37,49`). The manual
  live CLI walkthrough is documented (`docs/live-smoke.md:31-48`), while the doc says the
  web app has "the same source safeguards" (`docs/live-smoke.md:50-60`) — CLI/live smoke
  do not enforce host/path allowlist, HTTPS-only, public-IP DNS guard, content-type, or
  response-size limits. Verified: both adapters' default `_transport` is
  `http_get`.
- `http_get` accepts `max_bytes=None` and reads the entire body (`src/remote_jobs_agent/sources/http.py:35-58`);
  on `HTTPError` it reads the error body unbounded (`:65-66`). A large or hostile response
  can exhaust memory in CLI/live-smoke mode, and even the web path's error branch is not
  bounded.
- Web SSRF guard resolves DNS in `validate_outbound_url` (`src/remote_jobs_agent/sources/allowlist.py:59-92`)
  and then `http_get` resolves the hostname again (`allowlist.py:169-181`) — a
  DNS-rebinding TOCTOU window. Delivery's `_assert_public_host` (`src/remote_jobs_agent/services/delivery.py:162-184`)
  accepts an empty resolver result (the loop simply does not run), and the SMTP/webhook
  transports resolve again (`delivery.py:742-790`). No-redirect behavior and public-IP
  checks are otherwise implemented and tested.
- **Must be true for UAT:** route every live source path (web, CLI, live smoke) through
  one allowlist/SSRF/size-checked transport; pin or connect to the validated resolved IP
  (or revalidate the actual peer) for sources, SMTP, and webhooks; reject empty
  resolutions; cap error bodies; add tests for CLI/live-smoke guards and rebinding-style
  resolver changes. Keep the existing "never call `/api/v1/go/` or `/data/jobs/*`"
  contract (`AGENTS.md`; `docs/research/remote-jobs-application-source-2026-12-19.md`).

### B3. Scheduler still processes disabled accounts; lock TTL is never renewed

- `SchedulerService.run_due_scans` selects all non-archived profiles across accounts
  (`src/remote_jobs_agent/services/scheduler.py:242-283`) without joining
  `accounts.disabled_at IS NULL`. Verified in an isolated temp DB: after the owner
  disables a member, the member's due scheduled profile is still processed
  (`run_due_scans` returned the member's profile id), and the scheduled path can enqueue
  external email/webhook delivery (`scheduler.py:296-304`). The spec says the scheduler
  respects archived/disabled profiles and skips disabled profiles in tests
  (`spec/SPEC-scheduler-delivery.md:178,197`).
- The global scheduler lock has a fixed 300 s TTL (`src/remote_jobs_agent/services/scheduler.py:20,118-128`)
  and is never extended, while the spec says it is extended/released in `finally`
  (`spec/SPEC-scheduler-delivery.md:131`). A scan run can budget up to 20 source requests
  with 20 s timeouts (`docs/operations.md:24-28`; `services/scan.py:191-195`), so a slow
  run can outlive the lock; a second process/worker could then overlap.
- **Must be true for UAT:** skip profiles of disabled accounts (and clear their
  `schedule_state.next_run_at`), add a regression test; renew the lock during long runs or
  set a TTL longer than the worst-case run (and document single-worker operation), and
  test lock-expiry behavior.

### B4. Backup/restore and master-key rotation runbook is not drill-ready

- The backup command tars `opencode-go.env service.env` unconditionally
  (`docs/operations.md:81-89`), but `opencode-go.env` is explicitly optional (only if AI
  is used: `docs/operations.md:54-56`). If the optional file is absent, `tar` fails and
  the documented backup step does not complete. The online alternative assumes the
  `sqlite3` CLI (`docs/operations.md:94-96`), which is not a project dependency.
- The restore command extracts the archive over the existing data directory
  (`docs/operations.md:100-113`) without moving aside/clearing the old data dir. A
  restored `app.sqlite3` can be paired with newer `app.sqlite3-wal`/`-shm` or extra
  account/resume files; SQLite's WAL/backup guidance requires copying the DB with its
  WAL/SHM consistently or using the backup API, and warns against mixing files
  (https://www.sqlite.org/wal.html, https://www.sqlite.org/backup.html,
  https://www.sqlite.org/howtocorrupt.html).
- `.master.key` is included in the data archive while the warning says to keep a secure
  separate copy (`docs/operations.md:115-119`); the runbook should define the split-key
  backup and verify restore can decrypt a profile/draft, not only `/healthz`.
- `VaultService.rotate_master_key` (`src/remote_jobs_agent/vault/service.py:161-193`)
  rewraps account keys and `key_check` in the DB and updates the in-memory key, but does
  not write `.master.key` or update `RJA_DATA_KEY`. Verified in an isolated temp DB:
  after `rotate_master_key(new_key)` with the default file key, constructing
  `VaultService` again with the old key file fails `vault master key does not match
  existing data` (`vault/service.py:50`; `vault/keys.py:95-113`). README only says rotation
  is implemented/tested (`README.md:427-429`); there is no CLI/UI or documented procedure
  to persist the new key, and no CLI command exists (`spec/SPEC-vault.md:34`).
- **Must be true for UAT:** provide a tested backup/restore procedure/script (handle
  optional env files, restore into a fresh/empty dir, use SQLite backup API or document
  `sqlite3` requirement, separate key backup, post-restore decrypt verification) and a
  documented, tested master-key rotation procedure that updates the key source; run a
  real backup/restore/key-loss drill before declaring ops-ready.

---

## 3. Should-fix (non-blocking for a fixture UAT, but required before calling it done)

1. **Request body ceiling is Content-Length-only.** `SecurityHeadersMiddleware` checks
   only the `Content-Length` header (`src/remote_jobs_agent/web/headers.py:16,36-54`), so
   a chunked request without that header bypasses the documented 6 MiB ceiling
   (`README.md:430-434`; `spec/SPEC-foundation.md:140`). Multipart parsing happens before
   route-level read caps (`web/profile_routes.py:881-884,668-669`), and `http_get` error
   bodies are unbounded (see B2). Enforce a streaming byte limit in middleware/ASGI
   receive, test chunked/oversized uploads.
2. **Re-authentication and sensitive actions are not throttled.** Export/delete require
   the current password (`web/privacy_routes.py:150-220`) and password change requires the
   current password (`web/auth_routes.py:554-...`), but failed attempts are not throttled;
   only successful export has an in-memory 10-second limit (`services/privacy.py:481-496`),
   which resets on restart. Login throttling is per email+client host
   (`services/accounts.py:185-213`) with no IP/global limit, and unknown emails skip
   Argon2 (timing side channel; spec calls dummy verify optional at
   `spec/SPEC-identity.md:129`). Add failure throttles and persistent/shared rate limits.
3. **State-changing GETs contradict the spec/CSRF boundary.** `GET /locale/{locale}`
   persists the account locale (`web/auth_routes.py:237-255`); `GET /profiles/{id}/inbox?job=`
   and `GET /profiles/{id}/jobs/{job_id}` call `mark_viewed` (`web/review_routes.py:118-123,164-175`).
   `spec/SPEC-identity.md:177` requires "GET tidak mengubah state", and OWASP's CSRF
   guidance says state changes should not use GET. Also `_check_origin` only checks the
   `Origin` header when present (`web/auth_routes.py:57-64`); add Fetch Metadata/Referer
   fallback for defense-in-depth. Move locale/viewed mutations to POST+CSRF or document
   them as non-sensitive exceptions.
4. **Session/cookie hardening gaps.** Session cookies are `HttpOnly; SameSite=Lax` but
   not `__Host-` prefixed; `Secure` is set only when HTTPS/`RJA_COOKIE_SECURE=true`
   (`web/auth_routes.py:75-...`; `docs/operations.md:38-45`). The local service is
   currently served over plain HTTP on the private overlay, so the observed preauth
   cookie had no `Secure` flag — acceptable only under the documented trusted-transport
   assumption (`README.md:103-106`). Consider `__Host-` cookies under HTTPS and document
   Uvicorn proxy-header/`forwarded-allow-ips` configuration for `request.client.host`
   throttling behind a reverse proxy (https://uvicorn.dev/settings/).
5. **Upload validation and deletion guarantees.** Resume validation trusts client
   `Content-Type` plus a magic prefix; DOCX only checks ZIP magic `PK\x03\x04`
   (`services/profiles.py:546-563`; spec `spec/SPEC-profiles.md:181`). The app does not
   parse/execute CVs and stores them encrypted with random UUID names (0600/0700), so risk
   is low, but OWASP File Upload guidance favors stronger content validation. More
   importantly, `delete_profile` and `delete_account` use `shutil.rmtree(ignore_errors=True)`
   (`services/profiles.py:456-464`; `services/privacy.py:741-781`), so filesystem deletion
   failures are silent despite the "delete cascades DB/files/vault entries" promise
   (`README.md:435-438`); `account_keys`/`account_secrets` have no FK and are deleted in a
   separate transaction (`services/privacy.py:772-781`; migration `003_vault.sql`), so a
   crash can orphan them. Verify deletion/report errors, clean orphans, and test failure
   paths/symlinks.
6. **Concurrency and worker lifecycle.** `RateLimiter` is an in-memory, non-thread-safe
   dict/deque (`sources/rate_limit.py:14-39`); `start_scan` has no per-account/global scan
   lock (`services/scan.py:759-...`), so two concurrent manual scans in the threadpool can
   race the limiter/budget. Scheduled scans run synchronously; the daemon `SchedulerWorker`
   thread is joined only 5 s at shutdown (`scheduler_worker.py:24-57`), so a killed scan
   can leave `scan_runs.status='running'` with no startup recovery. Add a scan lock /
   stale-run recovery or explicitly document single-user non-concurrent usage.
7. **LLM budget enforcement is incomplete.** `max_calls_per_run`/`max_tokens_per_run` are
   enforced for match explanations (`services/llm/service.py:400-512`), but
   `suggest_draft` only checks the per-call token ceiling and has no run/action usage cap
   (`services/llm/service.py:514-560`), and `plan_query` records usage but does not count
   prior calls (`:250-345`). Repeated manual draft clicks can bypass the per-run budget.
   Optional AI only; fix if cost control is part of the promise.
8. **Health check is DB-only.** `/healthz` runs `SELECT 1` (`web/app.py:399-407`) and does
   not verify vault key/key_check or scheduler state; if the master key becomes unreadable
   at runtime, health stays OK while decryption fails. Add a vault/key-check readiness
   check (without leaking secrets).
9. **CI / test / browser coverage gaps.** CI runs only `uv sync --locked`, ruff, and
   pytest on Python 3.12 (`ci.yml:15-22`); it does not run the offline
   `scripts/live_transport_smoke.py`, has no browser/axe job, no dependency/secret audit,
   and pins `actions/checkout@v4` / `astral-sh/setup-uv@v5` to mutable tags rather than
   commit SHAs (`ci.yml:16-17`). Browser/axe audits are local manual tooling (`README.md:505-510`;
   `docs/live-smoke.md:98-107`), headless Chromium only, subset of pages/viewports, no
   Firefox/Safari/screen reader (`docs/audits/browser-ui-audit-2026-12-23.md:15-45`;
   `docs/audits/ui-polish-audit-2026-12-24.md:71-78`). Tests have no migration-upgrade
   scenario (fresh DB only; `storage/db.py:67-101`), no applied-version-newer-than-code
   guard, no session idle/absolute-expiry/revocation/fixation assertions (spec expects
   them at `spec/SPEC-identity.md:173-180`; current auth test covers throttle/happy path
   only at `tests/web/test_foundation_auth.py:227-300`), no cross-account route tests
   beyond profile/inbox, and no retention-scan-data or chunked-body tests. Add these to CI
   or a documented pre-UAT gate.
10. **Deployment hardening / hygiene.** Observed unit file is group-writable (`664`) and
    lacks `ProtectSystem`/`ProtectHome`/`MemoryMax`; consider mode `600`/`644`, sandboxing
    with `ReadWritePaths` for the data dir, `PrivateDevices`, `RestrictAddressFamilies`,
    and a memory cap (systemd exec guidance:
    https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html). If using
    `tailscale serve` HTTPS, set `RJA_COOKIE_SECURE=true` and update
    `RJA_TRUSTED_HOSTS` (https://tailscale.com/kb/1242/tailscale-serve,
    https://tailscale.com/kb/1153/enabling-https). `.gitignore` ignores `data/` and env
    files but not `*.sqlite3`, `*.key`, `*.pem`, or backup archives (`*.tgz`), so a
    backup/key copied to the repo root could show up in `git status` (`.gitignore:1-35`).
11. **Docs/claims drift.** README claims a 6 MiB body ceiling and bounded retention that
    are not fully true (B1, S1); README says master-key rotation is implemented/tested
    without the operational procedure (B4); `spec/SPEC-identity.md:177` says GET does not
    change state (S3); scheduler spec says lock is extended (B3); `maintenance --once`
    accepts `--once` but ignores the flag (no loop exists) (`cli.py:103-108,360-366`);
    "CI workflow pinned" in `tasks/plan.md` is not SHA-pinned (S9). Update docs/specs and
    add doc-consistency assertions for these claims.

---

## 4. Follow-ups (not blocking fixture UAT)

- Repository publication: no `LICENSE` file (`README.md:644-649`), and the repo is kept
  private because old history contains one pre-sanitization host path/IP
  (`docs/audits/docs-and-repo-verification-2026-12-24.md:26-31`). Rewrite history or keep
  private; choose a license before redistribution.
- `scripts/live_transport_smoke.py` leaves its temp directory (`/tmp/rja-transport-*`)
  with a generated key/cert/SQLite DB; clean it in a `finally` block.
- `maintenance` CLI does not install log redaction (it prints only counts); harmless
  today, but align with the app if future maintenance output includes identifiers.
- Optional AI has no UI to set the vault secret (`llm.opencode_go_api_key`); env-only is
  documented (`docs/live-smoke.md:61-65`). Real provider behavior, model pinning, and
  budget/fallback remain manual/live checks.
- No password reset/self-service recovery exists (explicitly deferred:
  `README.md:593-602`); a local user who forgets the password must restore a backup or
  use DB recovery. Document this in UAT instructions.
- SQLite migration runner splits SQL on `;` (`storage/db.py:18-30`) — current migrations
  pass, but future migrations with triggers/strings containing semicolons would break;
  add a migration-upgrade test and a safer parser or guard.

---

## 5. Explicitly manual (must be scheduled for human UAT; not proven by offline tests)

- **Fresh first-run flow:** use a fresh `--data-dir` (the existing `data/` already has an
  owner, so `/setup` redirects to `/login`); verify `/setup` with zero accounts, owner
  creation, consent checkbox, locale switch, `/setup` lock after owner, login/logout,
  invite/member acceptance, member isolation, owner disable/reenable, password change
  (old sessions revoked), and no default credentials.
- **Human usability:** non-technical job-seeker sessions in EN and ID (dossier progressive
  disclosure, validation recovery, inbox/evidence, draft preview, tracker, privacy).
- **Screen reader and WCAG 2.2 manual pass:** NVDA/VoiceOver keyboard-only full flow,
  focus visibility/order after errors and evidence selection, 200% zoom/reflow, target
  sizes (2.5.8), focus not obscured (2.4.11), redundant entry (3.3.7), accessible
  authentication/password-manager compatibility (3.3.8), contrast/focus (1.4.3/2.4.7),
  native Indonesian copy review. Automated axe evidence is headless Chromium, subset of
  pages, `bypassCSP` only for injection (`docs/audits/browser-ui-audit-2026-12-23.md:15-45`;
  `docs/audits/ui-polish-audit-2026-12-24.md:71-78`); manual checks are still required
  (WCAG 2.2: https://www.w3.org/TR/WCAG22/).
- **Live read-only sources:** run the opt-in `REMOTE_JOBS_AGENT_LIVE_SMOKE=1` checks and
  a live web scan manually; confirm freehire guest limits (300 req/60s; app default
  60/min), no `/api/v1/go/` or `/data/jobs/*`, `ignored_params`/429 handling, and
  zeroghostjobs pilot caveats (`docs/live-smoke.md`; source research note). Re-check
  current robots/terms at freehire.me/robots.txt and freehire.me/docs/api before relying
  on them; no zero-risk claim.
- **Real external delivery/TLS:** configure a real SMTP provider (STARTTLS/SSL) and a
  public HTTPS webhook endpoint; verify test-send rate limit, HMAC signature,
  idempotency header, retry/backoff/failure states, and no secrets/PII leakage. The local
  TLS smoke only proves local sinks (`scripts/live_transport_smoke.py`; `docs/live-smoke.md:83-96`).
- **Real backup/restore drill and key handling:** backup, restore to a fresh data dir,
  verify profiles/drafts/CVs decrypt, verify deletion removes encrypted files, and verify
  master-key loss/recovery behavior (B4).
- **Live optional AI (OpenCode Go):** real key in mode-600 service env or vault, pinned
  `deepseek-v4.1-flash`, consent/budget/fallback, no key in logs/export; verify vault
  secret lookup path separately.
- **Scheduler/outbox real-time check:** configure a short interval schedule, verify a
  scheduled scan creates a digest and only enqueues enabled channels; verify disabled
  accounts are not scheduled after B3 fix; check DST/timezone behavior with a real clock.
- **Browser/device matrix:** Firefox/Safari, real mobile device, tab icons/manifest in
  light/dark themes; multi-tab concurrent scan behavior.
- **Service/ops:** systemd user service start/restart/status, lingering, logs in
  journald with redaction, health check, trusted-host/TLS/cookie-secure config, optional
  env-file absence, and clean `git status` after env/backup operations.

---

## 6. Readiness checklist / acceptance criteria for manual UAT

**Gate 0 — scope and safety**
- [ ] No submit/apply/ATS-account/CAPTCHA/OTP/employer-email path exists; review-only
      banner and local "applied" note remain; tests/grep confirm.
- [ ] Source terms/robots honored; only documented freehire `/api/v1/jobs/search` and
      zeroghostjobs `jobs.json` are called; no paid/original-link claims.

**Gate 1 — blockers closed or explicitly descoped**
- [ ] B1 retention behavior matches Data Inventory/UI and is covered by fake-clock tests
      and `maintenance --once` evidence.
- [ ] B2 all live source paths use the safe transport; DNS/IP pinning or equivalent;
      error bodies capped; tests cover CLI/live-smoke and rebinding-style cases.
- [ ] B3 disabled accounts are skipped by scheduler/delivery and tested; scheduler lock
      cannot expire mid-scan or is renewed/tested.
- [ ] B4 backup/restore/key rotation runbook is corrected and a real drill passes with
      decrypt verification.

**Gate 2 — auth/session/CSRF/isolation**
- [ ] First-run setup only with zero accounts; `/setup` locked after owner; invite token
      one-time/expiring; last owner protected.
- [ ] Argon2id hashes (OWASP parameters), password policy, session idle/absolute expiry,
      logout revocation, password-change revocation, session fixation prevention
      (pre-auth deleted, new session/CSRF issued) verified by tests + manual check.
- [ ] All POSTs require CSRF + Origin/Host; no state-changing GET remains (or documented
      exception); cookies `HttpOnly`/`SameSite=Lax` and `Secure` under HTTPS; no secrets
      in logs/exports/errors.
- [ ] Cross-account access returns 404 across profiles, inbox, evidence, drafts, tracker,
      digests, delivery, scan runs, privacy export/delete; disabled account cannot log in
      and does not schedule/deliver.

**Gate 3 — data/privacy/vault**
- [ ] Profile/CV/drafts/secrets encrypted at rest with per-account AAD; wrong account/
      purpose/tamper rejected; master key mode 600 and data dir 700; key-loss warning and
      backup/key separation documented.
- [ ] CV upload allows PDF/DOCX/TXT ≤5 MiB, rejects bad type/magic/size, stores encrypted
      random path, replaces/deletes cleanly; body ceiling enforced for chunked requests.
- [ ] Export requires re-auth, excludes secrets/other accounts/caches, bounded 100 MiB;
      delete cascades DB/files/vault with verified error handling; retention prunes as
      promised.
- [ ] Consent status/history/withdraw matches UI; last-owner rule and member self-delete
      work.

**Gate 4 — sources/scan/delivery/LLM**
- [ ] Allowlist/SSRF/rate-limit/cache/budget behavior verified offline and live-smoke
      manual; 429/cooldown, response type/size, no redirects; source caveats/flags shown.
- [ ] Manual scan and scheduled scan produce expected runs/digests; external delivery only
      for scheduled scans with enabled profile+channel; webhook HMAC/idempotency/retries
      verified; private-host SMTP override never relaxes webhook SSRF.
- [ ] Optional LLM off by default; pinned model; consent/budgets/fallback; no secrets in
      logs/export.

**Gate 5 — ops/CI/accessibility/docs**
- [ ] Offline suite green (`210 passed, 2 skipped` baseline or newer), ruff clean,
      `live_transport_smoke.py` PASS (and added to CI or documented pre-UAT gate).
- [ ] CI actions SHA-pinned; dependency/secret audit and browser/axe reproducibility
      plan; migration upgrade test; targeted tests for blockers.
- [ ] `/healthz` verifies DB and vault key; service active; env/data/key permissions
      correct; unit hardening reviewed; trusted hosts/TLS/cookie-secure configured for the
      chosen access path; logs redacted.
- [ ] Manual accessibility (WCAG 2.2), screen reader, native Indonesian, usability, live
      SMTP/webhook/TLS, backup/restore, and live source smoke signed off with evidence.
- [ ] Docs/specs updated for every behavior change (retention, GET mutations, rotation,
      CI, backup/restore, optional env files); no host-private paths/IPs/secrets in git.

---

## 7. Sources

**Primary guidance consulted (fetched 2026-12-24 UTC)**
- OWASP ASVS project: https://owasp.org/www-project-application-security-verification-standard/ ;
  ASVS 5.0 requirements tree: https://github.com/OWASP/ASVS/tree/master/5.0/en
- OWASP Top 10: https://owasp.org/Top10/ (A01 access control, A02 crypto, A04 insecure
  design, A05 misconfiguration, A07 authentication failures, A10 SSRF)
- OWASP Cheat Sheets:
  - Authentication: https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
  - Session Management: https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
  - CSRF Prevention: https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
  - File Upload: https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
  - SSRF Prevention: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html
  - Secrets Management: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
  - Password Storage: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
  - Transport Layer Security: https://cheatsheetseries.owasp.org/cheatsheets/Transport_Layer_Security_Cheat_Sheet.html
  - Logging: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html
- FastAPI security / proxy / templates:
  https://fastapi.tiangolo.com/tutorial/security/ ;
  https://fastapi.tiangolo.com/advanced/behind-a-proxy/ ;
  https://fastapi.tiangolo.com/advanced/templates/
- Starlette middleware (TrustedHost/ProxyHeaders):
  https://starlette.dev/middleware/
- Uvicorn settings/deployment (proxy headers, single worker):
  https://uvicorn.dev/settings/ ; https://uvicorn.dev/deployment/
- SQLite WAL, backup API, corruption guidance, Python sqlite3 backup:
  https://www.sqlite.org/wal.html ; https://www.sqlite.org/backup.html ;
  https://www.sqlite.org/howtocorrupt.html ;
  https://docs.python.org/3/library/sqlite3.html
- systemd user/service/exec and linger:
  https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html ;
  https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html ;
  https://www.freedesktop.org/software/systemd/man/latest/systemd.html ;
  https://www.freedesktop.org/software/systemd/man/latest/loginctl.html
- Tailscale Serve/HTTPS/ACLs:
  https://tailscale.com/kb/1242/tailscale-serve ;
  https://tailscale.com/kb/1153/enabling-https ;
  https://tailscale.com/kb/1018/acls
- WCAG 2.2 and Understanding criteria:
  https://www.w3.org/TR/WCAG22/ ;
  https://www.w3.org/WAI/WCAG22/Understanding/accessible-authentication-minimum.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/redundant-entry.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/resize-text.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/focus-visible.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/contrast-minimum.html ;
  https://www.w3.org/WAI/tutorials/forms/validation/
- Source/API constraints already documented in this repo:
  `docs/research/remote-jobs-application-source-2026-12-19.md`; freehire robots/API:
  https://freehire.me/robots.txt ; https://freehire.me/docs/api ; zeroghostjobs:
  https://github.com/zeroghostjobs/daily-remote-tech-jobs

**Repository evidence**
- Current guides/specs: `README.md`, `docs/CONTEXT.md`, `docs/architecture.md`,
  `docs/operations.md`, `docs/user-flow.md`, `docs/live-smoke.md`, `spec/SPEC-*.md`,
  `tasks/plan.md`, `AGENTS.md`.
- Fresh local verification: ruff clean; `210 passed, 2 skipped`; local TLS smoke PASS;
  service active and `/healthz` OK; permissions and isolated probes described above.
- Dated evidence snapshots: `docs/audits/browser-ui-audit-2026-12-23.md`,
  `docs/audits/ui-polish-audit-2026-12-24.md`,
  `docs/audits/docs-and-repo-verification-2026-12-24.md`.

**Claim limits:** This is a readiness review, not a penetration test, legal/ToS opinion,
or zero-risk claim. No live external network/LLM/SMTP/webhook calls were made; no real
user data or secrets were inspected; manual/human and live checks listed in §5 remain
unproven until executed and recorded.
