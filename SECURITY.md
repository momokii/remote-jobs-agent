# Security policy

`remote-jobs-agent` is a local-first, **review-only** job search workbench. It never
submits applications, creates ATS accounts, bypasses CAPTCHA/OTP, or emails employers.
This document describes supported scope, reporting, and known boundaries.

## Reporting a vulnerability

Please report security issues **privately** using GitHub's private vulnerability
reporting for this repository (Security tab → Report a vulnerability) if available; do
not open a public issue with exploit details, secrets, personal data, CVs, API keys,
cookies, `.master.key`, or host-private paths/IPs. Include the affected version/commit,
impact, reproduction steps with synthetic data, and suggested remediation. We aim to
acknowledge reports and coordinate disclosure, but this is a small volunteer project
without a bug-bounty program or guaranteed SLA.

## Supported scope and deployment assumptions

- The app is designed for local/loopback use, or a private encrypted network/TLS
  reverse proxy with `RJA_COOKIE_SECURE=true` and exact `RJA_TRUSTED_HOSTS` /
  `RJA_TRUSTED_PROXIES`. Do not expose a plain-HTTP instance to the public internet.
- `/setup` is claimable by the first visitor while zero accounts exist; create the
  owner immediately on a fresh instance and do not expose an unclaimed instance.
- There is no password-reset flow. Losing the owner password requires restoring a
  backup; losing `.master.key`/`RJA_DATA_KEY` makes encrypted data unrecoverable.
- The UI export ZIP is not a full backup and excludes secrets/keys/caches; use the
  documented split key/archive backup and `scripts/backup_restore_drill.py`.
- Hardening implemented: Argon2id passwords, server-side sessions/CSRF + Origin/
  Referer/Fetch-Metadata checks, login/re-auth throttles, trusted-proxy forwarded HTTPS,
  AES-256-GCM vault, DNS-pinned public outbound connections, SSRF/allowlist/rate/size
  guards, CSP/security headers, bounded 6 MiB request bodies, structural PDF/DOCX
  validation, atomic account deletion, orphan sweep, log redaction, secret/history
  scanners and dependency audit in CI.
- Known limitations: uploaded PDFs/DOCX are validated structurally but never rendered
  or AV/CDR-scanned; source listings are advisory and may be stale/misclassified;
  optional LLM output is untrusted and falls back deterministically; webhook/SMTP
  credentials and user data are only as protected as the host and master key; browser/
  screen-reader/Firefox/Safari/mobile and real external integration checks remain
  manual. No zero-risk claim is made.

## Secret handling

Never commit `.env*`, `service.env`, `opencode-go.env`, `.master.key`, `*.key`, private
keys, API keys, cookies, SQLite/backup archives, CVs, or real profile data. Keep env
files mode `600` outside the repo and data dir mode `700`. The repository CI runs
working-tree and full-history secret scans (`scripts/secret_scan.py` and `--history`),
`pip-audit`, and `npm audit`; report suspected historical leaks privately so history
can be sanitized and the repository purged.
