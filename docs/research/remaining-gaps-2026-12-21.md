# Remaining gaps after UI-flow clarity & Waypoint brand — research (snapshot 2026-12-21)

> **Historical snapshot (2026-12-21).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Question:** After the latest UI-flow clarity delta and the Waypoint logo/brand work, what is still missing, and what is optional/deferred, in the local-first `remote-jobs-agent` web app?

**Snapshot:** Repo `remote-jobs-agent` at HEAD `b5a4935` (2026-12-21T22:56:28+07:00). The recent history is `00159be` (flow rail + flag explanations), `40b437f` (Waypoint logo/favicons), `cce3714` (brand docs), `c8126f2` (favicon semantics + logo accessibility), `b5a4935` (logo research + brand notes). Working tree was clean at research time; I changed no code, committed nothing, and wrote only this note. **All `file:line` citations below are against HEAD `b5a4935`.**

**Method:** Read the two prior research notes (`docs/research/ui-flow-clarity-2026-12-20.md`, `docs/research/logo-identity-2026-12-21.md`), `spec/SPEC-ui-flow-clarity.md`, the remaining `spec/SPEC-*.md` files, `docs/user-flow.md`, `docs/brand.md`, `README.md`, `tasks/plan.md`, `docs/live-smoke.md`, and the current templates/routes/CSS/JS/i18n/services/tests. Verified the brand assets (SVG/ICO/PNG dimensions, ICO frames, apple-touch RGB mode) and favicon/header markup with the existing tests plus a read-only Python check. Ran targeted offline verification: `uv run pytest tests/web/test_ui_flow.py tests/web/test_foundation_auth.py -q` → **18 passed**; `uv run ruff check .` → **All checks passed!**. No network, live source/LLM, SMTP/webhook, Tailnet/TLS, browser, axe, or screen-reader run was performed.

**Claim limits:** Static source/test inspection only. No browser tab at 16px/32px, no light/dark browser chrome, no apple-touch preview, no keyboard/axe/screen-reader run, no live SMTP/webhook delivery, no Tailnet/reverse-proxy TLS run. External standards/guidance below are carried forward from the existing research notes, not re-fetched on 2026-12-21. "Open" means no implementation or verification evidence exists in the repo; it is not a claim that a runtime is broken. Priorities P0/P1/P2 follow the UI-flow research table where it exists; C-bucket priorities are proposed V1 operations priorities. No zero-risk claims.

---

## 1. Verification matrix (recommendations vs HEAD)

| Research recommendation | Status at HEAD | Evidence |
|---|---|---|
| UI P0-1 flag dictionary, localized badges, inline legend, fallback | **Done** | `presentation.py:22-118`; `partials/flag_legend.html:2-17`; `inbox.html:74,108`; `_evidence.html:20-35`; tests `tests/web/test_ui_flow.py:26-69` |
| UI P0-2 evidence empty state + progressive evidence layout | **Partial** | Empty state done (`inbox.html:124-135`), humanized remote label done (`_evidence.html:10`); provenance/LLM/salary raw and no evidence `<details>` (`_evidence.html:15,37,42`) |
| UI P0-3 notices, status guidance, seniority copy, CV fix, "unknownd" | **Mostly done** | Notices `review_routes.py:202-209,226-227`; tracker guide `tracker.html:11-19`; seniority help `en.json:581-582`; CV fix `services/drafts.py:55-62,128-133`; age fix `inbox.html:106`. Residual: evidence has no status legend; draft missing-input labels still raw English (`draft_preview.html:20`, `report.py:41-54`) |
| UI P0-4 five-step rail, first-run guidance, dashboard next action, run CTA | **Partial** | Rail `presentation.py:140-201`, `partials/flow_rail.html:1-23`; dashboard next actions `presentation.py:216-235`, `dashboard.html:25-38,51-70`; run "Open Inbox" `run_detail.html:10`; run summary with match count and profile-create next-step notice still missing (`run_detail.html:69`, `profile_routes.py:256`, `en.json:167,654`) |
| UI P0-5 profile-new criteria helper + archived filter/status labels | **Done** | `profiles/new.html:19`; `profiles/list.html:10-11,37-38`; `en.json:649-653` |
| UI P1-1 progressive-disclosure Dossier criteria | **Open** | Flat 16-field grid `profiles/dossier.html:83-158`; only two `<details>` exist in all templates (`partials/flag_legend.html:2`, `review/tracker.html:11`) |
| UI P1-2 humanize run detail & tracker | **Partial** | Tracker status guide/empty hint done (`tracker.html:11-19,58`); raw event type `tracker.html:46`; raw run values `scan/run_detail.html:24,27,54,59,95,97-99` |
| UI P1-3 delivery clarity | **Open** | Digest list/detail/settings have no local-vs-email/webhook or "nothing sent to employers" copy (`delivery/digests.html:10-37`, `digest_detail.html:10`, `delivery_settings.html:15-111`); Dossier has only toggles + a small link (`dossier.html:265-282`) |
| UI P1-4 inbox no-result vs filtered-empty + unread row marker | **Open** | Single empty branch `inbox.html:89-93`; no unread marker in rows `inbox.html:103-108` (only in evidence `_evidence.html:73`); no active-filter chips |
| UI P1-5 raw LLM labels + provenance under details | **Open** | Raw `max_calls_per_run`/`max_tokens_per_run` labels `dossier.html:208,212`; raw provenance list `_evidence.html:15` |
| UI P2-1 focus continuity/live-region pass | **Open** | Dead `[data-page-focus]` selector `static/js/app.js:60-65` (no template renders it); `?job=` selection does not focus evidence heading; evidence `<aside>` comes after the list `inbox.html:115-135` |
| UI P2-2 touch/contrast/axe audit | **Open** | `.btn-small` remains 34px `static/css/app.css:122-123`; plan conflict (`docs/plans/ui-flow-clarity-design-2026-12-20.md:68-69` says ≥34–40px; `docs/plans/web-app-design-engineering-plan-2026-12-19.md:345` says ≥44px); no axe/browser evidence in repo |
| UI P2-3 regression tests for flow clarity | **Partial** | `tests/web/test_ui_flow.py:26-186` covers flags/rail/notices/docs; no tests for focus hooks, run detail humanization, no-result distinction, delivery copy, provenance/LLM labels, or draft labels |
| Brand favicon semantics/versioning, contextual brand href, `alt=""` lockup, `.brand` target, apple-touch/ICO/cache checks | **Done** | `base.html:7-10,19-21`; `static/css/app.css:179-190`; `templating.py:18`; `headers.py:17,59-60`; `app.py:205-219`; `tests/web/test_foundation_auth.py:443-533`; verified apple-touch 180×180 RGB and ICO 16/32/48/64 frames |
| Brand manual browser tab/light/dark/16px/focus/apple-touch verification | **Open** | Research claim limits `docs/research/logo-identity-2026-12-21.md:22-25`; acceptance criteria `:321-338,364-366`; current tests are static only |
| Brand optional manifest/PWA | **Deferred** | No `<link rel="manifest">` in `base.html:6-13` and no manifest/service-worker files; research `docs/research/logo-identity-2026-12-21.md:65-69,151-163,343-345` |

---

## 2. Already done — no action

- **All 28 pipeline flags** are mapped to friendly bilingual labels/help with an unknown-flag fallback; the inbox has a page-level "What the badges mean" disclosure, evidence shows friendly label + raw code + explanation, and dashboard previews use the friendly label. Verified in `web/presentation.py:22-118`, `templates/partials/flag_legend.html:2-17`, `templates/review/inbox.html:74,108`, `templates/review/_evidence.html:20-35`, and `tests/web/test_ui_flow.py:26-69`.
- **Evidence empty state** now has "Start with a match", three steps, and "Open the first match"; remote confidence is humanized; status notices are action-specific; draft notice is "Draft ready for review — nothing was submitted"; tracker has a status guide; `seniority_unknown` help matches the exclusion behavior; CV/resume is no longer falsely listed as missing after upload; inbox age no longer renders "unknownd". Verified in `templates/review/inbox.html:124-135`, `_evidence.html:10,73-74`, `web/review_routes.py:202-209,226-227`, `templates/review/tracker.html:11-19`, `web/i18n/en.json:581-582,638-643`, `services/drafts.py:55-62,128-133`, `templates/review/inbox.html:106`.
- **Five-step "Your review route"** renders on dashboard, dossier, new profile, inbox, job detail/evidence, draft preview, scan run detail, and tracker with exactly one `aria-current="step"`; dashboard has first-run 3-step guidance and contextual next actions; profile-new criteria helper and profile-list archive/status labels are fixed. Verified in `web/presentation.py:140-201`, `templates/partials/flow_rail.html:1-23`, `web/review_routes.py:44-88`, `templates/review/dashboard.html:25-38,51-70`, `templates/profiles/new.html:19`, `templates/profiles/list.html:10-11,37-38`, `web/i18n/en.json:649-653`.
- **Waypoint brand assets and wiring**: SVG/ICO/PNG/apple-touch assets exist; `base.html` declares SVG `sizes="any"`, ICO real sizes, PNG 32, apple-touch with `?v=1`; header brand uses contextual `/login` vs `/` href, decorative `alt=""` mark + wordmark, and `.brand` min-height 40px; root compatibility routes serve icons with correct MIME and are exempt from `no-store`; CSP remains `img-src 'self' data:`; apple-touch is opaque 180×180 RGB and ICO has 16/32/48/64 frames. Verified in `templates/base.html:7-10,19-21`, `static/css/app.css:179-190`, `web/templating.py:18`, `web/headers.py:17,59-60`, `web/app.py:205-219`, `tests/web/test_foundation_auth.py:443-533`, and `docs/brand.md:21-73`.
- **No submission path, no CAPTCHA/ATS account handling, no PII/secrets in git** remain true; `uv run pytest` and `uv run ruff check .` are the verification baseline. No action needed on the already-landed parts above.

---

## 3. Bucket A — remaining UI-flow clarity follow-ups

### A1. Evidence sheet is not yet progressive or fully humanized — **P0**

**Current evidence:** `templates/review/_evidence.html:15` renders provenance as raw `key: value` pairs with monospace keys; `:37` renders raw `llm_fit`/`llm_relevance` (`(strong, 78)`-style values); `:42` renders salary with `?` placeholders (`?–? /`); `:48` renders raw caveats. There is no `<details>` in the evidence template; the only `<details>` elements in the whole template tree are the flag legend and tracker status guide (`partials/flag_legend.html:2`, `review/tracker.html:11`). This falls short of UI-flow research P0-2/P1-5 acceptance (`docs/research/ui-flow-clarity-2026-12-20.md:281,294`) and the `spec/SPEC-ui-flow-clarity.md` claim that the evidence layout is done.

**Why it matters:** The evidence sheet is the decision surface. Raw provenance dictionaries, raw LLM fit/relevance, and `?` salary placeholders make the sheet look unfinished and can mislead users about salary or AI confidence. The research explicitly called this the most damaging clarity gap (`docs/research/ui-flow-clarity-2026-12-20.md:281`).

**Acceptance criteria:**
- Primary evidence shows human labels only; no raw provenance dict, no raw `llm_fit`/`llm_relevance`, no `?` salary placeholders. Salary shows formatted range or "Not provided"; LLM fit shows a human label with an "AI-generated, review required" caveat.
- Provenance, matched skills/titles, source IDs, and raw LLM fields live in a collapsed native `<details>` "Technical details & provenance" with readable labels and escaped values.
- Caveats are localized/readable; the verify checklist and apply-link honesty notes remain in the primary area.
- Tests cover en/id rendering and assert raw values do not appear as primary text.

**Priority:** P0.

### A2. Draft preview missing-input labels and title remain raw English — **P1**

**Current evidence:** `templates/review/draft_preview.html:20` renders `draft.missing_inputs` directly; those strings come from `report.PROFILE_FIELD_LABELS` (`src/remote_jobs_agent/report.py:41-54`, e.g. "Full name", "CV/resume path"), not from i18n. The page title/heading still uses `review.draft.title` = "Draft Packet" (`draft_preview.html:2,6`; `web/i18n/en.json:259`). The CV false-positive itself is fixed (`services/drafts.py:55-62,128-133`), and the redirect notice is fixed (`web/review_routes.py:226-227`).

**Why it matters:** Indonesian users see mixed-language missing-input labels, and "Draft Packet" is the cryptic label the research asked to replace (`docs/research/ui-flow-clarity-2026-12-20.md:135-140,240`). The draft is a key review checkpoint; its missing-input list should be as clear as the evidence sheet.

**Acceptance criteria:**
- Every missing-input label resolves through `en`/`id` i18n keys; no raw `PROFILE_FIELD_LABELS` English leaks into the `id` UI.
- Draft preview title/heading reads as a review-ready draft (or clearly states review-only), with the existing "DRAFT FOR USER REVIEW ONLY — NOT SUBMITTED" banner retained.
- Tests assert localized labels in both locales and that an uploaded resume does not appear as missing.

**Priority:** P1.

### A3. Profile Dossier criteria are still a flat grid; LLM budget labels are raw — **P1**

**Current evidence:** `templates/profiles/dossier.html:83-158` renders all 16 criteria fields in one flat `form-grid`, with no fieldsets, grouping, examples, or `<details>` for advanced exclusions. The Dossier has no `<details>` anywhere; only the flag legend and tracker guide use it. LLM budget labels at `dossier.html:208,212` are raw `max_calls_per_run` / `max_tokens_per_run`, while `max_tokens_per_call` at `:216` is localized. Optional sections (resume, AI, schedule/delivery, archive/delete) are all open at once (`dossier.html:168-310`). This is UI-flow research P1-1/P1-5 (`docs/research/ui-flow-clarity-2026-12-20.md:290,294`).

**Why it matters:** New users cannot tell which criteria are essential, how `titles_any`/`skills_all`/`seniority` differ, or what `max_calls_per_run` means. The flat grid increases cognitive load and the raw labels break bilingual parity.

**Acceptance criteria:**
- Criteria are grouped into `<fieldset>` blocks with legends and one-line help/examples: "What to look for", "Where & remote", "Pay & type", "Exclusions & shortlist"; advanced/exclusion fields are inside a collapsed `<details>` by default.
- Essential titles/skills/remote remain visible; validation errors auto-open the containing `<details>` and focus the first invalid field.
- `max_calls_per_run` / `max_tokens_per_run` labels are localized in `en`/`id` (or shown with localized labels plus raw key in help); no raw key as the visible label.
- Optional Dossier sections are progressively disclosed or anchored without hiding required flow actions; tests cover en/id keys and field reachability.

**Priority:** P1.

### A4. Run detail and tracker still expose machine values; scan/profile microcopy is incomplete — **P1**

**Current evidence:** `templates/scan/run_detail.html:24` renders run warnings as raw strings; `:27` renders raw `error_code`; `:54` renders raw `query_source` (`deterministic`/`llm`); `:59` joins raw per-profile warnings; `:95` renders raw fetch status (`succeeded`/`failed`/`rate_limited`); `:97` renders `f.rate_limit | tojson` as JSON; `:98-99` render raw fetch warnings/error codes. There is no single human summary sentence with match count; the page has table stats + `scan.stats_help` (`:69`), and the scan notice is generic "Scan finished — review matches in the inbox." without a count (`web/i18n/en.json:654`; `web/scan_routes.py:31,50`). The tracker still renders raw `event.event_type` (`templates/review/tracker.html:46`, e.g. `status_changed`, `draft_preview`), though its status guide is done (`tracker.html:11-19`). Profile creation notice is still generic "Profile created." (`web/profile_routes.py:256`, `web/i18n/en.json:167`). Evidence has only the one-line next-hint, not a status-meaning legend (`_evidence.html:73-74`). This is UI-flow research P1-2/P0-4 (`docs/research/ui-flow-clarity-2026-12-20.md:283,291`).

**Why it matters:** Machine codes and raw JSON undermine the "plain-language desk" promise and make it hard to tell what happened in a scan or why a tracker event exists. Users also miss the "next action" after a scan/profile creation.

**Acceptance criteria:**
- No raw `snake_case` warning/error/event code or raw `tojson` appears as the sole user-facing text; warning/error/fetch/query-source labels are localized or mapped to plain sentences.
- Run detail starts with a human summary ("Scan complete — N matches · profiles · fetched · shortlisted/excluded/duplicates") and a primary "Open Inbox" action; the scan notice includes the match count.
- Tracker event types are localized ("Status changed to Saved", "Draft preview generated"); evidence includes a collapsible status guide or one-line status meanings (tracker guide can be shared).
- Profile-create notice points to the next step (review criteria / run scan) rather than only "Profile created." Tests cover en/id.

**Priority:** P1.

### A5. Delivery clarity is still missing from digest/delivery screens — **P1**

**Current evidence:** `templates/delivery/digests.html:26` shows raw `run_id`; `templates/delivery/digest_detail.html:10` renders the digest as a raw `<pre>`; `templates/delivery/delivery_settings.html:15-111` has channel forms but no explanation that the in-app digest is local, email/webhook are optional scheduled-scan channels, and nothing is sent to employers. The Dossier schedule section has delivery toggles and a link to `/settings/delivery` (`templates/profiles/dossier.html:265-282`), but no distinction copy; that explanation exists only in `docs/user-flow.md:101,193-195`. This is UI-flow research P1-3 (`docs/research/ui-flow-clarity-2026-12-20.md:292`).

**Why it matters:** Users may assume enabling email/webhook sends something to employers or that a digest is an application submission. The app's core safety promise ("nothing is sent to employers") should be visible at the delivery surface, not only in repo docs.

**Acceptance criteria:**
- Digest list, digest detail, Dossier delivery section, and `/settings/delivery` each state the distinction: in-app digest is always local; email/webhook are optional for scheduled scans only; nothing is sent to employers or ATS.
- Working deep links both ways between Dossier delivery and `/settings/delivery`; digest run reference is a human-readable link (not raw `run_id` only); no secret/PII exposure in copy or HTML.
- Tests assert the copy appears in en/id and no new secret values leak.

**Priority:** P1.

### A6. Inbox cannot distinguish zero scan results from filtered-out results; rows have no unread marker — **P1**

**Current evidence:** `templates/review/inbox.html:89-93` has a single `{% elif not items %}` branch that always shows `review.filter.empty` ("No jobs match these filters.") with a Clear filters link, even when no filters are active and the scan genuinely returned zero matches. `web/review_routes.py:100-145` passes query state but does not compute a zero-vs-filtered distinction. Match rows (`inbox.html:103-108`) show company/location/age/status/flags but no unread marker; unread appears only in the evidence sheet (`_evidence.html:73`) and dashboard count. There are no active-filter chips. This is UI-flow research P1-4 (`docs/research/ui-flow-clarity-2026-12-20.md:293`).

**Why it matters:** A user seeing "No jobs match these filters" after a first scan may think their filters are wrong when the scan itself returned zero; unread matches are invisible until opened, so the inbox cannot function as a triage queue.

**Acceptance criteria:**
- Zero-result after a scan (no active filters) shows a criteria-adjustment CTA ("Adjust criteria" linking to Dossier criteria) and explains that the scan returned no matches.
- Filtered-empty shows "Clear filters" (and optionally active-filter chips); pagination preserves filters.
- Rows visibly mark unread; opening `?job=` clears unread and the row updates; tests cover both empty states and unread semantics.

**Priority:** P1.

### A7. Focus continuity and touch targets are still incomplete — **P2**

**Current evidence:** `static/js/app.js:60-65` implements `restorePageFocus` by querying `[data-page-focus]`, but no template renders that attribute (verified by grep across `web/templates`); `?job=` selection still reloads the page without focusing the evidence heading, and the evidence `<aside>` comes after the whole match list in DOM order (`templates/review/inbox.html:115-135`). `.btn-small` is still 34px (`static/css/app.css:122-123`). There is a plan conflict: UI-flow design says touch targets ≥34–40px (`docs/plans/ui-flow-clarity-design-2026-12-20.md:68-69`), while the web-app design plan says ≥44px (`docs/plans/web-app-design-engineering-plan-2026-12-19.md:345`) and research P2-2 says raise `.btn-small` to ≥44px or add spacing (`docs/research/ui-flow-clarity-2026-12-20.md:255,301`). Brand `.brand` min-height 40px is already fixed (`app.css:179-190`).

**Why it matters:** Keyboard/screen-reader users lose context after filter, pagination, and match selection; the dead selector is misleading maintenance debt. Touch users get small targets on row/status/action buttons. The conflicting target policy should be resolved explicitly.

**Acceptance criteria:**
- Either implement real `data-page-focus` targets or remove the dead JS and use explicit focus/scroll targets; `?job=` focuses the evidence heading (or selected match summary); filter/pagination reloads focus the list heading; sticky header does not obscure focused elements.
- Decide and document the touch-target policy (44px recommended; at minimum WCAG 2.5.8 24×24 plus spacing), then raise `.btn-small` and row/status controls accordingly or add spacing.
- Manual keyboard run at 320px/1440px shows visible, unobscured focus after each navigation; screen-reader smoke announces status changes without focus; no dead selectors remain.

**Priority:** P2.

### A8. Flow-clarity regression tests and browser/axe audit are incomplete — **P2**

**Current evidence:** `tests/web/test_ui_flow.py:26-186` covers flag coverage, flow-step copy/states, dashboard/inbox/evidence/tracker rendering, notices, and docs coverage. It does not test focus hooks, run-detail humanization, zero-vs-filtered inbox states, delivery copy, evidence progressive disclosure, raw LLM labels, or draft missing-input localization. `pyproject.toml:7-23` has no Playwright/axe dependency, and `tests/web` uses FastAPI `TestClient` only. The design plan calls for keyboard/focus/reduced-motion/responsive tests and opt-in axe/Playwright (`docs/plans/web-app-design-engineering-plan-2026-12-19.md:348,361,392`).

**Why it matters:** The residual gaps above are exactly the kind of UI regressions static HTML assertions miss; without tests, the "implemented" spec status can drift again.

**Acceptance criteria:**
- Offline tests added for each A1-A6 acceptance point in `en`/`id`, including the zero-vs-filtered inbox distinction, localized draft labels, evidence `<details>`/no raw placeholders, delivery copy, and run/tracker humanization.
- Opt-in browser/axe audit (not default CI) recorded with `file:line`/screenshot evidence for the key pages; no high-signal violations; `uv run pytest` and `uv run ruff check .` pass; no network/LLM in default tests; existing submit-blocking/isolation/CSRF guarantees unchanged.

**Priority:** P2.

---

## 4. Bucket B — remaining logo/brand follow-ups

### B1. Manual browser verification of tab icon, light/dark chrome, 16px raster, focus ring, and apple-touch preview is still missing — **P2**

**Current evidence:** The logo research explicitly records that no browser tab, dark-mode, 16px-raster, focus-ring, screen-reader, or axe run was performed (`docs/research/logo-identity-2026-12-21.md:22-25`), and its acceptance criteria require manual verification at 320px/1440px with keyboard and light/dark tab chrome, a 16px/32px visual check, no console/CSP errors, and an apple-touch opaque-corner preview (`:321-338,364-366`). Current tests verify markup, MIME, CSP, SVG/ICO/PNG signatures, ICO frames, apple-touch 180×180 RGB, `.brand` min-height 40px, and root icon cache exemption (`tests/web/test_foundation_auth.py:443-533`), but they are static. The dark-tab contrast argument depends on the mist route (14.23:1 on `#202124`) while the ink tile silhouette is only 1.03:1 (`docs/research/logo-identity-2026-12-21.md:52-57,208-232`); the 16px waypoint core is ~0.6px and needs visual confirmation (`:234-240`).

**Why it matters:** Static checks cannot prove the mark reads at 16px, that the tab is recognizable in both light and dark browser chrome, that the sticky header does not obscure the brand focus ring, or that iOS masking shows an opaque full-bleed tile.

**Acceptance criteria:**
- Manual/opt-in browser check documented with evidence (screenshots or notes) for `/setup` and `/` at 320px and 1440px, light and dark browser themes, 16px/32px tab icon, keyboard focus ring on the brand link, no console/CSP errors, and apple-touch preview with opaque corners.
- If the 16px ICO frame breaks up, adjust only the 16px frame (thicker route/larger waypoint) while keeping the SVG master geometry; record the result in `docs/brand.md`/research note.
- No regression to the existing static asset tests or CSP `img-src 'self' data:`.

**Priority:** P2.

### B2. Cache-version bump is manual; add a guard — **P2 (optional hardening)**

**Current evidence:** Icon URLs use `?v={{ asset_version }}` from a hardcoded `ASSET_VERSION = "1"` (`web/templating.py:18`), and tests assert `?v=1` (`tests/web/test_foundation_auth.py:454-465`). `docs/brand.md:39-42` says to bump `ASSET_VERSION` on geometry/color changes, but nothing enforces that. Root compatibility routes are exempt from `no-store` (`web/headers.py:17,59-60`; test `tests/web/test_foundation_auth.py:532-533`), so caches can retain the old icon.

**Why it matters:** Favicon caches are sticky; a geometry/color change without a version bump can leave users seeing the old mark indefinitely.

**Acceptance criteria:** Either content-hash the icon URLs or add a test/CI check that fails when any icon asset bytes change without an `ASSET_VERSION` bump; keep the root compatibility routes and CSP unchanged. Optional: assert explicit cache validators on root icons.

**Priority:** P2 (optional hardening; not required for current V1 behavior).

### B3. Optional web app manifest / PWA — **Deferred**

**Current evidence:** `base.html:6-13` has no `<link rel="manifest">`; there are no manifest or service-worker files in the web tree. The logo research recommends keeping manifest/service worker out of V0 and only adding a manifest if installability becomes a product requirement (`docs/research/logo-identity-2026-12-21.md:65-69,151-163`); if adopted, it needs 192×192 and 512×512 icons plus maskable full-bleed art with content inside the 40%-radius safe circle (`:343-345`).

**Why it matters:** The app is local-first and has no offline/install promise; adding PWA machinery would expand scope and risk violating the local-first/no-PII rules. This is explicitly optional/deferred, not a V1 gap.

**Acceptance criteria (only if adopted):** manifest linked in `base.html`, 192×192 + 512×512 icons and maskable variants with opaque full-bleed safe-zone art, no service worker/network caching that conflicts with local-first/no-PII; otherwise leave absent and keep `apple-touch-icon` only.

**Priority:** Deferred.

---

## 5. Bucket C — product/ops/deferred gaps

### C1. Live SMTP and webhook delivery is implemented but only verified with fake transports — **P1 (when external delivery is enabled)**

**Current evidence:** Delivery code exists (`services/delivery.py:420-505,679-761`) and tests inject fake email/webhook transports (`tests/test_scheduler_delivery.py:180-244`; `tests/web/test_web_flow.py:217-268`). `README.md:169` says default tests use fake LLM/email/webhook transports. `docs/live-smoke.md:1-78` documents only opt-in live source/LLM read-only smoke; it has no SMTP/webhook live check (grep for SMTP/webhook returns none). The web tests also fake `_email_transport`/`_webhook_transport` (`tests/web/test_web_flow.py:218-219`).

**Why it matters:** Real SMTP TLS/auth/provider quirks and real HTTPS webhook HMAC/idempotency/retry behavior are unverified end-to-end; silent delivery failures would only be discovered after relying on scheduled digests. This is optional delivery, so the default in-app digest path is unaffected.

**Acceptance criteria:**
- Add an opt-in manual smoke (not in default CI, no network by default) using a local SMTP sink (e.g. Mailpit) and an HTTPS webhook receiver: configure encrypted channel, `send_test`, scheduled scan enqueues and sends, verify HMAC signature and `X-RJA-Idempotency-Key`, verify retry/backoff and max-attempt failure handling.
- Confirm no secrets/payload PII appear in logs or returned status; document the procedure in `docs/live-smoke.md`.

**Priority:** P1 (verify before relying on optional external delivery).

### C2. Log rotation / file logging does not match the privacy spec and inventory — **P1**

**Current evidence:** `spec/SPEC-privacy-data.md:208` requires local file log rotation (e.g. `RotatingFileHandler` 5 MiB × 3) configured by foundation/privacy; the Data Inventory lists `logs/*.log` with `security_log_days` (`services/privacy.py:198-203`). Retention cleanup handles DB tables and orphan resumes but no log files (`services/privacy.py:799-870`). There is no `FileHandler`, `RotatingFileHandler`, or `logging.basicConfig` in `src/`; only `SensitiveDataFilter` redaction (`services/privacy.py:910-942`) and Uvicorn's default stderr logging (`src/remote_jobs_agent/cli.py:347`). The redaction test exists (`tests/test_privacy_data.py:341-349`), but there is no file/rotation test.

**Why it matters:** The UI/spec promise local logs with rotation and retention, but no log file is configured; logs go to stderr (lost unless redirected) and retention does not age/delete log files. If a file handler is added later without rotation, logs can grow unbounded; redaction must apply to every handler.

**Acceptance criteria:**
- Either configure a rotating local file handler (e.g. `data/logs/*.log`, 5 MiB × 3) with `SensitiveDataFilter` applied to handlers, or align the spec/inventory to stderr-only if that is the intended V1 design.
- Retention cleanup ages/deletes log files per `security_log_days` (or documents why not); tests cover rotation/handler redaction and cleanup; docs mention the log path/permissions.

**Priority:** P1 (spec/privacy correctness).

### C3. Manual backup/restore runbook is missing; automated backup is deferred — **P1 (manual runbook) / Deferred (automation)**

**Current evidence:** `README.md:146-148` warns to back up `.master.key` and use Data & Privacy → Export before deleting. Export excludes secrets/keys/sessions/cache (`spec/SPEC-privacy-data.md:154-161`; `services/privacy.py:221-234,513-530`) and is a plaintext ZIP for user data, not a restorable backup of keys/config. Automated backup/restore is a non-goal in `spec/SPEC-vault.md:16,175` and `spec/SPEC-privacy-data.md:20,271`. No backup/restore CLI or runbook exists in the repo.

**Why it matters:** The SQLite DB plus `.master.key` (or `RJA_DATA_KEY`) are a single point of loss; losing the master key makes encrypted CV/drafts/outbox unrecoverable (`README.md:147-148`). Users need a concrete safe procedure, even if automation stays deferred.

**Acceptance criteria:**
- Document a manual backup/restore runbook: stop the app/worker, copy `data/` including DB/WAL/SHM and `.master.key` (or `RJA_DATA_KEY`) with 0600 permissions to secure offline storage, restore steps, and verification (`/healthz`, decrypt profile/draft, run tests or a small check).
- Clarify that Export ZIP is not a full restorable backup; automated/scheduled/cloud backup remains Deferred.

**Priority:** P1 (manual runbook); Deferred (automated backup/restore).

### C4. TLS / `cookie_secure` on Tailnet or any non-loopback bind is only a warning, not a runbook or verified path — **P1 (before non-loopback use)**

**Current evidence:** Settings support `RJA_TRUSTED_HOSTS` and `RJA_COOKIE_SECURE` (`web/config.py:48-71`); cookies are `Secure` when `cookie_secure` or request scheme is HTTPS (`web/auth_routes.py:73,90,438`); HSTS is sent when the request is secure (`web/headers.py:61-68`); the CLI warns non-loopback binds need TLS/reverse proxy and `RJA_COOKIE_SECURE=true` (`src/remote_jobs_agent/cli.py:320-324`). The only documentation is one sentence in `docs/live-smoke.md:61-62`. Tests only check Settings parsing (`tests/web/test_cli_web.py:65-77`); there is no proxy/Tailnet integration test, no runbook for trusted hosts/Origin/CSRF through a reverse proxy, and no check that the `Secure` cookie/HSTS behavior works behind `X-Forwarded-Proto`.

**Why it matters:** Tailnet or LAN access is an optional deployment, but without HTTPS termination, trusted host config, and `RJA_COOKIE_SECURE=true`, login/CSRF can break or cookies can be sent over HTTP; the warning is easy to miss.

**Acceptance criteria:**
- Add an ops runbook for Tailnet/reverse-proxy access: bind address, HTTPS termination, `RJA_TRUSTED_HOSTS`, `RJA_COOKIE_SECURE=true`, HSTS, no public bind by default, and firewall/Tailnet guidance.
- Add an integration test using `RJA_COOKIE_SECURE=true` and forwarded HTTPS headers asserting Secure cookies, HSTS, Origin/CSRF behavior, and trusted-host rejection/acceptance; keep loopback default.

**Priority:** P1 (only if exposing beyond loopback; otherwise V1 loopback remains the default and this is not required).

### C5. Real-browser E2E tests are absent — **P2**

**Current evidence:** `pyproject.toml:7-23` has no Playwright/Selenium/Cypress dependency; `tests/web` uses FastAPI `TestClient` (`tests/web/test_web_flow.py:1-20`). The design plan calls for opt-in axe/Playwright and screenshot/keyboard checks (`docs/plans/web-app-design-engineering-plan-2026-12-19.md:348,361,392`). No browser test covers the full setup → profile → scan → inbox → evidence → draft → tracker flow at 320/1440, keyboard focus, reduced motion, or download behavior.

**Why it matters:** Server-rendered HTML tests cannot catch JS focus/scroll behavior, responsive layout, tab order, reduced-motion compliance, download UX, or real cookie/header behavior in a browser. This is the automation counterpart to A7/A8 and B1.

**Acceptance criteria:**
- Opt-in Playwright test (not default CI) with fixture adapters covering the full local flow at 320px and 1440px, keyboard focus order, reduced-motion mode, console/CSP errors, and download; no network/PII; document command and keep default tests offline.

**Priority:** P2.

### C6. Real application submission (T8/V2) is blocked — **Deferred / Blocked**

**Current evidence:** `tasks/plan.md:60-66` marks T8 "Future phase (BLOCKED — requires user inputs + approval)"; `README.md:157-159,190-198` states submission is out of scope and lists required user inputs; `spec/SPEC-review-tracker.md:18,234` lists submit/apply/browser automation/ATS accounts as non-goals; the repo's non-negotiable rules forbid submission, ATS account creation, CAPTCHA/OTP bypass, and invented answers (`AGENTS.md`).

**Why it matters:** The product's safety boundary depends on stopping at review-only drafts; any submission work needs user criteria/profile/consent, an approved human-in-the-loop workflow, ATS/platform/ToS review, and explicit per-application approval. Implementing it prematurely would violate the repo's core rules.

**Acceptance criteria:** No implementation until user inputs/approval exist; keep the no-submit invariant tests; if approved later, a separate spec must define per-application human approval, user-driven submit in the official ATS, no CAPTCHA/OTP bypass, and no ATS account creation by the agent.

**Priority:** Deferred / Blocked.

### C7. Paid freehire original links remain a deferred product decision — **Deferred**

**Current evidence:** Public freehire `apply_url` is a `freehire.me` redirect; original employer `url`/`source_url` require a paid plan (`README.md:152-154,196`; `docs/live-smoke.md:71-74`; existing research `docs/research/remote-jobs-application-source-2026-12-19.md:16,88-89,260`; `docs/research/remote-jobs-pipeline-readiness-2026-12-19.md:84`). The current UI honestly labels the redirect (`templates/review/_evidence.html:55-58`) and the adapter never crawls `/api/v1/go/` or paid `/data/jobs/*`.

**Why it matters:** Direct employer links would improve verification, but require cost/terms/allowlist review; scraping `/api/v1/go/` is disallowed by robots and calling `/data/jobs/*` without a plan violates terms. This is a user/business decision, not an engineering gap.

**Acceptance criteria:** Explicit user decision recorded; if yes, a separate spec/terms/allowlist design for paid `/data/jobs/*` with rate limits and no scraping; if no, keep redirect labeling and never crawl `/api/v1/go/` or call `/data/jobs/*` without a plan.

**Priority:** Deferred.

### C8. Public ATS adapters (Greenhouse/Ashby/Lever/SmartRecruiters) remain deferred — **Deferred**

**Current evidence:** `spec/SPEC-sources-scan.md:20` makes full public ATS adapters a V1 non-goal (only the seam/interface); `README.md:17-19` says optional ATS public read-only adapters are a future phase not enabled in V1. Only freehire and zeroghostjobs adapters are wired in V1.

**Why it matters:** More direct-ATS coverage would reduce redirects and improve freshness/liveness, but each ATS needs its own API/terms/robots/rate-limit/caveat handling; the zeroghostjobs pilot already shows Hybrid/freshness caveats. This is a separate source-expansion phase.

**Acceptance criteria:** Separate spec + allowlist/robots/terms review + fixture-first adapter tests + SSRF/rate-limit/caveat handling; no submit/ATS account creation; keep existing source limits and deterministic pipeline.

**Priority:** Deferred.

### C9. Hosted multi-user / public deployment remains deferred — **Deferred**

**Current evidence:** V1 is local-first with loopback default (`README.md:37-44`; `web/config.py:26,67`); `spec/SPEC-foundation.md:288` puts hosted deployment/multi-worker/TLS provisioning in Phase 5; the web-app research recommends hosted only after a real need (`docs/research/remote-jobs-web-app-e2e-2026-12-19.md:136`); the engineering plan lists hosted multi-user/internet-facing as a separate design delta (`docs/plans/web-app-design-engineering-plan-2026-12-19.md:431`). Local multi-account support exists, but no hosted deployment/ops/auth-reset/backup/TLS package exists.

**Why it matters:** Hosted deployment adds TLS/reverse proxy, email verification/reset, backup/retention/privacy/legal obligations, multi-worker session/locking concerns, and external audit; it should not be smuggled into V1.

**Acceptance criteria:** Separate design/threat model and spec; no public bind by default; if built, include auth hardening, TLS/trusted hosts/cookie security, backup/restore runbook, retention/privacy controls, and isolation/load tests.

**Priority:** Deferred.

Other explicit spec deferrals (no action now): per-job free-text notes (`spec/SPEC-review-tracker.md:134`), inbox filtering by flag / excluded-jobs analytics (`spec/SPEC-ui-flow-clarity.md:142`), and extra delivery channels beyond email/webhook (`spec/SPEC-scheduler-delivery.md:18`).

---

## 6. Priority summary

| Priority | Gaps |
|---|---|
| **P0** | A1 evidence progressive disclosure/humanization |
| **P1** | A2 draft labels/title, A3 Dossier progressive disclosure + LLM labels, A4 run/tracker humanization + scan/profile microcopy, A5 delivery clarity, A6 inbox zero-vs-filtered + unread; C1 live SMTP/webhook smoke, C2 log rotation, C3 manual backup/restore runbook, C4 Tailnet/non-loopback TLS runbook |
| **P2** | A7 focus/touch targets, A8 flow regression tests + axe/browser audit; B1 manual browser tab/16px/dark/light/apple-touch verification, B2 cache-version bump guard; C5 browser E2E tests |
| **Deferred** | B3 manifest/PWA; C3 automated backup/restore; C6 T8/V2 submission (blocked); C7 paid freehire links; C8 public ATS adapters; C9 hosted multi-user |

---

## 7. Sources

**Repo (HEAD `b5a4935`, read 2026-12-21):**
- `docs/research/ui-flow-clarity-2026-12-20.md:9,253,255,280-302` (UI-flow gaps, P0/P1/P2 table, focus/touch/progressive-disclosure guidance)
- `docs/research/logo-identity-2026-12-21.md:22-25,36-69,151-163,208-240,321-345,364-366` (logo/brand recommendations, claim limits, manual acceptance checks)
- `docs/research/remote-jobs-application-source-2026-12-19.md:16,88-89,260` (freehire public redirect / paid original links / robots)
- `docs/research/remote-jobs-pipeline-readiness-2026-12-19.md:84` (paid-plan decision open)
- `docs/research/remote-jobs-web-app-e2e-2026-12-19.md:131-136` (local-first delivery/hosted guidance)
- `src/remote_jobs_agent/web/presentation.py:22-118,140-235`; `templates/partials/flow_rail.html:1-23`; `templates/partials/flag_legend.html:2-17`
- `src/remote_jobs_agent/web/templates/review/inbox.html:74,89-135`; `review/_evidence.html:10-105`; `review/tracker.html:11-58`; `review/dashboard.html:25-38,51-70`; `review/draft_preview.html:2,6,17-20`; `review/job_detail.html`
- `src/remote_jobs_agent/web/templates/scan/run_detail.html:10,22-99`; `profiles/dossier.html:83-158,168-310`; `profiles/new.html:19`; `profiles/list.html:10-11,37-38`
- `src/remote_jobs_agent/web/templates/delivery/digests.html:10-37`; `delivery/digest_detail.html:10`; `delivery/delivery_settings.html:15-111`
- `src/remote_jobs_agent/web/templates/base.html:6-13,16-21,45-46`; `web/headers.py:12-17,59-68`; `web/app.py:57,198-219`; `web/templating.py:18`; `web/config.py:48-71`; `web/auth_routes.py:73,90,438`; `src/remote_jobs_agent/cli.py:320-324,347`
- `src/remote_jobs_agent/web/static/js/app.js:53-88`; `web/static/css/app.css:58-60,77,122-123,179-190,932`; `web/i18n/en.json:167,225,259,267,581-582,638-654`; `web/i18n/id.json` (parity)
- `src/remote_jobs_agent/web/review_routes.py:44-150,202-209,226-227`; `web/profile_routes.py:256`; `web/scan_routes.py:31,50,65`; `web/templates/profiles/dossier.html:208,212,216,265-282`
- `src/remote_jobs_agent/services/drafts.py:45-63,128-133`; `report.py:41-54`; `services/inbox.py:155-283,286-350,354-365`; `services/privacy.py:198-203,221-234,513-530,799-870,910-942`; `services/delivery.py:420-505,679-761`
- `spec/SPEC-ui-flow-clarity.md:1-143`; `spec/SPEC-privacy-data.md:20,121,154-161,208,271`; `spec/SPEC-vault.md:16,175`; `spec/SPEC-foundation.md:123,288`; `spec/SPEC-sources-scan.md:20`; `spec/SPEC-review-tracker.md:18,134,234`; `spec/SPEC-scheduler-delivery.md:18`
- `docs/user-flow.md:101,193-195`; `docs/brand.md:21-73`; `docs/live-smoke.md:1-78`; `README.md:7-19,37-44,82-103,146-159,169,190-198`; `tasks/plan.md:60-66,94-125`
- `docs/plans/ui-flow-clarity-design-2026-12-20.md:68-69`; `docs/plans/web-app-design-engineering-plan-2026-12-19.md:345,348,361,392,431`
- Tests: `tests/web/test_ui_flow.py:26-186`; `tests/web/test_foundation_auth.py:443-533`; `tests/web/test_cli_web.py:65-77`; `tests/web/test_web_flow.py:1-20,217-268`; `tests/test_scheduler_delivery.py:180-244`; `tests/test_privacy_data.py:341-349`; `tests/test_live_smoke.py:1-58`; `pyproject.toml:7-23`
- Commands run (read-only/offline): `uv run pytest tests/web/test_ui_flow.py tests/web/test_foundation_auth.py -q` → 18 passed; `uv run ruff check .` → all checks passed; asset check confirmed `apple-touch-icon.png` 180×180 8-bit RGB and `favicon-32.png` 32×32 RGBA.

**External standards/guidance URLs (carried forward from the existing research notes; not re-fetched on 2026-12-21):**
- W3C WAI WCAG 2.2 Understanding: Status Messages SC 4.1.3 <https://www.w3.org/WAI/WCAG22/Understanding/status-messages.html>; Use of Color SC 1.4.1 <https://www.w3.org/WAI/WCAG22/Understanding/use-of-color.html>; Focus Not Obscured (Minimum) SC 2.4.11 <https://www.w3.org/WAI/WCAG22/Understanding/focus-not-obscured-minimum.html>; Target Size (Minimum) SC 2.5.8 <https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html>; Non-text Contrast SC 1.4.11 <https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html>; Non-text Content SC 1.1.1 <https://www.w3.org/WAI/WCAG22/Understanding/non-text-content.html>
- GOV.UK Design System, Error summary: <https://design-system.service.gov.uk/components/error-summary/>
- Nielsen Norman Group, Progressive Disclosure: <https://www.nngroup.com/articles/progressive-disclosure/>
- WHATWG HTML Living Standard, `rel="icon"` and `sizes`: <https://html.spec.whatwg.org/multipage/links.html#rel-icon> and <https://html.spec.whatwg.org/multipage/links.html#attr-link-sizes>
- MDN `<link>` / `rel` attributes: <https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/link> and <https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Attributes/rel>
- caniuse "SVG favicons": <https://caniuse.com/link-icon-svg>
- web.dev "Add a web app manifest": <https://web.dev/articles/add-manifest>; "Maskable icons": <https://web.dev/articles/maskable-icon>
- MDN Web App Manifest `icons`: <https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Manifest/Reference/icons>
