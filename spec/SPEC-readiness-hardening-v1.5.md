# Spec delta: readiness hardening V1.5 (outbound pinning, request trust, storage/ops)

**Status:** implemented (2026-12-26).
**Parent specs:** `SPEC-sources-scan.md`, `SPEC-scheduler-delivery.md`,
`SPEC-identity.md`, `SPEC-privacy-data.md`, `SPEC-foundation.md`,
`SPEC-profiles.md`, `SPEC-sources-scan.md`.
**Context:** closes the remaining automatable items from
`docs/research/remaining-work-review-2026-12-26.md` before controlled manual UAT.

## 1. Outbound DNS pinning (TOCTOU / DNS rebinding)

- Source fetches resolve the allowlisted host **once**, reject empty/mixed/private
  results, then try validated public IPs in order for TCP connect while preserving
  the original `Host` header, TLS SNI, and certificate hostname verification.
  Redirects remain disabled. Webhook response bodies are capped (64 KiB).
- Webhook and SMTP/SMTP_SSL transports resolve once on configure and once on send;
  the send connects to the validated IP with the original hostname for TLS/EHLO.
  Webhook private-host relaxation remains forbidden; `RJA_ALLOW_PRIVATE_SMTP` only
  affects email host validation for local dev/test.
- Resolver-switch tests prove no second DNS lookup occurs during a send/fetch.

## 2. Request trust, CSRF fallback, sessions and cookies

- All POST CSRF validation checks `Origin`/`Referer`/`Sec-Fetch-Site`
  (`same-origin`/`none` allowed; `cross-site`/`same-site`/`null` rejected) plus the
  per-session/pre-auth CSRF token. Requests without browser metadata remain
  protected by the synchronizer token.
- `X-Forwarded-Proto` is trusted only when the direct peer is an IP/CIDR in
  `RJA_TRUSTED_PROXIES` (default loopback `127.0.0.1,::1`), using the rightmost
  value appended by the closest proxy; invalid entries fail startup with
  `ConfigurationError`. Uvicorn proxy-header trust must match.
- Session idle/absolute expiry, logout revocation, disabled-account revocation,
  password-change session revocation, and login fixation rotation are tested.
- Cookie names stay `rja_session`/`rja_preauth`: `HttpOnly`, `SameSite=Lax`,
  `Path=/`, `Secure` when HTTPS/trusted proxy/`RJA_COOKIE_SECURE`. `__Host-` is not
  forced because the documented private-network/Tailscale plain-HTTP deployment uses
  `RJA_COOKIE_SECURE=false`; cookie names/attributes must be reviewed if HTTPS-only
  is made mandatory.

## 3. Storage, uploads, lifecycle and health

- Migration SQL splitting handles quoted semicolons, comments, trigger/CASE
  `BEGIN...END` blocks (token-based trigger detection, `END` identifier lookahead); `migrate()` refuses a DB containing unknown newer schema
  versions; upgrade from schema 009 to current preserves data.
- Resume validation checks PDF header/EOF trailer and DOCX ZIP structure (required
  members, no encrypted entries, path traversal rejection, member/uncompressed
  limits); files remain encrypted under random UUID names and are never rendered or
  parsed by the app (no AV/CDR claim).
- Retention orphan sweep removes `account_keys`/`account_secrets` rows and account
  directories with no account row (symlinks skipped, failures logged, idempotent);
  healthz failure-path tests cover DB/vault 503 JSON.
- `maintenance --once` is documented as one bounded cleanup pass + exit (flag kept
  for compatibility), installs log redaction, and the CLI backup/restore drill
  (`scripts/backup_restore_drill.py`) checks SQLite online backup, fresh-dir restore,
  decryption (requires an encrypted record), tamper detection, and strict temp cleanup.

## 4. Tooling / supply chain

- Dev dependency `pytest` upgraded to `>=9.0.3,<10` after `pip-audit` found
  PYSEC-2026-1845 in 8.4.2; `pip-audit` added to dev dependencies and CI.
- CI runs `scripts/secret_scan.py` (high-confidence secrets/host paths/CGNAT IPs)
  and a browser/a11y job using committed `tools/browser-audit/` + fixture server;
  `actions/setup-node@v5` (Node24 runtime) pinned to a full commit SHA; Dependabot
  watches uv, GitHub Actions, and browser-audit npm deps.
- Browser/axe harness packages are pinned with `package-lock.json`; the fixture
  server is loopback/synthetic only and never uses real data.

## 5. Verification and remaining non-automatable scope

- Offline suite, opt-in live source smoke, local TLS smoke, live browser/axe audit,
  backup/restore drill, pip-audit, and secret scan must pass before claiming done;
  evidence is recorded in `docs/audits/readiness-completion-v1.5-2026-12-26.md`.
- Manual/external-only: real external SMTP/webhook/TLS, human usability and
  screen-reader/keyboard passes, native Indonesian review, Firefox/Safari/device
  matrix, live OpenCode review, host backup/key-loss drill with real data, and
  host-specific systemd sandboxing where the host rejects it.
- Owner/product decisions remain: license/visibility choice for public release (git
  history was sanitized/rewritten on 2026-12-26; old commit SHAs in dated notes are
  pre-rewrite); deferred product scope (submission V2/T8, paid links, extra ATS adapters, hosted
  multi-user, SMTP invite/password reset, async progress, multi-worker, push/SMS).
