# UI flow clarity & job flag dictionary — Dispatch Desk research (snapshot 2026-12-20)

> **Historical snapshot (2026-12-20).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Question:** For the local-first "Dispatch Desk" web app: what exactly does every pipeline flag mean and why does it appear, where is the current setup → profile/criteria → scan → inbox → evidence → draft → tracker/delivery flow unclear, and what frontend/UX/accessibility changes turn it into an understandable step-by-step desk?

**Snapshot:** Repo `remote-jobs-agent` at HEAD `d405b88` (2026-12-20). While this note was being written, concurrent uncommitted edits appeared in the working tree (`web/presentation.py`, `partials/flow_rail.html`, `partials/flag_legend.html`, `review.flag.*`/`flow.*` i18n keys, template/CSS/route edits, `tests/web/test_ui_flow.py`). **All `file:line` citations below refer to HEAD `d405b88`** (checked with `git show HEAD:<path>`) unless explicitly marked as in-progress; re-check line numbers before applying the delta. I changed no code, committed nothing, and ran no live source/LLM/network calls beyond read-only fetches of public UX guidance.

**Method:** Read the pipeline/model/adapters, inbox/draft services, review/profile/scan routes, Jinja templates, `en.json`, specs (`SPEC-review-tracker.md`, `SPEC-sources-scan.md`), the design/engineering plan, and the existing research notes; inspected CSS/JS for focus/motion/live-region behavior; fetched W3C WAI WCAG 2.2 Understanding pages, GOV.UK Design System pages, and NN/g progressive-disclosure article on 2026-12-20.

**Claim limits:** Static source inspection only — no browser/axe/keyboard run, no screen-reader test, no user testing, no statistical sample. Flag rules describe the deterministic local code at HEAD; source APIs can change. "Current UI" statements are the baseline before the in-progress concurrent edits land. No zero-risk claims: liveness, remote status, and salary still require verification at the ATS.

---

## 1. Key findings

1. **Flags are honest internally but opaque in the UI.** All 28 flags exist in `models.py:15-45`, yet every template renders raw `snake_case` codes (`dashboard.html:57`, `inbox.html:100`, `_evidence.html:16`); there is no `flag.*` dictionary in HEAD's `en.json` and no legend/help text in the pages.
2. **Only shortlisted (kept) flags can ever appear in the Inbox.** Inbox reads `profile_matches` (shortlist), so 18 exclusion-removal flags (`title_excluded`, `skill_missing`, `seniority_unknown`, `salary_below_min`, ...) are invisible except as aggregate counts in run detail (`run_detail.html:51-54`). A legend must distinguish "kept with caveat" from "filtered out".
3. **Three "freshness" flags are different concepts:** `age_weak` = a numeric age exists but is derived from `updated_at` (zeroghostjobs Greenhouse); `age_unknown` = no age value at all; `fake_freshness` = freehire's `reality.fake_freshness=true` saying the posting date may be restamped. `remote_weak` (structured remote signal only, no explicit remote text) is orthogonal to `aggregator_redirect` (freehire redirect URL, not a direct employer link).
4. **The E2E flow has no explicit step model or next-action guidance.** After setup, the user lands on either an empty "create profile" state or the Dossier with six always-open sections; scan redirects to a raw run page; status changes show the wrong toast ("Profile saved." at `review_routes.py:163`); the no-job evidence panel is a near-blank fragment (`inbox.html:116-119`).
5. **The most damaging clarity gaps are evidence/draft/tracker states:** evidence prints raw `remote_confidence` + boolean (`_evidence.html:10`), raw provenance dicts (`:15`), raw `snake_case` flags (`:16`), and `?` salary placeholders (`:20`); draft missing-input labels are unlocalized English and always include "CV/resume path" even after upload (`services/drafts.py:57-58`); tracker shows raw `event_type` like `status_changed` (`tracker.html:36`).
6. **Accessibility basics exist but the flow breaks keyboard/focus continuity.** Skip link, `:focus-visible`, `aria-live="polite"` notice, and `prefers-reduced-motion` are present (`base.html:12,39`, `app.css:58-60,715-724`), but the `?job=` reload puts focus back at page top with the evidence `<aside>` after the list in DOM order; `restorePageFocus` queries `[data-page-focus]` which no template renders (`app.js:60-65`); `.btn-small` is 34px tall (`app.css:122-123`), below the 44px touch-target target; warning tags are identified by text but new badges must not rely on color alone.

---

## 2. Exact flag dictionary

Definitions live in `src/remote_jobs_agent/models.py:15-45` (`class Flag`). Emission is split between **source adapters** (`sources/freehire.py`, `sources/zeroghostjobs.py`) and the **deterministic pipeline** (`pipeline.py`, no network). "Kept" means the job stays in the ranked shortlist stored in `profile_matches` and can appear in the Inbox; "excluded" means it never reaches the Inbox UI.

### 2.1 Supporting vocabulary shown in the UI

| Term | Values | Rule / source |
|---|---|---|
| `link_kind` | `direct_ats`, `aggregator_redirect`, `unknown` | `sources/links.py:25-45`. `aggregator_redirect` only for `freehire.me`/`www.freehire.me` path `/api/v1/go/`. `direct_ats` for known ATS hosts (Ashby, Greenhouse, Lever, SmartRecruiters, `*.myworkdayjobs.com`, Stripe `gh_jid`). Empty/malformed/other hosts → `unknown`. Never fetched automatically. |
| `remote_confidence` | `explicit`, `weak`, `unknown`, `non_remote` | `pipeline.py:106-121`. `non_remote` if `work_mode` is `hybrid`/`onsite`, location matches hybrid/on-site/in-office, or `remote_flag` is `False`. `explicit` if location/title matches remote/worldwide/anywhere/distributed/work-from-anywhere. `weak` if no explicit text but `remote_flag=True` or `work_mode=remote`. Otherwise `unknown`. |
| `source_type` | e.g. `ats`, `aggregator`, `company`, `unknown` | Normalized from freehire/zeroghostjobs. Anything not `ats` is excluded (`pipeline.py:222-224`). |

### 2.2 Flags on jobs that stay in the shortlist (Inbox-visible)

| Flag | Emitted when (exact code) | User-facing plain-language meaning | Why it exists / what user should do |
|---|---|---|---|
| `age_unknown` | `pipeline.py:255-260` when `age_days` is still `None` after trying `posted_at`; also `sources/zeroghostjobs.py:94-95` when source `age_days` is missing/invalid | **Age unknown** — no usable posting date or age was found. | Do not read "unknown" as fresh. Verify the posting date at the ATS. |
| `age_weak` | `sources/zeroghostjobs.py:99-103` when `ats == "greenhouse"` and `age_days` exists (adds caveat "may be computed from updated_at") | **Age is approximate** — a number exists, but the source may compute it from last update, not first publish. | Keep the job, but verify freshness at the ATS; distinct from `age_unknown` (no number) and `fake_freshness` (date may be restamped). |
| `fake_freshness` | `pipeline.py:265-267` when `provenance.reality.fake_freshness is True` (freehire API field included in provenance, `sources/freehire.py:39-61`) | **Freshness may be stale** — the source itself warns posting dates can be re-stamped. | `age_days` may still look small; treat the displayed age as untrusted and check the ATS. Currently kept with no exclusion. |
| `remote_weak` | `pipeline.py:117-118` + `:235-236` — no explicit remote wording in location/title, but `remote_flag is True` or `work_mode == "remote"` | **Remote needs checking** — the source marks it remote, but the listing text does not confirm it. | Typical example: Ashby `isRemote=true` can be true for Hybrid; zeroghostjobs hardcodes `remote_flag=True` (`sources/zeroghostjobs.py:81`). Verify `workplaceType` at the ATS. |
| `remote_unknown` | `pipeline.py:121` + `:237-238` — no explicit remote text, no `remote_flag` true/false, no remote/hybrid/onsite work mode | **Remote unknown** — the listing does not clearly say remote. | Not a rejection; confirm remote eligibility before applying. |
| `aggregator_redirect` | `sources/freehire.py:244-247` (parser adds flag + caveat) and `pipeline.py:217-218` when `link_kind == "aggregator_redirect"`; classification `sources/links.py:35-37` | **Redirect link** — the apply button opens a freehire redirect, not the employer's direct ATS link. | Public freehire API hides the original employer URL (paid plan); the redirect is expected and must be labeled honestly. This is about the link, **not** remote status. |
| `link_unknown` | `sources/freehire.py:250-252`, `sources/zeroghostjobs.py:105-110`, `pipeline.py:219-220` when `link_kind == "unknown"` | **Unverified link** — apply URL is missing, malformed, or on a host not in the ATS allowlist. | Verify the destination before trusting it; never auto-fetch. |
| `location_unknown` | `pipeline.py:243-249` + `_geography_decision` `:148-190`: only when `remote_confidence != non_remote` and geography criteria exist (`worldwide_only` or countries/regions) but the listing provides no matching/conflicting geography evidence | **Location unclear** — remote geography could not be confirmed from the listing/provenance. | Kept with caveat; verify region/country eligibility. If evidence shows a conflict, `location_mismatch` excludes instead. |
| `salary_unknown` | `pipeline.py:297-315` when `criteria.salary_min` is set and salary is absent, currency differs from `criteria.salary_currency`, or currency matches but both min/max are absent | **Salary unknown** — compensation is missing or in a different currency. | Kept, not a rejection. Verify compensation at the ATS. |
| `employment_type_unknown` | `pipeline.py:317-327` when `criteria.employment_type` is set and provenance has no employment type | **Employment type unknown** — listing does not say full-time/part-time/contract/etc. | Kept; verify at the ATS. |

### 2.3 Flags that remove a job from the shortlist (not rendered in Inbox at HEAD)

These flags are attached deterministically, then the job goes to `PipelineResult.excluded` / `duplicates`; Inbox only reads `profile_matches` for the latest shortlist, so the user sees only aggregate counts (`scan/run_detail.html:51-54`) unless a future "excluded jobs" view is added.

| Flag | Emitted when (exact code) | User-facing plain-language meaning | Why it exists |
|---|---|---|---|
| `age_exceeds_limit` | `pipeline.py:261-263` when `max_age_days` set and `age_days > max_age_days` | **Older than your limit** — filtered out by max age. | Freshness criterion. |
| `non_remote` | `pipeline.py:111-114,119-120,239-241` (`work_mode` hybrid/onsite, location hybrid/on-site/in-office, or `remote_flag is False`) | **Not remote** — listing looks hybrid or on-site. | Remote-only rule. |
| `source_not_ats` | `pipeline.py:222-224` when `source_type != "ats"` | **Not an ATS source** — source type is aggregator/company/unknown. | Keeps only direct-ATS-like sources. |
| `source_excluded` | `pipeline.py:225-227` when `source_type in criteria.exclude_sources` | **Excluded source** — matches your `exclude_sources`. | User exclusion. |
| `title_excluded` | `pipeline.py:270-274` when any `titles_exclude` phrase is in normalized title | **Excluded title** — title contains a phrase you excluded. | User exclusion. |
| `title_not_matched` | `pipeline.py:275-278` when `titles_any` is non-empty and no phrase is in title | **Title mismatch** — title does not contain any target title. | Target-title filter. |
| `skill_missing` | `pipeline.py:280-286` when `skills_any` has no overlap or `skills_all` is not a subset | **Skills not matched** — required skill data absent. | Skill filter (source skill data can be incomplete; verify manually). |
| `seniority_mismatch` | `pipeline.py:288-295` when `criteria.seniority` set and inferred seniority not in list | **Seniority mismatch** — level does not match criteria. | Seniority filter. |
| `seniority_unknown` | `pipeline.py:289-292` when `criteria.seniority` set and seniority cannot be inferred | **Seniority unknown** — level could not be inferred. | **Note:** unlike other unknowns, this one is **excluded** (`reasons.append` at `:292`), while `age_unknown`/`salary_unknown`/`employment_type_unknown`/`location_unknown` are kept. Decide in the delta whether to keep this behavior (and say "filtered out, re-run without seniority filter") or keep the job. |
| `agency_excluded` | `pipeline.py:229-231` when `exclude_agencies` and company type (`enrichment.company_type` or `provenance.company_type`) is `agency` or `outstaff` | **Agency excluded** — company looks like agency/outstaff. | Agency/outstaff filter. |
| `location_mismatch` | `pipeline.py:243-247` with `_geography_decision` `:148-190`: `worldwide_only` and known countries/regions or residual non-remote location words; or countries/regions criteria where source-known countries/regions don't intersect | **Location mismatch** — remote geography conflicts with your countries/regions/worldwide-only. | Geography filter. Only evaluated when confidence is not `non_remote`. |
| `closed` | `pipeline.py:251-253` when `provenance.closed_at` is truthy | **Closed** — source marks the posting closed. | Liveness filter. |
| `salary_below_min` | `pipeline.py:306-313` when max salary (or min when max absent) is below `criteria.salary_min` | **Below salary minimum** — listed salary is below your minimum. | Salary filter; if currency differs, `salary_unknown` is kept instead. |
| `employment_type_mismatch` | `pipeline.py:317-330` when known normalized employment type is not in `criteria.employment_type` | **Employment type mismatch** — type does not match your criteria. | Employment-type filter. |
| `company_excluded` | `pipeline.py:332-336` when any excluded company substring is in normalized company | **Company excluded** — company matches your exclusion list. | User exclusion. |
| `keyword_excluded` | `pipeline.py:338-349` when any excluded keyword is in title+company+location+skills | **Excluded keyword** — listing text contains a keyword you excluded. | User exclusion. |
| `duplicate_of` | `pipeline.py:369-381` post-dedupe on normalized `company|title|location` (or `apply_url`/`url`/`source_id` when location blank); sets `duplicate_of = winner.id` | **Duplicate** — same company/title/location as an earlier ranked match. | Dedupe; winner preferred by rank (which favors direct ATS links and explicit remote). |
| `limit_exceeded` | `pipeline.py:384-388` when unique kept jobs exceed `criteria.limit` | **Beyond shortlist limit** — passed filters but cut by shortlist limit. | Shortlist size control; raising `limit` surfaces it. |

### 2.4 Disambiguations that must appear in UI copy

- **`age_weak` vs `age_unknown` vs `fake_freshness`**
  - `age_weak`: age value is present; only its derivation is doubtful (zeroghostjobs Greenhouse caveat: `updated_at` not first publish; `sources/zeroghostjobs.py:99-103`).
  - `age_unknown`: no age value can be determined from `age_days` or `posted_at` (`pipeline.py:255-260`); shows "Age unknown".
  - `fake_freshness`: freehire's API `reality.fake_freshness` booleans; age may be displayed and small but the source warns posting date can be restated (`sources/freehire.py:39-61`; research source note `docs/research/remote-jobs-application-source-2026-12-19.md:90`). It can co-occur with a normal numeric age.
- **`remote_weak` vs `aggregator_redirect`**: `remote_weak` = source claims remote without explicit listing text; `aggregator_redirect` = apply link is a freehire redirect (link provenance). Neither is an exclusion, and one does not imply the other. Also `link_unknown` ≠ `aggregator_redirect`: unknown means no recognized destination; aggregator means a known freehire redirect.
- **Unknowns are mostly kept, with one exception**: `age_unknown`, `remote_unknown`, `location_unknown`, `salary_unknown`, `employment_type_unknown` stay in the shortlist; `seniority_unknown` is excluded. This asymmetry is not explained anywhere in the UI or spec snippets (`en.json` proposed help text currently says "verify at the ATS" for `seniority_unknown`, which conflicts with the filter behavior).
- **"Flags are warnings, not rejections"** is true only for the 10 Inbox-visible flags; 18 flags are filter outcomes. Do not put the blanket claim above a legend that includes exclusion flags.

---

## 3. Current E2E flow audit (HEAD `d405b88`)

### 3.1 Setup → first run

- First-run routing is good: no accounts → `/setup`; logged-in → `/`; login redirects to setup when no account exists (`web/app.py:204-212`; `auth_routes.py:179-225`). Setup creates owner, logs in, redirects `/` (`auth_routes.py:224`).
- `/` with no profiles shows only a heading and "New Profile" link (`review/dashboard.html:19-23`; `en.json:105,208-209`). It does not explain that the flow is profile → scan → inbox → evidence → draft → tracker, nor that nothing is submitted.
- Creating a profile redirects to the Dossier with notice "Profile created." (`profile_routes.py:250`), but the Dossier has no "next step" callout; the top has links (inbox/tracker/digests) and a Scan Now button (`profiles/dossier.html:4-13`). All six sections are open at once (`dossier.html:17-26,28-302`).

### 3.2 Profile & criteria clarity

- Profile creation form's criteria-JSON helper is the **AI note** ("AI uses OpenCode Go with model deepseek-v4.1-flash...") under the criteria textarea (`profiles/new.html:15-18`; `en.json:178`) — irrelevant and confusing; users don't know criteria JSON is optional or what shape it takes.
- Criteria fields are a flat 16-field grid with labels like "Titles any (comma-separated)", "Countries (comma-separated ISO codes)", "Skills all", "Employment type" (`profiles/dossier.html:82-157`; `en.json` `profiles.field.*`). No grouping, examples, or explanation of:
  - difference between `titles_any`, `titles_exclude`, `skills_any`, `skills_all`, `seniority`;
  - what happens when a field is unknown (kept + flag vs excluded);
  - whether `exclude_agencies`/`exclude_companies` are substring matches;
  - that `remote.countries`/`regions` match provenance lists, not free-text location only.
- Save returns to the Dossier with generic "Profile saved." notice (`profile_routes.py:302`); there is no inline "what changed" or next-step prompt.
- LLM budget fields show raw keys `max_calls_per_run` / `max_tokens_per_run` in labels (`dossier.html:207-212`), while `max_tokens_per_call` is localized — inconsistent.
- Profiles list has a filter mislabeled as an action: the button says "Archive" / "Restore" but its href toggles `?archived=0/1` (`profiles/list.html:10-12`), and the Status column shows "Yes" for active profiles (`:36-39`). This reads like archiving the list, not filtering.
- No "missing profile inputs" summary on the Dossier; draft missing inputs are discovered only after generating a draft (and always include "CV/resume path", `services/drafts.py:57-58`).

### 3.3 Scan

- Scan is triggered from several surfaces (dashboard "Scan All Profiles" / lane "Scan Now", Dossier, Inbox, digests empty state) via POST with `data-scan-form`; the JS disables the button and adds `aria-busy`/`is-scanning` (`app.js:68-79`; `app.css` scan-strip).
- After scan, redirect is `/runs/{run_id}` with notice `scan.run_detail` = "Scan Run" (`web/scan_routes.py:30,49`; `en.json:182`). The notice repeats the page title rather than saying what happened ("Scan finished — N matches to review").
- Run detail shows raw machine values:
  - warnings as raw strings (`scan/run_detail.html:18-21`), error code raw (`:22-23`);
  - per-profile status localized, but `query_source` raw `deterministic`/`llm` (`:50`), warnings joined raw (`:55`);
  - stats numbers with no explanation (`:51-54`); no UI explanation of Total/Shortlisted/Excluded/Duplicates;
  - fetch table status raw `succeeded/failed/rate_limited/skipped_cache`, rate limit as `tojson` JSON (`:87-95`).
- Dashboard lane scan strip shows status/time/next run/warnings (raw joined) and run link (`review/_scan_strip.html:1-8`); no new-match count even though unread badge is shown separately (`dashboard.html:33`). Dashboard preview prints only the first flag, raw (`dashboard.html:57`; the full flag list is not shown).
- No-scan empty states: dashboard lane says "Run your first scan to see matched jobs." (`dashboard.html:63-64`), inbox says "No scan has run yet for this profile." with CTA (`review/inbox.html:73-81`), but no explanation of which sources are queried, that it's local/read-only, or what happens next.

### 3.4 Inbox, evidence, and review actions

- **Filter bar** is always-expanded 8-control form (status, freshness, link_kind, q, sort, order, per_page, Apply/Clear) (`inbox.html:15-72`). No active-filter chips, no result summary beyond `N matches`, no per-row unread indicator; selecting a job only adds `?job=` to title links (`:94`) and `mark_viewed` is called only when the detail/`?job=` opens (`review_routes.py:90-94`; `services/inbox.py:263-283`).
- **Empty states**: `not latest_run` → scan CTA (`inbox.html:73-81`); `not items` → "No jobs match these filters." even when no filters are active (`:82-85`; `en.json:225`). It cannot distinguish "scan returned zero matches" from "filters hide everything".
- **Match row** shows company, location or "unknown", age as `N d` or `unknownd` (`:98` — awkward concatenation), localized status, and every flag as a raw warning tag (`:100`). No match-reason snippet (matched skills/titles/LLM fit are only in evidence).
- **Blank evidence state**: when no job is selected the right column is just `<h2>Evidence</h2>` plus "Verify before applying — Open the apply/ATS link and confirm the posting is still open." (`inbox.html:115-119`). It looks unfinished and gives no instruction to select a match.
- **Evidence sheet** (`review/_evidence.html`):
  - Good: source + source_id (`:7`), translated link kind (`:11`), translated redirect/direct/unknown notes (`:29-31`), verify checklist (`:39-47`), localized status (`:48`), applied checkbox only in eligible states (`:59-70`).
  - Raw/machine output: `remote_confidence` + boolean, e.g. `weak (True)` (`:10`); provenance dict with raw keys and Python-rendered nested values (`:15`); flags raw `snake_case` warning tags (`:16`); LLM fit/relevance raw `n/a`/`strong` (`:19`); salary uses `?` placeholders (`:20`).
  - Caveats render as a muted unstyled list (`:22-24`); source-level `SOURCE_CAVEATS` in `report.py:16-33` are not surfaced in web evidence (only adapter caveats on the job).
  - Action cluster renders four undifferentiated buttons: Save / Skip / Needs my input / Ready for manual action (`:50-57`) with no explanation that these only record local decisions, no undo/reset action (`services/inbox.py:26-32` defines no reset), and no link telling "Needs my input" which profile fields are missing.
  - Status changes POST and redirect with notice **"profiles.saved" = "Profile saved."** (`review_routes.py:163`; `en.json:168`) — wrong context for a job status change; it is announced via `role="status"` only after full-page reload (`base.html:38-40`).
  - Unread is shown as a warning tag only inside evidence (`:48`) and as a count on dashboard; the inbox list itself has no unread marker.

### 3.5 Draft generation and preview

- Draft route redirects to `/profiles/{id}/drafts/{draft_id}` with notice `review.draft.title` = "Draft Packet" (`review_routes.py:179-182`) — cryptic; should say "Draft ready for review".
- Draft preview has a strong banner "DRAFT FOR USER REVIEW ONLY — NOT SUBMITTED." (`review/draft_preview.html:11-12`), AI banner and warning when applicable (`:13-14`), download button (`:9`), safe escaped `<pre>` (`:22`).
- Missing inputs are listed as raw English labels from `report.PROFILE_FIELD_LABELS` (`draft_preview.html:19`; `report.py:41-54`), not localized; `CV/resume path` is always marked missing in `services/drafts.py:57-58` even if a resume was uploaded, because `resume_path` is never in `profile_data` — confusing on every draft.
- Back link is the profile name pointing to inbox without `?job=` (`draft_preview.html:7`), losing the job context; no next-step guidance (verify at ATS, return to evidence, mark ready/applied manually). Generating a draft sets status to `draft_preview` and appends a tracker event (`services/drafts.py:180-198`), but the preview doesn't explain that status change.

### 3.6 Tracker and delivery

- Tracker renders `event.event_type` raw (`status_changed`, `draft_preview`) (`review/tracker.html:36`), before/after statuses localized (`:37-38`), job link to job detail (`:39`). Empty state is one line "No tracker events yet." (`:48`) with no explanation of what creates an event or that statuses are local records only.
- No legend explaining status meanings (`New`, `Saved`, `Skipped`, `Needs input`, `Draft preview`, `Ready for manual action`, `Applied myself (recorded)`) or that `user_reported_applied` requires confirmation and is never automatic (`services/inbox.py:286-352`; `SPEC-review-tracker.md:128-130`).
- Digests page shows a table of created digests with raw `run_id` link (`delivery/digests.html`); empty state offers Scan Now; digest detail is raw `<pre>`. No copy clarifies "digest is a local in-app summary; email/webhook only if you configure them; nothing is sent to employers." Delivery settings live under `/settings/delivery` while per-profile delivery toggles live in Dossier's schedule section (`profiles/dossier.html:188-221` region), split across two places without cross-links beyond a small link.

### 3.7 Accessibility & interaction observations

- Present and good: skip link + `main tabindex="-1"` (`base.html:12,37`), `:focus-visible` outline (`app.css:58-60`), `prefers-reduced-motion` rule (`app.css:715-724`), status notice `role="status" aria-live="polite"` (`base.html:38-40`), pagination `nav aria-label`/`aria-current="page"` (`partials/pagination.html:2,16-18`), profile shelf `aria-current` (`_profile_shelf.html:4`), error blocks `role="alert"` + first-error focus (`app.js:53-58`), scan forms `aria-busy` (`app.js:68-79`).
- Broken flow focus: `restorePageFocus` looks for `[data-page-focus]` (`app.js:60-65`), but no template renders that attribute (verified by grep across `web/templates`). Filter/pagination navigation never moves focus to the list heading, and `?job=` selection reloads the page without moving focus to the evidence heading; the evidence `<aside>` comes after the whole match list in DOM order (`inbox.html:88-120`).
- Live updates: selecting a job replaces the right panel through full navigation, not an aria-live region; status changes use the notice live region but with wrong text; scan completion redirects to run detail whose top-of-page heading receives no programmatic focus.
- Touch target: `.btn-small { min-height: 34px; }` (`app.css:122-123`) is below 44px recommended for touch; applicable to `Open`, status buttons, pagination? Pagination links use normal size, but row buttons and shelf chips matter.
- Color: `tag-warning` changes border/text to ochre (`app.css:333-336`) but the label text carries the meaning; keep text or icons for all new badges and statuses. Do not encode flag severity only by color.
- Motion: scan strip only changes border color and uses reduced-motion override; keep any new progress/step indicator transform/opacity-only and disabled under reduced motion.
- `aria-current="true"` on selected match link (`inbox.html:94`) is valid, but if converted to a tab/listbox pattern ensure roles/labels match; no need to over-ARIA.

### 3.8 Flow gap summary

| Step | What exists | Main confusion |
|---|---|---|
| Setup | Setup → `/`; dashboard empty state CTA | No "how this desk works" or 3-step expectation; empty state just asks for a Profile |
| Profile & criteria | Dossier six sections; save notice; import/export criteria | Flat opaque field grid; wrong helper text under criteria JSON; archived filter mislabeled; LLM raw keys |
| Scan | Scan Now everywhere → run detail | Notice says "Scan Run"; raw warnings/stats/query source; no "review N matches" next action |
| Inbox review | Filter form, match rows, `?job=` evidence | Raw flags; "unknownd"; filter/no-result empty states merged; no flag legend or match reason in row; no unread row cue |
| Evidence | Detailed sheet, redirect notes, verify checklist, status actions | Blank state when unselected; raw confidence/provenance/flags/salary; status buttons unexplained; wrong toast; no reset/undo; no missing-input link |
| Draft | Review-only banner, download, missing inputs | Generic notice; unlocalized mandatory missing labels; CV always missing; loses job context; no next step |
| Tracker/delivery | Paginated event table, digest pages, delivery settings | Raw event types; no status legend; split delivery config; no "nothing is sent to employers" statement |

---

## 4. Frontend-design / UX recommendations (Dispatch Desk)

Root the changes in the existing Dispatch Desk metaphor (desk lanes, profile shelf, scan strip, quiet surfaces, loud evidence) rather than adding a marketing wizard or card grid. The plan already commits to `aria-live`, reduced motion, URL-synced state, contextual empty states and componentized `Flow`/`Evidence` patterns (`docs/plans/web-app-design-engineering-plan-2026-12-19.md:130-136,344-347`).

### 4.1 Clear step/progress model

- Add a slim **Desk route** bar (not a full stepper page) with five ordered steps and deep links:
  1. `Set profile` → `/profiles/{id}` (or `/profiles/new` when none)
  2. `Scan sources` → `/profiles/{id}#schedule` (or a scan action block)
  3. `Triage matches` → `/profiles/{id}/inbox`
  4. `Verify & draft` → inbox with `?job={job_id}` when selected, else inbox
  5. `Track action` → `/profiles/{id}/tracker`
- Mark the current step with `aria-current="step"`, visible text "Current" (not color-only), done/upcoming as text or icon + text; keep it below the header and above page content; on mobile allow horizontal scroll with wrapping.
- Per-lane **next action** on the Dispatch Board:
  - no scan yet → "Run first scan" primary button (plus hint "Scan freehire and zeroghostjobs, then review matches");
  - matches exist → "Review N matches" linking to inbox;
  - scan ran but 0 matches → "Adjust criteria" linking to dossier criteria with hint why.
- After a scan completes, the run page should offer a primary "Open inbox" and say "Scan complete — N matches". The lane Scan Strip should show "N new/matches" next to status.
- Keep deep links stable (URL state) and don't hide the real scan/save errors behind the rail.

### 4.2 Flag legend inline (plain language, no color-only)

- Use a single shared presentation map (flag code → i18n label + help key + kept/excluded classification + optional icon). The in-progress `web/presentation.py` + `review.flag.*` keys already move this direction; the delta should wire it everywhere and add tests for all 28 codes.
- Render badges with the **plain-language label** (e.g., "Age is approximate", "Freshness may be stale", "Remote needs checking", "Redirect link", "Unverified link"), keeping the raw code only in secondary text/detail (`<code>` in evidence details or `title` attribute, not the primary badge).
- Add an inline collapsible legend on Inbox/Evidence: `<details>` with summary "What the badges mean (N)" listing only unique flags present on the page (plus link to full dictionary if desired). Explain kept flags as "verify at ATS" and exclusion flags separately ("filtered out by your criteria; not shown in inbox"). Do not claim all badges are non-rejections.
- Evidence: each badge should have its help sentence adjacent or in a definition list; use `aria-describedby` or visible text, not only tooltip/title.
- Ensure badge visual has text/icon/shape; color only secondary. Distinct wording:
  - `age_weak`: "Age is approximate — source may count from last update"
  - `age_unknown`: "Age unknown — no posting date provided"
  - `fake_freshness`: "Freshness may be stale — source may restate posting dates"
  - `remote_weak`: "Remote needs checking — source says remote, listing text doesn't confirm"
  - `remote_unknown`: "Remote unknown — listing doesn't say remote"
  - `aggregator_redirect`: "Redirect link — opens freehire redirect, not direct employer link"
  - `link_unknown`: "Unverified link — host not a known ATS"
- Because `seniority_unknown` is excluded while other unknowns are kept, either change the pipeline behavior in a separate decision or make the badge/help say "filtered out; remove seniority criterion to include" — never show "verify at the ATS" for a job the user cannot see.

### 4.3 Evidence empty state

- Replace the one-line stub (`inbox.html:115-119`) with a real empty state:
  - heading "Start with a match" (not "Evidence");
  - one sentence: "Pick a match from the list to see why it matched, what each badge means, and the apply link. Nothing is submitted automatically.";
  - ordered 3 steps: open a match and read evidence → Save/Skip/Needs my input → verify at ATS then generate a review-only draft;
  - primary link "Open the first match" when items exist (deep-link `?job={first.id}`);
  - keep the verify checklist out of the empty state or repeat it lightly.
- The in-progress i18n keys `review.evidence.empty_*` match this pattern; ensure the "open first match" link preserves current filters/page context if possible.

### 4.4 Progressive disclosure

- **Criteria (Profile Dossier):** group fields into `<fieldset>` blocks with legends and one-line help:
  - "What to look for": titles any/exclude, skills any/all, seniority (examples: `backend, go`; comma-separated; explain `all` requires every skill);
  - "Where & remote": worldwide remote only, countries (ISO codes, e.g. `ID, SG`), regions;
  - "Pay & type": minimum salary, currency, employment type;
  - "Exclusions & shortlist": exclude sources, companies, keywords, agencies, shortlist limit;
  - Move advanced/exclusion fields into a collapsed `<details>` ("Advanced filters") by default, keeping essential titles/skills/remote visible; never hide validation errors inside closed details without auto-opening/focusing.
- **Evidence:** show primary decision info first (title/company/location, verify checklist, apply link and link-kind warning, status actions, draft action). Put provenance, source IDs, matched skills/titles, LLM explanation fields, and raw codes into a collapsed `<details>` "Technical details & provenance". Replace raw values in the primary area:
  - Remote: human label e.g. "Remote: inferred from source flag (not confirmed by listing text)" with raw `weak`/`true` in details;
  - Salary: "Salary not provided" / formatted range, not `?–? /`;
  - LLM fit: "Strong match (AI explanation, 78/100)", caveated as AI-generated, instead of `strong, 78`.
- **Profile Dossier:** collapse optional sections (Resume, AI assistance, Schedule & delivery, Archive & delete) behind stable `<details>` or keep anchors; keep Identity + Criteria open as the essential path. On mobile, make dossier nav a collapsible jump list.
- **Run detail:** show human summary first ("Scan finished · 2 profiles · 24 fetched · 8 shortlisted · 14 excluded · 2 duplicates") with a help tooltip/legend; expand per-profile warnings and fetch details only as needed. Map warning codes (`request_budget_exceeded`, `llm_fallback`, etc.) to localized sentences.
- **Tracker:** add a status guide (collapsible) explaining each status and "This app never submits applications; statuses are your own records." Use localized event labels ("Status changed to Saved", "Draft preview generated").

### 4.5 First-run guidance and microcopy

- Dashboard with no profiles: heading + short "How this desk works" 3-step list (create a profile → scan free sources → triage matches and prepare drafts; nothing is submitted for you), then primary "Create your first profile". After profile creation, show a success notice with "Next: review criteria and run a scan" action.
- Profile new page: replace the AI helper under criteria JSON with "Optional: paste criteria JSON (v1/v2). Leave blank to fill criteria in the next step." Add a short explanation of Profile as a search persona. Consider hiding raw JSON behind `<details>` for beginners while keeping export/import.
- Fix microcopy defects found:
  - status POST notice: `"Job marked Saved."` / action-specific messages, not `"Profile saved."` (`review_routes.py:163`);
  - draft POST notice: `"Draft ready for review"` not `"Draft Packet"` (`review_routes.py:179-182`);
  - inbox age: `"Age unknown"` or `"3 days"`, not `"unknownd"` (`inbox.html:98`);
  - tracker event types localized;
  - profile list archive toggle: "Show archived" / "Back to active profiles" (or a filter checkbox) and status label "Active"/"Archived", not "Yes"/"Archive"/"Restore" ambiguity (`profiles/list.html:10-12,36-39`);
  - `max_calls_per_run`/`max_tokens_per_run` labels translated (`dossier.html:207-212`);
  - LLM budget/ranking toggles explain default deterministic behavior; keep the "review-only" safety copy.
- Surface the "review-only" promise at each consequential step: after scan, in evidence header, in draft preview, in tracker empty state. Avoid repeating it as a large banner everywhere; one sentence near the next action is enough.
- For "Needs my input": show missing profile fields inline in evidence (or link to Dossier identity with a list); don't mark `CV/resume path` missing when a resume is uploaded — either treat resume presence from `resume_info` or label it intentionally as a manual attachment step.

### 4.6 Accessibility requirements (WCAG 2.2 AA aligned)

- **Status messages:** use `role="status"`/`aria-live="polite"` for save/status/draft/scan result messages; the existing notice region is good (`base.html:38-40`) but text must be accurate. W3C 4.1.3 requires status messages to be programmatically determinable without receiving focus ([Understanding 4.1.3](https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html)).
- **Use of color:** pair every status/flag/state with text or icon; do not distinguish "kept warning" vs "excluded" only by hue; keep AA contrast for ochre/madder text ([Understanding 1.4.1](https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html)).
- **Focus management:** move focus to evidence heading (or selected match summary) after `?job=` navigation, to list heading after filter/pagination reloads, and to error summary/first invalid field on validation. Ensure sticky header and aside don't cover focused elements ([Understanding 2.4.11](https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html)). Implement real `data-page-focus` targets (or remove dead JS and use scroll-margin+heading focus).
- **Motion:** keep animation only for scan progress/step transitions, transform/opacity-based and disabled under `prefers-reduced-motion` ([Understanding 2.3.3](https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html)).
- **Touch & targets:** raise `.btn-small` min-height to ≥44px on touch layouts or provide spacing; ensure row Open/status buttons and filter controls meet target size.
- **Dialogs/empty states:** if step/flag help uses `<dialog>`, trap focus, Escape closes, restore focus; empty states should carry `role="status"` only when they replace dynamic content, not on initial page load (avoid noisy announcements).
- **Errors:** keep error list at top with `role="alert"` and links/field focus to errors (GOV.UK error-summary pattern reference: <https://design-system.service.gov.uk/components/error-summary/>); add field-level `aria-describedby` for helper text and errors.
- **Progressive disclosure:** [NN/g progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/) notes deferring advanced features to a secondary screen reduces learning cost; use native `<details>`/`<summary>` for keyboard/screen-reader behavior and ensure collapsed content is not required to understand the primary action.

### 4.7 Primary UX/accessibility references consulted (2026-12-20)

- W3C WAI, Understanding SC 4.1.3 Status Messages (AA): <https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html> — "Let assistive technology notify users about status changes that don't take focus."
- W3C WAI, Understanding SC 1.4.1 Use of Color (A): <https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html> — "Use information in addition to color, such as shape or text, to convey meaning."
- W3C WAI, Understanding SC 2.4.11 Focus Not Obscured (Minimum) (AA): <https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html> — focused component must not be entirely hidden.
- W3C WAI, Understanding SC 2.3.3 Animation from Interactions (AAA): <https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html> — support user motion preferences.
- GOV.UK Design System, Error summary: <https://design-system.service.gov.uk/components/error-summary/>
- GOV.UK Design System, Check answers: <https://design-system.service.gov.uk/patterns/check-answers/>
- Nielsen Norman Group, Progressive Disclosure: <https://www.nngroup.com/articles/progressive-disclosure/>

(Understanding pages are informative W3C explanations of WCAG 2.2 criteria, not the normative text.)

---

## 5. Prioritized delta-spec changes + acceptance criteria

### P0 — must fix for flow clarity and honesty

| # | Change | Files / areas | Acceptance criteria |
|---|---|---|---|
| P0-1 | **Flag dictionary + inline legend + localized badges.** Single map for all 28 flags with label, help, kept/excluded; use in dashboard/inbox/evidence; no raw `snake_case` as primary visible label; unknown code falls back to "Other note". | `models.Flag`, `web/presentation.py` (in progress), templates, `i18n/en.json` + `id.json` | (a) Unit test iterates all `Flag` values and asserts label/help keys exist in both locales and `flag_info` fallback. (b) In rendered inbox/evidence/dashboard, `aggregator_redirect`/`remote_weak`/`age_weak` appear only as localized labels (raw code allowed in `<details>`/`title`). (c) Legend `<details>` lists unique flags present, with help text; no color-only meaning. (d) Existing assertion `tests/web/test_web_flow.py:154` updated to assert localized label and code-in-detail. |
| P0-2 | **Evidence empty state + real progressive evidence layout.** Guided empty state with "Open first match"; primary evidence hides raw `remote_confidence`, booleans, provenance, salary `?`; technical details in collapsed `<details>`; raw values humanized. | `review/inbox.html`, `review/_evidence.html`, i18n | (a) No selected job shows title + 3 steps + "Open first match" link to first item's `?job=`. (b) Evidence shows human "Remote: …" sentence; `weak (True)` not visible by default. (c) Provenance/raw source id/matched skills under `<details>` with labels; empty salary shows "Not provided", not `?–? /`. (d) `?job=` load moves focus to evidence heading (verifiable via keyboard/JS test). |
| P0-3 | **Accurate feedback + status guidance.** Action-specific notices, draft notice, status help; explain statuses are local records, nothing submitted; fix "unknownd"; decide/implement `seniority_unknown` copy vs filter behavior; fix CV/resume missing-input false positive. | `web/review_routes.py`, `services/inbox.py` (notice metadata), `services/drafts.py`, `report.py`, templates, i18n | (a) Status save/skip/needs_input/ready/applied each yields a distinct localized notice in the live region, no "Profile saved." for jobs. (b) Draft redirect notice says draft ready for review. (c) Evidence includes a collapsible "What statuses mean" or inline one-line explanation; `seniority_unknown` help matches actual keep/exclude behavior. (d) After resume upload, draft preview does not list CV/resume as missing (or explicitly says "manual attachment"). (e) Inbox age renders "Age unknown" not "unknownd". |
| P0-4 | **Step/progress model + first-run guidance.** Five-step Desk route with `aria-current="step"`; dashboard no-profile "How this desk works" 3-step; dashboard lane next action; profile create notice next-step; scan run CTA. | `web/presentation.py` (in progress), partials/flow_rail, dashboard/dossier/inbox/run templates, routes | (a) Rail appears on dashboard/inbox/evidence/profile/tracker with current step marked by text+`aria-current="step"`. (b) No-profile dashboard explains profile → scan → triage → verify → track and links to `/profiles/new`. (c) Each dashboard lane with run shows "Review N matches" (or "Adjust criteria" when 0) linking to inbox/dossier criteria. (d) Run detail has primary "Open inbox" and summary sentence with match count. |
| P0-5 | **Profile new helper + list filter labels.** Replace AI note under criteria JSON with criteria help; rename archived filter button/status. | `profiles/new.html`, `profiles/list.html`, i18n | (a) Criteria JSON helper explains optional v1/v2 JSON; no LLM text. (b) List toggle reads "Show archived"/"Back to active profiles" with `aria-pressed` or clear filter semantics; status shows "Active"/"Archived". |

### P1 — high value, next slice

| # | Change | Acceptance criteria |
|---|---|---|
| P1-1 | **Progressive-disclosure Dossier criteria.** Fieldset groups + examples + `<details>` for advanced exclusions; help text for unknown/kept behavior. | Keyboard/AT users can reach all fields; labels+help in both languages; validation errors open the containing details and focus first invalid field; no required criteria hidden from the default flow without visible summary. |
| P1-2 | **Humanize run detail & tracker.** Localize warning/error codes, fetch status, query source, rate-limit display (no raw `tojson`), tracker event types, tracker status guide, empty-state hints. | No raw JSON or `snake_case` warning/event code appears as sole user-facing text; run summary explains Total/Shortlisted/Excluded/Duplicates; tracker empty state says where events come from; status legend present. |
| P1-3 | **Delivery clarity.** Explain local in-app digest vs optional email/webhook; link delivery settings from profile digest/schedule section; "nothing is sent to employers" copy. | Digest list/detail and Dossier delivery section include the distinction and a working deep link between them; no new secret/PII exposure. |
| P1-4 | **Inbox filter/no-result and unread clarity.** Distinguish "no matches after scan" vs "filters hide results" (clear-filters CTA); show unread marker on rows and "mark read" semantics documented; optionally active filter chips. | Zero-result after scan shows criteria-adjust CTA; filtered-empty shows "Clear filters"; row visibly marks unread and reading `?job=` clears it; pagination preserves filters. |
| P1-5 | **LLM labels & provenance.** Translate `max_calls_per_run`/`max_tokens_per_run`; move provenance to collapsed readable key/value list with friendly labels; avoid raw `dict` repr. | Labels localized in en/id; collapsed provenance expands with readable keys and escaped values; no secret/PII added. |

### P2 — polish and verification

| # | Change | Acceptance criteria |
|---|---|---|
| P2-1 | **Focus & live-region pass.** Implement `data-page-focus` targets or explicit JS focus to list heading after filter/page reload; focus evidence heading on `?job=`; add `aria-live` announcements where full-page reload isn't replaced; ensure sticky header doesn't obscure focus. | Manual keyboard run at 320px/1440px shows focus visible and not covered after each navigation; screen-reader smoke check announces status changes without focus; no dead JS selectors. |
| P2-2 | **Touch/contrast audit.** Raise `.btn-small` to ≥44px touch target or add spacing; check flag/status contrast AA in light theme; confirm focus-visible ring contrast. | Automated axe/browser audit + manual review show no high-signal violations; documented results with `file:line` (per plan's `web-design-guidelines` gate). |
| P2-3 | **Regression tests for flow clarity.** Offline tests for localized flags, legend, empty states, step rail, notices, run detail humanization, focus hooks, and existing isolation/CSRF behavior. | `uv run pytest` (offline) and `uv run ruff check .` pass; new UI tests cover en/id keys; no network/LLM in default tests; existing submit-blocking guarantees unchanged. |

### Notes for the delta spec writer

- Keep the safety boundary explicit in copy and tests: no submit/apply endpoint, no ATS accounts, no CAPTCHA/OTP bypass, no auto-mark applied, no PII in fixtures/git. The Dispatch Desk step "Verify & draft" must stop at review-only and point the user to the ATS.
- Revisit the single behavioral inconsistency (`seniority_unknown` excluded vs other unknowns kept) as an explicit product decision; whichever choice, make UI copy and spec match (`pipeline.py:288-295`).
- If an "excluded jobs" view is added later, it must label exclusion flags as filter outcomes and not imply they are current matches; until then, keep them in the full dictionary under a "Filtered out by criteria" section.
- Existing in-progress work (`web/presentation.py`, `review.flag.*`/`flow.*` keys, `flag_legend.html`, `flow_rail.html`, `test_ui_flow.py`) follows the suggested direction; validate it against the P0 acceptance criteria (especially no raw codes, no blanket "not rejections" claim, and the `seniority_unknown`/CV-missing fixes).

---

## 6. Primary sources

**Repo (HEAD `d405b88`):**
- `src/remote_jobs_agent/models.py:11-12,15-45` (Flag, LinkKind, RemoteConfidence)
- `src/remote_jobs_agent/pipeline.py:23-33,106-121,148-190,205-221,222-351,354-405`
- `src/remote_jobs_agent/sources/links.py:25-45`; `sources/freehire.py:39-61,166-205,214-252`; `sources/zeroghostjobs.py:81,89-110`
- `src/remote_jobs_agent/services/inbox.py:17-36,263-283,286-352`; `services/drafts.py:39-67,170-210`; `services/scan.py:958-1000`
- `src/remote_jobs_agent/report.py:16-33,41-54`; `docs/architecture.md:55-70`
- `src/remote_jobs_agent/web/review_routes.py:65-183,228-260`; `web/scan_routes.py:16-60`; `web/profile_routes.py:73-100,219-250`; `web/auth_routes.py:179-225`; `web/app.py:204-212`; `web/templating.py`
- Templates at HEAD: `review/dashboard.html:19-23,33,57,63-64`; `review/_scan_strip.html:1-12`; `review/inbox.html:15-72,73-85,88-120`; `review/_evidence.html:1-82`; `review/job_detail.html`; `review/draft_preview.html:7-22`; `review/tracker.html:5-48`; `profiles/new.html:15-18`; `profiles/list.html:10-12,36-39`; `profiles/dossier.html:4-26,82-157,159-164,188-221`; `scan/run_detail.html:18-23,46-56,70-104`; `delivery/digests.html`, `delivery/digest_detail.html`; `partials/pagination.html`; `base.html:12,17-26,37-42`
- `web/static/js/app.js:53-88`; `web/static/css/app.css:58-60,122-123,333-336,715-724` (HEAD line numbers)
- `web/i18n/en.json:168,178,200-201,213-217,225,236-255,269,276` (HEAD); `spec/SPEC-review-tracker.md:14-16,73-74,122-130,158-179`; `spec/SPEC-sources-scan.md:60-61,166-177,227-229`
- `docs/plans/web-app-design-engineering-plan-2026-12-19.md:130-136,190,344-347,367-372`; `docs/research/remote-jobs-web-app-e2e-2026-12-19.md:110-142`; `docs/research/remote-jobs-application-source-2026-12-19.md:87-90`
- Tests: `tests/web/test_web_flow.py:154` (asserts raw `aggregator_redirect` in inbox HTML); `tests/test_pipeline.py:172,225-231`; `tests/test_sources_zeroghostjobs.py:60,69`

**External primary/guidance (fetched 2026-12-20, read-only HTTP):**
- <https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html>
- <https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html>
- <https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html>
- <https://www.w3.org/WAI/WCAG22/Understanding/animation-from-interactions.html>
- <https://design-system.service.gov.uk/components/error-summary/>
- <https://design-system.service.gov.uk/patterns/check-answers/>
- <https://www.nngroup.com/articles/progressive-disclosure/>
