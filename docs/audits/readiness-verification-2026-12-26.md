# Readiness verification — 2026-12-26

> **Historical snapshot (2026-12-26).** This file records pre-UAT verification as of
> that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may
> have changed since this snapshot.

Follow-up to `docs/research/readiness-review-2026-12-24.md`; goal: ensure the app is
ready for a controlled manual end-to-end UAT.

## Blockers closed in this pass

- **B1 retention / Data Inventory:** `RetentionService.cleanup` removes expired
  `profile_matches` and `scan_fetches`, deletes old `scan_runs` with no retained
  digest/outbox (cascading `scan_run_profiles`), keeps run metadata linked to a
  still-retained digest until digest expiry, and then removes unreferenced jobs.
  Thresholds are applied per account; fake-clock tests cover single-account
  cleanup, multi-account isolation (short retention for one account does not prune
  another), and digest-linked run metadata kept until digest expiry while matches/
  fetches are removed.
- **B2 source safety parity:** both source adapters now default to
  `make_safe_transport(...)`, so CLI, web scans, and opt-in live smoke all enforce
  HTTPS-only allowlist, public-IP DNS guard, no redirects, content-type and
  response-size limits. `http_get` caps HTTP error bodies; delivery public-host
  guard rejects empty resolver results. (DNS pinning/rebinding TOCTOU remains a
  documented defense-in-depth follow-up; fixed allowlisted hosts reduce exposure.)
- **B3 scheduler:** disabled accounts are excluded from scheduling and their
  `next_run_at` is cleared; lock TTL is 60 minutes and renewed with the current
  clock before each due scan; ownership loss aborts the tick and `finally` releases
  only its own lock; regression tests cover disabled-account skip and lock
  renewal/ownership check.
- **B4 backup/rotation:** runbook handles optional env files, restores into a fresh
  data directory (moving old data aside), documents SQLite backup API and decrypt
  verification. New CLI `rotate-master-key --data-dir <dir> --new-key-file <file>`
  re-wraps all account keys, atomically updates `.master.key` (0600), verifies key
  check, refuses env-key mode to avoid lockout; tested with restart/decrypt.
- **Health/CI/hygiene:** `/healthz` verifies DB + vault key check independently
  (503 with accurate `db`/`vault` status on failure; success JSON unchanged). `.gitignore` blocks `.sqlite3`, `.db`, `.master.key`,
  `*.key`, `*.pem`, backup archives. CI runs offline TLS transport smoke.
- **Docs/specs:** operations/README/user-flow/specs updated for the above; research
  findings retained as a dated snapshot.

## Fresh verification evidence

```text
uv run ruff check .                         → All checks passed!
uv run pytest -q -o addopts=""              → 218 passed, 2 skipped
REMOTE_JOBS_AGENT_LIVE_SMOKE=1 uv run pytest tests/test_live_smoke.py -q
                                            → 2 passed (freehire public API + zeroghostjobs, read-only)
uv run python scripts/live_transport_smoke.py → live_transport_smoke: PASS
Deployed login page (Chromium/axe, Tailnet URL) → 0 violations, lang=en→id switch, 0 console errors
Isolated backup/restore drill (online SQLite backup + .master.key copy to temp dir)
  → owner/profile decrypt OK; tamper rejected; temp dir removed
Service active; GET /healthz                → {"status":"ok","version":"0.1.0","db":"ok"}
```

## Before manual UAT (important)

- The deployed `data/` already has an owner (`/setup` redirects to `/login`). For the
  **fresh first-run test**, launch a separate instance with a temporary data dir
  (`uv run remote-jobs-agent web --port 8766 --data-dir /tmp/rja-uat-data
  --no-scheduler`) or move existing data aside per the backup/restore runbook.
- Use the Tailnet URL for the existing deployment; for HTTPS/reverse proxy set
  `RJA_COOKIE_SECURE=true` and update `RJA_TRUSTED_HOSTS`.
- Manual checks not covered by automated tests remain: real SMTP/HTTPS delivery,
  human usability/non-technical sessions, screen reader (NVDA/VoiceOver), native
  Indonesian review, multi-browser/mobile device, backup/restore on the actual host,
  and live optional AI draft review.

## Residual follow-ups (not blockers for controlled single-user UAT)

- Pin outbound connections to validated IPs / verify peer for stronger DNS-rebinding
  protection in sources, SMTP, and webhooks (source hosts are fixed allowlisted
  domains; delivery remains user-configured with public-IP/no-redirect guards).
- Vault rotation is crash-recoverable via `.master.key.new` promotion; still keep an
  offline key backup before rotating.
- Stream-enforce the 6 MiB body ceiling (currently checked from Content-Length plus
  per-route upload caps; chunked requests can bypass the header check).
- Throttle failed current-password attempts for export/delete/password-change;
  document `GET /locale` and mark-viewed as documented non-sensitive GET exceptions.
- Surface filesystem deletion errors (currently `shutil.rmtree(ignore_errors=True)`),
  make account-key/secret deletion atomic with account delete, and add stale
  `scan_runs.status='running'` recovery for killed workers.
- Enforce per-run token/call budget for `plan_query`/`suggest_draft`, not only match
  explanations.
- Add per-action failure throttles for export/delete/password-change (login already
  throttled); optionally add a committed backup/restore drill script (isolated drill
  performed manually and recorded above).
- Migration runner splits SQL on `;`; add upgrade-path tests/guarded parser before
  future trigger/string migrations. Pin GitHub Actions to commit SHAs, add
  dependency/secret audit + reproducible browser/axe CI job, and add a LICENSE when
  distribution terms are decided.
- Unit file on host is group-writable and minimally sandboxed; review hardening when
  editing the systemd unit. Repository remains private due to one legacy commit with
  pre-sanitization host path/IP in history.
