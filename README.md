# remote-jobs-agent

[![CI](https://github.com/momokii/remote-jobs-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/momokii/remote-jobs-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

**Repository:** <https://github.com/momokii/remote-jobs-agent> · **License:** MIT · **Docs index:** [`docs/README.md`](docs/README.md) · **Contributing:** [`CONTRIBUTING.md`](CONTRIBUTING.md) · **Security:** [`SECURITY.md`](SECURITY.md)

A local-first, **review-only** job search workbench: it finds remote jobs that match
your own preferences, explains why each one matched (with honest source caveats),
prepares application drafts for **you** to review, and keeps your search data on your
machine.

> **Safety contract:** this project never submits applications, never creates ATS
> accounts, never bypasses CAPTCHAs/OTPs, and never emails employers. Every
> "applied" status is a local note you record yourself after applying manually.
> Real submission (V2/T8) is intentionally out of scope until separately designed,
> approved, and consented.

**Current version:** `0.1.0` — V0 dry-run CLI and the local web app v1 with all
module specs plus the UI clarity, UI polish, follow-up hardening, readiness
hardening V1.4, and readiness completion V1.5 delta specs implemented. See [Status & scope](#status--scope) and the [documentation index](docs/README.md).

---

## Table of contents

- [What it does](#what-it-does)
- [Architecture at a glance](#architecture-at-a-glance)
- [Quick start](#quick-start)
- [End-to-end user flow](#end-to-end-user-flow)
- [CLI reference](#cli-reference)
- [Criteria and preference schema](#criteria-and-preference-schema)
- [Sources, limits, and caveats](#sources-limits-and-caveats)
- [Optional AI assistance](#optional-ai-assistance)
- [Scheduler and delivery](#scheduler-and-delivery)
- [Security, privacy, and data](#security-privacy-and-data)
- [Configuration reference](#configuration-reference)
- [Testing and verification](#testing-and-verification)
- [Operations and deployment](#operations-and-deployment)
- [Repository layout](#repository-layout)
- [Status & scope](#status--scope)
- [Troubleshooting](#troubleshooting)
- [Contributing and security](#contributing-and-security)
- [Documentation](#documentation)
- [License](#license)

---

## What it does

1. **Reads only approved public job sources** — freehire public JSON API
   (`GET /api/v1/jobs/search`) and the zeroghostjobs `jobs.json` watchlist, or local
   fixtures for offline demos/tests. Optional ATS adapters are not enabled.
2. **Validates your criteria** (schema v1 or v2): titles, skills, seniority, countries
   (strict ISO 3166-1 alpha-2), regions, pay, employment type, exclusions, age limit,
   and result cap. Countries/currency are strictly ISO-validated; all regions and
   excluded source types are visible checkbox options.
3. **Normalizes, filters, deduplicates, ranks, and flags** jobs deterministically using
   a local pipeline. The pipeline remains authoritative even when AI help is enabled.
4. **Runs a local web app** with multiple accounts → many profiles per account:
   encrypted profile data/CVs/drafts/secrets, a review inbox with evidence, review-only
   drafts, an append-only local tracker, schedules/digests, optional email/webhook
   alerts, and a Data & Privacy page with export/delete controls.
5. **Stops at a human decision** — there is no apply/submit endpoint or browser
   automation in the codebase. See [Status & scope](#status--scope).

---

## Architecture at a glance

```mermaid
flowchart TB
  subgraph Client["Browser (local or private network)"]
    UI["Jinja2 server-rendered UI + minimal app.js<br/>EN / ID · accessible · mobile"]
  end
  subgraph Process["Single local process: FastAPI + Uvicorn"]
    Routes["HTTP routes<br/>auth · profiles · scan · review · delivery · privacy"]
    Services["Domain services<br/>accounts · profiles · scan · inbox · drafts<br/>scheduler · delivery · privacy · privacy/export"]
    Worker["Optional SchedulerWorker thread<br/>due scans · outbox retries · retention"]
  end
  subgraph Data["Local data dir (mode 700, gitignored)"]
    DB[("SQLite WAL<br/>10 ordered migrations")]
    Vault["Vault: AES-256-GCM<br/>profile data · CV · drafts · secrets · channel configs"]
    Files["Encrypted resume files"]
  end
  Sources["Approved read-only sources<br/>freehire public JSON · zeroghostjobs jobs.json · local fixtures"]
  LLM["Optional OpenCode Go<br/>deepseek-v4.1-flash only"]
  Delivery["Optional SMTP / HTTPS webhook<br/>scheduled scans only"]

  UI <-->|"same-origin HTTP(S)<br/>session cookie + CSRF"| Routes
  Routes --> Services
  Services --> DB
  Services --> Vault
  Vault --> DB
  Vault --> Files
  Worker --> Services
  Services -->|"allowlist · DNS pinning · SSRF/size/rate limits"| Sources
  Services -->|"opt-in consent · budgets · deterministic fallback"| LLM
  Worker -->|"outbox · HMAC · public-host pinning"| Delivery
```

**Read the diagram like this:** the browser only talks to the local app; the app owns
all source fetching, filtering, encryption, drafts, and optional delivery. There is
**no submit/apply route** from the browser or worker to an employer or ATS. Secrets
and user data stay in the local encrypted boundary; external services receive only
what is required for an opted-in read or delivery. Details: [`docs/architecture.md`](docs/architecture.md),
[`docs/operations.md`](docs/operations.md), [`docs/user-flow.md`](docs/user-flow.md).

---

## Quick start

**Requirements:** Python 3.12+ and [`uv`](https://docs.astral.sh/uv/). No Node build
step and no external CDN; assets are self-hosted.

```bash
uv sync --locked
uv run ruff check .
uv run pytest
uv run remote-jobs-agent --help
```

Start the local web app (defaults to loopback `127.0.0.1:8765` and stores data in
gitignored `data/`):

```bash
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/
```

Open `http://127.0.0.1:8765/`:

- With **zero accounts**, `/` and `/login` redirect to `/setup` to create the first
  owner account (email/username, display name, password ≥ 12 characters, consent
  checkbox).
- After an owner exists, `/setup` is locked (redirects to `/login`). Invite additional
  members from `/accounts` as the owner.

Useful development flags:

```bash
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --no-scheduler
uv run remote-jobs-agent web --host 127.0.0.1 --port 8765 --data-dir data/ --demo
uv run remote-jobs-agent maintenance --once --data-dir data/
```

- `--no-scheduler` disables the background scheduler worker (manual scans still work).
- `--demo` seeds synthetic demo profiles only if an owner account already exists
  (dev/test convenience; never real data).
- `maintenance [--once]` always runs one bounded retention cleanup pass and exits
  (`--once` is accepted for compatibility); cleanup also runs periodically when the
  scheduler worker is active.

### Offline web demo / browser fixture server

CLI `search --fixture ... --offline` is CLI-only and does **not** apply to the `web`
subcommand (web scans live freehire/zeroghostjobs by default). For a synthetic
offline browser demo or E2E test, run the loopback-only fixture server:

```bash
uv run python scripts/browser_fixture_server.py --port 8891
# seeded synthetic login: owner-browser@example.invalid / longpassword123
# prints READY + SYNTHETIC_LOGIN; temp data dir; never production/real data
# --empty starts with zero accounts (first-run /setup flow); --keep-data keeps temp dir
```

The seeded mode pre-creates a synthetic owner/profile/scan/digest/draft using closed
test fixtures. The server binds `127.0.0.1` only. Node/Playwright are needed only for
the optional browser audit/E2E scripts in [`docs/live-smoke.md`](docs/live-smoke.md).

> **Never expose the web app directly to an untrusted network.** Without TLS/reverse
> proxy use loopback or a private encrypted overlay such as Tailscale, and keep
> `RJA_COOKIE_SECURE=false` only for plain HTTP over that trusted transport. With
> HTTPS, set `RJA_COOKIE_SECURE=true`. See [docs/operations.md](docs/operations.md).

---

## End-to-end user flow

The UI is written in plain job-seeker language (EN/ID) and renders an ordered five-step
route on main screens: **Set job preferences → Find jobs → Review matches →
Check & prepare → My applications**.

```mermaid
flowchart LR
  Setup["0. First run / login<br/>owner · members · locale"] --> Prefs["1. Set job preferences<br/>profile · criteria · CV · consent"]
  Prefs --> Scan["2. Find jobs<br/>manual scan or schedule"]
  Scan --> Review["3. Review matches<br/>filters · evidence · flags"]
  Review --> Draft["4. Check & prepare<br/>review-only draft"]
  Draft --> Tracker["5. My applications<br/>local tracker note"]
  Review --> Digests["In-app digest"]
  Scan -. "optional: scheduled only" .-> Alerts["SMTP / webhook"]
  Tracker --> Privacy["Data & Privacy<br/>inventory · consent · export · delete · retention"]
```

### Route-by-route happy path

| Step | Main route / action | Expected state |
|---|---|---|
| 0. First run / login | `/setup` (first owner) or `/login`; `/locale/{en,id}`; `/accounts` invites; `/account` | Owner/member session, locale cookie/account preference, consent recorded |
| 1. Preferences | `/profiles/new` → `POST /profiles`; dossier `POST /profiles/{id}/{identity,criteria,criteria/import,llm,schedule,delivery,resume}` | Profile encrypted data/criteria/CV/prefs saved; criteria v1/v2 validated; typed `DELETE` required later |
| 2. Find jobs | `POST /profiles/{id}/scan` or `POST /profiles/scan-all` | Redirect `/runs/{run_id}`; fetch stats/warnings; matches + in-app digest saved |
| 3. Review matches | `/profiles/{id}/inbox` filters + `?job=` evidence; `POST .../jobs/{job_id}/status` | Status/tracker event saved; unread marked viewed; cross-account URLs 404 |
| 4. Check & prepare | `POST .../jobs/{job_id}/draft` → `/profiles/{id}/drafts/{draft_id}` + `/download` | Encrypted review-only draft, `draft_preview` status unless already later; `MISSING` inputs stay explicit |
| 5. My applications | `/profiles/{id}/tracker` | Append-only local status/draft events (`user_reported_applied` only via explicit confirm checkbox) |
| Delivery & privacy | `/profiles/{id}/digests`, `/settings/delivery`, `/settings/data-privacy` | Local digest; scheduled-only SMTP/webhook outbox; re-auth export ZIP/delete/retention/consent |

### Status/action mapping

| User action | What changes | Notes |
|---|---|---|
| Save / Skip / I need to add info / Ready to apply | Local `profile_job_state.status` + append-only tracker event | Nothing is sent to employers/ATS |
| Applied — record it | `user_reported_applied` | Requires explicit confirmation checkbox; local note only |
| Generate draft | Encrypted `draft_packet`, status `draft_preview` (unless already later) | Deterministic or optional AI with fallback; review-only label |
| Profile delete | Row + files removed | Requires exact typed `DELETE` server-side; account deletion also requires current password + typed `DELETE` |

The same flow in detail:

### 0. First run, login, and language

- `/setup` creates the first **owner** (Argon2id password hash, ≥ 12 characters,
  consent recorded with version `2026-12-19`). A pre-auth session and CSRF token
  protect the form.
- `/login` uses server-side sessions (`rja_session`), Origin checks on POST, and login
  throttling. Logout revokes the session and redirects to `/login` with a localized
  notice.
- Switch language with the header links (or `/locale/en`, `/locale/id`). The choice
  is stored in the `rja_locale` cookie and persisted to a logged-in account. Auth
  pages, forms, field errors, flashes, and the 404/error page honor the locale.
- As owner, `/accounts` manages the owner/member accounts and invite links: create
  invites, view the absolute invite URL and pending list, revoke/recreate, and
  enable/disable members (last owner is protected). Invitees accept at `/invite/{token}`.
- `/account` updates your display name/locale and changes your password (requires
  current password; other sessions are revoked).

### 1. Set job preferences (`/profiles/new` → `/profiles/{id}`, the dossier)

- Create a profile with a name, optional criteria JSON paste/import (v1 or v2), and
  consent. Every account can own many profiles; ownership checks return 404 across
  accounts.
- The dossier has progressive sections:
  - **About you** — identity/contact fields (`full_name`, `email`, `phone`, `location`,
    `timezone`, `links`, `work_authorization`, `salary_expectation`,
    `earliest_start_date`, `standard_answers` JSON, `notes`). Stored encrypted
    (AES-256-GCM); optional fields stay empty and are shown as missing inputs later.
  - **Job preferences** — grouped fieldsets for titles/skills/seniority, countries
    (datalist of common localized suggestions) + regions (10 checkbox options),
    job age + worldwide-only, pay (minimum + currency dropdown + optional common
    currencies/custom value), employment type checkboxes, and advanced exclusions
    (sources as 5 checkbox options, limit, companies, keywords, agencies). A
    read-back **"Your preferences at a glance"** summary lists saved values with
    labelled **Change** links; following a link opens a closed `<details>` section
    and focuses the target. Server-side validation uses `novalidate` forms, a linked
    error summary, inline field errors, `aria-invalid`/`aria-describedby`, preserved
    non-secret values, and localized messages (EN/ID).
  - **Resume / CV** — upload PDF, DOCX, or TXT up to **5 MiB**; files are encrypted
    under the account's profile data directory. Delete/replace is available.
  - **AI help (optional)** — opt-in LLM settings and budgets; see
    [Optional AI assistance](#optional-ai-assistance).
  - **Scheduled searches** — manual, interval (15–10080 minutes), daily, or weekly
    with IANA timezone/time/weekday and enabled toggle; plus per-profile delivery
    preferences (in-app digest always on; optional email/webhook).
  - **Archive & delete** — archive/restore; permanent deletion requires typing exact
    `DELETE`. A mismatch returns a linked field error and deletes nothing.
- Criteria import/export works as JSON v1/v2; import errors are localized and linked.

### 2. Find jobs (`Find jobs` on dashboard/inbox/dossier; `Scan all` on dashboard)

- A scan is synchronous in the request (the button shows a busy label and a live
  region announces it). For each **unique per-profile query**, freehire is fetched
  once (deduplicated by query; LLM planning can change filters), while zeroghostjobs
  gets one shared fetch per run. Normalized jobs are shared across profiles in that
  run, then the deterministic pipeline runs per profile and writes matches, scan
  stats, and an in-app digest.
- Source safety is built in: host/path allowlist, HTTPS-only outbound URLs, DNS + IP
  SSRF guard (public addresses only), response type/size limits, no redirect
  following, per-source rate limits, 429 cooldown, shared cache, and a freehire fetch
  budget per run. Default limits: freehire 60 req/min (override via
  `RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE`, clamped 1–300), zeroghostjobs 10 req/min,
  freehire 20 fetches per run (`RJA_MAX_SOURCE_REQUESTS_PER_RUN`, 1–60; zeroghostjobs
  adds one shared fetch, not counted in that cap), source cache TTL 300 s
  (`RJA_SOURCE_CACHE_TTL_SECONDS`, 0–86400).
- The run detail page (`/runs/{run_id}`) shows fetches, profile stats, warnings,
  source error codes (localized), and links to digests.
- CLI `search --fixture/--offline` is CLI-only; the web app's default adapters are
  live sources. Use the [offline fixture server](#offline-web-demo--browser-fixture-server)
  for synthetic browser demos/E2E tests.

### 3. Review matches (`/profiles/{id}/inbox`)

- URL-synced filters: default Search / Status / Sort, with **More filters** for
  freshness, link type, ascending/descending order, and per-page (20/25/50/100,
  default 25). Pagination preserves filters; validation errors preserve form values.
- Each match row shows title/company/location/age/status/friendly flags. Collapsible
  badge legends explain every flag on the page (friendly label, raw code, help text).
- Selecting a match opens the evidence sheet (`?job=...`): salary (humanized ranges),
  remote confidence, link kind, source notes, "What to do next" steps, "Why it
  matched", a **Verify before applying** checklist, collapsed technical details and
  provenance, status help, and action buttons: Save, Skip, "I need to add info",
  "Ready to apply". On mobile the evidence sheet appears before pagination and has a
  **Back to results** link that keeps filters and targets the matches list.
- Apply links are honest: `direct_ats` means a direct company/ATS URL; freehire public
  `apply_url` is an `aggregator_redirect` (a `freehire.me` redirect, not an employer
  link); unknown/unsafe links are not made clickable.
- Empty states distinguish **no matches in this scan** from **no jobs match these
  filters**; zero-match scans link back to preferences.
- The separate **Applied — record it** action asks for explicit confirmation that you
  applied yourself; it only records a local note.

### 4. Check & prepare (evidence and draft preview)

- Generate a deterministic draft or, when AI consent/budget/config allow, an
  AI-assisted draft. Drafts are always labelled review-only ("DRAFT FOR USER REVIEW
  ONLY — NOT SUBMITTED"), stored encrypted, marked `draft_preview` (or left at a later
  status), and downloadable as Markdown.
- Missing profile fields stay explicit (`MISSING — user input required`); the UI
  lists missing inputs with hints. Sensitive/legal topics (work authorization, salary,
  visa, attestations, consent) are never generated as answers.
- If AI is disabled/unavailable/invalid, the app falls back to a deterministic draft
  and shows a warning.
- Draft preview renders the safe Markdown subset as HTML (no raw HTML injection) with
  a raw-text download option.

### 5. My applications (`/profiles/{id}/tracker`)

- Append-only local event log per profile (status changes, draft previews) with
  job links, status labels, and a **"What does this status mean?"** guide. Timestamps
  are formatted via the browser's locale-aware `Intl` with a readable server fallback.
- Statuses: `new` (New), `saved` (Saved), `skipped` (Skipped), `needs_user_input`
  (Needs more info), `draft_preview` (Draft ready to review),
  `ready_for_manual_action` (Ready to apply), `user_reported_applied`
  (Applied (recorded)). There is no submitted-by-app status.

### Delivery, digests, and Data & Privacy

- **Digests** (`/profiles/{id}/digests`, detail page): every successful/partial scan
  produces a deterministic in-app digest. The page renders localized summary stats,
  structured match rows (title/company/location/age/friendly flag labels/link kind),
  translated known warnings with a localized generic fallback for unknown source
  notes, and a collapsed raw text version for email/copy. Raw flag codes appear only in
  legends/technical disclosures.
- **Scan alerts** (`/settings/delivery`): configure optional SMTP email or HTTPS
  webhook channels (encrypted secrets; non-secret fields preserved on error, secrets
  never echoed), toggle channels, and send rate-limited test messages (1/min). Email
  supports STARTTLS/SSL with public-host DNS/IP validation (`RJA_ALLOW_PRIVATE_SMTP=1`
  affects **only** email dev/test, never webhooks). Webhooks require `https://`, public
  host, ≥16-char secret, HMAC-SHA256 signature, and idempotency header.
- **Data & Privacy** (`/settings/data-privacy`): data inventory (categories, storage
  tables/files, purpose, retention), consent status/history/withdrawal, retention
  settings (within documented bounds), password-reauthenticated export ZIP, and
  account deletion requiring **current password + exact typed `DELETE`** server-side
  (plus a JS confirm prompt as convenience; last-owner protection still applies).
  Profile deletion also requires exact typed `DELETE`. Consent types: terms, profile
  storage, LLM profile data, LLM drafting, email delivery, webhook delivery;
  withdrawing LLM/delivery consent disables those optional features and appends an
  audit record (terms/profile storage are managed by account lifecycle).
- **Export ZIP** is **plaintext personal data** (the UI warns you); it requires
  re-authentication and has a 10-second success cooldown plus failure throttle. It
  excludes password hashes, sessions/pre-auth sessions, invites, throttles, security
  events, vault keys/secrets, source/LLM caches, scheduler locks, delivery channel
  configs/secrets, outbox payloads, and all other accounts; it **includes** non-secret
  delivery channel metadata (`kind`, `enabled`, `updated_at`). It has a 100 MiB safety
  cap and is **not** a full backup. Retention defaults: job cache 30 days, LLM cache 7
  days, digests 30 days, delivery outbox 30 days, LLM usage 90 days, security events
  90 days, all configurable in bounded ranges (job cache 1–365; LLM cache 0–365; the
  rest 1–365).

### Error recovery

- All normal POST forms use `novalidate`; validation is authoritative on the server.
- Failures render a linked error summary and matching inline field errors
  (`id="error-<field>"`), `aria-invalid`/`aria-describedby`, focus the first invalid
  field, and open the relevant collapsed section. Login shows a titled alert with
  aria wiring; validation errors on login use the linked summary/field pattern.
- Action-level failures not tied to one field (rate limit, last-owner protection,
  consent state) show a localized summary alert.
- Error pages (400/401/403/404/405/409/422/429/500) only display `detail` when it is a
  known bilingual catalog key; unknown raw exception text is omitted from HTML and
  JSON error bodies. Error pages resolve locale from account/cookie/Accept-Language.

---

## CLI reference

All commands operate locally; none submit applications or create ATS accounts.

```text
remote-jobs-agent --help
remote-jobs-agent --version
remote-jobs-agent validate-criteria --criteria criteria.json
remote-jobs-agent search --criteria criteria.json --source freehire --out out/
remote-jobs-agent search --criteria criteria.json --source zeroghostjobs --out out/
remote-jobs-agent preview-draft --job-id <id> --out out/ [--profile profiles/candidate_profile.json]
remote-jobs-agent web [--host 127.0.0.1] [--port 8765] [--data-dir data/] [--no-scheduler] [--demo]
remote-jobs-agent maintenance --once [--data-dir data/]
remote-jobs-agent rotate-master-key --data-dir data/ --new-key-file /path/to/new.key
```

- `search --fixture PATH` parses a local fixture with **no network**; `--offline`
  refuses network and requires `--fixture`. `--as-of ISO-8601` fixes the clock for
  deterministic age/ranking checks. Live `search`, `web` scans, and opt-in live smoke
  all default to the allowlisted/SSRF/size-checked source transport (HTTPS-only,
  public IPs only, no redirects, capped response/error body).
- `validate-criteria` exits non-zero on schema errors and prints warnings for weak
  criteria.
- V0 outputs (all gitignored): `out/shortlist.json`, `out/shortlist.md`,
  `out/draft-<id>.md`, and append-only `out/tracker.jsonl`.

Offline fixture walkthrough (verified):

```bash
uv run remote-jobs-agent validate-criteria --criteria examples/criteria.example.json
uv run remote-jobs-agent search --criteria examples/criteria.example.json \
  --source freehire --fixture tests/fixtures/freehire_search_ignored.json \
  --out out/ --as-of 2026-12-19T12:00:00Z
# pick an id from out/shortlist.json:
uv run remote-jobs-agent preview-draft --job-id <id-from-shortlist> \
  --out out/ --profile examples/candidate_profile.example.json
```

---

## Criteria and preference schema

`criteria.json` accepts **version 1 or 2**. Copy/adapt
[`examples/criteria.example.json`](examples/criteria.example.json) to a local
gitignored path (`criteria.json` or `profiles/criteria.json`).

- v1 keys: `version`, `titles_any`, `titles_exclude`, `skills_any`, `skills_all`,
  `seniority`, `remote` (`worldwide_only`, `countries`, `regions`), `max_age_days`,
  `exclude_sources`, `exclude_agencies`, `limit`.
- v2 adds: `salary_min`, `salary_currency`, `employment_type`, `exclude_companies`,
  `exclude_keywords`.
- Unknown keys fail validation (never silently ignored). Lists are normalized/deduped
  case-insensitively; `seniority` accepts `mid` as an alias for `middle`.
- **Country codes** must belong to the embedded ISO 3166-1 alpha-2 set (249 codes).
- **Currency codes** must belong to the embedded ISO 4217 set (164 currency/salary
  codes from the current SIX List One, excluding non-currency metal/accounting/test
  codes); `salary_currency` requires `salary_min`, and freehire further restricts the
  currency parameter to `{USD, EUR, GBP, RUB}` for its public API.
- **Regions** (10): `global`, `north_america`, `latam`, `eu`, `uk`, `mena`, `africa`,
  `apac`, `cis`, `none`. **Excluded sources** (5): `ats`, `company`, `aggregator`,
  `social`, `unknown`.
- `max_age_days` is a non-negative integer (absent = no age cutoff); `limit` is 1–100
  (default 20). `salary_min` is a non-negative integer. `exclude_agencies` is boolean.
- Full semantics and flags: [`spec/SPEC-profiles.md`](spec/SPEC-profiles.md),
  [`spec/SPEC-sources-scan.md`](spec/SPEC-sources-scan.md), and
  [`docs/user-flow.md`](docs/user-flow.md).

---

## Sources, limits, and caveats

- **freehire public API** (`https://freehire.me/api/v1/jobs/search`): guest limit
  300 req/60s; the app identifies itself and defaults lower. Only documented read-only
  query parameters are sent (`work_mode=remote`, `source_type=ats`, plus supported
  filters); the app never calls `/api/v1/go/` (disallowed by robots.txt), paid
  `/data/jobs/*`, or scrapes HTML. Public `apply_url` is a `freehire.me` redirect
  (`aggregator_redirect`); original employer URLs require a paid plan and are not
  pretended to exist. `meta.ignored_params` and rate-limit/429 responses are surfaced.
- **zeroghostjobs `jobs.json`**: small pilot watchlist (GitHub raw). Ashby `isRemote`
  can be true for Hybrid roles, and Greenhouse `age_days` may come from `updated_at`
  (flagged `age_weak`). Treat as a secondary signal, not ground truth.
- **No zero-risk claims:** a successful fetch/filter/flag is not proof a listing is
  open, remote-valid, correctly paid, or still accepting applications. Always open
  and verify the source/ATS page. Every job keeps provenance, caveats, and link-kind
  honesty.
- **Pipeline flags** (all 28 are presented with friendly EN/ID labels + help):
  `age_unknown`, `age_exceeds_limit`, `age_weak`, `fake_freshness`, `remote_weak`,
  `remote_unknown`, `non_remote`, `source_not_ats`, `source_excluded`,
  `aggregator_redirect`, `link_unknown`, `duplicate_of`, `title_excluded`,
  `title_not_matched`, `skill_missing`, `seniority_mismatch`, `seniority_unknown`,
  `agency_excluded`, `location_mismatch`, `location_unknown`, `closed`,
  `limit_exceeded`, `salary_unknown`, `salary_below_min`,
  `employment_type_mismatch`, `employment_type_unknown`, `company_excluded`,
  `keyword_excluded`. The full dictionary with meanings is in
  [`docs/user-flow.md`](docs/user-flow.md#3-kamus-flag--badge-lengkap) and
  [`web/presentation.py`](src/remote_jobs_agent/web/presentation.py).

---

## Optional AI assistance

- **Provider:** OpenCode Go only; model is **pinned to `deepseek-v4.1-flash`**
  (`PINNED_MODEL`); any other model is rejected with a config error.
- **Configuration:** set `OPENCODE_GO_BASE_URL`
  (verified: `https://opencode.ai/inference/go/openai/v1`) and
  `OPENCODE_GO_API_KEY` in the **service environment** (e.g. a mode-600 env file
  outside the repo, not committed). The vault secret lookup key
  `llm.opencode_go_api_key` is supported by the service, but there is no UI/CLI to set
  it yet; the service environment is the practical path today. No API key is stored in
  git, logs, or exports. The
  provider sends the required `x-opencode-session` header and refuses non-HTTPS URLs
  unless `RJA_LLM_ALLOW_INSECURE_HTTP=1` is explicitly set for loopback dev.
- **Opt-in per profile:** requires `enabled` + `allow_profile_data` (ranking toggle
  optional); disabling these leaves everything deterministic. Budgets:
  `max_calls_per_run` (1–50), `max_tokens_per_run` (1000–200000), and
  `max_tokens_per_call` (200–4000, default 3000).
- **Uses:** structured query planning within documented source filters, advisory
  match explanations/ranking hints (never changes eligibility/flags), and review-only
  draft suggestions. Responses must be strict JSON matching schemas; prompt-injection
  guards and sensitive-topic denylists apply. Budgets, encrypted cache (keyed by
  account/model/purpose/input), usage records, and deterministic fallback on any
  config/network/schema/budget failure keep the pipeline safe.
- **Status:** the dossier shows AI configured/not-configured and per-profile usage.

---

## Scheduler and delivery

- Per-profile schedules: `manual` (default), `interval` (15–10080 minutes), `daily`,
  `weekly` with weekday, time, IANA timezone, and enabled flag. A single local
  `SchedulerWorker` daemon thread (started on app lifespan unless
  `--no-scheduler`/`RJA_SCHEDULER_ENABLED=false`, polling every
  `RJA_SCHEDULER_POLL_SECONDS`, default 30 s) runs due scans, drains the delivery
  outbox, and runs retention cleanup. A DB lock prevents overlapping scheduled runs.
- In-app digests are always created for successful/partial scans (manual triggers
  create the digest but do not enqueue external delivery).
- **Scheduled** scans may enqueue email/webhook delivery only when both the profile
  delivery toggle and the configured account channel are enabled. Email uses SMTP
  with `starttls` (default) or `ssl`, public-host validation, and a vault-encrypted
  password; test emails are rate-limited to 1/minute. SMTP and webhook sends resolve
  and validate once per send, then connect to the pinned public IP while preserving
  the hostname for EHLO/TLS/SNI. Webhooks use HTTPS only, public host checks,
  HMAC-SHA256 `X-RJA-Signature: sha256=<hex>`, `X-RJA-Event`, and
  `X-RJA-Idempotency-Key`. Outbox sends retry up to 3 attempts with 60 s/300 s
  backoff. Webhook secrets require at least 16 characters.
- Vault encryption covers channel configs/payloads; the UI never echoes stored
  passwords/secrets (blank means keep existing on edit). `RJA_ALLOW_PRIVATE_SMTP=1`
  exists only for local SMTP testing and never relaxes webhook SSRF checks.

---

## Security, privacy, and data

- **No submission path:** code tests enforce the absence of submit/apply/ATS-account
  primitives; there are no auto-submit tokens, POSTs to employers, browser automation,
  or CAPTCHA/OTP handling.
- **Auth:** Argon2id password hashing (min 12/max 256 chars, non-blank), server-side
  sessions with idle/absolute expiry and revocation, pre-auth sessions for auth forms,
  CSRF tokens on all POSTs with Origin/Referer/Fetch-Metadata checks, `TrustedHostMiddleware`,
  login throttling + uniform dummy verification for unknown/disabled emails,
  per-account re-auth throttles for export/delete/password change, account isolation
  (`account_id` in queries; cross-account access returns 404), and append-only
  security events.
- **Vault encryption at rest:** AES-256-GCM for profile data, resumes, drafts, LLM
  cache, outbox payloads, delivery channel configs, and stored secrets. A local master
  key (`data/.master.key`, mode `0600`) wraps per-account keys; alternatively provide
  a base64 32-byte `RJA_DATA_KEY`. Master-key rotation (`VaultService.rotate_master_key`)
  and tamper/wrong-context rejection are implemented/tested. Back up the master key
  (or `RJA_DATA_KEY`) securely: losing it makes encrypted data unrecoverable.
- **Web hardening:** strict CSP (`default-src 'self'; ...`), `X-Content-Type-Options`,
  `X-Frame-Options: DENY`, `Referrer-Policy: same-origin`, `Permissions-Policy`,
  `Cache-Control: no-store` for dynamic pages, HSTS/secure cookies only when HTTPS,
  `RJA_COOKIE_SECURE`, or a trusted proxy in `RJA_TRUSTED_PROXIES` sends
  `X-Forwarded-Proto: https`, a bounded 6 MiB request-body ceiling enforced by ASGI
  middleware before parsing (buffers up to 6 MiB; chunked/DELETE cannot bypass),
  self-hosted CSS/JS/images, no inline styles/scripts/handlers, autoescaped Jinja
  templates, and safe external URL filtering. PDF/DOCX uploads are structurally
  validated (PDF header/EOF, DOCX ZIP members/caps) and never rendered or executed.
- **Privacy:** local-by-default storage; no telemetry/cloud sync; log redaction for
  secrets/PII; Data Inventory documents every category/storage/purpose/retention;
  export excludes secrets/caches/other accounts; delete cascades local DB/files/vault
  entries atomically; retention cleanup is bounded, configurable, and sweeps orphan
  vault rows/account dirs (idempotent, symlink-safe, failures logged).
- **Local data locations:** `data/app.sqlite3` (SQLite WAL), `data/.master.key`
  (0600), encrypted resumes under `data/accounts/<account_id>/profiles/<profile_id>/resumes/<resume_id>.enc`;
  optional external `.env*` files remain outside git. Gitignored user data:
  `data/`, `profiles/`, `out/`, `cv/`, `resume/`, `applications/`, `logs/`,
  `criteria.json`, `candidate_profile.json`, `.env*`, `opencode-go.env`, `service.env`.
- **Brand/PWA:** original Waypoint mark + self-hosted favicon set
  (`favicon.svg`, `favicon.ico` 16/32/48/64, `favicon-32.png`,
  `apple-touch-icon.png`) and an optional `manifest.webmanifest` with 192/512 icons
  (no service worker/offline promise). See [`docs/brand.md`](docs/brand.md).
- **UI/bilingual:** compact centered auth cards with concise error alerts; complete `en`/`id` catalogs with enforced key parity; design
  tokens and responsive layout; skip link, landmarks, focus states, 44 px mobile
  targets, no horizontal overflow at 390 px (audited), `aria-current` flow rail, and
  locale-aware date/number formatting with server fallbacks.

---

## Configuration reference

Web settings are read from environment variables (`web/config.py`); CLI flags can
override host/port/data dir/no-scheduler for `web` and `--data-dir` for `maintenance`.

| Variable | Default | Purpose |
|---|---|---|
| `RJA_DATA_DIR` | `data` | Local data directory (gitignored) |
| `RJA_HOST` | `127.0.0.1` | Bind host for `web` (non-loopback logs a TLS warning) |
| `RJA_PORT` | `8765` | Bind port (1–65535) |
| `RJA_ENV` | `dev` | Reserved validation-only (`dev`/`prod`); no runtime behavior yet |
| `RJA_TRUSTED_HOSTS` | `127.0.0.1,localhost,testserver` | Comma-separated allowed Host headers |
| `RJA_COOKIE_SECURE` | `false` | Set `Secure` cookies + HSTS; use `true` with HTTPS |
| `RJA_TRUSTED_PROXIES` | `127.0.0.1,::1` | Comma-separated proxy IPs/CIDRs whose `X-Forwarded-Proto` is trusted |
| `RJA_SCHEDULER_ENABLED` | `true` | Start background scheduler/delivery/retention worker |
| `RJA_SCHEDULER_POLL_SECONDS` | `30` | Worker poll interval (seconds, > 0) |
| `RJA_DATA_KEY` | unset | Optional base64 32-byte master key (overrides file) |
| `RJA_ALLOW_PRIVATE_SMTP` | unset | `1` allows private SMTP hosts for local email testing only |
| `RJA_LLM_ALLOW_INSECURE_HTTP` | unset | `1` allows loopback HTTP LLM base URL for dev only |
| `RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE` | `60` | Freehire limiter override (clamped 1–300) |
| `RJA_MAX_SOURCE_REQUESTS_PER_RUN` | `20` | Freehire fetch budget per scan run (1–60); zeroghostjobs adds one shared fetch |
| `RJA_SOURCE_CACHE_TTL_SECONDS` | `300` | Shared source query cache TTL (0–86400) |
| `OPENCODE_GO_BASE_URL` | unset | OpenCode Go base URL (`https://opencode.ai/inference/go/openai/v1`) |
| `OPENCODE_GO_API_KEY` | unset | OpenCode Go API key (kept outside git in service env) |
| `REMOTE_JOBS_AGENT_LIVE_SMOKE` | unset | `1` opts into live read-only smoke tests; default CI never calls network |

---

## Testing and verification

```bash
uv sync --locked
uv run ruff check .
uv run pytest
```

- **Default suite is offline:** fixtures/fake LLM/email/webhook transports; live
  read-only smoke tests are skipped unless `REMOTE_JOBS_AGENT_LIVE_SMOKE=1`
  (see [`docs/live-smoke.md`](docs/live-smoke.md)). Current baseline at the public
  release/docs commit: **264 passed, 2 skipped** (234 passed + 2 skipped before V1.5).
- **CI:** `.github/workflows/ci.yml` has two jobs:
  - `checks` — `uv sync --locked`, `ruff`, offline `pytest`, offline
    `scripts/live_transport_smoke.py`, working-tree + full-history secret scans
    (`fetch-depth: 0`), `pip-audit`, and a wheel build/metadata/asset check
    (`uv build` + `scripts/verify_wheel.py`) on Python 3.12.
  - `browser-audit` — installs pinned Playwright/axe dev packages, runs `npm audit`,
    starts the synthetic fixture server, runs the axe audit (`tools/browser-audit/audit.mjs`),
    then runs the real-browser first-run → privacy E2E flow
    (`tools/browser-audit/e2e.mjs`) against a fresh empty fixture server.
  Pushes to `main` and pull requests trigger both jobs; Dependabot watches uv,
  GitHub Actions, and browser-audit npm dependencies.
- **Live local transport smoke (offline, opt-in):**

  ```bash
  uv run python scripts/live_transport_smoke.py   # expects: live_transport_smoke: PASS
  ```

  Exercises SMTP STARTTLS and HTTPS webhook HMAC against local TLS sinks with a
  self-signed cert trusted via `SSL_CERT_FILE`; no external network/credentials.
- **Browser + axe audits (manual + CI audit job):** recorded in [`docs/audits/`](docs/audits/).
  The committed harness under `tools/browser-audit/` runs real headless Chromium +
  axe-core at desktop 1440×960 and mobile 390×844 across dashboard, inbox, evidence,
  dossier, privacy, and delivery (0 axe violations, 0 console errors). Earlier audit
  runs also covered digest, validation errors, delete confirmation, error pages, and
  Indonesian states; those results remain in dated audit notes. Playwright/axe are
  dev-only packages, not app runtime dependencies.
- **Browser E2E (CI + local):** `tools/browser-audit/e2e.mjs` starts from **zero
  accounts** on a fresh fixture server (`scripts/browser_fixture_server.py --empty
  --port 8892`) and verifies the complete public flow:
  `/setup` owner creation → profile + criteria + identity + PDF upload (at-rest
  encryption covered by unit/privacy tests) → fixture scan → inbox match → evidence
  + save status → review-only draft + Markdown download → tracker → in-app digest →
  password-reauthenticated ZIP export → EN/ID locale switch → logout → wrong-password
  alert → correct login. It runs with real CSP enforced (no bypass). Commands and
  environment variables are in [`docs/live-smoke.md`](docs/live-smoke.md#browser--axe-audit-committed-harness-synthetic-fixtures).
- **E2E test matrix:**

  | Surface | Automated evidence | Still manual / external |
  |---|---|---|
  | Auth, roles, isolation, CSRF, export/delete | `tests/web/test_foundation_auth.py`, `test_auth_security.py`, `tests/web/test_ui_polish.py` + browser E2E | Real screen-reader/keyboard pass, human usability |
  | Profile/criteria/upload/scan/draft/tracker | `tests/web/test_web_flow.py`, `tests/web/test_ui_flow.py`, unit/service suites + browser E2E | Live freehire/zeroghostjobs calls (opt-in smoke) |
  | Delivery/scheduler/digests | `tests/test_scheduler_delivery.py`, `tests/test_review_tracker.py`, local TLS smoke | Real external SMTP/HTTPS webhook, real wall-clock/DST scheduler run |
  | Privacy/backup/security | `tests/test_privacy_data.py`, `tests/test_ops_scripts.py`, backup drill, secret scans, pip-audit/npm audit | Real-data host backup/key-loss drill, dependency/alert review |
  | UI accessibility/responsive | `tools/browser-audit/audit.mjs` (axe+layout), browser E2E | NVDA/VoiceOver, Firefox/Safari/real devices, native Indonesian copy review |
  | Live AI | fake-provider tests + deterministic fallback | Real OpenCode Go review with spend/consent |
- **Test areas:** criteria/ISO validation (`tests/test_criteria_v2.py`,
  `test_models_criteria.py`), sources/SSRF/scan (`test_sources_*.py`,
  `test_pipeline.py`), vault (`test_vault.py`), profiles, LLM agent, review/inbox,
  scheduler/delivery, privacy/export/delete/retention, CLI, and web route/E2E tests
  (`tests/web/` including `test_ui_flow.py`, `test_ui_polish.py`, `test_web_flow.py`,
  `test_foundation_auth.py`, `test_cli_web.py`).
- **Automated checks: local vs CI.** CI (`checks` + `browser-audit`) gates: `ruff`,
  offline `pytest`, local TLS transport smoke, working-tree + history secret scans,
  `pip-audit`, wheel build/metadata/assets + installed-wheel CLI smoke, `npm audit`,
  axe audit, and fresh first-run browser E2E. Local/unit-gated only:
  `scripts/backup_restore_drill.py` against a **real** data dir (unit tests cover the
  drill with synthetic data; host drill remains manual), live source smoke (opt-in),
  and running browser scripts against your own Chromium (`RJA_BROWSER_EXECUTABLE`).
- **Manual checks still recommended:** human usability sessions with non-technical
  job seekers, screen-reader/keyboard pass (NVDA/VoiceOver), native Indonesian copy
  review, Firefox/Safari/real-device matrix, real external SMTP/webhook/TLS delivery,
  live OpenCode review, and a host backup/key-loss drill with real data.

---

## Operations and deployment

The full runbook is [`docs/operations.md`](docs/operations.md). Key points:

- Run as a single local process (default loopback) or behind a private network/TLS
  reverse proxy for remote access. For a systemd user service, keep env files under
  `~/.config/remote-jobs-agent/` with mode `600`, data under a mode-`700` directory,
  and a dedicated unit that sets `RJA_DATA_DIR`, `RJA_HOST`, `RJA_PORT`,
  `RJA_TRUSTED_HOSTS`, `RJA_TRUSTED_PROXIES`, and `RJA_COOKIE_SECURE`. The host
  unit is also hardened with `ProtectSystem=strict`, `ProtectHome=read-only`,
  `ReadWritePaths=<data-dir>`, `RestrictAddressFamilies`, `RestrictNamespaces`, and
  related user-manager directives (see runbook).
- Health check: `GET /healthz` → `{"status":"ok","version":"0.1.0","db":"ok"}`; it
  verifies both SQLite and the vault key check (503 on failure). Public assets:
  `/favicon.ico`, `/favicon.svg`, `/favicon-32.png`, `/apple-touch-icon.png`,
  `/manifest.webmanifest`.
- Backups must include the SQLite database + encrypted files and (separately or in
  the same protected archive) `.master.key` plus service env files; stop the service
  or use SQLite `.backup` for consistency. The UI export ZIP is **not** a backup (it
  intentionally excludes secrets/keys/caches). Restore env files to the config
  directory, never into the repo, and verify `git status` stays clean. Run
  `uv run python scripts/backup_restore_drill.py --data-dir <data-dir>` before relying
  on a backup.
- Logs go to stdout/stderr (systemd journal) — no application log files are written;
  log redaction is enabled. Retention cleanup runs in the scheduler worker and via
  `maintenance --once`.

---

## Repository layout

```text
src/remote_jobs_agent/
  __init__.py               # version
  models.py criteria.py iso_codes.py pipeline.py report.py tracker.py cli.py
  auth/                     # Argon2id passwords, sessions, throttles
  vault/                    # AES-256-GCM crypto, keys, secret store, service
  services/                 # accounts, profiles, scan, inbox, drafts, scheduler, privacy, delivery
  services/llm/             # provider protocol, OpenCode Go pinned provider, schemas, agent service
  sources/                  # base, http, allowlist/SSRF, links, rate_limit, registry, freehire, zeroghostjobs
  storage/                  # db.py + migrations/001..010 (10 ordered SQL migrations)
  web/                      # app factory, config, headers, request_meta, i18n, presentation, form_errors, templating, routes
    templates/              # base + auth/, profiles/, review/, scan/, delivery/, privacy/, errors/, partials/
    static/                 # css/tokens.css, css/app.css, js/app.js, img/ (Waypoint + PWA icons), manifest.webmanifest
    i18n/                   # en.json, id.json (key parity enforced)
  scheduler_worker.py       # background worker thread
scripts/
  browser_fixture_server.py # synthetic loopback fixture server for browser audit + E2E
  live_transport_smoke.py   # local SMTP STARTTLS + HTTPS webhook smoke
  backup_restore_drill.py   # SQLite online backup, fresh restore, decrypt, tamper check
  secret_scan.py            # working-tree + history secret/host leak scan
  verify_wheel.py           # validate built wheel/sdist metadata + package assets
tools/browser-audit/        # pinned Playwright/axe dev harness: audit.mjs, e2e.mjs, fixture E2E
examples/                   # synthetic criteria/profile examples
spec/                       # V0 + module specs, capability map, delta specs (implemented)
docs/                       # current guides, ops runbook, docs index, dated audits/research/plans
tests/                      # offline unit/integration/web tests + fixtures
.github/workflows/ci.yml    # CI checks + browser-audit (axe + real-browser E2E)
.github/dependabot.yml      # weekly uv / GitHub Actions / npm updates
LICENSE                     # MIT
CONTRIBUTING.md             # contributor workflow and safety rules
SECURITY.md                 # vulnerability reporting and security model
```

---

## Known limitations and non-goals

- **Review-only by design:** no submit/apply endpoint, ATS account creation, CAPTCHA/OTP
  bypass, employer email, browser automation, or auto-submit. V2/T8 is intentionally
  blocked (see [Status & scope](#status--scope)).
- **Local single-process assumption:** one Uvicorn process and optional single
  scheduler worker; SQLite is local; multi-worker/hosted multi-tenant is deferred.
- **Auth/recovery:** `/setup` is open to the first visitor when zero accounts exist
  (claim immediately on a fresh instance); there is **no password reset** (restore a
  backup if the owner password is lost); sessions are 12 h idle / 7 days absolute;
  invite links are valid for 7 days; owner cannot be disabled/deleted while other
  accounts exist; `RJA_ENV` has no runtime effect yet.
- **Data/key loss:** losing `.master.key`/`RJA_DATA_KEY` makes encrypted data
  unrecoverable; the UI export ZIP is plaintext personal data, not a full backup;
  use split key/archive backups and the drill script; migrations are forward-only.
- **UI/product gaps:** no drafts index (open a draft from evidence/generate again),
  resume is upload/replace/delete (no separate browser download; decrypted copy is in
  the export ZIP), no outbox-history UI or manual scheduler tick, no web fixture toggle
  (use the synthetic fixture server for offline browser demos), no AV/CDR scanning
  (PDF/DOCX structural validation only; files are never rendered/executed).
- **Sources/AI:** source listings are advisory (freehire public `apply_url` is a
  redirect; original employer links need a paid plan; zeroghostjobs can be stale or
  misclassify remote); optional LLM output is untrusted and always falls back to
  deterministic results; no zero-risk claim.
- **Verification scope:** committed axe audit covers 6 desktop pages + 2 mobile pages;
  browser E2E covers the happy-path first-run flow; earlier one-off audits covered
  extra states (see [`docs/audits/`](docs/audits/)). Manual/external checks and real
  integrations remain as listed under [Testing and verification](#testing-and-verification).
- **Browser/cookie caveat:** cookie names are `rja_session`/`rja_preauth` (not
  `__Host-`) because plain-HTTP tailnet deployment uses `RJA_COOKIE_SECURE=false`; use
  HTTPS + `RJA_COOKIE_SECURE=true` off-loopback when TLS is available.

---

## Status & scope

**Implemented and verified:**

- V0 deterministic dry-run CLI: criteria validation, read-only source adapters,
  pipeline normalize/filter/dedupe/rank/flags, shortlists, review-only draft packets,
  append-only local tracker.
- Web app v1 (all nine module specs): local multi-account auth/isolation, encrypted
  vault, many profiles with criteria v1/v2 + encrypted data/CV, optional pinned
  OpenCode Go LLM, scan orchestration with allowlist/SSRF/rate limits/cache, inbox +
  evidence + review-only drafts + tracker, per-profile scheduler/digest/SMTP/webhook
  delivery, Data Inventory/consent/export/delete/retention/log redaction.
- UI flow clarity (V1.1), non-technical plain-language pass + bilingual EN/ID UI,
  mobile navigation, server-side validation/error recovery, ISO-validated preference
  controls, preference check-answers summary, typed server-side profile delete,
  structured localized digests, safe error pages, Waypoint brand/PWA assets
  (V1.2/V1.3 delta specs `SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`,
  `SPEC-followup-hardening.md`).
- Readiness hardening V1.4/V1.5: compact auth UX, bounded body ceiling, re-auth
  throttles, atomic delete/orphan sweep, scan leases, LLM budgets, DNS-pinned
  outbound connections, CSRF/trusted-proxy/session hardening, migration parser/
  upgrade guard, PDF/DOCX structural validation, backup/restore drill, pip-audit/
  secret scan/Dependabot, and reproducible browser/axe CI (`SPEC-readiness-hardening-v1.4.md`,
  `SPEC-readiness-hardening-v1.5.md`).

**Explicitly deferred / blocked (do not assume available):**

- Real application submission (V2/T8): browser form automation, ATS account
  creation, CAPTCHA/OTP bypass, emailing employers, or auto-submit. Requires explicit
  user approval, real criteria/profile/consent, legal/ToS review, and a separate
  human-in-the-loop design. No such code exists.
- Paid freehire plans/original employer links; direct public ATS integrations beyond
  the two approved sources; hosted multi-tenant deployment; email invite/password
  reset via SMTP; async scan progress/streaming; SMS/push notifications; multi-worker
  scheduler. Project is open source under the MIT License on the public GitHub
  repository (`momokii/remote-jobs-agent`), recreated from sanitized history on
  2026-12-26 (old commit SHAs in dated notes are pre-rewrite).
- Manual/external validation listed under [Testing and verification](#testing-and-verification)
  (human usability, screen reader/keyboard, native Indonesian review, Firefox/Safari/
  device matrix, live external delivery/OpenCode, real host backup/key-loss drill).

---

## Troubleshooting

| Symptom | Meaning / action |
|---|---|
| `/` or `/login` redirects to `/setup` | No accounts exist yet; create the first owner. |
| `/setup` redirects to `/login` | An owner already exists; sign in instead. |
| Login says email or password is incorrect | Check credentials; repeated failures are throttled. |
| Scan says no matches in this scan | Check the run detail for fetch/warning/stat details; loosen preferences or verify the source; empty inbox distinct from filtered-empty. |
| A badge like `age_weak` appears often | Source freshness caveat (e.g. Greenhouse age may reflect `updated_at`); verify the original posting at the company page. |
| Apply link is a freehire redirect | Expected for the freehire public API; original employer URLs require a paid plan and are not fabricated. |
| AI draft does not appear | Confirm `OPENCODE_GO_BASE_URL` + `OPENCODE_GO_API_KEY` in the service environment, profile AI enabled + `allow_profile_data`, and budget not exhausted; failures fall back deterministically with a warning. |
| Delivery test fails / channel disabled | Configure/ enable the channel in `/settings/delivery`; SMTP needs a public host unless `RJA_ALLOW_PRIVATE_SMTP=1` for local dev; webhook must be public HTTPS with a ≥16-char secret. |
| "Invalid request" or 404 error page | Error pages never echo unknown raw details; check the run/profile URL and account ownership (cross-account returns 404). |
| Forgot master key / cannot decrypt | Restore `data/.master.key` (or `RJA_DATA_KEY`); without it encrypted data cannot be recovered. Check mode `600` and ownership. |
| Startup says `Configuration error` | Check `RJA_PORT`/`RJA_ENV` (`dev`/`prod`), `RJA_TRUSTED_PROXIES` IPs/CIDRs, and `RJA_TRUSTED_HOSTS`; see `docs/operations.md`. |
| Startup says database schema is newer | The DB contains an unknown newer migration; check out matching newer code or restore the matching backup (never roll DB back without backup). |
| Scan partial / budget / rate limit | Review `/runs/{run_id}` warnings (`RJA_MAX_SOURCE_REQUESTS_PER_RUN` caps freehire fetches; zeroghostjobs adds one fetch); wait for 429 cooldown or reduce profiles/filters. |
| Re-auth/delete/export returns 429 or 403 | 5 failed current-password attempts lock that action for 15 minutes (`Retry-After`); export success has a 10-second cooldown; wait or check password. |
| Invite invalid or expired | Invites expire after 7 days / single use; owner revokes and creates a new invite at `/accounts`. |
| `--offline` CLI fails | `search --offline` requires `--fixture PATH`; web scans are live by default (use `browser_fixture_server.py` for synthetic browser demos). |
| `maintenance --once` | Always performs one cleanup pass and exits; `--once` is optional/compatibility only. |

---

## Contributing and security

- Read [`CONTRIBUTING.md`](CONTRIBUTING.md) for setup, test commands, TDD/docs
  expectations, and the **no PII/secrets / no submission / no ATS automation** rules;
  [`AGENTS.md`](AGENTS.md) is the same contract for coding agents.
- Report vulnerabilities privately per [`SECURITY.md`](SECURITY.md) (GitHub private
  vulnerability reporting); never paste secrets, `.master.key`, CVs, or live personal
  data into an issue, PR, screenshot, or log.
- Keep changes small and evidence-backed: `uv run ruff check .`, `uv run pytest`, docs
  consistency tests, and when relevant browser audit/E2E; default tests must stay
  offline. The project is MIT-licensed; see [`LICENSE`](LICENSE).

---

## Documentation

Start with [`docs/README.md`](docs/README.md) for the full documentation index,
which distinguishes current guides from dated historical research/plans/audits:

- [`docs/user-flow.md`](docs/user-flow.md) — detailed Indonesian narrative guide, statuses, and bilingual (EN/ID) flag labels; English equivalent is this README + [`docs/architecture.md`](docs/architecture.md).
- [`docs/CONTEXT.md`](docs/CONTEXT.md) — current project context and decisions for contributors/agents.
- [`docs/architecture.md`](docs/architecture.md) — current architecture, seams, data ownership, and flows.
- [`docs/operations.md`](docs/operations.md) — generic systemd/Tailscale/TLS deployment, backup/restore, logs, and updates.
- [`docs/live-smoke.md`](docs/live-smoke.md) — opt-in live read-only and local TLS smoke checks.
- [`docs/brand.md`](docs/brand.md) — Waypoint brand, icon/PWA assets, and usage rules.
- [`spec/`](spec/) — V0 spec, capability map, nine module specs, and implemented delta specs (`SPEC-ui-flow-clarity.md`, `SPEC-ui-polish.md`, `SPEC-followup-hardening.md`, `SPEC-readiness-hardening-v1.4.md`, `SPEC-readiness-hardening-v1.5.md`).
- [`tasks/plan.md`](tasks/plan.md) — completed task/verification history and blocked T8/V2.
- [`docs/audits/`](docs/audits/) and [`docs/research/`](docs/research/) — dated verification evidence and historical source research (snapshots, not current contracts).
- [`AGENTS.md`](AGENTS.md) — non-negotiable rules for contributors/agents.

---

## License

This project is released under the [MIT License](LICENSE) © 2026 Kelana Chandra
Helyandika. You may use, copy, modify, merge, publish, distribute, sublicense, and/or
sell copies of the Software under the terms in [`LICENSE`](LICENSE). Git history was
rewritten on 2026-12-26 to remove a pre-sanitization host path/Tailscale address; old
commit hashes referenced in historical notes are pre-rewrite. Third-party source APIs
(freehire, zeroghostjobs) remain subject to their own terms and rate limits.
