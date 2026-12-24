# End-to-end web app flow, UI/UX, and docs/ops readiness audit — remote-jobs-agent (snapshot 2026-12-21)

> **Historical snapshot (2026-12-21).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Question:** After `docs/research/remaining-gaps-2026-12-21.md`, is the local web app end-to-end flow usable ("siap pakai"), which prior gaps still remain, and what NEW flow/UX/accessibility/docs/ops gaps are left?

**Snapshot:** Research started at HEAD `009d8c6` (the remaining-gaps note commit). While this audit was running, two concurrent commits landed in the same checkout at `2026-12-21T23:27:08+07:00`: `e11415b` ("feat: close UI and UX clarity gaps across the review flow") and `cd141ce` ("docs: add operations runbook and document UI follow-ups"). **All findings and `file:line` citations below are re-pinned to `cd141ce`** (HEAD observed at `2026-12-21T23:30:24+07:00`; working tree clean). I changed no code, committed nothing, wrote only this note, and did not read secret env file contents. If HEAD moves again, re-check line numbers before acting. Paths below are repo-relative.

**Method:** Read `README.md`, `docs/CONTEXT.md`, `docs/architecture.md`, `docs/user-flow.md`, `docs/brand.md`, `docs/live-smoke.md`, `docs/operations.md`, all `spec/SPEC-*.md` (including `SPEC-ui-flow-clarity.md`), `tasks/plan.md`, the prior UI-flow/logo/remaining-gaps research notes, and the current routes, templates, CSS/JS, i18n catalogs, services, auth/vault, CLI, tests, and `.gitignore`. Walked the E2E journey from first-run `/setup` through login, profile create/criteria/identity/resume/AI/schedule/delivery, scan/dashboard/dossier/inbox/evidence, draft, tracker, digests/delivery settings, Data & Privacy/export/delete/consent/retention, accounts/roles, and logout. Ran read-only verification:

- `uv run ruff check .` → **All checks passed!**
- `uv run pytest -o addopts="" -q` → **178 passed, 2 skipped in 7.36s** (live smoke skipped by design)
- `uv run pytest tests/web/test_ui_flow.py tests/web/test_foundation_auth.py -o addopts="" -q` → **19 passed**
- Read-only live check on the documented deployment: `systemctl --user is-active remote-jobs-agent.service` → `active`; `/healthz` over the documented Tailscale bind → HTTP 200 `{"status":"ok","version":"0.1.0","db":"ok"}`; `~/.config/remote-jobs-agent/` is mode `700` with `opencode-go.env` and `service.env` mode `600`.
- Static checks: i18n catalogs are 701 keys each with identical key sets; no `.woff2`/`.woff`/`.ttf` files under `web/static/`; computed token contrast ratios (muted/surface 5.46:1, muted/mist 4.93:1, petrol/mist 6.70:1, ochre-dark/surface 6.67:1, madder/surface 7.18:1).

**Claim limits:** Static source/test inspection plus one read-only service/health check. No browser tab at 16/32px, no light/dark browser chrome, no 390px screenshot, no keyboard/screen-reader/axe/Playwright run, no live SMTP/webhook/LLM call, no reverse-proxy/TLS/Tailscale-header test, no backup/restore execution, and no user testing were performed. The health check proves only that the running service answers `/healthz`; it does not prove browser correctness or current code parity with the running process. External standards/guidance are carried forward from the prior research notes and not re-fetched. "Open/partial" means implementation or verification evidence is missing in the repo, not that the runtime is definitely broken. No zero-risk claims.

---

## 1. Verification matrix — prior gaps at `cd141ce`

`e11415b` closed several UI follow-ups and `cd141ce` added `docs/operations.md`; statuses below distinguish what actually landed from what remains.

| Prior gap (`docs/research/remaining-gaps-2026-12-21.md`) | Status at `cd141ce` | Evidence / residual at `cd141ce` |
|---|---|---|
| UI P0-1 flag dictionary, localized badges, legend | **Done** | `web/presentation.py:22-118`, `templates/partials/flag_legend.html:2-17`, `templates/review/inbox.html:121`, `_evidence.html:23-34`; unchanged |
| UI P0-2 evidence empty state + progressive layout | **Partial** | Technical `<details>`/status help landed (`_evidence.html:66-82`); residual salary `?` placeholders (`_evidence.html:14-15`), raw English caveats (`:40`), raw provenance keys (`:76`), and posted date uses `data-intl-date` which JS does not format (`:8`; `static/js/app.js:10`) — see R1 |
| UI P0-3 notices, status help, seniority copy, CV fix, "unknownd" | **Partial (mostly done)** | Status notices/help, CV/resume fix, age, status guide done; residual `review.draft.title` still "Draft Packet" (`i18n/en.json:259`, `id.json:259`; `draft_preview.html:2,6`) and AI `missing_inputs` can still fall back to raw strings (`presentation.py:253-281`, `services/drafts.py:78-80`) |
| UI P0-4 five-step rail, first-run, dashboard next action, run CTA | **Partial (minor residual)** | Rail/next actions/profile-created notice done (`en.json:167`); run summary added (`scan_routes.py:62-66`, `run_detail.html:17`); scan notice itself still has no match count (`scan_routes.py:31,50`, `en.json:654`) |
| UI P0-5 profile-new criteria helper + archived filter/status | **Done** | `templates/profiles/new.html:19`, `profiles/list.html:10-11,37-38` |
| UI P1-1 progressive-disclosure Dossier criteria | **Partial** | Four `<fieldset>` groups + help text (`dossier.html:87-169`), LLM labels localized (`:223,227`); still zero `<details>` in the dossier and optional sections all open (`:183,204,239,303`), no auto-open/focus of invalid fields |
| UI P1-2 humanize run detail & tracker | **Partial** | Run summary, localized query/fetch status and readable rate-limit added (`run_detail.html:17,59,100,103-105`; `tracker.html:46`); residual raw `error_code` (`run_detail.html:32,108`) and unmapped warnings fall back raw (`presentation.py:238-248` vs `sources/freehire.py:374,385`; `sources/zeroghostjobs.py:185,190`) — see R3 |
| UI P1-3 delivery clarity | **Partial** | Clarity copy now on delivery settings, digests, digest detail, dossier (`delivery_settings.html:13-16`, `digests.html:10-13`, `digest_detail.html:10-13`, `dossier.html:281`); raw `run_id` remains (`digests.html:30`) and digest body still raw machine codes (N8) — see R2 |
| UI P1-4 inbox zero-vs-filtered + unread row marker | **Done** | `review_routes.py:143-148` passes `has_active_filters`; `inbox.html:89-105` separates "No matches in this scan" from "No jobs match these filters"; row unread marker `inbox.html:120`; filter-state loss on evidence is NEW N1 |
| UI P1-5 raw LLM labels + provenance under details | **Done** | `max_calls_per_run`/`max_tokens_per_run` localized (`dossier.html:223,227`; `en.json` keys); LLM fit humanized + provenance in `<details>` (`_evidence.html:66-78`) |
| UI P2-1 focus continuity / live-region pass | **Partial** | Evidence focus hook (`_evidence.html:3`, `app.js:68-74`), matches heading (`inbox.html:109`), `scroll-margin-top` (`app.css:950-953`) added; `restorePageFocus` only fires when `page=` is present (`app.js:60-66`), so filter/search apply does not focus it, and `/jobs/{id}` has no `?job=` trigger — see N11 |
| UI P2-2 touch/contrast/axe audit | **Partial** | `.btn-small` raised to 44px (`app.css:122-123`); nav links, pagination, flow links remain below 44px and no axe/browser evidence exists — see N7 |
| UI P2-3 regression tests for flow clarity | **Partial** | `tests/web/test_ui_flow.py:99-268` extended (static HTML/CSS/JS string assertions); no filter-state preservation, salary/caveat/date, digest, consent, or real browser/keyboard tests |
| Brand B1 manual browser verification (16px tab, light/dark, apple-touch) | **Open** | No browser/axe/screenshot evidence in repo; prior logo note limits still apply (`docs/research/logo-identity-2026-12-21.md:22-25`) |
| Brand B2 cache-version bump guard | **Open** | `web/templating.py:24` hardcodes `ASSET_VERSION = "1"`; no test fails on asset change without bump |
| Brand B3 optional manifest/PWA | **Deferred** | No manifest/service worker; unchanged |
| C1 live SMTP/webhook verification | **Partial / Open** | `docs/operations.md:86-103` added manual guidance; `docs/live-smoke.md` still has no SMTP/webhook smoke, no opt-in test code; default tests only fake transports |
| C2 log rotation / file logging vs inventory/spec | **Partial / Open** | `docs/operations.md:69-84` now documents journald on this deployment and acknowledges the gap; code still has no `RotatingFileHandler`/file logging, retention does not age log files, and Data Inventory still lists `logs/*.log` as deletable (`services/privacy.py:198-205`, `spec/SPEC-privacy-data.md:121,208`, `privacy.py:799-875`) |
| C3 manual backup/restore runbook | **Done (with new defect N5)** | `docs/operations.md:34-67` added; restore command has a secret-file placement bug — see N5 |
| C4 TLS/cookie_secure on Tailnet/non-loopback | **Partial** | `docs/operations.md:29-32,121-125` documents Tailscale-only bind with HTTP + `RJA_COOKIE_SECURE=false` and future HTTPS note; still no reverse-proxy/TLS config or integration test; cookies only check `request.url.scheme` (`auth_routes.py:73,90`) while HSTS checks `X-Forwarded-Proto` (`headers.py:63,68`) |
| C5 real-browser E2E tests | **Open** | `pyproject.toml:20-24` has no Playwright/Selenium; tests are `TestClient` only |
| C6 T8/V2 real application submission | **Deferred / Blocked** | No submit endpoint or form; `tasks/plan.md:60-66`; `docs/user-flow.md:210`; requires user criteria/profile/consent + approved human-in-the-loop design |
| C7 paid freehire original links | **Deferred** | Public apply links remain redirects, honestly labeled; user/business decision |
| C8 public ATS adapters | **Deferred** | Only freehire + zeroghostjobs wired in V1 |
| C9 hosted multi-user / public deployment | **Deferred** | Local-first/Tailnet only; no hosted TLS/backup/multi-worker package |
| Other explicit deferrals (notes, flag filters, extra channels) | **Deferred** | Unchanged (`spec/SPEC-ui-flow-clarity.md:156-160`, specs) |

---

## 2. Remaining prior-gap residuals (still actionable)

### R1. Evidence primary surface still has `?` salary placeholders, raw English caveats/provenance, and unformatted posted date — **P1**

**Evidence:** `templates/review/_evidence.html:14-15` renders `{{ min or '?' }}–{{ max or '?' }} {{ currency or '' }} / {{ period or '' }}` even when parts are missing; `:39-40` renders adapter caveats as raw English; `:76` renders raw provenance keys/values; `:8` uses `data-intl-date="medium"` but `static/js/app.js:10` only formats `[data-intl-datetime]`.

**Why it matters:** The evidence sheet is the decision surface; `?–? /` looks unfinished/misleading about salary, caveats remain English in the Indonesian UI, provenance keys are machine names, and the posted date stays raw ISO. The follow-up spec claims the evidence sheet is progressive/humanized (`spec/SPEC-ui-flow-clarity.md:109-112`), so this is a claim/implementation mismatch.

**Acceptance criteria:** Format salary as `min–max currency / period` with graceful unknown bounds or `Not provided` (no `?`); localize/map known caveats or keep the technical caveat list under the existing `<details>` with a localized heading; map provenance keys to readable labels; format posted date through the Intl hook (or extend JS for date-only); tests assert no `?`-placeholder and both locales render cleanly.

### R2. Digests still expose raw `run_id` and raw digest body — **P2**

**Evidence:** `templates/delivery/digests.html:30` prints `digest.run_id` without a link; `templates/delivery/digest_detail.html:14` renders the digest in a raw `<pre>`; `services/delivery.py:388-397` embeds raw `link_kind`/flag codes (N8).

**Acceptance criteria:** Link the run reference to `/runs/{id}` (or show a human label/date with a link), humanize digest flags/link kinds or show a legend, and add tests for the rendered digest surface.

### R3. Run detail/tracker residual machine values and scan notice count — **P2**

**Evidence:** `templates/scan/run_detail.html:32,108` still render raw `error_code`; unknown warnings fall back to raw text (`run_detail.html:29,64,107`, `presentation.py:238-248`) while adapters emit dynamic strings such as `freehire reported ignored_params: ...` and `freehire response skipped ...` (`sources/freehire.py:374,385`; `sources/zeroghostjobs.py:185,190`); `scan.notice.finished` has no match count (`i18n/en.json:654`; `scan_routes.py:31,50`).

**Acceptance criteria:** Map known error/warning codes to localized sentences (keep raw code in a secondary `<code>`), preserve unknown raw text only as fallback; include match count in the scan-complete notice or link text; tests cover en/id and both known/unknown warnings.

### R4. Dossier progressive disclosure and inline validation focus — **P2**

**Evidence:** `templates/profiles/dossier.html:87-169` adds fieldsets but no `<details>` anywhere (verified count 0); exclusions and optional sections are all open (`:183,204,239,303`); dossier forms have no `data-focus-error`/`aria-invalid` markers (cf. setup `auth/setup.html:16`). This overlaps N2's form-state acceptance; prior P1-1 asked advanced exclusions collapsed by default and errors auto-open/focus.

**Acceptance criteria:** Move advanced/exclusion criteria into a native `<details>` (keep essential titles/skills/remote visible), ensure validation errors open the containing details and focus the first invalid field, and test keyboard/AT reachability at 390/1440.

### R5. Verification and ops-proof residuals — **P2**

**Evidence:** No browser/axe/Playwright evidence (`pyproject.toml:20-24`); no live SMTP/webhook smoke (`docs/live-smoke.md` unchanged; `docs/operations.md:86-103` only manual guidance); no reverse-proxy/forwarded-header integration test for HSTS/Secure-cookie/CSRF (`headers.py:63-68`, `auth_routes.py:73,90`); log inventory/spec mismatch (C2); brand manual tab checks open (B1).

**Acceptance criteria:** Opt-in (not default CI) browser/axe run at 390/1440 + keyboard/reduced-motion; live SMTP sink/webhook receiver smoke verifying HMAC/idempotency/retry and no secret/PII leakage; forwarded-HTTPS test with `RJA_COOKIE_SECURE=true`, trusted hosts, and Origin/CSRF behavior; either implement rotating file logs + retention/inventory alignment or update the privacy spec/inventory to journald-only; record evidence in repo notes.

---

## 3. NEW findings (ranked)

### P0 — none found

No application-submission path, ATS account creation, CAPTCHA/OTP bypass, or invented-answer flow exists; route list has only auth/profile/scan/review/delivery/privacy routes; `user_reported_applied` requires explicit checkbox + eligible state and is append-only (`services/inbox.py:286-352`). CSRF/Origin checks, account isolation, vault encryption, export exclusions, and no-secrets-in-git rules are present and tested. No runtime P0 data-loss/safety defect was found. One P1 ops runbook defect (N5) carries a secret-hygiene risk if followed verbatim.

### P1 findings

#### N1. Inbox filter/page context is lost when opening a match or returning from a status action — **P1**

**Evidence:** Match title links are hardcoded as `/profiles/{{ profile.id }}/inbox?job={{ item.job.id }}` (`templates/review/inbox.html:114`), the evidence `next_url` is built from only `profile.id` + `job` (`inbox.html:132`), status/draft/apply forms submit that `next` (`_evidence.html:89,98`), and the job-detail page also sets `next_url` without filters (`job_detail.html:7,11`). `review_routes.py:207` redirects to that `next`.

**Why it matters:** A user who filters (e.g. `status=saved&q=go&per_page=20&page=2`) and opens a match immediately loses the filter/page state; after Save/Skip/Needs input/Ready, they land on the unfiltered inbox with only the job selected, not the filtered page they were triaging. This breaks the "URL-synced state" and pagination-preservation promise in `spec/SPEC-review-tracker.md` and makes triage repetitive.

**Acceptance criteria:** Build match links, "Open the first match", job-detail back link, and evidence `next` hidden inputs via the current query (preserving `status`, `freshness`, `link_kind`, `q`, `sort`, `order`, `per_page`, `page`, plus `job`) using `update_query`/safe path building; after status/draft actions redirect back to the same filtered page with the job selected (or to inbox if the filter now hides it, with a notice); add tests that POST status with filtered query preserves all params in `Location`.

#### N2. Profile form validation loses entered values; invalid criteria JSON on create lands on a generic 400 page — **P1**

**Evidence:** `profile_create` only catches `ValidationError`; valid JSON with invalid criteria schema raises `CriteriaError` (`criteria.py:70-75`) and escapes to the global handler (`web/app.py:232-240`) which renders `errors/error.html:8-9` with `t(detail)` over the English exception string (`str(exc)` joins schema errors), losing the form and returning a generic page (`profile_routes.py:225-256`). Identity/criteria/LLM/schedule/delivery validation error paths re-render the dossier from the stored profile (`profile_routes.py:270-288,291-308,355-390,392-427,429-451`), so unsaved input is discarded; dossier fields have no `data-focus-error`/`aria-invalid`/`aria-describedby` (cf. `templates/profiles/dossier.html:31-80`).

**Why it matters:** The Dossier has long identity/criteria/schedule forms; one rejected value (invalid email, bad number, invalid timezone, invalid criteria) wipes the user's edits and gives no field-level focus/error association. This directly contradicts `spec/SPEC-profiles.md:189` ("render ulang form dengan error inline + fokus error pertama (tanpa kehilangan input non-sensitive)").

**Acceptance criteria:** Catch `CriteriaError` inline on create and criteria routes; re-render each form with submitted (in-memory) values without logging/storing them elsewhere; render field-level errors with `aria-invalid`/`aria-describedby` and focus the first invalid field; preserve criteria import file errors inline; add tests for invalid profile email, invalid criteria JSON/schema, invalid timezone/interval, and invalid LLM budget.

#### N3. AI configuration is not completable from the app despite README/runbook claims; no configured status or usage in UI — **P1**

**Evidence:** `README.md:68-72` and `docs/operations.md:88-93` say the OpenCode Go key can be stored in the vault as `llm.opencode_go_api_key`. The only consumer reads it with env fallback (`services/llm/service.py:110-124`); `vault.set_secret` exists (`vault/service.py:125`) but no route/CLI/script calls it (grep finds no caller). The Dossier AI section only exposes toggles/budgets (`templates/profiles/dossier.html:204-238`); `AgentService.is_available` and `usage_summary` (`services/llm/service.py:126,620`) have no route/template call. If env config is missing while AI is enabled, the only visible signal is an `llm_fallback` scan warning (`services/scan.py:661-678`) or draft warning.

**Why it matters:** A user following the docs cannot store the key in the vault, sees no "AI configured / unavailable" state, cannot configure `OPENCODE_GO_BASE_URL` from the UI, and gets no budget/usage feedback; the AI feature silently degrades to deterministic fallback. The concurrent mockup/dossier gives no hint that env vars are required. (Optional AI does not block the deterministic workflow.)

**Acceptance criteria:** Either (a) add account-level AI settings UI/route to enter/rotate the key write-only via vault (never echoed/logged/exported), show masked `configured` status + provider availability/reason + usage/budget summary, or (b) explicitly remove the vault claim from README/ops and show "AI not configured — set OPENCODE_GO_* in service env" in the Dossier; add tests that the key never appears in HTML/log/export and that enabling AI without config surfaces a clear status.

#### N4. Invite lifecycle can block member onboarding: relative one-time link, 7-day pending lockout, no list/revoke — **P1**

**Evidence:** Invite URL is a relative path `f"/invite/{invite.token}"` (`web/auth_routes.py:487`) rendered only in the direct POST response (`templates/auth/accounts.html:12-18`); refreshing/navigating loses it. Pending invite duplicates are rejected (`services/accounts.py:220-226`; expiry 7 days at `accounts.py:26`), and there is no list/revoke/regenerate invite route (route list in `web/auth_routes.py:498-553`; only create/disable). The Accounts status column uses Yes/No (`accounts.html:40`).

**Why it matters:** If the owner closes the tab or copies a relative link to another Tailnet device, the invited member cannot accept and the owner cannot reissue the same email until the 7-day invite expires; there is also no way to see pending invites or disable a mistaken invite. This is a real multi-account onboarding blocker.

**Acceptance criteria:** Show a full absolute invite URL based on configured app base/trusted host (or request base URL), allow listing pending invites (email/role/expiry) with revoke/regenerate, and provide a resend/re-reveal path that does not expose old tokens; use Active/Disabled text labels; tests for invite loss/revoke/reissue and cross-account isolation.

#### N5. Operations restore runbook extracts secret env files into the repo root (not `~/.config/...`) — **P1 (ops secret-hygiene risk)**

**Evidence:** Backup command archives `data` plus `~/.config/remote-jobs-agent/opencode-go.env` and `service.env` at archive root (`docs/operations.md:45-46`); restore extracts the whole archive with `tar -C <repo> -xzf ...` (`docs/operations.md:60`). `.gitignore:1-4` ignores `.env`/`.env.*` but not `opencode-go.env`/`service.env`, so following the runbook drops unignored secret-bearing files into the repo root, and the systemd service would not find them at the restored config path.

**Why it matters:** After a restore, secrets can appear as untracked files in the working tree (risking accidental commit, against the repo's non-negotiable rules) while the service fails to load its env config. It also contradicts the runbook's own instruction not to commit secrets.

**Acceptance criteria:** Split restore into explicit steps: extract `data/` into `<repo>` with safe permissions; extract env files into `~/.config/remote-jobs-agent/` with mode `600`; add `*.env` or exact agent env filenames to `.gitignore` as defense-in-depth; verify `healthz`, decrypt a profile/draft, and confirm no unexpected untracked files; fix the "heati" typo while editing.

#### N6. Scan POST is synchronous with weak progress feedback and a potentially long worst-case wait — **P1/P2 (flow readiness)**

**Evidence:** `POST /profiles/{id}/scan` and `/profiles/scan-all` call `start_scan` inline (`web/scan_routes.py:17-31,34-50`); `start_scan` performs sequential source fetches (`services/scan.py:759+`), source timeout is 20s (`scan.py:123,126`) and freehire request budget defaults to 20 per run (`scan.py:192-195`, up to 60 via env). `app.js:76-87` only disables the submit button, sets `aria-busy` on it, and adds a border class to `.scan-strip`; there is no "Scanning…" text, no live-region status, no elapsed/progress, and `partials/loading_skeleton.html` is rendered nowhere.

**Why it matters:** A multi-profile `scan-all` can take tens of seconds to minutes on slow sources; the user sees only a disabled button with no textual/announced progress and may hit browser/proxy timeouts. Screen-reader users get no status message (button `aria-busy` alone is easy to miss).

**Acceptance criteria:** Show and announce a visible busy state in a live region ("Scanning sources… this can take up to N seconds"), update button text, keep `aria-busy` on the form/region, and document a worst-case/bounded duration; consider reducing/streamlining the request budget or making runs async with status polling; add a JS/HTML test and a manual browser check.

### P2 findings

#### N7. Mobile sticky header, sub-44px nav/pagination/flow targets, and anchors hidden by the sticky header — **P2**

**Evidence:** Header is sticky (`app.css:161-167`) with `flex-wrap` (`:169-177`) and contains brand + up to 6 nav links + account menu (`base.html:17-42`); `site-nav a` only has small padding (`app.css:218-223`), pagination controls are 36px (`:620-628`), flow links have `padding: 2px 0` (`:742-752`); the only narrow breakpoint adjusts alignment/font sizes (`:971-990`), with no mobile nav collapse. `scroll-margin-top: 84px` exists only for `[data-page-focus]`/`[data-evidence-focus]` (`:950-953`), not for `section[id]` anchors such as `#criteria`/`#identity`.

**Why it matters:** At 390px the wrapped sticky header can occupy a large share of the viewport permanently, small nav/pagination/flow links fall below the 44px touch target used elsewhere, and the inbox "Adjust criteria" / dossier nav anchor jumps land under the sticky header (Focus Not Obscured). This is the main remaining responsive/a11y risk after `.btn-small` reached 44px.

**Acceptance criteria:** Collapse nav into a keyboard-accessible mobile disclosure under ~640px or unstick the header at narrow widths; give nav, pagination, and flow links ≥44×44px targets (or equivalent spacing policy); add `scroll-margin-top` to anchored sections and `:target` headings; verify 390px and 1440px keyboard + axe with evidence.

#### N8. Digest content exposes raw machine codes and is English-only in the Indonesian UI — **P2**

**Evidence:** `services/delivery.py:388-397` builds digest lines with raw `[link_kind]` and `flags: aggregator_redirect, age_weak`; `templates/delivery/digest_detail.html:14` renders `<pre>{{ digest.content_text }}</pre>` with no legend; digest text labels ("Run", "Shortlisted", "Matches", "No application was submitted") are hardcoded English (`delivery.py:361-415`). The digests list/detail pages now show clarity copy but no flag legend.

**Why it matters:** A user reading an in-app digest sees unexplained snake_case flags/link kinds (violating `spec/SPEC-ui-flow-clarity.md:152` "Never show raw snake_case flags without an explanation") and Indonesian users get an English-only digest body. This is the same clarity problem the inbox/evidence fixes solved.

**Acceptance criteria:** Map flags/link kinds to friendly labels (with a legend or inline explanation) in digest content or page, localize digest structural copy (or generate localized digests), and assert no raw snake_case flag appears as sole primary text in en/id tests.

#### N9. Consent audit trail records withdrawals only; Data & Privacy shows status booleans without version/timeline — **P2**

**Evidence:** `ConsentService.record` exists (`services/privacy.py:343-375`) but the only call is `self.record(..., granted=False)` inside `withdraw` (`privacy.py:416`); setup/profile/LLM/delivery toggles never call `record`, so `consent_records`/export contains no grant events. `templates/privacy/data_privacy.html:58-81` shows only Granted/Not granted, no consent version, timestamps, or history; `spec/SPEC-privacy-data.md:137-141` asks privacy to show status & version and consent_records as audit trail.

**Why it matters:** The user-facing privacy/export record cannot show when or under what version consent was granted; it looks like consent was never recorded until withdrawn, weakening transparency and the "consent_records append-only audit" claim.

**Acceptance criteria:** Record grant/withdraw consent events when terms/profile storage are accepted, when LLM/delivery toggles change, and on withdraw (append-only, versioned); show current version, last change, and a collapsible consent history in Data & Privacy; include grant/withdraw records in export tests.

#### N10. Dynamic validation messages are not localized; retention UI allows out-of-bound values; i18n test misses f-strings — **P2**

**Evidence:** Retention inputs all use `min="0"` (`templates/privacy/data_privacy.html:94`) while bounds require min 1 for most keys (`services/privacy.py:45-52`); submitting 0 raises a dynamic message like `job_cache_days must be between 1 and 365` (`privacy.py:261-271`), which is absent from both catalogs. Profile numeric parsing raises `f"{field} must be an integer"` (`web/profile_routes.py:65-70`) — e.g. `max_age_days must be an integer`/`salary_min must be an integer` are missing from `en.json`/`id.json`; templates render `t(e)` which falls back to the raw English key (`auth/setup.html:9`, `delivery_settings.html:11`, etc.). The catalog-coverage test only scans literal `ast.Constant` args, not f-strings (`tests/web/test_foundation_auth.py:408-440`).

**Why it matters:** In the Indonesian UI, realistic form mistakes display raw English/internal keys; a value the browser permits (0) is rejected server-side with untranslated text, and future dynamic errors can regress unnoticed.

**Acceptance criteria:** Use per-key `min`/`max` in the retention form; convert dynamic validation errors to i18n keys with parameters (or add exact translated templates for reachable fields); extend the catalog coverage test to include joined f-string templates/reachable field names; add en/id tests for retention and numeric form errors.

#### N11. Focus continuity conditions are too narrow: filter/sort apply and `/jobs/{id}` do not move focus — **P2**

**Evidence:** `restorePageFocus` returns unless `/[?&]page=/` matches (`static/js/app.js:60-66`), so GET filter/search/sort submissions (no `page=` param) never focus the matches heading; `focusSelectedEvidence` requires `/[?&]job=/` (`app.js:68-74`), so the standalone job detail page `/profiles/{id}/jobs/{job_id}` (no query string; `job_detail.html:1-12`) does not focus the evidence heading; the filtered-empty state has no `data-page-focus` target (`inbox.html:89-105`).

**Why it matters:** Keyboard/screen-reader users are left at page top after filtering or opening a job-detail fallback, losing the result context the follow-up tried to fix. The DOM order still puts evidence after the full list.

**Acceptance criteria:** Focus the result heading on any inbox navigation that changes filters/sort/page (or whenever a query string is present and `data-page-focus` exists), focus the evidence heading on `/jobs/{id}`, give empty-state headings a focus target, and add a real keyboard/browser test (not just string assertions).

#### N12. Delivery channel settings cannot be edited without re-entering all non-secret fields; failed validation resets the form — **P2**

**Evidence:** `/settings/delivery` email/webhook forms render empty host/port/username/from/to/url/secret inputs (`templates/delivery/delivery_settings.html:24-60,86-103`); `_delivery_context` passes only `ChannelStatus` (configured/enabled/updated_at), not non-secret config (`web/delivery_routes.py:59-66`); validation errors re-render fresh blank forms (`delivery_routes.py:104-111,131-138`). The UI status shows disabled as `common.no` ("No") rather than "Disabled" (`delivery_settings.html:22,49`).

**Why it matters:** Fixing one typo or toggling a channel requires retyping all SMTP/webhook settings and secrets (or losing host/from address on error), increasing mistakes and encouraging weak passwords. Keeping secrets blank is correct; non-secret fields could be prefilled safely.

**Acceptance criteria:** Prefill non-secret channel fields from a dedicated safe status/config read (never secrets), keep secret fields blank with "leave blank to keep", preserve submitted non-secret values on validation error, show translated Enabled/Disabled state, and add route/UI tests.

#### N13. Declared brand fonts are never loaded (no self-hosted font files / `@font-face`) — **P2**

**Evidence:** `tokens.css:16-18` declares `Bricolage Grotesque` / `IBM Plex Sans` / `IBM Plex Mono`, but there are no font files under `web/static/` and no `@font-face` in CSS; `spec/SPEC-foundation.md:32,82` expects self-hosted woff2 fonts and `docs/plans/ui-flow-clarity-design-2026-12-20.md` bases the visual direction on that typography. The app therefore falls back to `system-ui`/generic monospace.

**Why it matters:** The Dispatch Desk visual identity/brand typography is not actually rendered, and the design docs/tests overstate typography fidelity. (Fallback stack is readable and contrast-safe.)

**Acceptance criteria:** Either add licensed self-hosted woff2 files + `@font-face` + tests (CSP `font-src 'self'` already present), or update tokens/spec/design notes to the intentional system font stack; verify rendering in a browser if fonts are added.

#### N14. Small account/profile UX defects: no rename, Yes/No account status, setup "Sign in" bounce — **P2**

**Evidence:** `ProfileService.update_profile` exists (`services/profiles.py:406`) but no web route/template calls it (route list in `web/profile_routes.py`; no rename form in `dossier.html`); Accounts status column uses Yes/No (`templates/auth/accounts.html:40`); `/setup` shows a "Sign in" link (`setup.html:37`) even when no accounts exist, which `GET /login` immediately redirects back to `/setup` (`web/auth_routes.py:230-236` → `setup_page` redirect) — dead-end bounce. Accounts also list disabled accounts without a re-enable action (only Disable, `accounts.html:42-46`).

**Why it matters:** Users cannot rename a profile without recreating it; admin status labels are ambiguous compared with the fixed profile list; first-run setup offers a confusing link; disabled members cannot be restored from the UI.

**Acceptance criteria:** Add rename route/form with CSRF + tests; show Active/Disabled tags; hide/relabel the login link on first-run setup; consider re-enable member (or document disable as irreversible except delete); update tests.

### Deferred (new/unchanged, no immediate action)

- Async scan execution/progress UI beyond the minimal busy-state fix (N6); email invite delivery/password reset via SMTP (hosted Phase 5; N4 only needs list/revoke/absolute URL now).
- Rotating file log handler + log retention (C2) if the deployment stays on journald; PWA manifest (B3); full browser E2E automation (C5); live SMTP/webhook/TLS smoke harnesses (C1/C4); paid freehire original links (C7); public ATS adapters (C8); hosted multi-user/public deployment (C9); automated external backup/restore (C3 automation).
- **Blocked:** real application submission (T8/V2) — requires user criteria/profile/CV/consent, approved human-in-the-loop workflow, ATS/ToS review, and explicit per-application approval; current no-submit boundary is correct.

---

## 4. "Ready to use" verdict checklist

### Production-ready (verified in repo/tests at `cd141ce`)

- [x] Local first-run `/setup` → login/logout → owner/member role isolation, CSRF/Origin/session controls, login throttling, password change, invite setup (with N4 caveat).
- [x] Encrypted profile data/CV/drafts/LLM cache/delivery configs via per-account vault keys; secrets in vault/env; no secrets/PII in git; export excludes hashes/tokens/keys/secrets/caches/other accounts; password-confirmed export/delete; last-owner protection; retention cleanup CLI/tests.
- [x] Source allowlist/SSRF/rate-limit/cache, deterministic criteria v1/v2 pipeline, flags, inbox zero-vs-filtered states, unread markers, evidence progressive details/status help, draft preview review-only banner + localized known missing fields, append-only tracker, no submit endpoint, `user_reported_applied` explicit confirm only.
- [x] Bilingual en/id catalogs (701 keys each, parity); flow rail/flag dictionary; 178 offline tests pass, 2 live-smoke skipped; ruff clean; service `active` and `/healthz` 200 on the documented Tailnet bind; env config files present mode `600`.
- [x] Operations runbook exists (`docs/operations.md`) covering systemd/Tailscale, backup/restore, logs/journald, SMTP/webhook/LLM, update/rollback — **fix N5 before trusting restore steps**.

### Needs user action / verification before calling it fully "siap pakai"

- [ ] Fix P1 items: N1 filter-state preservation, N2 form-error preservation/inline CriteriaError, N3 AI config/status, N4 invite lifecycle, N5 restore path, N6 scan busy feedback; plus R1 evidence salary/caveat/date residual.
- [ ] Run and record manual browser/axe/keyboard checks at 390px and 1440px, light/dark tab, reduced motion, 16px favicon/apple-touch preview (B1/R5); no browser evidence exists yet.
- [ ] Live-test SMTP/webhook only if external delivery is wanted (configure channel + Send Test; verify HMAC/idempotency/retry and no secret/PII leak); currently only fake-transport tests exist.
- [ ] For optional AI: set `OPENCODE_GO_BASE_URL` + `OPENCODE_GO_API_KEY` in the service env (mode 600) or implement the vault UI (N3); otherwise leave AI off and deterministic.
- [ ] If exposing beyond the private Tailnet: install HTTPS (`tailscale serve`/Caddy/nginx), set `RJA_COOKIE_SECURE=true`, trusted hosts, and verify Secure cookie/HSTS/Origin/CSRF behind `X-Forwarded-Proto`; current documented deployment is Tailscale HTTP with `RJA_COOKIE_SECURE=false`.
- [ ] Decide logging model: keep journald (then align Data Inventory/spec wording) or add rotating file logs (C2/R5).
- [ ] Supply real criteria/profile/CV/answer bank if you want real scans/drafts; verify source caveats and apply at ATS manually.
- [ ] Execute a backup→restore drill after N5 fix and verify `/healthz` + decrypt + permissions; clarify that Data & Privacy Export ZIP is not a restorable backup.

### Blocked / not ready (by design or missing verification)

- [ ] Real application submission / ATS account creation / form filling / CAPTCHA/OTP bypass — **blocked** (T8/V2; user criteria/profile/consent + approved human-in-the-loop design required; never auto-submit).
- [ ] Hosted public multi-user deployment, paid freehire original employer links, full public ATS adapters — **deferred**; no hosted TLS/backup/legal/privacy package.
- [ ] Browser/axe E2E suite, live SMTP/webhook/TLS integration tests, automated backups, PWA manifest — **not present**.
- [ ] Accuracy caveat: `spec/SPEC-ui-flow-clarity.md:107-124` and `tasks/plan.md:123-133` say the follow-ups are DONE; they are only partially done against their own acceptance criteria (R1–R5), and `spec/SPEC-privacy-data.md` still overstates log rotation/consent history relative to code.

**Bottom line:** The local-first V1 workbench is functional, healthy, well-tested, and safe against its no-submit/PII boundaries for a single operator today. It is **not yet "zero-surprise siap pakai"** until the P1 flow/ops defects (N1–N6, plus R1 residual) are fixed and the manual browser/live-delivery/TLS verification items are recorded.

---

## 5. Sources

**Repo at pinned HEAD `cd141ce` (read 2026-12-21; started at `009d8c6`, concurrent `e11415b` + `cd141ce` landed during audit):**
- `docs/research/remaining-gaps-2026-12-21.md:9,48-158,195-290` (prior gap matrix; pinned b5a4935)
- `spec/SPEC-ui-flow-clarity.md:107-124,152-160`; `spec/SPEC-profiles.md:189`; `spec/SPEC-privacy-data.md:70-84,121,137-141,208`; `spec/SPEC-foundation.md:32,82,181,266`; `spec/SPEC-review-tracker.md` (URL-synced/pagination contracts)
- `docs/operations.md:1-142`; `docs/user-flow.md:65-84,108-117,210`; `docs/brand.md`; `docs/live-smoke.md`; `README.md:60-76,147-151`; `tasks/plan.md:123-133`
- `src/remote_jobs_agent/web/templates/review/inbox.html:89-146`; `templates/review/_evidence.html:1-98`; `templates/review/job_detail.html:1-12`; `templates/review/draft_preview.html:1-23`; `templates/review/tracker.html:1-60`
- `src/remote_jobs_agent/web/templates/scan/run_detail.html:14-110`; `templates/delivery/digests.html:10-36`; `templates/delivery/digest_detail.html:10-14`; `templates/delivery/delivery_settings.html:10-103`; `templates/profiles/dossier.html:29-303`; `templates/profiles/new.html:6-19`; `templates/auth/accounts.html:12-50`; `templates/auth/setup.html:16,37`; `templates/privacy/data_privacy.html:58-94`; `templates/base.html:17-48`
- `src/remote_jobs_agent/web/profile_routes.py:225-256,270-308,355-451`; `web/review_routes.py:92-159,186-235`; `web/scan_routes.py:17-66`; `web/delivery_routes.py:59-138`; `web/auth_routes.py:65-90,179-187,230-236,484-496,498-553`; `web/app.py:232-240`; `web/presentation.py:22-118,238-282`; `web/templating.py:24`
- `src/remote_jobs_agent/web/static/js/app.js:10,60-97`; `static/css/app.css:122-123,161-177,211-223,620-628,741-753,950-953,971-990`; `static/css/tokens.css:16-18`
- `src/remote_jobs_agent/web/i18n/en.json` / `id.json` (701 keys each; cited keys at en.json:167,259,654,675,679,683,696)
- `src/remote_jobs_agent/services/accounts.py:26,215-226`; `services/profiles.py:406`; `services/drafts.py:78-80`; `services/delivery.py:334-415`; `services/privacy.py:45-52,198-205,261-271,343-416,443,711,799-875`; `services/llm/service.py:110-132,620`; `vault/service.py:125`; `services/inbox.py:286-365`
- `docs/research/logo-identity-2026-12-21.md:22-25,321-345`; `docs/plans/ui-flow-clarity-design-2026-12-20.md:18-28,68-69`
- Tests/config: `tests/web/test_ui_flow.py:99-268`; `tests/web/test_foundation_auth.py:408-440`; `pyproject.toml:20-24`; `.gitignore:1-13`

**Commands run (read-only/offline except health check):** `uv run ruff check .`; `uv run pytest -o addopts="" -q`; `uv run pytest tests/web/test_ui_flow.py tests/web/test_foundation_auth.py -o addopts="" -q`; `systemctl --user is-active remote-jobs-agent.service`; `curl /healthz` on the documented Tailnet bind; static line/`git show` inspection and contrast arithmetic. No code was edited and nothing was committed.

**External standards/guidance (carried forward from prior research notes, not re-fetched on 2026-12-21):** W3C WCAG 2.2 Understanding SC 4.1.3 Status Messages, SC 1.4.1 Use of Color, SC 2.4.11 Focus Not Obscured, SC 2.5.8 Target Size (Minimum), SC 1.4.11 Non-text Contrast; GOV.UK error-summary pattern; NN/g progressive disclosure — URLs listed in `docs/research/ui-flow-clarity-2026-12-20.md:328-336` and `docs/research/logo-identity-2026-12-21.md` sources.
