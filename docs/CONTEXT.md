# Context — remote-jobs-agent

**Snapshot:** 2026-12-26 (UTC). **Current baseline:** `main` includes V0 dry-run
CLI, local-first multi-account web app v1, UI clarity delta (V1.1), UI polish delta
(V1.2), follow-up hardening delta (V1.3), and readiness hardening/auth UX delta (V1.4). Latest full verification: `uv run ruff
check .` clean; `uv run pytest -o addopts=""` → **232 passed, 2 skipped** (offline
default; 2 opt-in live smoke tests skipped); browser/axe audits → **0 violations**.

**Purpose:** concise handoff context for a fresh contributor/agent. Start with
[`README.md`](../README.md) and [`docs/README.md`](README.md); code and tests are the
final source of truth. Dated research/plans/audits are historical evidence.

## 1. What this project is

A local-first job-search workbench that helps a user **find** remote jobs matching
their own criteria and **prepare review-only application drafts**. It never submits
applications, creates ATS accounts, bypasses CAPTCHA/OTP, or emails employers.
Multiple accounts can each own many profiles; every query is isolated by
`account_id`.

Core loop: **Set job preferences → Find jobs → Review matches → Check & prepare →
My applications**. See [`docs/user-flow.md`](user-flow.md) for the complete guide,
statuses, and all 28 flag definitions.

## 2. Source constraints (non-negotiable)

- **freehire public API:** only `GET https://freehire.me/api/v1/jobs/search` (public
  JSON). Never call `/api/v1/go/` (disallowed by robots.txt), paid `/data/jobs/*`,
  or scrape HTML. Guest limit 300 req/60s; the app identifies itself and defaults to
  60 req/min (`RJA_FREEHIRE_MAX_REQUESTS_PER_MINUTE`, clamped 1–300). Public
  `apply_url` is a `freehire.me` redirect recorded as `aggregator_redirect`; original
  employer `url`/`source_url` requires a paid plan and is never pretended to exist.
  Filter `work_mode=remote`, `source_type=ats`; never claim every listing is valid.
- **zeroghostjobs `jobs.json`:** pilot watchlist from GitHub raw. Ashby `isRemote`
  can be true for Hybrid roles; Greenhouse `age_days` may come from `updated_at`
  (flag `age_weak`). Never treat it as sole truth; verify at the ATS.
- **No zero-risk claims:** a 200 response or filter pass does not prove a listing is
  open, remote-valid, or correctly paid. Surface provenance, caveats, and flags.

## 3. Implemented system (2026-12-26)

| Area | What exists | Evidence/spec |
|---|---|---|
| V0 CLI/library | `models.py`, `criteria.py` (v1/v2), `iso_codes.py`, `pipeline.py`, `report.py`, `tracker.py`, `sources/*`, `cli.py`: `validate-criteria`, `search`, `preview-draft` (+ `web`, `maintenance`) | `spec/SPEC-v0.md`; `tests/test_*.py` |
| Foundation | FastAPI + Uvicorn + Jinja2 + minimal `app.js` (no HTMX, Node build, CDN, or inline styles/scripts), SQLite + 10 ordered migrations (`001`–`010`), security headers/CSP/body cap, bilingual `en`/`id` i18n with enforced key parity, design tokens/CSS, pagination, partials | `spec/SPEC-foundation.md` |
| Identity | First-run owner setup, invite/member roles, owner-only account management, Argon2id passwords (≥12 chars), server-side sessions/pre-auth sessions, CSRF/Origin/Host checks, login throttles, cross-account 404 isolation | `spec/SPEC-identity.md`; `tests/web/test_foundation_auth.py` |
| Vault | AES-256-GCM encryption for profile data, resumes, drafts, LLM cache, outbox payloads/configs/secrets; per-account keys wrapped by `data/.master.key` (0600) or `RJA_DATA_KEY`; master-key rotation; tamper/wrong-context rejection | `spec/SPEC-vault.md`; `tests/test_vault.py` |
| Profiles | Account → many profiles; encrypted profile data/CV (PDF/DOCX/TXT ≤5 MiB); criteria v1/v2 with strict ISO 3166-1 alpha-2 / ISO 4217 membership; 10 region + 5 source checkbox groups; check-answers preference summary; LLM consent/budgets; schedule/delivery prefs; archive/restore; typed `DELETE` server-side delete | `spec/SPEC-profiles.md`, `spec/SPEC-followup-hardening.md`; `tests/test_profiles.py`, `tests/web/test_ui_polish.py` |
| LLM agent (optional) | OpenCode Go only at `OPENCODE_GO_BASE_URL` (`https://opencode.ai/inference/go/openai/v1`), model pinned `deepseek-v4.1-flash`, `x-opencode-session` header; structured query planning, advisory match explanations/ranking, review-only draft suggestions; strict JSON schemas, budgets/cache/usage, sensitive-topic denylist, deterministic fallback; configured via service env `OPENCODE_GO_API_KEY` (or vault secret lookup) | `spec/SPEC-llm-agent.md`; `tests/test_llm_agent.py` |
| Sources/scan | Allowlist HTTPS fetch, DNS/public-IP SSRF guard, no redirects, content-type/size limits, per-source rate limits, 429 cooldown, shared cache, run request budget; shared scan across profiles + per-profile deterministic pipeline; manual scan routes and run detail | `spec/SPEC-sources-scan.md`; `tests/test_sources_*.py`, `test_sources_scan.py`, `tests/web/test_ui_flow.py` |
| Review/tracker | Home dashboard lanes (max 6, contextual next action), paginated/URL-synced inbox filters, evidence sheet with flags/caveats/provenance/link-kind honesty, mobile back-to-results, deterministic or AI-labelled review-only drafts, append-only tracker; no submit/apply endpoint | `spec/SPEC-review-tracker.md`, `spec/SPEC-ui-flow-clarity.md`; `tests/test_review_tracker.py`, `tests/web/test_web_flow.py` |
| Scheduler/delivery | Per-profile manual/interval/daily/weekly schedule with IANA timezone; single `SchedulerWorker` thread + 60-min DB lock renewed per due scan, disabled-account skip; in-app digests for every successful/partial scan; optional SMTP (STARTTLS/SSL) + HTTPS webhook (HMAC-SHA256, idempotency, 3-attempt backoff) only for scheduled scans when profile + channel enabled; local TLS smoke script | `spec/SPEC-scheduler-delivery.md`; `tests/test_scheduler_delivery.py`, `scripts/live_transport_smoke.py` |
| Privacy/data | Data Inventory scopes (account, sessions/security, vault, profiles/resumes, scan/job cache, AI, review/tracker, scheduler/delivery, consent/retention, logs, system), consent status/history/withdrawal, retention scan/cache/cleanup (incl. old scan runs/matches/fetches), password-reauthenticated export ZIP (secrets/caches/other accounts excluded, 100 MiB cap) and account deletion, log redaction | `spec/SPEC-privacy-data.md`; `tests/test_privacy_data.py` |
| Brand/UI polish | Waypoint logo mark + favicon/PWA asset set and manifest; plain-language progressive UI, field-level linked server errors (`novalidate` forms), safe error pages (unknown raw details omitted), localized states | `docs/brand.md`, `spec/SPEC-ui-polish.md`; `docs/audits/*` |

## 4. Safety boundary

- **No submission path exists.** Never add submit/apply/auto-apply/ATS account
  creation/CAPTCHA or OTP handling/or emailed applications. Tests assert these
  primitives stay absent.
- **Never invent answers** (work authorization, salary expectations, legal
  attestations, consent). Missing profile fields remain explicit missing inputs.
- **User approval is mandatory** before any future submission workflow; V2/T8 is
  blocked on explicit user approval, real criteria/profile/consent, and a separate
  design/ToS review.
- **No PII/secrets in git:** `.gitignore` covers `.env*`, `*.env`,
  `opencode-go.env`, `service.env`, `/data/`, `/profiles/`, `/out/`, `/cv/`,
  `/resume/`, `/applications/`, `logs/`, `criteria.json`,
  `candidate_profile.json`. Use synthetic fixtures/`example.invalid` in tests.
  Deployment-specific host paths/IPs stay out of docs (use placeholders).

## 5. Decisions locked in

- Python 3.12; `uv`; runtime deps: `fastapi`, `uvicorn`, `jinja2`,
  `python-multipart`, `argon2-cffi`, `cryptography`; dev: `pytest`, `ruff`,
  `httpx2`. SQLite via stdlib.
- Local-first loopback default; systemd user service / private network or TLS
  required for non-loopback exposure; `RJA_COOKIE_SECURE=true` with HTTPS (the app
  also honors `X-Forwarded-Proto` for secure cookies/HSTS).
- LLM model locked to `deepseek-v4.1-flash`; no other provider/model; failures
  always fall back to deterministic results.
- Webhooks never allow private hosts (`RJA_ALLOW_PRIVATE_SMTP` only affects email
  for local dev/test).
- UI vocabulary job-seeker first (EN/ID), raw flag codes traceable in legends/
  technical disclosures only; default locale resolution: account > cookie >
  Accept-Language > `en`.
- Brand palette: ink `#17262A`, mist `#EDF2F0`, surface `#FBFDFC`, petrol `#1F5C63`,
  ochre `#A76B2B`, madder `#8E3B46`; font stack with system fallback (no bundled
  woff2, no CDN).

## 6. Deferred / blocked work

- Real application submission (V2/T8), browser automation, ATS accounts, CAPTCHA/OTP
  bypass, paid freehire original links, additional public ATS adapters, hosted
  multi-user deployment, email invite/password reset via SMTP, async scan
  progress/streaming, SMS/push channels, multi-worker scheduler.
- Manual verification still recommended: human usability tests, screen-reader pass,
  native Indonesian review, backup/restore drill, real external SMTP/webhook/TLS
  delivery test.

## 7. Historical research

Original research snapshots remain under [`docs/research/`](research/) (indexed in
[`docs/README.md`](README.md)); they document how source constraints and design
decisions were derived and are not current contracts. Use current guides and specs
for present behavior.
