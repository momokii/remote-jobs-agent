# Operations Runbook — remote-jobs-agent (local-first)

Runbook for a single-process local deployment (for example a `systemd --user`
service reachable over a private encrypted network such as Tailscale, or behind a
TLS reverse proxy). Secrets are never written into this document or git; host
configuration lives in mode-`600` env files under `~/.config/remote-jobs-agent/`.

Placeholders used below: `<repo>` = checkout path, `<data-dir>` = `RJA_DATA_DIR`
(default `<repo>/data`), `<bind-host>` / `<port>` = `RJA_HOST` / `RJA_PORT`
(defaults `127.0.0.1` / `8765`), `<base-url>` = `http://<bind-host>:<port>` (or
`https://<host>` behind TLS). Keep real paths/IPs/credentials out of git.

## 1. Runtime model and health

| Item | Value |
|---|---|
| Process | Single Uvicorn worker; background `SchedulerWorker` thread unless disabled |
| Default bind | `127.0.0.1:8765` (loopback only) |
| Data dir | `<data-dir>` (mode `700`, gitignored); DB `<data-dir>/app.sqlite3`, master key `<data-dir>/.master.key` (mode `600`) |
| Service unit (example) | `~/.config/systemd/user/remote-jobs-agent.service` with `EnvironmentFile` entries or `Environment=` values loading `~/.config/remote-jobs-agent/*.env` |
| Health | `GET /healthz` → `{"status":"ok","version":"0.1.0","db":"ok"}` (checks DB and vault key check; 503 on failure) |
| Public assets | `/favicon.ico`, `/favicon.svg`, `/favicon-32.png`, `/apple-touch-icon.png`, `/manifest.webmanifest` |

Manual scans run synchronously in the request: the button shows a busy label and a
live region (`aria-live`), and the safe default budget is
`RJA_MAX_SOURCE_REQUESTS_PER_RUN=20` with bounded per-source timeouts, so a worst
case can take a while if sources are slow. For many profiles use per-profile scans
(from the dashboard/inbox/dossier) or the scheduler; scan-all is also available.
`GET /runs/{run_id}` shows fetch/warning/stats details.

```bash
systemctl --user status remote-jobs-agent.service
systemctl --user restart remote-jobs-agent.service
journalctl --user -u remote-jobs-agent.service -n 100 --no-pager -o cat
curl -fsS <base-url>/healthz
```

Bind to a private interface (e.g. a Tailscale IP) rather than `0.0.0.0` when remote
access is needed. Plain HTTP is only acceptable over an encrypted private transport
such as WireGuard/Tailscale; otherwise put TLS in front (reverse proxy or
`tailscale serve`) and set `RJA_COOKIE_SECURE=true`, plus `RJA_TRUSTED_HOSTS`
containing the exact host(s)/IP(s) clients use. `X-Forwarded-Proto: https` is
honored for secure-cookie/HSTS decisions **only** when the direct peer is in
`RJA_TRUSTED_PROXIES` (comma-separated IPs/CIDRs; default loopback
`127.0.0.1,::1`). If the reverse proxy runs on another host, add its IP/CIDR to
`RJA_TRUSTED_PROXIES` and keep Uvicorn `FORWARDED_ALLOW_IPS` aligned; do not add
untrusted client ranges. Never expose the app to the public internet without TLS
and a deliberate host/port review.

### Example systemd user unit (sanitized)

Keep the unit file readable only by the owner (`chmod 600`). Prefer `-` before
optional environment files so a host without AI configuration still starts:

```ini
[Unit]
Description=remote-jobs-agent local web workbench
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
WorkingDirectory=<repo>
Environment=PYTHONUNBUFFERED=1
Environment=PYTHONDONTWRITEBYTECODE=1
EnvironmentFile=<config-dir>/service.env
EnvironmentFile=-<config-dir>/opencode-go.env
ExecStart=<repo>/.venv/bin/remote-jobs-agent web
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=read-only
ReadWritePaths=<data-dir>
RestrictNamespaces=yes
RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6
RestrictRealtime=yes
RestrictSUIDSGID=yes
LockPersonality=yes
UMask=0077
MemoryMax=512M

[Install]
WantedBy=default.target
```

Replace `<repo>` and `<config-dir>` with host paths (keep them out of git); verify
with `systemd-analyze verify` and a restart including the case where
the optional AI env file is absent (`EnvironmentFile=-...` must be used for optional
files; without `-` a missing file prevents startup). Keep unit mode `600`/`644`.
The unit above uses the directives supported by an unprivileged systemd user
manager on the deployment host. `PrivateDevices=yes`, `ProtectKernelTunables=yes`,
`ProtectKernelModules=yes`, and `ProtectControlGroups=yes` caused
`status=218/CAPABILITIES` on this host's user manager and were intentionally omitted;
add host-specific directives incrementally with `systemd-analyze --user verify` and a
service restart, and remove unsupported ones rather than leaving the service down.
`ReadWritePaths` must point at the real data dir; config/env files stay read-only.

## 2. Environment files (never commit)

Put service configuration outside the repository, e.g.:

- `~/.config/remote-jobs-agent/service.env` (mode `600`):
  `RJA_DATA_DIR`, `RJA_HOST`, `RJA_PORT`, `RJA_TRUSTED_HOSTS`,
  `RJA_COOKIE_SECURE=false|true`, `RJA_TRUSTED_PROXIES`,
  `RJA_SCHEDULER_ENABLED`, `RJA_SCHEDULER_POLL_SECONDS`. (`RJA_ENV` is accepted as
  reserved validation-only `dev`/`prod`; it currently has no runtime behavior and is
  not required in the env file.)
- `~/.config/remote-jobs-agent/opencode-go.env` (mode `600`):
  `OPENCODE_GO_BASE_URL=https://opencode.ai/inference/go/openai/v1`,
  `OPENCODE_GO_API_KEY=...` (only if optional AI is used).
- Optional host-only overrides: `RJA_DATA_KEY` (base64 32-byte master key
  alternative to `.master.key`), `RJA_ALLOW_PRIVATE_SMTP=1` (email local dev/test
  only), `RJA_LLM_ALLOW_INSECURE_HTTP=1` (loopback LLM dev only),
  `RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE` (1–300, default 60),
  `RJA_MAX_SOURCE_REQUESTS_PER_RUN` (freehire fetch budget per scan run, 1–60,
  default 20; zeroghostjobs adds one shared fetch),
  `RJA_SOURCE_CACHE_TTL_SECONDS` (0–86400, default 300).

The repository `.gitignore` blocks `.env*`, `*.env`, `opencode-go.env`,
`service.env`, `data/`, `profiles/`, `out/`, `cv/`, `resume/`, `applications/`,
`logs/`, `criteria.json`, and `candidate_profile.json`. Keep the data dir mode
`700` and the key/env files mode `600`.

## 3. Backup and restore

Back up **all** of:

1. the SQLite database (consistent online copy or stopped-service archive) plus
   encrypted resume/account files — the default procedure below keeps `.master.key`
   **out** of the data archive for split-key separation;
2. the master key separately: `<data-dir>/.master.key` copied to a protected path
   (`chmod 600`) or `RJA_DATA_KEY` in the protected env backup;
3. the env files under `~/.config/remote-jobs-agent/`.

Never commit backups, `.master.key`, env files, or PII-bearing data. Prefer stopping
the service briefly for a consistent copy, then store the data archive and key on
different protected media where practical:

```bash
# Backup with split key/archive (recommended)
systemctl --user stop remote-jobs-agent.service
STAMP=$(date +%Y%m%d-%H%M%S)
DATA_DIR_PARENT="$(dirname "<data-dir>")"
DATA_DIR_NAME="$(basename "<data-dir>")"
tar -C "$DATA_DIR_PARENT" --exclude="$DATA_DIR_NAME/.master.key" \
  -czf /path/secure/rja-data-$STAMP.tgz "$DATA_DIR_NAME"
cp "<data-dir>/.master.key" /path/secure/rja-master-$STAMP.key
chmod 600 /path/secure/rja-master-$STAMP.key /path/secure/rja-data-$STAMP.tgz
# Config backup works even when optional opencode-go.env is absent:
ENV_FILES=()
for f in service.env opencode-go.env; do
  [ -f "$HOME/.config/remote-jobs-agent/$f" ] && ENV_FILES+=("$f")
done
if [ "${#ENV_FILES[@]}" -gt 0 ]; then
  tar -C "$HOME/.config/remote-jobs-agent" -czf /path/secure/rja-config-$STAMP.tgz \
    "${ENV_FILES[@]}"
  chmod 600 /path/secure/rja-config-$STAMP.tgz
fi
systemctl --user start remote-jobs-agent.service
curl -fsS <base-url>/healthz
```

For an online SQLite copy without stopping the service, use Python's built-in
backup API for `app.sqlite3`, then copy the encrypted `accounts/` tree and key
separately (do not copy a live `-wal`/`-shm` pair by hand):

```bash
python3 -c 'import sqlite3; s=sqlite3.connect("<data-dir>/app.sqlite3"); d=sqlite3.connect("/path/secure/app.sqlite3"); s.backup(d); d.close(); s.close()'
```

A single stopped-service archive that includes `.master.key` is simpler for
isolated testing, but is not the recommended default because one archive then
contains both ciphertext and key. The UI export ZIP is **not** a full backup: it
deliberately excludes secrets, vault keys, caches, security events, other accounts,
and logs.

Restore into a fresh/empty data directory (never over live SQLite/WAL files):

```bash
systemctl --user stop remote-jobs-agent.service
DATA_DIR_PARENT="$(dirname "<data-dir>")"
DATA_DIR_NAME="$(basename "<data-dir>")"
[ -e "<data-dir>" ] && mv "<data-dir>" "<data-dir>.pre-restore-$(date +%Y%m%d-%H%M%S)"
tar -C "$DATA_DIR_PARENT" -xzf /path/secure/rja-data-YYYYMMDD-HHMMSS.tgz
cp /path/secure/rja-master-YYYYMMDD-HHMMSS.key "<data-dir>/.master.key"
chmod 700 "<data-dir>"
chmod 600 "<data-dir>/.master.key"
mkdir -p ~/.config/remote-jobs-agent
[ -f /path/secure/rja-config-YYYYMMDD-HHMMSS.tgz ] && \
  tar -C ~/.config/remote-jobs-agent -xzf /path/secure/rja-config-YYYYMMDD-HHMMSS.tgz
chmod 700 ~/.config/remote-jobs-agent
chmod 600 ~/.config/remote-jobs-agent/*.env 2>/dev/null || true
systemctl --user start remote-jobs-agent.service
curl -fsS <base-url>/healthz
git -C <repo> status --short   # confirm no env/secret files leaked into the repo
```

Verify restore beyond `/healthz` with the committed drill script (SQLite online
backup API, fresh restore dir, forward migration check, decrypt first resume/
profile/draft, tamper a key copy, cleanup):

```bash
uv run python scripts/backup_restore_drill.py --data-dir <data-dir>
# prints JSON report + backup_restore_drill: PASS
```

The drill requires a file-based `.master.key` and at least one encrypted resume,
profile-data, or draft record to decrypt; otherwise it fails instead of reporting a
hollow pass. It never prints secret material.

If the restore is invalid, stop the service and move the pre-restore directory
back. Never mix a restored `app.sqlite3` with old `-wal`/`-shm` files. Keep a
secure offline copy of `.master.key`; losing it (and having no `RJA_DATA_KEY`)
makes encrypted profiles, resumes, drafts, caches, and channel configs
unrecoverable. SQLite migrations run forward on startup; never roll back database
files without a matching data backup.

## 4. Logs and retention

- The app writes logs to stdout/stderr only (systemd journald in service mode);
  no application log files are created. Data Inventory lists logs as
  `journald (systemd) / stderr` (not deletable from the app). Manage retention with
  journald (e.g. `journalctl --vacuum-time=...`).
- Application logging goes through `install_log_redaction()` to mask passwords,
  tokens, secrets, API keys, and sensitive fields. Do not add request bodies, full
  query strings, auth/cookie headers, LLM prompts, or email/webhook payloads to
  logs.
- `RetentionService.cleanup()` runs periodically from the scheduler worker and via
  `remote-jobs-agent maintenance --once --data-dir <data-dir>` (the command always
  performs one bounded pass and exits; `--once` is accepted for compatibility). It
  also removes orphan vault rows and account directories, then prunes expired
  job cache, LLM cache/usage, digests/outbox, security events, sessions, and
  unreferenced jobs according to the per-account retention settings (defaults: job
  cache 30 days, LLM cache 7 days, digests 30 days, outbox 30 days, LLM usage 90
  days, security events 90 days; admin UI bounds apply). There is no rotating file
  handler; if adding file logging later, add rotation and update Data Inventory.

## 5. SMTP / webhook / LLM

- **Rotating the vault master key (file key source):** stop the service, generate a
  new base64 32-byte key file (`python3 -c "import base64,secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())" > /path/secure/new.key; chmod 600 /path/secure/new.key`), run
  `uv run remote-jobs-agent rotate-master-key --data-dir <data-dir> --new-key-file /path/secure/new.key`,
  then restart and check `/healthz`. The command re-wraps all account keys, updates
  `.master.key` atomically (mode 600), and verifies the new key; keep an offline copy
  of the new key. Rotation with `RJA_DATA_KEY` env is manual: generate/update that env
  value consistently instead (the CLI refuses env-key mode to avoid lockout).
- **OpenCode Go (optional):** `OPENCODE_GO_BASE_URL=https://opencode.ai/inference/go/openai/v1`
  and `OPENCODE_GO_API_KEY` in a mode-`600` service env file (or vault secret lookup
  key `llm.opencode_go_api_key`). Model is locked to `deepseek-v4.1-flash`; the
  provider sends the required `x-opencode-session` header. Enable AI per profile
  (`enabled` + `allow_profile_data`) and run a scan; fallback is deterministic on
  any failure/budget/config issue. Rotate the key by updating the env file,
  restarting, checking `/healthz`, and running a scan; the old key is not stored in
  DB/logs.
- **SMTP:** configure host (public DNS, guarded against private/loopback IPs),
  port 1–65535, `starttls` or `ssl`, username/password (encrypted in vault),
  from/to addresses. Test button sends a rate-limited (1/minute) test message.
  Email is only enqueued for **scheduled** scans when both the profile delivery
  toggle and the configured/enabled account channel allow it. `RJA_ALLOW_PRIVATE_SMTP=1`
  is only for local dev/test (e.g. the TLS smoke script) and never relaxes webhook
  guards.
- **Webhook:** requires `https://`, a public host (private/loopback/metadata IPs
  blocked on configure and send), and a ≥16-character secret stored encrypted.
  Requests include `X-RJA-Signature: sha256=<HMAC-SHA256 hex>`,
  `X-RJA-Idempotency-Key`, and `X-RJA-Event`; outbox retries up to 3 attempts with
  60 s/300 s backoff. Test sending via `/settings/delivery` (rate-limited 1/minute).
- **Local transport smoke (no external network):**
  `uv run python scripts/live_transport_smoke.py` exercises SMTP STARTTLS and HTTPS
  webhook HMAC against local TLS sinks; expected final line
  `live_transport_smoke: PASS`. It also runs in CI. Never use its resolver
  stub/private-SMTP flag in production.

## 6. Update and rollback

```bash
# from the repo; working tree should be clean and commit present
git status --short
uv sync --locked
uv run ruff check .
uv run pytest                 # offline; live smoke skipped by default
uv run python scripts/secret_scan.py
uv run python scripts/secret_scan.py --history
uv run pip-audit --progress-spinner off
systemctl --user restart remote-jobs-agent.service
curl -fsS <base-url>/healthz
```

Rollback: check out the previous commit, `uv sync --locked`, run tests, restart the
service. Protect `<data-dir>` with a backup before any rollback; migrations only run
forward on startup.

## 7. Access, first-run, and quick checks

- `/setup` is open only while zero accounts exist; after the first owner is created,
  `/setup` locks (redirects to `/login`) and other pages redirect to `/login` when
  signed out.
- New members are created only via owner invitations at `/accounts` (absolute URL,
  removable/revocable and recreatable). Do not share owner credentials.
- If the private IP/host or TLS setup changes, update `RJA_HOST`/`RJA_TRUSTED_HOSTS`/
  `RJA_COOKIE_SECURE` in the env file and restart.

```bash
systemctl --user is-active remote-jobs-agent.service
curl -fsS <base-url>/healthz
curl -sS -o /dev/null -w 'setup=%{http_code}\n' <base-url>/setup
curl -sS -o /dev/null -w 'favicon=%{http_code}\n' <base-url>/favicon.ico
journalctl --user -u remote-jobs-agent.service -n 30 --no-pager
```

Automated checks cover the offline suite, local TLS transport smoke, backup/restore
drill, secret scan, dependency audit, browser/axe fixture audit, and the fresh
first-run browser E2E `tools/browser-audit/e2e.mjs` (see
[`docs/live-smoke.md`](live-smoke.md) for the release-gate commands). Still manual/
external: real external SMTP/webhook/TLS delivery, live OpenCode draft review, host
backup/key-loss/rotation drill with real data, human usability sessions, screen-reader/
keyboard WCAG pass, native Indonesian copy review, Firefox/Safari/real-device matrix,
and browser tab icons in light/dark themes. See [`docs/audits/`](audits/) for the
latest evidence.
