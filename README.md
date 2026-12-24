# remote-jobs-agent

Agent-assisted pipeline for **finding** remote jobs that match user-provided criteria and
**preparing** application drafts for human review. It never submits applications or bypasses
ATS protections.

**Status:** V0 dry-run CLI (T2–T7), local-first multi-account web app v1
(`spec/SPEC-foundation.md` … `spec/SPEC-privacy-data.md`), and UI flow clarity delta
(`spec/SPEC-ui-flow-clarity.md`) are implemented. Real application submission remains
blocked/deferred (T8/V2) until the user supplies criteria/profile/consent and approves a
separate human-in-the-loop workflow. Research snapshots are under
[`docs/research/`](docs/research/); the end-to-end user guide is
[`docs/user-flow.md`](docs/user-flow.md).

## What this repo does

1. Fetches job listings from read-only free sources: freehire public API (`/jobs/search`) and
   zeroghostjobs `jobs.json`, or local fixtures for offline demos/tests. Optional ATS public
   read-only adapters are a future phase (not enabled in V1).
2. Validates explicit user criteria (schema v1/v2) with clear errors.
3. Normalizes, filters, deduplicates, ranks, and flags jobs deterministically.
4. Runs a local web app with **multiple accounts → many profiles per account**, configurable
   schedules/delivery, an optional LLM assistant pinned to `deepseek-v4.1-flash`, and
   review-only drafts. No submission path exists.

## Quick start

Requires Python 3.12 and `uv`.

```bash
uv sync --locked
uv run pytest
uv run ruff check .
uv run remote-jobs-agent --help
```

Run the local web app (binds `127.0.0.1` by default, stores all data under `data/` which is
gitignored):

```bash
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/
```

Open `http://127.0.0.1:8765/` — with zero accounts it redirects to `/setup` to create the first
owner account; once an owner exists, `/setup` is locked and `/login` is used. Create a profile,
run a scan, then triage matches in the inbox. Optional dev flags:

```bash
uv run remote-jobs-agent web --no-scheduler --demo     # no background worker; synthetic profiles if owner exists
uv run remote-jobs-agent maintenance --once --data-dir data/  # run retention cleanup once
```

## Web app features (v1)

- **Accounts & profiles:** Argon2id passwords, server-side sessions, CSRF/Origin checks, login
  throttling, owner invite links; every query is scoped by `account_id` (cross-account → 404).
  Each account owns many profiles with profile data/answer bank/CV, criteria v1/v2, LLM
  consent/budget, schedule and delivery settings.
- **Encryption at rest & secrets:** profile data, CV files, drafts, LLM cache, outbox payloads,
  and delivery channel configs are encrypted with AES-256-GCM via per-account keys wrapped by
  a local master key (`data/.master.key` mode `0600`, or `RJA_DATA_KEY` base64 32 bytes).
  LLM/SMTP/webhook secrets live in the vault or local env, never in git/logs/exports.
- **Sources & scan:** freehire `/api/v1/jobs/search` and zeroghostjobs `jobs.json` only;
  HTTPS-only allowlist with DNS/private-IP SSRF guard, no redirects, response size/type limits,
  per-source rate limiter, 429 cooldown, shared cache/coalescing, per-profile deterministic
  pipeline (criteria v2 salary/employment/exclusions + flags). Never calls
  `/api/v1/go/`, paid `/data/jobs/*`, or scrapes HTML.
- **LLM agent (optional):** uses the existing OpenCode Go subscription with model pinned to
  **`deepseek-v4.1-flash` only**. Configure `OPENCODE_GO_BASE_URL` (verified:
  `https://opencode.ai/inference/go/openai/v1`) and `OPENCODE_GO_API_KEY` in the service
  environment (mode `600`, outside git). The Dossier shows whether AI is configured and the
  profile usage; without env config, AI stays off and deterministic flow works. The provider sends the required
  `x-opencode-session` routing header internally. Used for
  structured query planning, match explanations, and review-only draft suggestions with strict
  schema validation, budget/cache/usage, prompt-injection guards, and deterministic fallback
  when disabled/unavailable/invalid. Sensitive topics (work authorization, salary, visa,
  legal attestations, consent, etc.) are never generated—only listed as missing inputs.
- **Inbox, evidence, drafts, tracker:** paginated inbox/filter/sort URL state, evidence sheet
  with flags/caveats/provenance and link-kind honesty (`aggregator_redirect` ≠ direct employer
  link), deterministic/AI-labeled draft packet with `MISSING — user input required`, and an
  append-only local tracker. `user_reported_applied` only records an explicit user
  confirmation; the app never submits.
- **Flow clarity:** every main screen shows an ordered **"Your review route"** (Set profile →
  Scan sources → Triage matches → Verify & draft → Track action) with `aria-current="step"`,
  a contextual next action, and plain-language explanations for every pipeline flag (e.g.
  `age_weak` = "Age is approximate — Greenhouse dates may use `updated_at`"). The inbox shows
  a badge legend for flags on the page; the evidence sheet explains flags in place; the
  tracker includes a status guide. See [`docs/user-flow.md`](docs/user-flow.md) for the full
  E2E guide and flag dictionary.
- **Scheduler & delivery:** per-profile manual/interval/daily/weekly schedule with timezone and
  DST handling, DB lock anti-overlap, local worker optional (`--no-scheduler`), in-app digests
  for every scan, optional email SMTP and HTTPS webhook delivery for scheduled scans only
  (HMAC signature + idempotency key + outbox retries/backoff).
- **Data & Privacy:** Data Inventory lists every stored table/file, retention defaults and
  controls, consent status/withdrawal, password-confirmed export ZIP (excludes password hashes,
  session tokens, CSRF tokens, secrets, keys, caches, other accounts), and password-confirmed
  account deletion. Logs are filtered to redact secrets/PII; no telemetry/cloud sync default.
- **Brand & logo:** original "Waypoint" route mark (`web/static/img/logo-mark.svg`) with a
  header lockup and complete browser-tab assets (`favicon.svg`, multi-size `favicon.ico`,
  `favicon-32.png`, `apple-touch-icon.png`), documented in [`docs/brand.md`](docs/brand.md).
- **UI:** job-seeker language by default (progressive technical details), language switch
  before login, bilingual `en`/`id` with English fallback, design tokens/CSS, responsive local pages,
  clean fork of `web-design-guidelines` rules (semantic HTML, focus-visible, labels, pagination
  `aria-current`, reduced motion, no inline JS/CSS, no submit/apply controls). Static assets are
  self-hosted; no CDN or Node build step.

## CLI usage (dry-run + web)

```text
remote-jobs-agent validate-criteria --criteria criteria.json
remote-jobs-agent search --criteria criteria.json --source freehire --out out/
remote-jobs-agent search --criteria criteria.json --source zeroghostjobs --out out/
remote-jobs-agent preview-draft --job-id <id> --out out/ [--profile profiles/candidate_profile.json]
remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ [--no-scheduler] [--demo]
remote-jobs-agent maintenance --once --data-dir data/
```

`search --fixture PATH` parses a local fixture without network; `search --offline` refuses
network; `search --as-of ISO-8601` fixes the clock for deterministic age checks.

### Offline fixture walkthrough

```bash
uv run remote-jobs-agent validate-criteria --criteria examples/criteria.example.json
uv run remote-jobs-agent search --criteria examples/criteria.example.json \
  --source freehire --fixture tests/fixtures/freehire_search_ignored.json \
  --out out/ --as-of 2026-12-19T12:00:00Z
uv run remote-jobs-agent preview-draft --job-id <id-from-out/shortlist.json> \
  --out out/ --profile examples/candidate_profile.example.json
```

## Criteria schema (`criteria.json`, version 1 or 2)

Copy `examples/criteria.example.json` to a local gitignored path (`criteria.json` or
`profiles/criteria.json`). Version 1 remains accepted; version 2 adds optional `salary_min`,
`salary_currency`, `employment_type`, `exclude_companies`, `exclude_keywords`. Unknown keys fail
validation; no criteria text is executed as code/free-text queries. Missing lists default to
empty; missing `max_age_days` means no cutoff; `limit` defaults to 20. See
[`spec/SPEC-profiles.md`](spec/SPEC-profiles.md) for full semantics and flags.

## Outputs & local data

All outputs/local data are gitignored: `out/`, `data/`, `profiles/`, `cv/`, `resume/`,
`applications/`, `logs/`, `.env*`, `/criteria.json`, `/candidate_profile.json`.

- V0 CLI outputs: `out/shortlist.json`, `out/shortlist.md`, `out/draft-<id>.md`,
  `out/tracker.jsonl`.
- Web app data lives under `data/`: SQLite (`app.sqlite3`), encrypted resumes/drafts in DB/files,
  and `.master.key` (mode `0600`). Back up the master key securely; losing it makes encrypted
  data unrecoverable. Use Data & Privacy → Export before deleting data.

Operational runbook (systemd, Tailscale/TLS, backup/restore, logs, SMTP/webhook, update):
[`docs/operations.md`](docs/operations.md).

## Source caveats & safety boundaries

- **Freehire public API** (guest 300 req/60s) aggregates third-party listings and does not
  guarantee a listing is open; public `apply_url` is a `freehire.me` redirect and original links
  require a paid plan. Never crawl `/api/v1/go/` or call paid `/data/jobs/*`.
- **Zeroghostjobs** is a small pilot watchlist; Ashby `isRemote` can be true for Hybrid roles
  and Greenhouse age may use `updated_at`. Verify at the ATS.
- **ATS submission is out of scope:** no accounts, no CAPTCHA/OTP bypass, no auto-submit, no
  inventing authorizations/salary/legal answers. V1 stops at review-only drafts and explicit
  local tracking; future submission requires a separate approved design/consent/ToS review.

## Testing & verification

```bash
uv sync --locked
uv run pytest
uv run ruff check .
```

Default tests are offline (fixtures + fake LLM/email/webhook transports; no network calls).
Manual live read-only source/LLM smoke is opt-in only; see [`docs/live-smoke.md`](docs/live-smoke.md).

## Repository layout

```text
src/remote_jobs_agent/
  core V0: models.py criteria.py pipeline.py report.py tracker.py sources/
  auth/              # passwords, sessions, throttles
  vault/             # AES-GCM crypto, keys, secret store
  services/          # accounts, profiles, scan, llm/, inbox, drafts, delivery, scheduler, privacy
  storage/           # SQLite DB + 9 ordered migrations
  web/               # FastAPI app, routes, Jinja templates, static tokens/CSS/JS, i18n en/id
  scheduler_worker.py
  cli.py
spec/                # V0 spec + capability map + module specs
docs/                # context, architecture, live smoke, research notes, web app plan
examples/            # synthetic criteria/profile examples
tests/               # offline tests (+ opt-in live smoke)
```

## Open user inputs (required before any future application submission)

- Real criteria and profiles (role/skills/seniority/remote definition/countries/timezone/salary/
  max age/exclusions/limit).
- Profile/CV and standard answers, work authorization, salary expectations; consent/storage and
  approval rules.
- Optional freehire paid plan decision if original employer links are needed instead of redirects.
- Future V2 submission workflow design (explicit per-application approval, human submit; never
  CAPTCHA/OTP bypass or account creation by the agent).
