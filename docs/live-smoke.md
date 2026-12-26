# Live read-only smoke tests (manual / opt-in only)

The default test suite never touches the network. Live smoke checks are manual and must not
run in CI. They perform at most one bounded GET per source, identify the client with a
`remote-jobs-agent` User-Agent, and never call freehire `/api/v1/go/` (disallowed by
`robots.txt`) or paid `/data/jobs/*`.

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

Verifies the **default** SMTP STARTTLS (`smtplib`) and HTTPS webhook transports
end-to-end against local TLS sinks (self-signed cert trusted via `SSL_CERT_FILE`,
local resolver stub only for webhook validation, `RJA_ALLOW_PRIVATE_SMTP=1` only
for the local SMTP test). No external network or credentials required:

```bash
uv run python scripts/live_transport_smoke.py
```

Expected output ends with `live_transport_smoke: PASS`. Never use the resolver
stub or `RJA_ALLOW_PRIVATE_SMTP` in production; see `docs/operations.md` for the
real SMTP/webhook configuration and guardrails.

## Browser + axe audit (optional, local fixtures)

The UI was audited in real headless Chromium with Playwright + axe-core against
fixture-backed local instances at desktop 1440×960 and mobile 390×844 (dashboard,
inbox, evidence, dossier, privacy, delivery, structured digest, field validation
errors, delete confirmation, error page, and Indonesian states). Results and fixes
are recorded in `docs/audits/browser-ui-audit-2026-12-23.md` and
`docs/audits/ui-polish-audit-2026-12-24.md` (0 axe violations, no unexpected console
errors). The Playwright/axe harness is local manual tooling and not bundled as a
runtime dependency; default CI stays offline/TestClient. Re-run after UI changes.
