# README and E2E documentation review — 2026-12-26

> **Historical snapshot (2026-12-26).** Independent documentation/E2E review at
> HEAD `31acd9cb7c3f8eb2025f295eba3ae13eea1ab9ff`; not a current contract. Current
> guides: `README.md`, `docs/README.md`, `docs/CONTEXT.md`. Update those guides if
> this snapshot disagrees with later code.

**Question:** Are the public README and current guides accurate, clear, complete,
and best-practice for humans and other agents across the full review-only workflow
(setup → login → profile/criteria → scan → inbox → evidence → draft → tracker →
delivery/digest → privacy export/delete)? What documentation, diagram, real-browser
E2E, and public-repository gaps remain?

**Snapshot / working tree:** Review is against HEAD `31acd9c` on `main`
(`origin` `github.com/momokii/remote-jobs-agent`; 87 commits, 213 tracked files).
All `file:line` citations below are relative to HEAD `31acd9c`. During the review,
unrelated concurrent uncommitted work appeared in the checkout (including
`scripts/browser_fixture_server.py`, `tools/browser-audit/package.json`, new
`tools/browser-audit/e2e.mjs`, and later README/docs/`CONTRIBUTING.md`/`SECURITY.md`
edits). That work is not in HEAD, was not made by this review, and is excluded from
findings; check `git diff`/`git show HEAD:<path>` when line numbers drift.

**Method / primary sources inspected:** `README.md`; `docs/README.md`,
`docs/CONTEXT.md`, `docs/architecture.md`, `docs/user-flow.md`,
`docs/operations.md`, `docs/live-smoke.md`, `docs/brand.md`; `spec/*.md`; `AGENTS.md`;
`tasks/plan.md`; `tests/web/test_web_flow.py`, `test_ui_flow.py`,
`test_foundation_auth.py`, `test_ui_polish.py`, `test_cli_web.py`;
`tests/test_docs_consistency.py`; `scripts/browser_fixture_server.py`;
`tools/browser-audit/audit.mjs` and `package.json`; `.github/workflows/ci.yml` and
`.github/dependabot.yml`; source routes/templates/services/config; local git state;
read-only GitHub metadata/PRs/Actions logs; `docs/audits/*.md`. No code, config, or
GitHub state was changed. This is a documentation/E2E review, not a penetration test
or zero-risk claim.

---

## 1. Verified baseline and claim limits

All commands were run from the repo root at HEAD `31acd9c` on 2026-12-26 UTC.

| Check | Result | Evidence |
|---|---|---|
| Lint | `All checks passed!` | `uv run ruff check .` |
| Offline tests | **261 passed, 2 skipped** in 20.17s | `uv run pytest`; matches `README.md:503-506`, `docs/CONTEXT.md:6-9`, `docs/README.md:3-5`, `docs/architecture.md:6-8`, `AGENTS.md:88`, `tasks/plan.md:9-12`; the 2 skips are opt-in live smoke (`tests/test_live_smoke.py:15-21`) |
| Local TLS smoke | PASS | `uv run python scripts/live_transport_smoke.py` → `EMAIL_SMTP_TLS_OK 1 message(s)`, `WEBHOOK_HTTPS_HMAC_OK digest.test signature=valid`, `live_transport_smoke: PASS` |
| Secret scans | PASS / PASS (213 files) | `uv run python scripts/secret_scan.py`, `uv run python scripts/secret_scan.py --history` |
| Dependency audits | no known Python vulnerabilities; local package skipped; npm 0 | `uv run pip-audit --progress-spinner off`; `npm audit --prefix tools/browser-audit` |
| CLI shape | `--help` lists `validate-criteria`, `search`, `preview-draft`, `web`, `maintenance`, `rotate-master-key`; one stale help string found | `uv run remote-jobs-agent --help`; `src/remote_jobs_agent/cli.py:39-42` says schema version 1 while `criteria.py:1,180-200` supports 1 and 2 |
| GitHub publication | Public, MIT, default branch `main`, repo created `2026-12-26T14:56:41Z`, pushed `2026-12-26T15:04:28Z` | `gh repo view momokii/remote-jobs-agent --json visibility,isPrivate,licenseInfo,createdAt,pushedAt,defaultBranchRef`; `LICENSE:1-3`; `README.md:680-687` |
| History claim spot-check | Old pre-rewrite SHA not resolvable (`HTTP 422 No commit found`) | `gh api repos/momokii/remote-jobs-agent/commits/cd141ce`; `docs/audits/history-and-host-hardening-2026-12-26.md:30-37` reports repository recreation; 84 rewritten commits + 3 later commits = current 87 |
| CI on HEAD | Latest `CI` run `51965384418` on `31acd9c` succeeded (both `checks` and `browser-audit`) | `gh run list --limit 10`; `gh run view 51965384418 --log` shows 8 `AXE ... violations: 0`, `console_errors []`, `axe_violations []`; `.github/workflows/ci.yml:22-28,41-56` |
| Open PRs / community profile | 4 open Dependabot PRs (`#1`–`#4`); community health 42%, no CoC/CONTRIBUTING/SECURITY/issue/PR templates, no topics | `gh pr list --state all`; `gh api repos/momokii/remote-jobs-agent/community/profile`; `.github/` contains only `ci.yml` and `dependabot.yml` |
| Docs consistency tests | 5 tests pass inside the suite; checks env vars/flags/migrations/links/banners/license | `tests/test_docs_consistency.py:34-88`; run inside `uv run pytest` |

**Counts/facts spot-checked as accurate:** version `0.1.0` matches
`pyproject.toml:3`, `src/remote_jobs_agent/__init__.py:3`, and `/healthz`
(`web/app.py:407-424`); 28 `Flag` values (`models.py:15-45`); 10 migrations
(`storage/migrations/001..010`); 249 ISO 3166-1 alpha-2 codes and 164 ISO 4217
currency codes (`iso_codes.py`; runtime count printed); 5 consent types and 6
retention keys/defaults (`services/privacy.py:29-52`); 10 regions and 5 excluded
source types (`criteria.py`; `docs/CONTEXT.md:47`); route list in
`docs/architecture.md:60-85` matches the `@router`/`@app` decorators in
`src/remote_jobs_agent/web/*_routes.py` and `web/app.py:228-424`; no `/submit` or
apply POST route exists; MIT license text matches README.

**Not verified here (explicitly unverified):**
- Opt-in live source smoke (`REMOTE_JOBS_AGENT_LIVE_SMOKE=1 ...`) — skipped, not run.
- Direct `scripts/backup_restore_drill.py --data-dir <data-dir>` against a real data
  directory (would touch local user data/key); its unit tests ran inside the suite
  (`tests/test_ops_scripts.py:22-52`). “backup/restore drill PASS” in current guides
  is therefore a recorded/previous-run claim, not re-established here.
- Real-browser audit re-run locally; only the successful CI run log was inspected.
- Live external SMTP/webhook/TLS, live OpenCode Go, real host systemd hardening,
  screen-reader/keyboard/manual multi-browser or native Indonesian review.

---

## 2. (a) Inaccurate, stale, or misleading README/doc claims

### A1 (High) — Browser/axe coverage claim is broader than the committed harness

`README.md:520-527` says headless Chromium + axe-core runs covered desktop and
mobile across “dashboard, inbox, evidence, dossier, privacy, delivery, digest,
field-error, delete-confirmation, error-page, and Indonesian states”; the same
“0 violations” snapshot is repeated without scope at `docs/CONTEXT.md:6-9`,
`docs/architecture.md:6-8`, and `docs/README.md:3-5`.

What the committed harness actually exercises at HEAD is 8 states only:
desktop 1440×960 dashboard, inbox, inbox+evidence, dossier, privacy, delivery; mobile
390×844 dashboard and inbox (`tools/browser-audit/audit.mjs:77-146`; confirmed in
CI log run `51965384418`). It never visits digest detail, validation-error states,
delete confirmation, error/404 page, Indonesian locale, draft preview, tracker, run
detail, auth/setup/accounts, or mobile evidence.

`docs/live-smoke.md:103-106` is more careful (“previous audit runs also covered
digest, validation errors, delete confirmation, error page, and Indonesian
states”), but those earlier checks used throwaway `/tmp` scripts
(`docs/audits/ui-polish-audit-2026-12-24.md:29-32,48-69,156-166`), not the committed
harness. README and the three summaries should either mirror that qualification or
the harness should be extended to match the claim.

### A2 (Medium) — “Fetches each source once per run” is inaccurate

`README.md:166-169` says a scan “fetches each source once per run, sharing
normalized jobs across the profiles in that run.” The code fetches freehire **once
per unique per-profile query** (deterministic criteria, or an LLM-planned filter set
when enabled), deduplicated by query hash and capped by the request budget
(`services/scan.py:223-263,499-531`); zeroghostjobs gets one shared fetch per run
(`services/scan.py:553-565`). `docs/live-smoke.md:60-64` states this correctly (“one
bounded GET per unique profile query (freehire) plus one shared zeroghostjobs
GET”), and `tests/test_sources_scan.py:368-396` demonstrates two distinct freehire
queries. README should use that wording.

### A3 (Medium) — `RJA_MAX_SOURCE_REQUESTS_PER_RUN` is described as a total source budget, but code caps only freehire

`README.md:174-176,487`, `docs/CONTEXT.md:52`, and `docs/architecture.md:20,52`
describe a shared/per-run source request budget. In code, `fetch_count` is
incremented only inside the freehire unique-query loop; the zeroghostjobs fetch is
unconditional and not counted (`services/scan.py:506-565`; the error text is
“freehire request budget exceeded”, `scan.py:513-514`). Either document it as
“freehire fetches per run (zeroghostjobs adds one shared fetch)” or count both in
code. The same nuance affects `docs/live-smoke.md` if it is read as a total budget.

### A4 (Medium) — `RJA_ENV` is presented as a meaningful `dev`/`prod` setting, but has no runtime effect

`README.md:477` lists `RJA_ENV` with purpose “`dev` or `prod`”, and
`docs/operations.md:104-107` recommends `RJA_ENV=prod` in the service env file.
Code only validates that the value is one of those strings and stores it on
`Settings`; nothing branches on `env` (`web/config.py:25,34-40,62-64,77`;
`web/app.py:207-215` re-reads none of it; `cli.py:326` merely copies it). The only
test only checks parsing (`tests/web/test_cli_web.py:65-90`). This can falsely
suggest a hardened production mode. Document it as reserved/validation-only (or
implement defined behavior) and consider removing `RJA_ENV=prod` from the runbook
example until it does something.

### A5 (Medium) — Offline fixture wording blurs CLI vs web and omits the synthetic fixture server’s credentials

`README.md:179-180` places “Fixture adapters (`--fixture` CLI / test fixtures)
allow fully offline demos” inside the web **Find jobs** step. The `--fixture` /
`--offline` flags exist only on the CLI `search` subcommand (`cli.py:57-66`); the
`web` subcommand has no fixture option (`cli.py:85-101`) and its default
`ScanService` adapters are live freehire/zeroghostjobs (`services/scan.py:129-137`).
The only offline web approach at HEAD is `scripts/browser_fixture_server.py`, which
seeds a synthetic owner/profile, fixture adapters, a scan, digest, and draft over
loopback (`scripts/browser_fixture_server.py` HEAD:43-105). Its hard-coded synthetic
login is `owner-browser@example.invalid` / `longpassword123`
(`scripts/browser_fixture_server.py` HEAD:52-56; defaults also in
`audit.mjs:9-10`), but `docs/live-smoke.md:112-125` gives run commands without
credentials and README never mentions the script. README should clearly separate
CLI fixtures from the web app’s default live scans, and document (or print) the
fixture server’s synthetic login and loopback-only warning. Also note the fixture
server cannot be used by a newcomer without Node/Playwright only when running the
audit; the server itself is Python.

### A6 (Medium) — Account deletion’s typed `DELETE` requirement and JS confirm are undocumented

`README.md:241-246` describes only “password-reauthenticated account deletion”;
`docs/user-flow.md:142-151` mentions typed `DELETE` only for profile deletion
(`:65-66,286-288`) and says account deletion is “last-owner dilindungi”. The code
requires both the current password and `confirm_text.strip() == "DELETE"` for
`/settings/data/delete-account` (`web/privacy_routes.py:202-252`), and the privacy
template adds a JS confirm dialog (`templates/privacy/data_privacy.html:163-175`;
handler `static/js/app.js:66-75`). Tests send `confirm_text="DELETE"`
(`tests/web/test_web_flow.py:391-397`; `tests/web/test_foundation_auth.py:364-368`).
Document the typed confirmation for **both** profile and account deletion, and note
that the last remaining owner can be deleted when no other accounts exist
(`services/privacy.py:767-772`) but not while other accounts exist.

### A7 (Low) — “Export ZIP excludes channel configs” is slightly imprecise

`README.md:247-249` and `docs/architecture.md:104-106` say the export excludes
channel configs. The export intentionally excludes encrypted configs/secrets and
outbox payloads, but it **does include** non-secret delivery-channel metadata
(`kind`, `enabled`, `updated_at`) under `account.json.delivery_channels`
(`services/privacy.py:512-515,591-605`). Say “excludes channel configs/secrets and
outbox payloads; includes channel kind/enabled/updated_at metadata”. Also the UI
warns the downloaded ZIP contains personal data in plain text
(`web/i18n/en.json:319`) while README/operations mention only that it is not a
backup; surface the plaintext warning in user-facing docs.

### A8 (Low) — `docs/user-flow.md` is Indonesian-only narrative while README advertises it as the complete guide

`README.md:667` calls `docs/user-flow.md` the “complete end-to-end guide, statuses,
and all 28 flag definitions (EN/ID)”. The guide’s prose is Indonesian
(`docs/user-flow.md:1-8`, all sections), and the flag dictionary gives bilingual UI
labels only (`docs/user-flow.md:169-204`); `tests/web/test_ui_flow.py:212-227`
enforces Indonesian headings/labels. The UI is bilingual and the public README is
English, so English-speaking newcomers cannot read the detailed E2E guide. Label
the guide’s language in README/docs index, or add an English translation/summary
(updating the docs test accordingly).

### A9 (Low) — Minor command/wording drift

- `README.md:83-85` says `/`, `/login`, and `/setup` redirect to `/setup` with zero
  accounts; `/setup` itself renders the setup page (`web/auth_routes.py:270-278`).
  Say `/` and `/login` redirect to `/setup`.
- `README.md:310-313` documents criteria v1/v2, but
  `remote-jobs-agent validate-criteria --help` still says “schema version 1”
  (`cli.py:39-42`).
- `README.md:282` lists `maintenance --once`; `--once` is accepted only for
  compatibility and the command always performs one pass (`cli.py:103-112,371`;
  `docs/operations.md:227-229`). Show `maintenance [--once]`.
- `README.md:373-379` presents storing the OpenCode key via vault secret lookup
  (`llm.opencode_go_api_key`), while `docs/user-flow.md:229-235` says there is no
  UI to set it; there is no documented CLI/route for that secret either. State that
  the service environment is the practical path today.
- `docs/live-smoke.md:1-6` titles/scopes the file “manual / opt-in only … must not
  run in CI”, yet the same file documents the local TLS smoke and browser/axe audit
  that CI **does** run (`.github/workflows/ci.yml:25,30-56`;
  `docs/live-smoke.md:71-128`). Split or retitle into “manual live smoke” vs
  “offline/CI checks”.

### A10 (Low) — CI vs local “automated checks” are not clearly distinguished

`README.md:534-536` lists `backup_restore_drill.py`, `secret_scan.py`, `pip-audit`,
and `npm audit` under “Automated ops checks”. CI runs `secret_scan.py` (working tree
and history), `pip-audit`, local TLS smoke, and the browser audit, but not a direct
backup/restore drill run and not `npm audit`
(`.github/workflows/ci.yml:22-28,41-56`; backup/restore only runs as unit tests
inside `pytest`, `tests/test_ops_scripts.py:22-52`). `docs/README.md:102-104` calls
secret scan/pip-audit/browser harness release-gate checks and says CI runs them,
which is accurate; README should mark which commands are local-only vs CI-gated.

### A11 (Low) — Public packaging metadata does not reflect the MIT license claim

README and `LICENSE` agree and GitHub detects MIT (`LICENSE:1-21`,
`README.md:680-687`), but `pyproject.toml:1-17` has no `license`, `authors`,
classifiers, or project URLs. A published wheel/sdist would not declare the license
metadata that README states. Not a README falsehood today, but a release-metadata
gap to close before tagging/publishing.

### A12 — Spot-checked accurate claims (do not “fix” these)

- License, public visibility, repo age, and old-SHA non-resolvability are consistent
  with README (`README.md:634-641,680-687`; `gh repo view`; `gh api .../commits/cd141ce`
  → 422).
- 28 flags, 10 migrations, 261+2 tests, 5 consent types, 6 retention settings,
  10 regions/5 sources, and the architecture route list all match code.
- No submission/apply route exists in `web/*_routes.py` or templates; the safety
  contract in `README.md:8-12,421-423` and `AGENTS.md` is accurate.
- `docs/live-smoke.md` correctly says the browser harness exits non-zero on axe
  violations or console errors (`audit.mjs:151`), and correctly distinguishes
  “previous audit runs” from the committed harness (`docs/live-smoke.md:103-106`).
- `docs/operations.md` placeholders avoid host-specific secrets; backup/restore and
  key-rotation procedures match the scripts/code inspected (subject to the unverified
  real-data drill noted in §1).

---

## 3. (b) E2E flow explanation gaps for a newcomer

The README is unusually thorough for a personal project, with a safety contract,
five-step flow, CLI reference, env table, and troubleshooting table. The remaining
gaps are mostly **orientation and “how do I actually walk it” clarity**, plus
undocumented product limits.

### B1. No route-by-route happy path or click sequence

README sections describe capabilities per step, but a newcomer must infer the
actual navigation and POST/redirect behavior. The implemented sequence (verified
from routes/tests) is:

| Stage | Route transition (POST → redirect / GET) |
|---|---|
| First run | `GET /` or `/login` → `/setup`; `POST /setup` creates owner + session → `/` (`auth_routes.py:270-330`) |
| Profile | `GET /profiles/new` → `POST /profiles` → `/profiles/{id}`; all dossier edits are separate POSTs to `/profiles/{id}/{identity,criteria,resume,llm,schedule,delivery,archive,delete,...}` (`profile_routes.py:460-534,546-949`; `docs/architecture.md:70-72`) |
| Scan | `POST /profiles/{id}/scan` (or `/profiles/scan-all`) → redirect `/runs/{run_id}`; digest created only for `succeeded`/`partial` (`scan_routes.py:17-59`) |
| Review | `GET /profiles/{id}/inbox` (append `?job=<id>` for evidence); `POST /profiles/{id}/jobs/{job_id}/status`; `GET /profiles/{id}/jobs/{job_id}`; `POST .../draft` → `/profiles/{id}/drafts/{draft_id}`; `GET .../download`; `GET /profiles/{id}/tracker` (`review_routes.py:94-287`) |
| Digests/delivery | `GET /profiles/{id}/digests`, `.../digests/{id}`, `GET/POST /settings/delivery/*` (`delivery_routes.py:24-241`) |
| Privacy | `GET /settings/data-privacy`; POST retention/export/delete-account/consent-withdraw (`privacy_routes.py:77-269`) |

There is no table like this in README; it would remove ambiguity about which
“Save changes” button updates what, that a scan redirects to run detail (not
inbox), and how to get back to digests/tracker/drafts.

### B2. Live vs local/fixture behavior is not stated at the point of use

- Quick start says to start `web` and open `/`, but does not say the first scan
  contacts `freehire.me` and `raw.githubusercontent.com` live
  (`services/scan.py:129-137`; capabilities in `sources/registry.py`). It should
  state the outbound endpoints, that criteria-derived query parameters are sent,
  and that no UI toggle selects fixture mode.
- `--demo` only seeds synthetic profiles when an owner already exists (`cli.py:342-355`;
  `README.md:98-99`). Those profiles still scan live sources; there is no
  documented offline web demo. The existing offline path is the fixture-backed
  server in `docs/live-smoke.md:112-125`, whose login is undocumented there and
  whose URL is `http://127.0.0.1:8891` with `--no-scheduler` inside the script.
- No visible label in the UI distinguishes a fixture/cache run from a live run
  (query mode is stored, e.g. `services/scan.py:310-341`, but docs do not claim a
  UI indicator). A newcomer may assume a fresh database starts in a safe “demo”
  mode; it does not.

### B3. Account lifecycle, roles, and recovery gaps

- Invite expiry is 7 days (`services/accounts.py:27,245-286`) but README only
  describes creating/revoking invites (`README.md:127-129`); `docs/user-flow.md:41-43`
  only hints “without waiting 7 days”.
- Owner vs member abilities are only partly described (owner-only `/accounts`,
  invite/disable; `web/auth_routes.py:628-760`); README should state that members
  cannot invite/manage accounts and that the last owner cannot be disabled/deleted
  while other accounts exist (`services/accounts.py:505-511`;
  `services/privacy.py:767-772`).
- There is **no password-reset/recovery flow** (deferred email reset in
  `docs/CONTEXT.md:98-103`; password change requires the current password,
  `services/accounts.py:425-446`, `web/auth_routes.py:564-628`). README
  troubleshooting does not mention forgotten passwords at all. It should state this
  limitation and the operational recovery path (backup/restore or owner recovery
  procedure — do not imply an email reset).
- Session lifetimes (12h idle / 7d absolute, `auth/sessions.py:16-17`;
  `docs/architecture.md:96-97`) are not mentioned in the README login section.
- Logout/login locale persistence is documented, but first-run language behavior
  (auth pages have the EN/ID switch; account locale is persisted on setup/invite)
  is not shown in the step-by-step flow.

### B4. Scan semantics and failure recovery need a “what to expect” block

README says scans are synchronous (`README.md:166`) but does not explain:
- both sources are always queried; one failing produces a `partial` run while both
  failing produces `failed` (`services/scan.py:745-750`), and `succeeded`/`partial`
  both create digests (`web/scan_routes.py:27-30,45-47`);
- per-source errors/warnings include `rate_limited`, `request_budget_exceeded`,
  `offline mode: no fixture provided`, and adapter errors; where to see them
  (`/runs/{run_id}`), and that only freehire queries consume the budget
  (`scan.py:506-565`; `sources/freehire.py:449-455`);
- `search`/`scan` can take a while because the request is synchronous and the
  default transport timeout is 20s per fetch (`sources/scan.py:129-137`;
  `docs/operations.md:24-28`); the operations doc says this, README does not;
- what empty outcomes mean (no matches in scan vs filtered empty) is in
  `docs/user-flow.md:100-102` and `tests/web/test_ui_flow.py:230-277`, but README
  only mentions it in the troubleshooting row (`README.md:652`).

### B5. Status/action mapping and inbox details

README lists status names (`README.md:222-225`) but not which action produces each
status; `docs/user-flow.md:157-167` has descriptions, and code maps actions
(`services/inbox.py:17-32`). Add a small table:
`save→saved`, `skip→skipped`, `needs_user_input→needs_user_input`,
`ready_for_manual_action→ready_for_manual_action`, `user_reported_applied` requires
the confirmation checkbox, and new/skipped behavior. Also explain unread/mark-viewed
behavior (`services/inbox.py` mark viewed; route `review_routes.py:164-185`) and
that filters/pagination are URL state (`review_routes.py:101-115`).

### B6. Drafts are not discoverable after leaving the preview; resume is only a presence marker

README says a draft is generated and downloadable (`README.md:203-215`), but:
- There is **no drafts index route**: the only draft URLs are
  `/profiles/{id}/drafts/{draft_id}` and `.../download`
  (`docs/architecture.md:73-76`; `web/review_routes.py:220-287`). The service has
  `list_drafts` (`services/drafts.py:247-250`) but no route/template uses it. The
  tracker links to the job page, not the draft
  (`web/templates/review/tracker.html:43-51`), and the evidence page offers a new
  “Prepare application draft” button (`templates/review/_evidence.html:132-141`).
  A user who navigates away from the preview has to re-generate (or use browser
  history) to find the draft. Document this limitation or add a drafts list link.
- Uploaded CV/resume is encrypted (`README.md:153-154`), but the draft only records
  a marker `"uploaded (encrypted locally)"` for `resume_path`; it does not include
  or attach the CV, and there is no resume download route in
  `web/profile_routes.py:866-919` (upload/delete only). A newcomer may think the
  draft will contain/attach their CV. State this in the draft/resume sections.
- AI vault-secret path has no UI/CLI as noted in A9; mention env-only practically
  in the AI section.

### B7. Delivery/digest observability and scheduler expectations

README documents channel configuration, scheduled-only external delivery, retries,
and HMAC (`README.md:394-415`), and `docs/operations.md:245-265` repeats config
guardrails. Gaps for a newcomer:
- No manual scheduler tick command or UI to run a due scheduled scan; the worker
  polls (`RJA_SCHEDULER_POLL_SECONDS`, default 30s) and runs when due
  (`web/app.py:183-198`; `scheduler_worker.py`; documented in
  `docs/operations.md:13-29`). The test channel button is the only immediate check;
  say so and say scheduled runs require an enabled, configured channel plus profile
  toggle and trigger `schedule`.
- There is no outbox/delivery-delivery history page among the routes
  (`docs/architecture.md:78-80`: digests list/detail and settings only). Mention
  where delivery failures are visible (logs only; retries/backoff), or document the
  absence.
- Digest page structure is described in README, but how to reach it from a scan
  (`/runs/{id}` links to digest? `delivery_routes.py` lists digests; dossier links
  to digests per template) should be in the route map.

### B8. Privacy specifics omitted from the flow

- Export rate limit is 10 seconds per account (`services/privacy.py:490-496`), and
  export creation records a security event (`privacy.py:725-730`); README does not
  mention either.
- Export ZIP contains plaintext PII/resumes/drafts (UI warning
  `web/i18n/en.json:319`); README says “not a full backup” but not “contains
  plaintext personal data”.
- Withdrawing consent has concrete effects: `llm_profile_data`/`llm_drafting`
  disable profile LLM settings; `email_delivery`/`webhook_delivery` disable the
  profile flag and account channel (`privacy.py:412-464`). `docs/user-flow.md:142-151`
  only says withdrawal exists. Document per-type effects.
- Account deletion requires typed `DELETE` (A6); export excludes secrets/caches
  but includes metadata (A7); note the last-owner rule.

### B9. Troubleshooting table omits common startup/config/recovery failures

Current README table (`README.md:645-658`) and Indonesian table
(`docs/user-flow.md:307-319`) cover auth redirects, empty scans, flags, AI fallback,
delivery config, error pages, and master key loss. Missing common cases verified in
code:
- `.master.key` exists with permissions too open → startup error “run chmod 600”
  (`vault/keys.py:46-52`); `.master.key` auto-generated on first run if absent
  (`keys.py:58-69`).
- Database schema newer than application → `database schema is newer than this
  application: …` (`storage/db.py:183-188`).
- Configuration/startup errors (bad port, invalid trust proxy, port in use) print
  `Configuration error` / `Startup error` (`cli.py:332-359`); `TrustedHostMiddleware`
  rejects unexpected Host headers (`web/app.py:220-223`, `web/config.py:51-56`).
- `--demo` without an owner prints a warning (`cli.py:348-355`); `--fixture`
  without `--offline` still reads fixture, while `--offline` without `--fixture`
  fails with “offline mode: no fixture provided” (`sources/freehire.py:449-455`).
- Re-auth throttles (export/delete/password change) return 429/403 with localized
  errors (`web/privacy_routes.py:216-234`; `web/auth_routes.py:564-628`); export
  rate limit 10s.
- Expired/used invites render a 404 “invalid invite” page (`web/auth_routes.py:429-459`).
- Partial scan / budget exhausted warnings (B4).
- Node/Playwright prerequisites belong in the browser-audit docs (`docs/live-smoke.md:117-125`),
  not necessarily README debugging, but a cross-link would help.

### B10. No E2E test matrix or “what is verified” map

README “Test areas” is a prose list (`README.md:528-533`); `docs/live-smoke.md`
describes individual commands. There is no table mapping each E2E step to its
route, TestClient test, browser-audit coverage, and manual check. A newcomer/agent
cannot see at a glance that, e.g., digest localization is covered in
`tests/web/test_ui_polish.py:411-506` but not in the committed browser audit, or
that full-flow TestClient E2E lives in `tests/web/test_web_flow.py:20-335`. Add the
matrix (see §5/§6).

---

## 4. (c) Missing diagrams/visuals and best-practice documentation sections

### C1. Missing visuals and diagrams

**Verified:** no image assets are committed under `docs/` (`find docs -type f`
shows Markdown files only); browser-audit screenshots are explicitly written to
`/tmp/rja-browser-shots/` and not committed (`docs/audits/browser-ui-audit-2026-12-23.md:37`;
`audit.mjs:8`). README has no screenshot/diagram. The only diagrams are small ASCII
blocks in `docs/architecture.md:11-39` (data pipeline) and
`docs/user-flow.md:16-19` (five-step rail).

Recommended diagrams/visuals:
1. **E2E route/sequence diagram** (browser → FastAPI route → service → SQLite/vault
   → source/delivery/LMM), showing sync manual scan, redirect to `/runs/{id}`,
   digest creation, and scheduled worker/outbox path. Current architecture diagram
   omits the request/route sequence and the scheduler/worker split.
2. **Trust/outbound network boundary diagram**: loopback/private overlay/reverse
   proxy + `RJA_TRUSTED_PROXIES`; allowlisted HTTPS sources with DNS pinning; LLM
   endpoint; SMTP/webhook DNS pinning; vault master key/per-account keys; local
   data dir; export ZIP boundary. Architecture prose
   (`docs/architecture.md:87-117`) could be one picture plus residual-risk notes.
3. **Data/encryption/export/retention matrix**: table/file ↔ vault context ↔
   in export? ↔ deletable? ↔ retention setting. The facts live across
   `docs/architecture.md:142-150`, `services/privacy.py:29-53,75-215`, and tests;
   one table would be much easier for agents to keep in sync.
4. **Match/status state diagram** (`new` → saved/skipped/needs info/draft
   preview/ready/applied) and **scan lifecycle** (running/succeeded/partial/failed,
   lease/stale recovery, digest/outbox).
5. **E2E test coverage matrix** (flow step × route × TestClient test × real-browser
   coverage × manual-only checks).
6. **One or two README screenshots/GIF** (synthetic fixture data only; no real PII)
   for dashboard/inbox/evidence. No screenshots are committed today.

### C2. Missing public-repository best-practice sections/files

Verified absent: `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`,
`.github/ISSUE_TEMPLATE/`, `.github/pull_request_template.md`, `CHANGELOG.md`, tags/
releases (`gh api repos/.../community/profile` shows null contributing/
code_of_conduct/issue_template/pull_request_template; `gh pr list --state all`
shows only 4 Dependabot PRs; `.github/` has only `ci.yml` and `dependabot.yml`).
GitHub community health is 42%. For a public MIT repo this is the biggest
“best-practice” gap besides the README claims:

- **CONTRIBUTING.md**: dev setup (`uv sync --locked`), ruff/pytest, offline rule
  (no network in default tests), fixture-based tests, docs-sync obligations,
  safety contract (no submission code / no PII), conventional commits, how to run
  browser audit (Node 22 + Chromium) and `npm audit`.
- **SECURITY.md**: private vulnerability-reporting contact/channel, supported
  version (`0.1.x`), scope (local app, no submission path, no real secrets in repo),
  what is out of scope/manual, and residual risks (host deployment, browser,
  key loss, no AV).
- **CODE_OF_CONDUCT.md**, issue/PR templates (optional but standard).
- **Changelog/release notes** (and a `v0.1.0` tag/release if 0.1.0 is a real
  release); four Dependabot PRs (`#1`–`#4`) are currently open.
- **ADR/decision log**: key decisions are currently only in
  `docs/CONTEXT.md:75-96` and specs; a small `docs/adr/` or “decisions” section
  with rationale (loopback default, cookie names, pinned model, no auto-submit,
  fixture strategy) would help agents/humans.
- **Glossary/domain terms**: ATS, direct ATS, aggregator redirect, match, dossier,
  digest, flag, tracker, archive, review-only draft — user-flow has many, but the
  public English README doesn't link a glossary. Add a compact table (EN/ID).
- **Threat model / residual risks**: README safety contract is strong, architecture
  has boundaries, but no explicit threat-model table covering untrusted network
  exposure, SSRF/DNS rebinding, malicious uploads (structural validation, no AV),
  LLM prompt injection/consent, backup/key compromise, export plaintext, and
  single-user/local assumptions. State assumptions and residual risk rather than
  “safe”.
- **Known limitations**: consolidate what is currently scattered across README
  Status & scope, CONTEXT §6, specs, and this review: no password reset, no drafts
  index, resume not attached, no web fixture toggle, no outbox history UI, no
  async scan progress/multi-worker, browser audit partial, no full backup via UI,
  no code-execution/AV scanning, etc.
- **Bilingual docs**: user-flow Indonesian-only (A8); label or translate.
- **Packaging metadata**: add license/authors/URLs to `pyproject.toml:1-17` (A11).
- **Documentation index**: after this note (and the concurrent
  `docs/research/remaining-work-post-publication-2026-12-26.md`) is committed, add
  both to the Research list in `docs/README.md:73-90`; no index entry currently
  exists at HEAD because both are untracked in this working tree.

**Strengths to keep:** `docs/README.md` clearly separates current guides from dated
snapshots; dated notes carry the historical banner enforced by
`tests/test_docs_consistency.py:74-78`; docs consistency tests cover env/flag
presence, migration count, local links, spec status, and LICENSE/README agreement
(`tests/test_docs_consistency.py:34-88`); AGENTS.md is unusually actionable for
agents. Extend rather than replace these.

---

## 5. (d) Real-browser E2E coverage gaps vs the current audit harness

### D1. What the committed harness actually does (HEAD)

`tools/browser-audit/audit.mjs`:
- Starts from `/`, logs in with hard-coded fixture credentials (lines 9-10, 53-59).
- Checks `/healthz` is ok and its CSP header contains `default-src 'self'`
  (lines 20-24), using `bypassCSP: true` so axe can be injected (line 19).
- Audits/desktop-screenshots: dashboard, inbox, inbox+evidence, dossier, privacy,
  delivery (lines 77-114); mobile 390×844: dashboard and inbox (lines 115-146).
- Logs login URL, logo load metrics, favicon links, inbox match count, evidence
  focus, focus-after-Tab, mobile overflow/header/nav/flow/pagination metrics
  (lines 60-70,81-103,118-146).
- Fails CI only when `violations.length > 0 || errors.length > 0` (line 151;
  `axe` labels at lines 50,77-146; console/page errors captured at lines 26-31).

`scripts/browser_fixture_server.py` at HEAD seeds an owner, profile, data,
fixture adapters, a manual scan, digest, and one draft (HEAD:52-101), so digest and
draft pages are already reachable—the harness simply doesn’t visit them.

### D2. Assertions that are missing (CI can pass while regressions occur)

- No assertion on page response status/content for any route: `page.goto` resolves
  for 404/500 responses too; a page could error with a generic error template and
  zero axe violations, and the script would still pass.
- No assertion that login succeeded, inbox has matches, logo loaded, favicon links
  are correct, evidence focus landed on `evidence-title`, mobile overflow is
  `false`, header is static, or touch targets meet 44px — all metrics are only
  `console.log`’d (lines 60-70,82-103,118-146). The CI run happens to show
  `overflow:false`, `navMinHeight:44`, `brandHeight:40`, `navMinHeight:44`,
  `evidence_focus:evidence-title` (CI log `51965384418`), but none is enforced by
  `audit.mjs` or tested in CI as an assertion.
- CSS/JS runtime behavior is not checked: schedule field toggling, Intl date/number
  formatting, confirm dialogs, first-error focus, details auto-open on `#hash`,
  page/evidence focus restoration, scan busy label/live region (`static/js/app.js:8-176`)
  are only checked as static strings in Python tests
  (`tests/web/test_ui_flow.py` asserts `data-scanning-label`, `data-evidence-focus`,
  CSS `min-height: 44px`; `tests/web/test_ui_polish.py` asserts markup),
  not executed in a browser except a logged focus log.
- `bypassCSP: true` applies to the whole browser context (line 19), so runtime CSP
  enforcement is bypassed; only `/healthz`’s header is checked, not HTML page
  headers or blocked inline styles/scripts. Tests assert templates have no inline
  style/script (`tests/web/test_foundation_auth.py:61-69`), which helps, but the
  browser check is not under real CSP.
- Selectors are English-copy-dependent: `a.btn:has-text("Open Inbox"),
  a:has-text("Review ")` (line 79) and `table a` (line 106) will break on copy or
  locale changes; there is no Indonesian-locale browser run.
- `waitUntil: 'networkidle'` (lines 53,58, etc.) is a wait heuristic, not a
  functional assertion; no trace/screenshot artifact upload on failure.

### D3. E2E states not exercised in a real browser (vs TestClient coverage)

| Flow area | TestClient / static coverage | Real browser at HEAD |
|---|---|---|
| First-run setup, login error/throttle, logout, `/account`, `/accounts`, invite accept/revoke | `tests/web/test_foundation_auth.py:101-374,554-712` | None (only positive login in `audit.mjs:53-59`) |
| Profile create/dossier/validation/import/export/resume/LLM/schedule/archive/delete | `tests/web/test_web_flow.py:20-186,405-636`; `test_ui_polish.py:47-410,508-632` | Dossier page only (no forms submitted) |
| Scan trigger/`scan-all`, busy label/live region, run detail, partial/failure/rate-limit | `tests/web/test_ui_flow.py:71-210`; service tests | None (fixture server pre-seeds scan) |
| Inbox filters/pagination/sort/URL state, empty vs filtered-empty, unread, status actions, applied confirm | `tests/web/test_ui_flow.py:230-345`; `test_web_flow.py:169-192`; service tests | Inbox page + first evidence link only (no filter/status actions) |
| Draft generate/AI fallback/preview/download/HTML vs raw/Markdown | `tests/web/test_web_flow.py:192-211`; `test_ui_polish.py:411-506`; `test_review_tracker.py` | None (fixture server seeds one draft but audit doesn't open it) |
| Tracker | `tests/web/test_web_flow.py:213-216` | None |
| Digests list/detail, structured/localized/raw toggle | `tests/web/test_ui_polish.py:411-506`; `test_ui_flow.py:348-434`; `test_web_flow.py:218-223` | None |
| Delivery settings config/test/toggle/invalid/private host | `tests/web/test_web_flow.py:225-289`; `test_ui_polish.py:154-220`; `test_ui_flow.py:348-434` | Delivery page axe only |
| Privacy retention/export/delete/consent/withdraw | `tests/web/test_web_flow.py:291-335,357-403`; `test_ui_polish.py:154-220,369-410`; `test_foundation_auth.py:805-825` | Privacy page axe only |
| Error pages 400/403/404/405/409/422/429/500, Indonesian locale | `tests/web/test_ui_polish.py:508-632`; `test_foundation_auth.py:408-442,715-772`; `test_web_flow.py:528-636` | None (no error/ID states; no mobile evidence/back link) |
| Mobile 390px: evidence ordering/Back-to-results, forms, dossier, digest, tracker | CSS/HTML assertions in `test_ui_polish.py:411-506`; `test_ui_flow.py` | Dashboard + inbox overflow log only; no evidence mobile |

`tests/web/test_web_flow.py:20-335` is a genuine full-flow **HTTP** E2E (create
profile → identity/criteria/LLM/schedule/delivery/resume → scan → evidence/status →
draft/download → tracker → digest → delivery config/test → privacy export/retention/
withdraw → profile delete), but it uses Starlette `TestClient`, so it never runs
`app.js`, CSS layout, real browser focus, or selectors. The browser harness is an
axe/console smoke, not a functional E2E; there is no committed real-browser
assertion suite at HEAD. (The untracked concurrent `tools/browser-audit/e2e.mjs`
observed in the working tree may address this; it is not in HEAD and was not
evaluated.)

---

## 6. (e) Prioritized recommendations

### P0 — Correct misleading/stale claims (small doc edits, do first)

1. **Scope the browser/axe claim or extend the harness** (A1): in `README.md:520-527`,
   `docs/CONTEXT.md:6-9`, `docs/architecture.md:6-8`, and `docs/README.md:3-5`,
   either list exactly the 8 currently audited states or say “current harness covers
   X; earlier one-off audits covered Y” matching `docs/live-smoke.md:103-110`.
2. **Fix scan/source semantics** (A2/A3/A4):
   - README/architecture/CONTEXT: “freehire fetched once per unique profile query
     (LLM can alter filters), zeroghostjobs once per run; freehire fetches capped by
     `RJA_MAX_SOURCE_REQUESTS_PER_RUN` (1–60), zeroghostjobs adds one fetch”.
   - Clarify `RJA_ENV` is validation-only/reserved or give it behavior; remove
     `RJA_ENV=prod` from `docs/operations.md:105` until meaningful.
   - Fix README scan wording, config table, and `--help` “schema version 1” text
     (or README note) (A9).
3. **Make the offline demo usable** (A5): add a short README section for
   `scripts/browser_fixture_server.py` (loopback only, temp data dir, synthetic
   owner credentials documented or printed on startup, Node/Playwright only needed
   for audit), and explicitly state CLI `--fixture` does not apply to `web`.
4. **Close privacy/account doc gaps** (A6/A7/B8): typed `DELETE` for account deletion
   (+ JS confirm), export plaintext warning, export includes non-secret channel
   metadata, export 10s rate limit, consent-withdrawal effects, last-owner rules.
5. **Split/retitle `docs/live-smoke.md`** (A9) into manual live-source checks vs
   offline/CI checks; label CI-run vs local-only checks in README (A10). Fix
   `README.md:83` and maintenance `--once` wording (A9).

### P1 — Make the E2E flow learnable and the public repo contributor-ready

6. **Add a route/state “happy path” table and two diagrams**: route transitions
   (B1 table), E2E sequence, and trust/outbound boundary (C1). Also add a
   status/action mapping table (B5) and a compact glossary (C2).
7. **Document known limitations in one place** (C2/B6/B7/B8): no password reset,
   invite TTL 7 days/session lifetimes, no drafts index, resume marker/no download,
   no web fixture toggle, no outbox history UI/no manual scheduler tick, no AV
   scanning, no full backup from UI, single worker/local assumption, browser audit
   scope. Link it from README Status & scope.
8. **Expand Troubleshooting** with the error cases in B9 (`.master.key` mode,
   newer-schema DB, config/trusted-host/startup errors, partial scan/budget/rate
   limit, re-auth 429/403, expired invite, export rate limit, `--offline` without
   fixture).
9. **English/bilingual user-flow** (A8): label language in README/docs index or add
   an English translation/summary; keep bilingual flag labels and update
   `tests/web/test_ui_flow.py:212-227` if headings change.
10. **Add public-repo governance docs** (C2): `CONTRIBUTING.md`, `SECURITY.md`,
    `CODE_OF_CONDUCT.md`, issue/PR templates, changelog/tag/release, ADR/decision
    record, `pyproject.toml` license/authors/URLs. Update GitHub repo settings to
    match (e.g. enable security/merge protections as needed; merge the 4 open
    Dependabot PRs #1–#4 after verifying).
11. **Add an E2E test/verification matrix** (B10): flow step → route → TestClient
    test → browser harness state → manual-only check. Link the actual test names
    (`tests/web/test_web_flow.py:20`, `test_ui_flow.py:71,230,279,348`,
    `test_ui_polish.py:369,411,553`, `test_foundation_auth.py`).
12. **Add `docs/README.md` entries** for this note and the concurrent
    `docs/research/remaining-work-post-publication-2026-12-26.md` once committed;
    extend `tests/test_docs_consistency.py` to also guard route-list parity/CLI
    command/version text if practical.

### P2 — Harden the real-browser E2E suite (after/with P0 claim fix)

13. **Split functional Playwright E2E from axe audit** (D2/D3):
    - Add assertions on every navigation: HTTP status/content markers, expected
      URLs/redirects, login success, match count > 0, draft/download content type,
      digest/tracker headings, mobile `overflow === false`, min touch sizes,
      evidence focus target, and no unexpected console/page errors.
    - Cover first-run setup (empty fixture), login error/throttle, profile creation/
      validation, scan trigger via UI, run detail, inbox filters/empty states,
      status actions/confirm-applied, draft generation/preview/download, tracker,
      digest list/detail + ID locale, delivery config/test invalid/private-host,
      privacy retention error/export/wrong password/delete confirmation/consent
      withdraw, error pages, and mobile evidence “Back to results”/focus.
    - Use stable href/role/data-testid selectors, not English button text
      (`audit.mjs:79,106,129`).
    - Run a non-`bypassCSP` page context (or a separate CSP-enforcement check) so
      blocked inline assets/scripts fail; check CSP/security headers on HTML
      responses too.
    - Persist screenshots/traces as CI artifacts on failure; add a real fixture
      server `--empty` mode or reset path for first-run tests (no such mode at HEAD).
14. **Optional visuals:** commit synthetic screenshots (dashboard, inbox+evidence,
    dossier, digest) under `docs/assets/` and reference them in README; do not use
    real user data or deployment paths.
15. **Verify documentation edits against commands/tests** before committing:
    `uv run ruff check .`, `uv run pytest` (261 passed, 2 skipped expected; update
    counts if tests change), plus docs consistency tests; after doc-only edits the
    first two suffice, and keep historical snapshot banners on any new dated note.

---

## 7. Bottom line

The README and current guides are substantially accurate about scope, safety
contract, license/public status, counts, routes, and most configuration; the
261+2 test baseline, CI, secret scans, and local TLS smoke all reproduce. The
highest-value fixes are (1) **scope the browser/axe coverage claim** (or extend the
committed harness to match), (2) **correct the scan fetch/request-budget and
`RJA_ENV` descriptions**, (3) **document the offline web fixture path and
credentials**, (4) **add the missing route/state walkthrough, diagrams, known
limitations, account-deletion/export/privacy specifics, and E2E test matrix**, and
(5) **add CONTRIBUTING/SECURITY/community metadata** for the public MIT repository.
The committed browser harness is a useful axe/console smoke (8 states, verified
green in CI on HEAD), but it is not a functional E2E suite; the full HTTP flow is
covered only by `tests/web/` TestClient tests. No code or configuration was changed
by this review; no zero-risk claim is made.
