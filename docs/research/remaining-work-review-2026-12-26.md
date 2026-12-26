# Remaining work review — 2026-12-26

> **Historical snapshot (2026-12-26).** This file records an independent audit at
> HEAD `2c4fd2b`, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md),
> [operations](../operations.md); counts/status may have changed since.

**Question:** Besides human/manual UAT attempts, what work still needs to be done or
remains before this local-first, review-only job-search workbench is truly done?
In particular: which residual follow-ups in
[`docs/audits/readiness-verification-2026-12-26.md`](../audits/readiness-verification-2026-12-26.md)
and [`docs/research/readiness-review-2026-12-24.md`](readiness-review-2026-12-24.md)
are still open or closed, and what did those reviews overlook?

**Snapshot:** Repo `remote-jobs-agent`, HEAD `2c4fd2b0f9001596a4836758fe4a4023c5b04db1`
(2026-12-26), working tree clean. I edited no code/secrets/data, committed nothing,
and wrote only this note. Host-private paths/IPs, env values, credentials, and user
data are deliberately omitted. All `file:line` references are against `2c4fd2b`.

**Method / limits:** Read `AGENTS.md`, `README.md`, `docs/CONTEXT.md`,
`docs/README.md`, `docs/architecture.md`, `docs/operations.md`, `docs/user-flow.md`,
`docs/live-smoke.md`, `tasks/plan.md`, `spec/SPEC-*.md`, the two readiness notes and
related audits, all `src/remote_jobs_agent/**` seams touched by the residuals, tests,
`.github/workflows/ci.yml`, `pyproject.toml`, `uv.lock`, `.gitignore`, and
`scripts/live_transport_smoke.py`. Inspected host user-unit metadata/permissions and
data-dir key permissions only (no env values or database contents read). Fresh local
checks on 2026-12-26 UTC:

- `uv run ruff check .` → **All checks passed!**
- `uv run pytest -q -o addopts=""` → **218 passed, 2 skipped in 12.82s**
  (offline default; the 2 skipped are opt-in live source smoke tests).
- Host service was active; deployed data dir is mode `700` and `.master.key` mode
  `600`; the host systemd user unit is mode `664` (see §2.13).

**Not done here:** no live freehire/zeroghostjobs call, no live OpenCode Go call, no
real SMTP/webhook/TLS delivery, no fresh browser/Playwright/axe run (no committed
harness exists), no screen reader, no human usability session, no native Indonesian
review, no fresh backup/restore or key-rotation drill, no dependency-audit or
secret-scan tool run, no live smoke script run this pass (it still creates an
uncleaned `/tmp/rja-transport-*` dir; inspected by code). Primary-source pages were
fetched 2026-12-26 UTC. This is an audit, not a penetration test or zero-risk claim.

---

## 1. Verdict

**No new code blocker was found for the scoped controlled UAT** (fixture/offline,
single-user, loopback/temp data dir) — the four pre-UAT blockers B1–B4 in
[`readiness-verification-2026-12-26.md`](../audits/readiness-verification-2026-12-26.md)
remain closed and covered. **The workbench is not yet "truly done"**: the
2026-12-26 note explicitly parked a sizeable set of hardening/debt items, and nearly
all of them are still open at HEAD. A few were only partially closed (documented
exceptions, rotation, health, CI smoke, resume orphan cleanup), and several
gaps from the 2026-12-24 review or newly observed are not in the 2026-12-26 residual
list at all.

Before a controlled UAT, only **operational prerequisites** remain (fresh data dir /
first-owner claim, backup, and — if using systemd on a fresh host — fixing the unit's
non-optional AI env file). Everything else open below is category (2) should-fix
hardening/debt, category (3) deferred/blocked product scope, or category (4)
manual-only validation. None of the category (2) items should be silently declared
done; several are cheap and directly contradict current README/tests promises.

---

## 2. Residual follow-up verification at HEAD `2c4fd2b`

Status legend: **Closed** = implementation + regression test/evidence present;
**Partial** = part closed, part remains; **Open** = no implementation/evidence.

### 2.1 DNS-rebinding IP pinning for sources, SMTP, webhooks — **Open**

- `make_safe_transport` calls `validate_outbound_url(...)` and then calls `http_get`,
  which lets `urllib` resolve the hostname again:
  `src/remote_jobs_agent/sources/allowlist.py:169-184`,
  `src/remote_jobs_agent/sources/http.py:46`.
- Delivery validates with `_assert_public_host` and then re-resolves in `smtplib`
  (`src/remote_jobs_agent/services/delivery.py:751-777`) and `urllib` webhook
  (`services/delivery.py:779-801`). Empty-resolution/private-IP checks were fixed and
  tested (`tests/test_scheduler_delivery.py:543-564`), but the check-then-connect
  TOCTOU window remains.
- Sources are restricted to two fixed allowlisted hosts, lowering exposure; delivery
  targets arbitrary user-configured public hosts, so it is the higher-risk path.
  No rebinding-style test exists (`tests/test_sources_scan.py:44-183` only tests
  static allowlist/SSRF/resolver behavior).
- **Acceptance:** resolve once, validate every returned public IP, connect to the
  validated IP while preserving `Host`/TLS SNI/hostname verification (custom
  HTTP/SMTP connections), reject empty/mixed results, keep no-redirect behavior, and
  add a resolver-switch test proving no second resolution occurs. **Effort: M.**

### 2.2 Streaming/chunked 6 MiB request-body ceiling — **Open**

- `SecurityHeadersMiddleware` only reads the `Content-Length` header
  (`src/remote_jobs_agent/web/headers.py:36-54`); a chunked request with no
  `Content-Length` bypasses the limit.
- Multipart parsing happens before route-level caps such as
  `await resume.read(MAX_RESUME_BYTES + 1)` (`web/profile_routes.py:883-885`);
  `MAX_BODY_BYTES = 6 * 1024 * 1024` is declared at `web/headers.py:16`. No chunked
  or lying-`Content-Length` test exists.
- **Acceptance:** ASGI receive-stream byte counter in middleware (before multipart
  parsing) that returns 413 once >6 MiB, handles missing/negative/inconsistent
  headers, keeps route caps (CV 5 MiB) intact, and tests chunked/multipart overflow
  plus a normal 6 MiB boundary. **Effort: M.**

### 2.3 Re-auth / export / delete / password-change brute-force throttles + unknown-email timing — **Open**

- Login throttling is DB-backed, 5 failures/15 min per `(email, client_host)` and
  clears on success (`src/remote_jobs_agent/auth/throttles.py:16-82`,
  `services/accounts.py:183-211`), but there is no per-IP/global limiter and the key
  depends on the client host (proxy-header trust matters; see §2.4).
- Export/delete re-auth calls `verify_account_password` directly with no failure
  throttle or audit event (`web/privacy_routes.py:151-176`, `:187-221`).
  Password change verifies directly inside `AccountService.change_password`
  (`services/accounts.py:394-409`, route `web/auth_routes.py:554-586`). Failed
  re-auth attempts are unlimited and unlogged.
- Export has only a per-process, in-memory 10-second success cooldown
  (`services/privacy.py:481,493-496`), which resets on restart and does not throttle
  failures; delivery test-send has a similar in-memory dict
  (`services/delivery.py:280`). The spec asks for e.g. 3/min per account export
  limiting (`spec/SPEC-privacy-data.md:135`).
- Unknown/disabled emails skip Argon2 verification and return immediately, while
  existing accounts verify a hash (`services/accounts.py:196-204`); `SPEC-identity.md:129`
  currently calls a dummy verify optional. This is a timing side channel and an
  enumeration oracle in combination with timing.
- **Acceptance:** DB-backed per-account/action failure throttles (with
  `Retry-After`, fake-clock tests, restart persistence) for current-password checks
  on export/delete/password-change and persisted/shared login limiting; dummy
  Argon2 verify for unknown/disabled emails with a test that verify is invoked;
  update spec to match; consider audit security events for failed re-auth. **Effort: M.**

### 2.4 State-changing GET exceptions, Origin fallback, proxy headers, cookie hardening — **Partial / Open**

- Documented exceptions: `spec/SPEC-identity.md:177` now explicitly lists
  `GET /locale/{locale}` and mark-viewed as non-sensitive GET exceptions — **closed**
  at spec level.
- Implementation still mutates on GET: locale persists account preference and sets a
  cookie (`web/auth_routes.py:237-256`); inbox/job-detail GET calls `mark_viewed`
  (`web/review_routes.py:118-122,174`). Important actions remain POST+CSRF.
- `_check_origin` only checks `Origin` when present and ignores missing headers
  (`web/auth_routes.py:57-64`); no `Referer` / Fetch Metadata fallback (OWASP CSRF
  guidance recommends origin verification + Fetch Metadata defense in depth).
- `X-Forwarded-Proto` is trusted unconditionally for secure-cookie/HSTS decisions
  (`web/headers.py:67-70`, `web/auth_routes.py:67-72`). `uvicorn.run` is called
  without explicit proxy settings (`cli.py:358`); Uvicorn defaults
  `proxy_headers=True` with `forwarded_allow_ips` defaulting to loopback
  (`127.0.0.1`/`::1`). Docs define `RJA_TRUSTED_HOSTS`/`RJA_COOKIE_SECURE` but never
  document reverse-proxy trust / `FORWARDED_ALLOW_IPS` or the client-host implication
  for throttling.
- Session/pre-auth cookies are `HttpOnly; SameSite=Lax; Path=/` with conditional
  `Secure`, but names are plain `rja_session`/`rja_preauth` with no `__Host-`
  prefix under HTTPS (`auth/sessions.py:13-14`, `web/auth_routes.py:75-100`). No
  session idle/absolute-expiry/revocation/fixation tests exist; only a happy-path
  cookie/login/logout test (`tests/web/test_foundation_auth.py:114-192,227-300`).
- **Acceptance:** either move locale/mark-viewed mutations to POST+CSRF or keep the
  documented exceptions and add Fetch Metadata/Origin/Referer checks with tests;
  document trusted-proxy setup (`FORWARDED_ALLOW_IPS`, TLS termination) and do not
  trust forwarded proto from untrusted peers; decide `__Host-` cookie use under HTTPS
  or document rationale; add expiry/idle/revocation/fixation tests. **Effort: S–M.**

### 2.5 Delete filesystem errors, atomic account key/secret deletion, orphan cleanup — **Partial / Open**

- `shutil.rmtree(..., ignore_errors=True)` remains in both profile delete paths
  (`services/privacy.py:741-756`, `services/profiles.py:456-464`) and account delete
  (`services/privacy.py:758-781`). Filesystem failures are silent despite the
  "delete cascades DB/files/vault" promise.
- Account delete commits the account DB deletion, then calls
  `vault.delete_account_data` (a separate transaction, `vault/service.py:180-185`),
  then removes the directory (`services/privacy.py:771-781`). `account_keys` and
  `account_secrets` have no FK/cascade (`storage/migrations/003_vault.sql:2-15`), so a
  crash/failure between steps leaves orphan keys/secrets/files. `delete_resume`
  unlinks files after the DB commit without error handling
  (`services/profiles.py:651-662`).
- Orphan resume cleanup was actually implemented in retention
  (`services/privacy.py:949,952-969`) — **closed/partial** — but has no test, does
  not cover orphan account keys/secrets/account directories, and `path.unlink` can
  abort cleanup on an `OSError`.
- **Acceptance:** make account DB/key/secret deletion atomic (FK cascade migration
  or same transaction/reconcilable cleanup), stop swallowing `rmtree` errors (log,
  audit, surface a safe error), add an idempotent orphan sweep for resumes, keys,
  secrets, and account dirs, and add failure-injection/symlink/path tests. **Effort: M.**

### 2.6 Stale `scan_runs.status='running'` recovery + scan concurrency lock + thread-safe RateLimiter — **Open**

- `start_scan` inserts `status='running'` (`services/scan.py:773-787`), does the
  fetch/pipeline work, and only finalizes at the end (`services/scan.py:849-857`);
  no `try/except/finally` or startup/maintenance recovery exists, so a killed worker
  or raised exception leaves a run `running` forever.
- There is no per-account/global scan lock; manual sync routes run in FastAPI's
  threadpool and can overlap each other and the scheduler (scheduler only holds its
  own DB lock around its tick). `RateLimiter` is an unsynchronized dict/deque
  (`sources/rate_limit.py:14-39`); `SchedulerWorker.stop` joins only 5 s
  (`scheduler_worker.py:54-58`). No concurrency/stale-run tests exist.
- **Acceptance:** finalize/fail `running` runs in `finally`; mark stale runs on
  startup and in `maintenance`/scheduler cleanup with a documented threshold; add a
  shared per-account/global scan lock (manual + scheduled) with contention tests;
  make `RateLimiter` (and in-memory test/export cooldown maps) thread-safe. **Effort: M.**

### 2.7 LLM budget enforcement for `plan_query` / `suggest_draft` — **Open**

- `plan_query` and `suggest_draft` only check that `max_calls >= 1` and
  `max_tokens >= 200`, call the provider, then compare the single response's tokens
  against the per-run token cap (`services/llm/service.py:271-340`, `:525-590`).
  Neither counts prior calls/tokens; `run_id` is recorded as `None` for both
  (`:287,318,568`). Only `explain_matches` queries prior usage for the current run
  (`:384-397`).
- This contradicts `spec/SPEC-llm-agent.md:202-203` ("before call check budget").
  Repeated manual draft generations for different jobs can bypass the per-run cap.
- **Acceptance:** define the scope for plan/draft (per run/action window), count
  prior calls/tokens before each provider call, enforce both `max_calls_per_run` and
  `max_tokens_per_run`, record `budget_exceeded` without calling the provider, add
  fake-provider call-count tests, and update spec/UI. **Effort: S–M.**

### 2.8 Migration runner `;` splitting + upgrade-path tests — **Open**

- `_split_sql` naively splits on every `;` and strips comment lines
  (`storage/db.py:18-25`); future SQL with triggers, strings, or comments containing
  semicolons breaks. `migrate()` only checks applied versions and has no guard when
  the DB has a version newer than the code (`storage/db.py:67-101`), which matters if
  rolling back code against a newer DB.
- There is no migration upgrade test (all tests build a fresh DB) and no applied-
  version-newer test.
- **Acceptance:** semicolon-safe SQL statement handling (or a migration format/
  guard/parser tested on a trigger + quoted `;`), an upgrade test from every previous
  schema snapshot to current (and data preservation), and a clear error when
  `schema_migrations` contains a version not known to the code. **Effort: S–M.**

### 2.9 CV/resume upload validation — **Open (low risk)**

- `_validate_resume` trusts the client `Content-Type`, checks 1..5 MiB, checks
  `%PDF-` prefix or ZIP magic `PK\x03\x04` for DOCX, and UTF-8 for text
  (`services/profiles.py:546-563`); multipart upload then reads at most 5 MiB+1
  (`web/profile_routes.py:880-885`). No DOCX ZIP member validation/uncompressed-size
  limit, no PDF structure/EOF check.
- Files are never parsed/executed, stored encrypted under random UUID filenames
  (`services/profiles.py:565-630`), with CSRF/auth — so impact is low locally, but it
  falls short of OWASP File Upload guidance ("don't trust Content-Type", validate
  content/signature, size limits; AV/CDR where applicable).
- **Acceptance:** validate DOCX with stdlib `zipfile` (required `[Content_Types].xml`
  and `word/document.xml`/`_rels`, member count and uncompressed-size caps), basic PDF
  header/trailer sanity, reject spoofed/truncated files, keep random encrypted
  storage + 5 MiB cap, add malformed/ZIP-bomb tests, and document that no renderer/
  AV is used. **Effort: S.**

### 2.10 Backup / restore / master-key rotation ops — **Mostly closed / Partial**

- **Closed:** `rotate-master-key` CLI (`cli.py:380-422`), atomic `.master.key.new`
  pending promotion/recovery on restart (`vault/service.py:47-77,200-267`), tests for
  rotation/restart/tamper/recovery (`tests/test_vault.py:142-197`); runbook now
  handles optional env files, fresh restore directory, Python SQLite backup API, and
  post-restore decryption verification (`docs/operations.md:69-155`).
- **Remaining:** no committed backup/restore drill script or automated test; restore
  still includes `.master.key` inside the whole-data tar by default while prose
  recommends separate key storage (`docs/operations.md:73,102-105`); the SQLite
  online example still assumes the external `sqlite3` CLI and duplicates the
  "Without stopping..." paragraph (`docs/operations.md:107-121`); rotation with
  `RJA_DATA_KEY` remains manual (documented). `scripts/live_transport_smoke.py:30`
  still leaves a `/tmp/rja-transport-*` dir containing generated key/cert/SQLite DB
  (no `finally` cleanup).
- **Acceptance:** add a script/test drill (SQLite online backup API + fresh dir +
  decrypt check + tamper check + cleanup), make split key/archive handling explicit
  in the default procedure, remove/clarify the `sqlite3` CLI duplicate, and clean the
  smoke temp dir in `finally`. **Effort: S.**

### 2.11 Health / CI / audit / browser reproducibility / docs-tests — **Partial / Open**

- **Closed:** `/healthz` checks DB `SELECT 1` and vault key check and returns 503
  with accurate `db`/`vault` status (`web/app.py:398-417`); CI runs the offline local
  TLS smoke (`ci.yml:23`). **Gap:** only the success path is tested
  (`tests/web/test_foundation_auth.py:25-29`); no failure-path tests for DB/vault
  -> 503.
- **Open — Actions pinning + Node 20:** `.github/workflows/ci.yml:16-17` uses
  mutable tags `actions/checkout@v4` and `astral-sh/setup-uv@v5`. Their `action.yml`
  runs declare `using: node20`; GitHub's changelog deprecates Node 20 actions and
  scheduled default Node 24 migration/removal (June 16/Sep 23 2026). GitHub security
  guidance recommends full-length commit SHA pinning (or workflow dependency
  lockfiles, now GA). Update to Node24-capable releases and pin SHAs.
- **Open — supply-chain/secret/dependency audit:** no dependency vulnerability audit
  (e.g. `pip-audit`/OSV/`uv export` + scanner; `uv 0.9.30` has no `audit` command),
  no secret-scanning/gitleaks job, no Dependabot config, no CodeQL; only
  `permissions: contents: read` and 10 min timeout are present.
- **Open — browser/axe reproducibility:** no committed Playwright/axe harness,
  package metadata, or CI job; audits are local manual evidence
  (`docs/live-smoke.md:98-107`).
- **Open — docs/tests drift:** `docs/architecture.md:6` still says "214 passed +
  2 skipped" while actual/other guides say 218 (`README.md:496`, `docs/CONTEXT.md:6`,
  `docs/README.md:3`); `test_docs_consistency.py` does not guard numeric test
  baselines. Missing tests: session expiry/revocation/fixation, broad cross-account
  route matrix beyond profile/inbox (`tests/web/test_foundation_auth.py:303-374`
  covers only profile + inbox), health failure 503, chunked body, migration upgrade,
  upload failure, orphan resume cleanup, delete failure paths. `maintenance --once`
  accepts `--once` but ignores it (`cli.py:103-108,362-378`); maintenance does not
  install log redaction (low impact today).
- **Acceptance:** pin/upgrade Actions to Node24 SHAs (or lockfile), add dependency +
  secret audit and reproducible Playwright/axe job (or documented release gate),
  add missing regression tests, fix stale counts and add a count/claim consistency
  check, decide `--once` semantics. **Effort: M.**

### 2.12 License / repository history / release hygiene — **Open**

- No `LICENSE` file; README says no license yet (`README.md:649-653`). Repository is
  private because an old commit in history still contains a pre-sanitization
  host path/IP (`docs/audits/docs-and-repo-verification-2026-12-24.md:26-31`);
  history has not been rewritten. No `SECURITY.md`/contribution guide/CHANGELOG.
- **Acceptance:** decide distribution terms; if public, choose/add a license and
  rewrite history (or keep private and document that); add a security reporting
  contact if distribution is planned. **Effort: decision + S.**

### 2.13 Host systemd user unit — **Open**

- Observed host unit: mode `664` (group-writable, so a group member can alter
  `ExecStart`), `NoNewPrivileges=true`, `PrivateTmp=true`, `UMask=0077`, but
  `ProtectSystem=no`, `ProtectHome=no`, `MemoryMax=infinity`,
  `RestrictAddressFamilies=~` (observed via `systemctl --user show`), no
  `ReadWritePaths` or device/kernel sandboxing.
- **Newly observed bug:** the unit has a non-optional
  `EnvironmentFile=.../opencode-go.env`, while `docs/operations.md:52-56` documents
  that file as optional ("only if optional AI is used"). systemd's `EnvironmentFile=`
  docs state that a missing/unreadable file makes the service fail to start unless
  the path is prefixed with `-`. On a fresh host without AI, the documented unit
  would not start.
- **Acceptance:** chmod unit `600`/`644`; use `EnvironmentFile=-...` for optional
  files; add `ProtectSystem=strict`/`ProtectHome=read-only` with needed read-only
  paths and `ReadWritePaths=<data-dir>`, `PrivateDevices=yes`,
  `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, kernel/control-group and
  personality protections, and a bounded `MemoryMax`; verify with
  `systemd-analyze verify` and service restart (including absent optional env file).
  Keep any sanitized example free of host paths/IPs. **Effort: S.**

### 2.14 Production data owner / first-run implications — **Partial / operational**

- Deployed `data/` already has an owner (`/setup` redirects to `/login`); fresh
  first-run UAT must use a separate temp data dir or move data aside per
  `docs/audits/readiness-verification-2026-12-26.md:57-64`. Data dir/key modes are
  `700`/`600`.
- `/setup` is open to whoever reaches a zero-account instance first; there is no
  setup token. That is acceptable only on loopback/private transport and with the
  owner created immediately. No password-reset/self-service recovery exists
  (deferred); losing the owner password requires restoring a backup, and losing
  `.master.key` makes data unrecoverable. These recovery/first-claim caveats are not
  clearly documented in the UAT/user guide.
- **Acceptance:** add UAT prerequisite text (fresh dir, first-claim warning, backup
  before destructive tests, no password reset, key-loss recovery); consider a
  one-time setup secret or explicit `RJA_SETUP_TOKEN` if setup can ever be reachable
  off loopback. **Effort: S (docs) / M if code.**

---

## 3. Gaps not carried into the 2026-12-26 residual list (overlooked/partial)

- **Optional `EnvironmentFile` vs documented optional AI env** — makes a fresh
  host service fail to start (§2.13); verify and add `-` prefix/template.
- **Duplicate profile-delete implementations** (`ProfileService.delete_profile`
  and `DeleteService.delete_profile`) both swallow filesystem errors; fixing one
  without the other leaves inconsistent behavior.
- **Resume orphan cleanup exists but is untested and incomplete** — it covers only
  `profiles/*/resumes/*.enc`, not orphan account keys/secrets/account directories,
  and can raise on `unlink` errors (`services/privacy.py:952-969`).
- **`/healthz` failure path untested** — DB/vault failure 503 behavior has code but
  only the success test exists.
- **In-memory cooldowns are per-process, reset on restart, and not thread-safe**
  (`ExportService._last_export`, `DeliveryService._last_test`) — part of the
  throttle/rate-limit debt.
- **`scripts/live_transport_smoke.py` temp-dir leak** — generated private key/cert +
  SQLite DB left in `/tmp/rja-transport-*` (no `finally` cleanup).
- **Docs test-count drift** — `docs/architecture.md:6` stale at 214; the docs
  consistency test does not enforce counts/claims such as "pinned".
- **`maintenance --once` flag is parsed but ignored** (`cli.py:362-378`), and
  maintenance does not install log redaction (harmless while it only prints counts).
- **No password-reset/recovery documentation** for local users; no setup-claim
  warning in the fresh-UAT instructions.
- **Proxy-header trust guidance absent** — Uvicorn trusts forwarded headers from
  loopback by default; `X-Forwarded-Proto` is also trusted unconditionally by app
  middleware for HSTS/Secure decisions.

---

## 4. Categorization

### (1) Genuinely required before controlled UAT

No **offending code path** was found that blocks the scoped fixture/offline,
single-user loopback UAT; B1–B4 closure evidence still holds, and the offline suite
is green (`218 passed, 2 skipped`). The required non-manual/operational
prerequisites are:

1. **Fresh first-run instance:** use a separate temp `--data-dir` (or move existing
   data aside per the runbook) because the deployed data already has an owner; run
   over loopback/trusted transport only; create the owner immediately (no setup
   token) before exposing the port.
2. **Backup before destructive UAT:** preserve the current data dir/key (and verify a
   restore) before testing delete/account/privacy flows; remember there is no
   password-reset path.
3. **Fresh-host systemd deployment:** fix the optional `EnvironmentFile` (`-` prefix)
   and unit permissions if using the systemd path on a new host; otherwise use the
   documented `web --port 8766 --data-dir /tmp/rja-uat-data --no-scheduler` CLI path.
4. **Scope/test-data expectations:** synthetic fixtures only; do not configure real
   SMTP/webhooks/live AI as part of the offline gate; keep `RJA_COOKIE_SECURE`/
   `RJA_TRUSTED_HOSTS` aligned if using HTTPS/Tailnet.

### (2) Should-fix hardening/debt (required before calling it "done")

In rough priority order (all remain open at `2c4fd2b` unless noted):

1. **P1 — Request-body ceiling stream enforcement** (§2.2) — README claims a 6 MiB
   ceiling that chunked requests bypass.
2. **P1 — Re-auth/export/delete/password-change failure throttles + unknown-email
   timing** (§2.3), replacing in-memory cooldowns; per-IP/global login limit.
3. **P1 — Delete integrity/concurrency:** surface filesystem errors, make
   account-key/secret deletion atomic, extend/test orphan cleanup; stale `running`
   scan recovery; scan lock; thread-safe `RateLimiter` (§2.5–2.6).
4. **P1 — LLM per-run budget for `plan_query`/`suggest_draft`** (§2.7); matches
   documented spec promise.
5. **P1 — DNS-rebinding IP pinning** for sources/SMTP/webhooks (§2.1); source risk
   lower due fixed hosts, delivery is the real exposure.
6. **P1 — CI/ops closure:** Node24 Actions/upgrade + full-SHA pinning, dependency/
   secret audit, reproducible browser/axe job, health-503/migration/session/
   cross-account tests, docs-count fix (§2.11).
7. **P2 — State-changing GET/Origin/proxy-header/cookie hardening** (§2.4); upload
   validation (§2.9); migration parser/upgrade guard (§2.8); backup/restore drill
   script + smoke cleanup (§2.10); host systemd hardening + optional env fix (§2.13).

### (3) Deferred / blocked product scope (not required for this review-only workbench)

- Real application submission (V2/T8): browser form automation, ATS account
  creation, CAPTCHA/OTP bypass, employer email, auto-submit — explicitly blocked
  pending user approval, criteria/profile/consent, legal/ToS and HITL design.
- Paid freehire plans/original employer links; additional public ATS adapters;
  hosted multi-tenant deployment; SMTP invite/password reset; async scan progress;
  multi-worker scheduler; SMS/push channels; optional-AI vault-secret UI; OAuth/SSO/
  MFA/WebAuthn; encrypted export ZIP; formal GDPR/legal/DLP compliance; AV/CDR-grade
  file scanning.
- License choice/distribution/history rewrite (§2.12) is a product/owner decision,
  not a code feature — but it must be resolved before redistribution.

### (4) Manual-only (must be executed by a human and recorded)

- Fresh first-run flow on a fresh data dir: `/setup` lock after owner, consent,
  locale switch, invites/member isolation, disable/reenable, password change
  (sessions revoked), logout, no default credentials.
- Human usability/non-technical job-seeker sessions in EN and ID; native Indonesian
  copy review.
- Screen-reader/keyboard WCAG 2.2 pass (NVDA/VoiceOver): focus order/visibility,
  error focus, evidence selection, 200% zoom/reflow, target size 2.5.8, focus not
  obscured 2.4.11, redundant entry 3.3.7, accessible authentication 3.3.8, contrast
  1.4.3/focus 2.4.7.
- Live read-only source smoke and fresh robots/terms check; verify guest limits,
  no `/api/v1/go/` or paid `/data/jobs/*`, `ignored_params`/429 handling, and
  zeroghostjobs caveats.
- Real external SMTP (STARTTLS/SSL), HTTPS webhook (HMAC/idempotency/retries), TLS/
  reverse-proxy/Tailnet config (`RJA_COOKIE_SECURE`, trusted hosts, forwarded IPs).
- Real backup/restore drill on the host, key-loss/recovery drill, master-key rotation
  with offline key backup, and verify encrypted profile/CV/draft decrypt.
- Live optional OpenCode Go flow (pinned `deepseek-v4.1-flash`, consent/budgets/
  fallback, no key in logs/export); vault secret lookup path.
- Scheduler/outbox real-time/DST/timezone behavior; disabled accounts not scheduled;
  browser/device matrix (Firefox/Safari, real mobile), manifest/icons in light/dark.
- Host ops: service start/restart/status, lingering, journald redaction/logs,
  `git status` clean after backup/env operations.

---

## 5. Checklist / acceptance criteria

**Closed at `2c4fd2b` (verified, keep regression coverage):**
- [x] B1 retention cleanup prunes scan matches/fetches/runs per account and keeps
      digest-linked metadata until digest expiry (`tests/test_privacy_data.py:393-460`;
      `services/privacy.py:846-950`).
- [x] B2 all live source adapters default to safe allowlist/SSRF/size transport;
      error bodies capped; empty resolver rejected
      (`sources/freehire.py:411-423`, `sources/zeroghostjobs.py:223-235`,
      `sources/http.py:45-70`, `tests/test_sources_scan.py:453+`).
- [x] B3 scheduler skips disabled accounts/clears next_run; lock TTL 60 min renewed
      with current clock, fail-closed ownership check
      (`services/scheduler.py`, tests `tests/test_scheduler_delivery.py:512-601`).
- [x] B4 backup runbook updated for optional env/fresh restore/SQLite backup API/
      decrypt check; rotation CLI + crash-recoverable pending key
      (`docs/operations.md:69-155`, `cli.py:380-422`, `vault/service.py:47-77,200-267`,
      `tests/test_vault.py:142-197`).
- [x] `/healthz` DB + vault key check with 503 statuses (`web/app.py:398-417`);
      **add failure tests**.
- [x] GET exceptions documented in `spec/SPEC-identity.md:177`;
      `.gitignore` backup/key/db patterns (`ci.yml` runs local TLS smoke too).

**Remaining checklist:**
- [ ] Stream-enforced 6 MiB body ceiling (chunked/no-Content-Length tests).
- [ ] Persistent per-action re-auth failure throttles for export/delete/password
      change + uniform timing dummy Argon2 verify for unknown/disabled login;
      per-IP/global login limit; remove reliance on in-memory cooldowns.
- [ ] Delete failures surfaced; account keys/secrets atomic with account delete;
      orphan sweep covers resumes/keys/secrets/dirs and is tested.
- [ ] Stale `running` scan recovery; scan concurrency lock; thread-safe rate limiter.
- [ ] LLM budget enforced before provider calls for plan/draft/explain; tests + spec.
- [ ] DNS-rebinding IP pinning for sources/SMTP/webhooks; resolver-switch tests.
- [ ] Upload content validation (DOCX structure/ZIP limits, PDF sanity) + tests.
- [ ] Migration parser safe for triggers/strings + upgrade-path/newer-schema tests.
- [ ] Origin/Referer/Fetch-Metadata defense or POST+CSRF for GET mutations; trusted
      proxy/forwarded-header docs/config; `__Host-` decision; session expiry/
      revocation/fixation tests.
- [ ] Backup/restore drill script/test; split-key procedure clear; remove duplicate
      `sqlite3` CLI doc; clean smoke temp dir.
- [ ] CI Actions Node24 + commit-SHA pinning (or workflow lockfile); dependency +
      secret audit; reproducible browser/axe CI job; health 503/cross-account tests;
      fix stale docs count and add docs-claim consistency.
- [ ] Host systemd unit hardened/readable mode; optional `EnvironmentFile=-...`;
      `systemd-analyze verify`; absent optional env start test.
- [ ] Manual-only validation §4 recorded with date/commit/evidence.
- [ ] License/history decision; no PII/secrets/paths in tracked docs or git.
- [ ] UAT prerequisites documented: fresh data dir, first-claim warning, backup,
      no password reset / key-loss recovery.

---

## 6. Sources

**Primary external sources fetched/verified 2026-12-26 UTC**
- OWASP ASVS 5.0.0 (published 2025-05-30): https://owasp.org/www-project-application-security-verification-standard/ ;
  requirements: https://github.com/OWASP/ASVS/tree/master/5.0/en
- OWASP Top 10: https://owasp.org/Top10/
- OWASP Cheat Sheets:
  - Authentication (re-auth, uniform error responses, throttling):
    https://cheatsheetseries.owasp.org/cheatsheets/Authentication_Cheat_Sheet.html
  - Session Management (`__Host-` prefixed cookies, expiry/revocation):
    https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html
  - CSRF Prevention (state-changing GET, Origin/Referer/Fetch Metadata):
    https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html
  - File Upload (Content-Type untrusted, content/signature validation, limits):
    https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html
  - SSRF Prevention: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html
- SQLite WAL / backup / corruption guidance:
  https://www.sqlite.org/wal.html ; https://www.sqlite.org/backup.html ;
  https://www.sqlite.org/howtocorrupt.html ; https://docs.python.org/3/library/sqlite3.html
- Uvicorn settings/deploy (proxy headers default, `forwarded_allow_ips` default
  loopback): https://uvicorn.dev/settings/ ; https://uvicorn.dev/deployment/
- FastAPI/Starlette behind proxy/middleware:
  https://fastapi.tiangolo.com/advanced/behind-a-proxy/ ;
  https://starlette.dev/middleware/
- systemd exec (`EnvironmentFile=` missing file fails start unless `-` prefix;
  sandbox directives): https://www.freedesktop.org/software/systemd/man/latest/systemd.exec.html ;
  https://www.freedesktop.org/software/systemd/man/latest/systemd.service.html
- GitHub Actions security hardening (pin actions to full-length commit SHA or
  workflow dependency lockfile; least privilege): https://docs.github.com/en/actions/security-for-github-actions/security-guides/security-hardening-for-github-actions
- GitHub Actions Node 20 deprecation/migration dates:
  https://github.blog/changelog/2025-09-19-deprecation-of-node-20-on-github-actions-runners/
  (action manifests checked: `actions/checkout@v4` and
  `astral-sh/setup-uv@v5` declare `node20`; `actions/checkout@v5` and
  `astral-sh/setup-uv@v10.4.2` declare `node24`),
  https://github.com/actions/checkout/releases ; https://github.com/astral-sh/setup-uv/releases
- WCAG 2.2 (W3C Recommendation 2024-12-12):
  https://www.w3.org/TR/WCAG22/ ; Understanding criteria:
  https://www.w3.org/WAI/WCAG22/Understanding/accessible-authentication-minimum.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html ;
  https://www.w3.org/WAI/WCAG22/Understanding/redundant-entry.html

**Repository evidence**
- Current guides/specs: `README.md`, `docs/README.md`, `docs/CONTEXT.md`,
  `docs/architecture.md`, `docs/operations.md`, `docs/user-flow.md`,
  `docs/live-smoke.md`, `spec/SPEC-*.md`, `tasks/plan.md`, `AGENTS.md`.
- Prior snapshots: `docs/research/readiness-review-2026-12-24.md`,
  `docs/audits/readiness-verification-2026-12-26.md`,
  `docs/audits/docs-and-repo-verification-2026-12-24.md`.
- Fresh local verification: `uv run ruff check .` clean; `uv run pytest -q
  -o addopts=""` → 218 passed, 2 skipped; host service active; permissions/unit
  metadata as noted in §2.13–2.14.

**Claim limits:** static source/test/docs/ops audit plus offline suite only. No
external network, live source/LLM, real delivery, browser/axe, screen reader, native
Indonesian review, host backup/restore drill, dependency audit, or secret scan was
performed in this pass. "Open" means no implementation or verification evidence
exists in the repo; it is not a claim that a runtime is broken or exploited.
