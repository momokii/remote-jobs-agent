# Smoke, TLS, and browser E2E checks

This file separates **manual/opt-in live checks** from **offline/CI/local tooling**:

- **Manual/opt-in live source smoke** (sections below) never runs in CI and performs
  at most one bounded GET per source, identifies the client with a
  `remote-jobs-agent` User-Agent, and never calls freehire `/api/v1/go/` (disallowed
  by `robots.txt`) or paid `/data/jobs/*`. The default test suite never touches the
  network.
- **Offline/CI checks** (local TLS transport smoke, secret scans, dependency audits,
  browser axe audit, fresh first-run browser E2E) run locally and in CI; see the
  browser and TLS sections below.

## Opt-in pytest smoke

```bash
REMOTE_JOBS_AGENT_LIVE_SMOKE=1 uv run pytest tests/test_live_smoke.py
```

Without `REMOTE_JOBS_AGENT_LIVE_SMOKE=1`, those tests are skipped and make no network calls.
They respect the guest limit (freehire: 300 requests/60 s) by making a single `limit=1`
search request and a single `jobs.json` GET.

## Manual CLI smoke (read-only)

All commands below are manual and opt-in. Default tests/CI never call the network.
For offline replay use `--fixture tests/fixtures/<file>.json` (and optionally
`--offline`), which bypasses HTTP entirely. Live CLI/smoke calls use the same
allowlist, SSRF/public-IP, no-redirect, content-type, and size-capped transport as
the web scan (response and error bodies are bounded).

1. Validate a local criteria file (copy `examples/criteria.example.json` to a gitignored
   path such as `criteria.json` or `profiles/criteria.json` and edit it with your criteria):

```bash
uv run remote-jobs-agent validate-criteria --criteria criteria.json
```

2. Run one freehire public search (no token; public API only). This writes gitignored
   `out/shortlist.json`, `out/shortlist.md`, and appends `out/tracker.jsonl`:

```bash
uv run remote-jobs-agent search --criteria criteria.json --source freehire --out out/
```

3. Run one zeroghostjobs watchlist read:

```bash
uv run remote-jobs-agent search --criteria criteria.json --source zeroghostjobs --out out/watchlist/
```

4. Preview a draft packet for a shortlisted job ID from `out/shortlist.json` (never submits):

```bash
uv run remote-jobs-agent preview-draft --job-id <id> --out out/ --profile profiles/candidate_profile.json
```

## Web app live read-only search (manual)

The web app has the same source safeguards. Start it locally and use a fixture for demos/tests:

```bash
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --no-scheduler
```

Live search from the UI makes one bounded GET per unique profile query (freehire) plus one
shared zeroghostjobs GET; default freehire limiter is 60 req/min (below the guest 300/60s cap),
with 429 cooldown and response allowlist/SSRF/size checks. The LLM agent is optional and uses
the OpenCode Go subscription only with model `deepseek-v4.1-flash` (configure
`OPENCODE_GO_BASE_URL=https://opencode.ai/inference/go/openai/v1` and
`OPENCODE_GO_API_KEY` in the service environment, mode `600` outside git; the vault
secret lookup key `llm.opencode_go_api_key` is also supported, though there is no UI to
set it yet; the provider adds the required `x-opencode-session` header);
invalid/unavailable/budget-exhausted outputs fall back to deterministic results. Never
expose a non-loopback bind without TLS/reverse proxy and `RJA_COOKIE_SECURE=true`.

## Safety notes

- **No submissions, accounts, CAPTCHA/OTP bypass, or emails.** Live mode only reads the two
  approved public JSON endpoints.
- **Freehire limits:** guest `300 req/60 s`; this CLI makes one search request per command
  (overfetch up to 3x `limit`, capped at 100) and stops on 429 without retrying aggressively.
  Check `meta.ignored_params` warnings in the output; dropped filters can broaden results.
- **Freehire links:** public `apply_url` is a `freehire.me` redirect recorded as
  `aggregator_redirect`; original employer links require a paid plan and are out of V0 scope.
- **Zeroghostjobs caveats:** small pilot watchlist; Ashby `isRemote` can be true for Hybrid
  roles, and Greenhouse `age_days` may reflect `updated_at`. Verify every listing at the ATS.
- **Not verified by smoke tests:** liveness, remote eligibility, salary, and application form
  fields. A 200 response is not proof that a listing is still open.

## Local TLS transport smoke (offline, opt-in)

Verifies the **default** pinned SMTP STARTTLS (`smtplib` subclass) and HTTPS webhook
transports end-to-end against local TLS sinks (self-signed cert trusted via
`SSL_CERT_FILE`, local resolver/pin override only to reach the local sink,
`RJA_ALLOW_PRIVATE_SMTP=1` only for the local SMTP test). No external network or
credentials required; temp dirs are cleaned via `atexit`:

```bash
uv run python scripts/live_transport_smoke.py
```

Expected output ends with `live_transport_smoke: PASS`. Never use the resolver
stub or `RJA_ALLOW_PRIVATE_SMTP` in production; see `docs/operations.md` for the
real SMTP/webhook configuration and guardrails.

## Browser + axe audit (committed harness, synthetic fixtures)

The UI is audited in real headless Chromium with Playwright + axe-core against
the synthetic fixture server at desktop 1440×960 and mobile 390×844 (dashboard,
inbox, evidence, dossier, privacy, delivery; previous audit runs also covered
digest, validation errors, delete confirmation, error page, and Indonesian states).
Results and fixes are recorded in `docs/audits/browser-ui-audit-2026-12-23.md`,
`docs/audits/ui-polish-audit-2026-12-24.md`, and
`docs/audits/readiness-completion-v1.5-2026-12-26.md` (0 axe violations, no
unexpected console errors).

The harness lives in `tools/browser-audit/` (pinned `package-lock.json`, dev-only
Playwright/axe; never a runtime dependency) and uses
`scripts/browser_fixture_server.py` (synthetic owner/profile, loopback only,
temp data dir; seeded login **`owner-browser@example.invalid` /
`longpassword123`**, printed on startup as `SYNTHETIC_LOGIN`). Run from the repo
root:

```bash
# one-time deps (or use the browser-audit CI job)
npm ci --prefix tools/browser-audit
./tools/browser-audit/node_modules/.bin/playwright install --with-deps chromium
# terminal 1: synthetic fixture server
uv run python scripts/browser_fixture_server.py --port 8891
# terminal 2: audit (set RJA_BROWSER_EXECUTABLE to use an existing Chromium)
node tools/browser-audit/audit.mjs
```

`audit.mjs` exits non-zero on axe violations or console errors. It injects axe with
`bypassCSP` only for the audit script and separately checks the real CSP header; the
fresh first-run E2E below runs with normal CSP enforcement.

### Fresh first-run browser E2E (`e2e.mjs`)

`tools/browser-audit/e2e.mjs` verifies the complete public flow from zero accounts
against a fresh fixture server (synthetic data only):

```bash
# terminal 1: empty fixture server (no accounts/profiles; /setup creates the owner)
uv run python scripts/browser_fixture_server.py --empty --port 8892
# terminal 2: E2E (fresh setup → scan → draft → export → login/logout)
RJA_BROWSER_BASE_URL=http://127.0.0.1:8892 node tools/browser-audit/e2e.mjs
# expected final lines: console_errors [] / browser_e2e: PASS
```

If using an existing Chromium build, also set
`RJA_BROWSER_EXECUTABLE=/path/to/chrome`. The E2E script covers:
`/setup` owner creation → profile/criteria/identity resume upload → fixture scan →
inbox match → evidence + save → review-only draft + Markdown download → tracker →
digest detail → password-reauthenticated ZIP export → EN/ID locale switch → logout →
wrong-password alert → correct login. It does not replace the manual checks below.

CI runs **both** `audit.mjs` and `e2e.mjs` in the `browser-audit` job. Local manual
documentation checks still include keyboard/screen reader, native language, and
Firefox/Safari/mobile devices.
