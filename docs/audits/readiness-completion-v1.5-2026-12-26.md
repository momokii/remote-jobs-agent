# Readiness completion audit V1.5 — 2026-12-26

> **Historical snapshot (2026-12-26).** This file records verification evidence at
> this date/commit, not a current contract. Current guides: [`docs/README.md`](../README.md),
> [`docs/architecture.md`](../architecture.md), [`docs/operations.md`](../operations.md).

**Scope:** close the automatable residual items from
`docs/research/remaining-work-review-2026-12-26.md` after V1.4; leave only genuinely
manual/external checks and owner decisions.

## Closed in this pass

- **DNS pinning:** sources resolve once + validate all public IPs + connect pinned;
  delivery resolves once + pins SMTP/SMTP_SSL/webhook while preserving hostname/SNI;
  resolver-switch tests added; local TLS smoke still passes.
- **CSRF/proxy/session hardening:** Origin/Referer/Sec-Fetch-Site checks, null and
  cross-site rejection; `RJA_TRUSTED_PROXIES` IP/CIDR trusted only for forwarded
  HTTPS inference; session idle/absolute expiry, logout/password-change revocation
  and cross-account route matrix tests; generic login alert behavior retained.
- **Storage/uploads:** semicolon-safe migration splitter (quotes/comments/triggers),
  newer-schema guard, 009→current upgrade test; PDF EOF and DOCX ZIP structural
  validation with size/member/path/encryption limits; PDF/DOCX test fixtures updated.
- **Lifecycle/ops:** orphan vault rows + account directory sweep (symlink-safe,
  logged, idempotent); healthz 503 failure tests; maintenance `--once` semantics
  clarified if not already; backup/restore drill script tests SQLite online backup,
  restore decrypt, tamper detection, cleanup.
- **Supply chain/CI:** `pytest` 8.4.2 PYSEC-2026-1845 fixed by upgrading to 9.x;
  `pip-audit` dev dependency + CI step; `scripts/secret_scan.py` + CI step;
  Dependabot config for uv/actions/npm; pinned `setup-node@v5` (Node24) browser job;
  committed fixture server + Playwright/axe harness (`tools/browser-audit/`) with
  lockfile; `npm ci`/audit clean locally.
- **Docs/specs:** V1.5 delta spec, README/docs/CONTEXT/architecture/operations/
  live-smoke/AGENTS/tasks/module specs aligned; test counts refreshed.

## Review follow-ups (same day)

- Webhook response body capped at 64 KiB; pinned HTTP/SMTP transports try all
  validated IPs in order on connect failures (no retry after connect/send);
  SMTP_SSL closes raw socket on wrap failure and SNI is unit-tested.
- `X-Forwarded-Proto` uses the rightmost value appended by the closest trusted
  proxy (not client-controlled leftmost). Migration splitter ignores `END`
  identifiers inside triggers and detection is token-based. Backup drill strictly
  removes temp files and fails if no encrypted record was decrypted; test hygiene
  fixed. Browser audit verifies the real CSP header despite axe injection context.

## Fresh verification evidence

Results are recorded in `tasks/plan.md` and commit verification after the final
full run: `uv run ruff check .` clean; `uv run pytest -q -o addopts=""` offline
suite; `REMOTE_JOBS_AGENT_LIVE_SMOKE=1` opt-in read-only smoke; local TLS transport
smoke PASS; `uv run python scripts/secret_scan.py` PASS; `uv run pip-audit` clean;
`npm audit --prefix tools/browser-audit` clean; browser fixture + axe audit 0
violations/0 console errors; backup/restore drill tests pass; healthz live OK.

## Remaining (not automatable here / owner decisions)

- Real external SMTP (STARTTLS/SSL), HTTPS webhook, TLS reverse-proxy/Tailnet,
  live OpenCode draft review, and host backup/key-loss/rotation drill with real data.
- Human usability and native Indonesian review, screen-reader/keyboard WCAG pass,
  Firefox/Safari/device matrix, manifest/icon light-dark visual check.
- Host systemd extra sandboxing where the host rejects user-namespace/capability
  directives (conservative unit remains active; document per-host limits).
- License choice/repository-history rewrite before any public redistribution.
- Deferred product scope: real submission V2/T8, paid freehire links, additional ATS
  adapters, hosted multi-tenant, SMTP invite/password reset, async scan progress,
  multi-worker scheduler, push/SMS.
