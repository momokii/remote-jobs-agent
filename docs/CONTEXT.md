# Context — remote-jobs-agent

**Snapshot:** 2026-12-19 (research notes are dated 2026-12-18/19 UTC).
**Purpose of this file:** complete, concise handoff context for a fresh implementation thread.
The full evidence snapshots are copied into `docs/research/`.

## 1. Background

The user wants an agent to search remote jobs and later **apply on their behalf** using criteria
they will provide. Prior research compared GitHub repos and found no single static repo is
sufficient for an application pipeline. Recommended source architecture:

1. **`strelov1/freehire` public API** (`https://freehire.me/api/v1`) — primary discovery/filter
   backend. Keyless `GET /jobs/search`; filters include `work_mode=remote`, `source_type=ats`,
   `posted_within_days`, `open_within_days`, `regions`, `countries`, `skills`, seniority.
   Rate limit 300 req/60s for guests. Public records include title/company/location/remote/work
   mode/source type/posted_at/last_seen_at/apply_url plus enrichment fields (skills, salary,
   seniority, etc. per docs). **Public API hides employer original URL**: `url` is empty and
   `apply_url` is a `freehire.me/api/v1/go/...` redirect; original links require a paid plan
   (`/data/jobs/*`). `robots.txt` disallows `/api/v1/go/`. Catalog mixes ATS/company/aggregator/
   social sources; filter `source_type=ats` and verify every candidate at the ATS. Terms do not
   guarantee listings remain open.
2. **`zeroghostjobs/daily-remote-tech-jobs`** — pilot/watchlist direct-ATS source. `jobs.json`
   (82 jobs at snapshot) with `company`, `title`, `location`, `ats`, `age_days`, `apply_url`
   (82/82 direct Ashby/Greenhouse/Stripe), daily GitHub Actions runs. Caveats: created 2026-12-13,
   1★, only 82 shown (399 matched), Ashby `isRemote` can be true for Hybrid, Greenhouse age uses
   `updated_at`. Not a sole source.
3. **Rejected as primary:** `maurobonfietti/remote-jobs` (fresh volume but 100% aggregator
   `opentoworkremote.com`, ~58% locations not explicit remote, 61 duplicates);
   `Nithur-M/work-from-anywhere` (2/18 404, 8/18 expired, only 5/18 active ≤7d, stale labels);
   `remoteintech/remote-jobs` (877 company profiles, not jobs; 0/833 profiles updated ≤90d);
   `lukasz-madon/awesome-remote-job` (resource list; last commit 2026-09-21);
   `speedyapply/2027-SWE-College-Jobs` (direct ATS but niche intern/new-grad; ~3.2% remote);
   `remote-jp/remote-in-japan` (Japan company directory only).

## 2. Readiness gaps (why V0 is dry-run only)

The 2026-12-19 readiness review found:

- **Ready:** research notes; freehire public API for read-only search (fresh check: HTTP 200,
  `remote+ats+posted_within_days=7` → `meta.total` 25,446 at 11:26 UTC, value changes over time);
  zeroghostjobs `jobs.json` as watchlist.
- **Not ready:** user criteria, CV/profile/contact/work authorization/salary/answer bank,
  ATS account/session/OTP handling, browser automation code, CAPTCHA/consent handling,
  user approval gate, local tracker/privacy policy, paid freehire original links.
- **Safety boundary:** never auto-submit, forge answers, bypass CAPTCHA, create accounts, or
  store secrets/PII in git. Any future submit must be an explicit user-approved action.

## 3. Research snapshot index (copied into this repo)

- `docs/research/remote-jobs-github-repos-2026-12-18.md` — popularity metrics and GitHub
  star-history comparison; warns repo stars ≠ live job freshness.
- `docs/research/remote-jobs-freshness-recommendation-2026-12-19.md` — freshness/liveness
  checks; Nithur rejection; mauro caveats; raw samples.
- `docs/research/remote-jobs-application-source-2026-12-19.md` — source comparison for an
  application pipeline; freehire API details/plans/robots/terms; zeroghostjobs caveats; ATS
  primary-source constraints; safe workflow.
- `docs/research/remote-jobs-pipeline-readiness-2026-12-19.md` — readiness matrix and P0/P1/P2
  checklist.

Original non-copied copies live under `~/cybersec/research/` with the same filenames.

## 4. Decisions carried into V0

- Stack: Python 3.12 + `uv`; runtime stdlib-first; `pytest` + `ruff` for tests/quality.
- V0 builds: normalized job model, criteria schema/validation, freehire and zeroghostjobs
  read-only adapters, deterministic filter/dedupe, freshness/remote-confidence flags, dry-run
  shortlist + application-draft packet, local JSONL tracker.
- V0 does **not** include: browser automation, ATS submission, account creation, CAPTCHA
  handling, paid API calls, LLM calls, alerting, UI.
- User criteria and profile/CV are still missing; implementation can proceed with synthetic
  fixtures and a documented criteria schema, and must not perform real applications.

## 5. Next user inputs needed before any real application

- Criteria: titles/roles, skills, seniority, remote definition (worldwide vs country/timezone),
  countries/regions, salary floor, max posting age, exclusions (agency, hybrid, onsite), limit.
- Profile/CV, contact info, work authorization, salary expectations, standard answers; consent
  and approval policy for a future submit phase.
- Optional: freehire API plan decision if direct employer links are required instead of redirects.

## 6. V0 implementation status (2026-12-19)

- **Implemented (T2–T7):** typed models + `criteria.json` v1 validation; fixture-first freehire
  adapter (`/jobs/search` only; no `/api/v1/go/`, no `/data/jobs/*`); zeroghostjobs `jobs.json`
  adapter with direct-ATS link classification and caveats; deterministic filter/dedupe/rank/flags;
  dry-run `out/shortlist.json`/`.md`, `out/draft-<id>.md`, append-only `out/tracker.jsonl`; CLI
  `validate-criteria` / `search` / `preview-draft` with `--fixture`/`--offline`; offline tests
  and opt-in live smoke doc (`docs/live-smoke.md`).
- **Not verified in V0:** live source liveness/remote validity, original employer links (paid),
  any real application submission, ATS accounts/sessions/CAPTCHA, user profile/criteria
  (still synthetic fixtures/examples only).
- **Blocked (T8):** real application workflow requires user criteria/profile, approval policy,
  ATS/legal review, and a separate approved implementation phase. No submissions were made.
