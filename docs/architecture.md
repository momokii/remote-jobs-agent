# Architecture — remote-jobs-agent

**Status:** V0 dry-run CLI + local-first multi-account web app v1 implemented, with
UI clarity (V1.1), UI polish (V1.2), follow-up hardening (V1.3), readiness
hardening/auth UX (V1.4), and readiness completion (V1.5) deltas. There is
**no application submission path**. Current baseline verification: `ruff` clean,
263 passed + 2 skipped offline tests; browser/axe audit + fresh first-run browser
E2E PASS; secret scan/pip-audit clean; backup/restore drill PASS. Dates and
numeric snapshots live in [`docs/audits/`](audits/).

```text
 criteria.json / web preference form
              │  (ISO country/currency validation, v1/v2)
              ▼
      criteria.py / profiles.criteria (encrypted at rest)
              │
              ▼
 freehire public JSON API ──┐
 zeroghostjobs jobs.json ───┤ (allowlist/SSRF/size/rate-limit/cache/
 fixtures (offline) ────────┘  budget; shared fetch per run)
              │
              ▼
   models.py (Job, Salary, Flag, FetchResult)
              │
              ▼
 pipeline.py (normalize, filter, dedupe, rank, flags/provenance)
              │
     ┌────────┴───────────────────────────────┐
     ▼                                        ▼
 V0 CLI report.py / tracker.py        Web scan run + profile matches
 JSON/MD shortlist, draft packet      inbox/evidence/draft/tracker (encrypted)
 out/tracker.jsonl (gitignored)               │
                                              ├── optional pinned LLM
                                              │   (explanations/suggestions;
                                              │    deterministic fallback)
                                              ├── in-app digest + optional
                                              │   SMTP/webhook outbox
                                              └── Data & Privacy retention/export/delete
```

## Module seams and ownership

| Area | Key files | Responsibility | Must not |
|---|---|---|---|
| Core models | `models.py` | Typed `Job`, `Criteria`, `RemoteCriteria`, `Salary`, `Flag`, `FetchResult`, `PipelineResult`; deterministic IDs/to_dict | Know HTTP or SQL |
| Criteria | `criteria.py`, `iso_codes.py` | Parse/normalize criteria v1/v2; strict embedded ISO 3166-1 alpha-2 (249) + current SIX ISO 4217 (164 filtered salary/currency) validation; region/source/seniority/employment orders; warnings | Fetch, apply, or execute text |
| Pipeline/report | `pipeline.py`, `report.py`, `tracker.py` | Deterministic filtering/dedupe/ranking/flags; Markdown/JSON shortlist; review-only draft packets with `MISSING — user input required`; append-only JSONL tracker | Submit/apply, invent answers, hide caveats |
| Auth | `auth/passwords.py`, `sessions.py`, `throttles.py`, `services/accounts.py`, `web/request_meta.py` | Argon2id hashing/policy, server-side sessions + pre-auth sessions with idle/absolute expiry/revocation, Origin/Referer/Fetch-Metadata CSRF checks, trusted-proxy HTTPS inference, login/re-auth throttling, owner/member roles, invite lifecycle, account isolation | Store plaintext passwords; bypass CSRF/Origin; trust forwarded headers from arbitrary peers |
| Vault | `vault/{crypto,keys,secrets,service}.py` | AES-256-GCM primitives, per-account wrapped keys, master key file/`RJA_DATA_KEY`, encrypted secret store, key rotation | Export keys/secrets; decrypt wrong account/context |
| Profiles | `services/profiles.py` | Profile CRUD/archive/delete, encrypted profile data, encrypted resume files (PDF/DOCX/TXT ≤5 MiB) with PDF header/EOF + DOCX ZIP member/encryption/path/size validation, criteria import/export, LLM/schedule/delivery settings, demo seed | Execute scans/delivery; render/execute CV content; claim AV scanning |
| LLM | `services/llm/{provider,opencode_go,schemas,service}.py` | OpenCode Go provider pinned `deepseek-v4.1-flash` with `x-opencode-session`; query planning, match insights, draft suggestions; strict JSON schemas/denylist, budgets, account-scoped encrypted cache/usage, fallback | Use another model; send profile data without consent; change eligibility |
| Sources | `sources/{base,http,allowlist,links,rate_limit,registry,freehire,zeroghostjobs}.py` | Source protocol; allowlisted HTTPS fetch with DNS pinning (resolve/validate once, connect validated IP, original Host/SNI); link-kind classifier; rate limiter; request builder; fixture/offline modes | Call `/api/v1/go/` or paid `/data/jobs/*`; follow redirects; scrape HTML; re-resolve host after validation |
| Scan | `services/scan.py`, `web/scan_routes.py`, `web/presentation.py` | Shared fetch/cache/coalescing across profiles, per-profile pipeline runs, run/profile stats, match storage, FLAG/FLOW presentation, dashboard next-action | Trust source remote/age claims blindly; submit |
| Review | `services/inbox.py`, `services/drafts.py`, `web/review_routes.py`, templates under `web/templates/review/`, `delivery/` | Paginated/URL-synced inbox, unread state, evidence sheet, review-only draft generation/preview/download, append-only tracker, structured digest pages, dashboard lanes | Add apply/submit controls; silently downgrade skipped/applied statuses |
| Scheduler & delivery | `services/scheduler.py`, `services/delivery.py`, `scheduler_worker.py`, `web/delivery_routes.py` | Schedule validation/next-run computation, 60-min DB lock renewed per due profile, skipped disabled accounts, in-app digest creation, DNS-pinned SMTP/webhook channel config/test/outbox retries/idempotency/HMAC; worker thread + retention cleanup | Enqueue external delivery for manual scans; relax webhook SSRF; re-resolve outbound delivery host after validation |
| Privacy/data | `services/privacy.py`, `web/privacy_routes.py`, `scripts/backup_restore_drill.py` | Data Inventory scopes, consent status/history/withdrawal, retention settings/cleanup + idempotent orphan sweep (keys/secrets/account dirs/resumes, symlink-safe, logged), password-reauthenticated export ZIP and atomic cascading account deletion, backup/restore decryption/tamper drill, log redaction | Export secrets/keys/hashes/caches/other accounts; let last-owner state break |
| Web foundation | `web/app.py`, `config.py`, `headers.py`, `request_meta.py`, `i18n.py`, `templating.py`, `pagination.py`, `form_errors.py`, `static/` | App factory/lifespan/exception handlers, settings env (incl. `RJA_TRUSTED_PROXIES`), CSP/security headers/body cap, EN/ID catalogs, safe error rendering, Jinja context/partials/macros, tokens/CSS/JS, Waypoint/PWA assets, routes | Inline styles/scripts; CDN; raw exception detail in responses; trust forwarded proto from untrusted peers |
| Storage | `storage/db.py`, `storage/migrations/001..010_*.sql` | SQLite connection/transactions, PRAGMA config, ordered SQL migrations with quote/trigger-safe splitter and newer-schema rejection | Store PII plaintext outside vault encryption |

## Routes (implemented)

All HTML routes require a session unless noted; all state-changing routes require
CSRF + same-origin checks and return 404 across accounts.

- Auth/account: `GET /locale/{locale}`, `GET/POST /setup`, `GET/POST /login`,
  `POST /logout`, `GET/POST /invite/{token}`, `GET /account`,
  `POST /account/profile`, `POST /account/password`, owner-only `GET /accounts`,
  `POST /accounts/invites`, `POST /accounts/invites/{id}/revoke`,
  `POST /accounts/{id}/enable`, `POST /accounts/{id}/disable`.
- Profiles: `GET /profiles`, `GET /profiles/new`, `POST /profiles`, `GET /profiles/{id}`,
  `POST /profiles/{id}/{rename,identity,criteria,criteria/import,llm,schedule,delivery,resume,resume/delete,archive,delete}`,
  `GET /profiles/{id}/criteria/export`.
- Review: `GET /` (home), `GET /profiles/{id}/inbox`, `GET /profiles/{id}/jobs/{job_id}`,
  `POST /profiles/{id}/jobs/{job_id}/status`, `POST /profiles/{id}/jobs/{job_id}/draft`,
  `GET /profiles/{id}/drafts/{draft_id}`, `GET /profiles/{id}/drafts/{draft_id}/download`,
  `GET /profiles/{id}/tracker`.
- Scan: `POST /profiles/{id}/scan`, `POST /profiles/scan-all`, `GET /runs/{run_id}`.
- Delivery: `GET /profiles/{id}/digests`, `GET /profiles/{id}/digests/{digest_id}`,
  `GET /settings/delivery`, `POST /settings/delivery/{email,webhook}`,
  `POST /settings/delivery/{kind}/toggle`, `POST /settings/delivery/{kind}/test`.
- Privacy: `GET /settings/data-privacy`, `POST /settings/retention`,
  `POST /settings/data/export`, `POST /settings/data/delete-account`,
  `POST /settings/data/consent/withdraw`.
- Infra/public: `GET /healthz` (DB + vault key check), `GET /static/*`, root compatibility `/favicon.ico`,
  `/favicon.svg`, `/favicon-32.png`, `/apple-touch-icon.png`, `/manifest.webmanifest`.

## Data ownership and boundaries

- **Outbound network boundary:** source HTTPS, SMTP/SMTP_SSL, and webhook sends
  resolve once, validate every resolved IP as public (SMTP private override only for
  local dev/test), and connect to a validated IP with original hostname for Host/TLS
  SNI/certificate verification; resolver-switch tests guard against DNS rebinding.
- **Request trust boundary:** all POST CSRF validation checks
  Origin/Referer/Sec-Fetch-Site plus the session/pre-auth token; HSTS/secure-cookie
  inference trusts `X-Forwarded-Proto` only from peers in `RJA_TRUSTED_PROXIES`
  (default loopback). Sessions have 12h idle/7d absolute expiry and revocation on
  logout/password change/disable.
- **User data is local and account-scoped:** `data/app.sqlite3` (WAL), `data/.master.key`
  (mode 0600, or `RJA_DATA_KEY`), encrypted resume files under
  `data/accounts/<account>/profiles/<profile>/resumes/*.enc`. `account_id` scoping is
  enforced in every service query; cross-account probes return 404.
- **Encryption boundary:** vault encrypts profile data (`profile.sensitive`), resumes
  (`profile.resume`), drafts, LLM cache, outbox payloads, delivery channel configs,
  and secrets via per-account keys wrapped by the master key. Export ZIP excludes
  password hashes, sessions/pre-auth, invites, throttles, security events, account
  keys/secrets, caches, scheduler locks, channel configs, and other accounts.
- **Source truth:** each normalized job preserves `source`, `source_id`, provenance,
  caveats, `posted_at`/age, link kind, and flags. Source values are advisory; the
  local deterministic pipeline is authoritative. Freehire public `apply_url` is
  recorded as `aggregator_redirect`; zeroghostjobs links are classified by host.
- **Application boundary:** drafts are review-only (`DRAFT FOR USER REVIEW ONLY — NOT
  SUBMITTED`); user-reported applied is an explicit local note with confirmation.
  No browser automation/ATS account/submission code exists. Future V2/T8 requires a
  separate approved design, real user data/consent, and human-in-the-loop review.
- **Error boundary:** `web/app.py` renders generic localized error pages; only
  known catalog detail keys are shown (HTML and JSON), with locale resolved from
  account/cookie/Accept-Language. Unknown raw exception text is omitted.

## Web UI flow & presentation (current)

The ordered five-step route rendered by `partials/flow_rail.html` from
`web/presentation.py` is: **Set job preferences → Find jobs → Review matches →
Check & prepare → My applications**. It appears on dashboard, profile new/dossier,
inbox/evidence/job detail, draft preview, scan run detail, and tracker; the active
step uses `aria-current="step"` and dashboard lanes expose a contextual next action
(first scan / review matches / adjust preferences).

- `FLAG_PRESENTATION` maps every `Flag` value (28) plus a fallback to bilingual
  labels/help; raw codes stay traceable in legends/technical details.
- The web UI is server-rendered Jinja2 + minimal `app.js` (no HTMX/Node/CDN).
  `base.html` supplies skip link, header language links, account identity/logout,
  status live region, and self-hosted Waypoint/PWA icons. Design tokens are in
  `web/static/css/tokens.css`; layout/interaction styles in `app.css`.
- Forms use `novalidate`; server validation returns linked summaries, inline field
  errors, `aria-invalid`/`aria-describedby`, opens `<details>` on errors, and
  preserves non-secret inputs. Dossier includes strict ISO country/currency inputs,
  10-region/5-source checkbox groups, and a localized "Your preferences at a glance"
  summary with Change links that open/focus collapsed targets.
- Digests show structured localized stats/matches/warnings; raw text version is
  collapsed. Inbox evidence has a mobile "Back to results" link preserving filters.

## Data model (SQLite migrations)

`001_foundation` (meta/schema tracking), `002_identity` (accounts, sessions,
pre-auth, invites, throttles, security events), `003_vault` (keys, secrets, meta),
`004_profiles` (profiles, resumes, job state), `005_llm_agent` (cache, usage),
`006_sources_scan` (runs, run profiles, fetches, jobs, matches, cache),
`007_review_tracker` (state, drafts, tracker events), `008_scheduler_delivery`
(schedule state/locks, channels, digests, outbox), `009_privacy_data`
(consent/retention/events), `010_draft_warning` (draft warning code). Schema changes
add a new ordered migration; never edit applied ones.

## Validation flags (deterministic pipeline)

- `age_*`: computed from source timestamps where available; `age_unknown` when
  missing, `age_weak` when freshness is approximate (e.g. Greenhouse `updated_at`),
  `age_exceeds_limit`/`fake_freshness` for over-age or source-flagged dates.
- `remote_*`: `remote_weak` (source flag only, e.g. Ashby), `remote_unknown`,
  `non_remote`; explicit location/title evidence increases confidence.
- `source_not_ats`, `source_excluded`, `aggregator_redirect`, `link_unknown`,
  `duplicate_of`, `title_*`, `skill_missing`, `seniority_*`, `agency_excluded`,
  `location_*`, `closed`, `limit_exceeded`, `salary_*`, `employment_type_*`,
  `company_excluded`, `keyword_excluded`. Full dictionary:
  [`docs/user-flow.md`](user-flow.md).

## Future phases (not implemented)

- V2/T8 browser-assisted preparation/submission with explicit per-application
  approval, human submits, no account creation/CAPTCHA/OTP bypass — blocked on
  user criteria/profile/consent and separate design/legal review.
- Paid freehire original employer links, additional public ATS adapters, hosted
  multi-user, SMTP invite/password reset, async scan progress, multi-worker
  scheduler, push/SMS channels.
