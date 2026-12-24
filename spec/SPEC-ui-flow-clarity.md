# Spec Delta: UI Flow Clarity & Flag Explanations — V1.1

Status: implemented (2026-12-20; follow-ups, E2E audit fixes, non-technical pass and labels 2026-12-24; current code is authoritative)
Origin specs: `spec/SPEC-review-tracker.md`, `spec/SPEC-foundation.md`,
`spec/SPEC-sources-scan.md`; design plan:
`docs/plans/ui-flow-clarity-design-2026-12-20.md`; research:
`docs/research/ui-flow-clarity-2026-12-20.md`; user guide: `docs/user-flow.md`.

## Objective

Make the end-to-end review loop legible in the UI and in repo documentation. A
new user must be able to answer three questions on every main screen without
guessing:

1. **Where am I?** Which step of the review route am I on?
2. **What does this mean?** What does each flag/badge (e.g. `age_weak`,
   `remote_weak`, `aggregator_redirect`) mean in plain language and what should
   I verify?
3. **What happens next?** What is the single next useful action, and what will
   the app never do (submit applications)?

This is a UI/presentation/documentation delta only. No pipeline semantics,
source adapters, ranking, LLM behavior, delivery, or privacy behavior changes.

## Current Behavior

- Pipeline flags are shown as raw snake_case tags (`age_weak`, `remote_weak`,
  `aggregator_redirect`) in the inbox, dashboard, and evidence sheet with no
  explanation (`src/remote_jobs_agent/web/templates/review/inbox.html`,
  `_evidence.html`, `dashboard.html`).
- The evidence column shows a one-line placeholder when no job is selected.
- The dashboard initially gave equal weight to "Open Inbox" and "Scan Now" regardless (labels later changed to current plain-language flow)
  of whether the profile has ever been scanned or has matches.
- There is no visible ordered route across setup → profile → scan → triage →
  evidence → draft → tracker; the flow only exists in documentation/specs.
- The tracker shows raw event types/status values without explaining what the
  statuses mean or that the app only records the user's own actions.
- Flag semantics are split across `models.Flag`, `pipeline.py`,
  `sources/zeroghostjobs.py`, and report caveats; no single documented
  dictionary explains them.

## New Behavior

### Flag dictionary & inline explanations

- `web/presentation.py` owns `FLAG_PRESENTATION`, covering every `Flag` enum
  value with a friendly label key and a plain-language help key, plus a
  fallback for unknown future flags. Tests assert full coverage and bilingual
  catalog entries (en/id).
- Labels and explanations are shown:
  - in the inbox match rows (friendly tag with help text as `title` and the raw
    code in `data-flag`),
  - in a page-level **"What the badges mean (N)"** disclosure listing only the
    flags present on the page, each with friendly label, raw code, and action-
    oriented explanation,
  - in the evidence sheet for the selected job, with the raw code visible in
    `code` style,
  - on dashboard lane match previews (first flag friendly label).
- `age_weak` explicitly explains the Greenhouse `updated_at` caveat:
  "The source may derive this age from the last update time ... not the first
  publish date. Treat it as approximate and verify at the ATS."
- `remote_weak` explains source-flag-only remote confidence; `aggregator_redirect`
  explains that freehire public results open a freehire redirect, not a direct
  employer link.

### Ordered review route ("Your review route")

- `web/presentation.py` defines a real ordered sequence (so numbered markers
  are meaningful): **Set job preferences → Find jobs → Review matches →
  Check & prepare → My applications** (initial V1.1 labels
  "Set profile → Scan sources → Triage matches → Verify & draft → Track action"
  were replaced by the V1.2 plain-language pass; see `SPEC-ui-polish.md`).
- `partials/flow_rail.html` renders this route on the dashboard, profile
  dossier, new-profile page, inbox, job detail/evidence page, draft preview,
  scan run detail, and tracker.
- The current step is marked with `aria-current="step"`; current-step hint
  explains what to do; completed/upcoming steps link to the matching page.
- On the dashboard, each profile lane gets one contextual primary action:
  - no scan yet → **Run your first scan** (with profile link),
  - matches available → **Review N matches** + secondary Find jobs (initial label: Scan Now),
  - scan done with zero matches → **Adjust criteria**/**Change job preferences** + secondary Find jobs (initial label: Scan Now).
- First-run dashboard explains the desk in plain language and keeps the
  existing "Create a profile" CTA; no auto-submit.

### Orientation & status helpers

- Inbox evidence empty state becomes a short orientation panel: what the
  evidence sheet is for, 3 numbered steps, "Open the first match" link when
  matches exist, and the no-auto-submit reminder.
- Scanner strip shows a compact stats summary for the selected profile
  (`total found → shortlisted/excluded/duplicates`) when available.
- Scan run detail explains the four stats.
- Tracker shows an open status guide explaining all statuses and that statuses
  only record user decisions; empty state links back to the inbox.
- Evidence sheet adds a short "actions happen outside this app" note.

### Documentation

- `docs/user-flow.md`: full E2E flow, screen-by-screen guide, status table,
  complete flag dictionary, source limits, AI consent, delivery/privacy, and
  safety rules.
- `docs/research/ui-flow-clarity-2026-12-20.md`: research findings with primary
  sources (repo code/spec lines + accessibility/design guidance).
- `docs/plans/ui-flow-clarity-design-2026-12-20.md`: Dispatch Desk design
  direction (palette, typography, layout, principles, self-critique).
- README/architecture/tasks updated; tests assert documentation lists every
  flag and flow step.

## Implemented Follow-ups (2026-12-21)

- Evidence Sheet is now progressive: primary decision info stays visible and
  source_id/URL/skills/matched fields/LLM/provenance live under **"Technical
  details & provenance"**; current status is explained inline under **"What
  does this status mean?"**; focus moves to the Evidence heading after `?job=`.
- Dossier criteria grouped into four fieldsets (what/where/pay/exclusions) with
  help text; LLM budget labels translated (`max_calls_per_run`,
  `max_tokens_per_run`, `max_tokens_per_call`).
- Inbox distinguishes zero-match scans from active-filter empties, shows an
  unread marker on rows, and uses a focusable matches heading after pagination.
- Run detail shows a run summary, localized query source/fetch status/warnings,
  and human-readable rate limits (no raw JSON); tracker events show friendly
  labels + raw code.
- Delivery screens and Dossier explain local in-app digests vs optional
  email/webhook (never sent to employers).
- Draft preview localizes known missing-input labels; `.btn-small` target is
  44px; operation runbook added at `docs/operations.md`.

## E2E Audit Follow-ups (2026-12-21, `docs/research/e2e-ui-ux-gap-audit-2026-12-21.md`)

- Inbox filter/page/query state is preserved when opening a match, opening job
  detail, and returning from status actions (`update_query` links + `next`).
- Profile create catches `CriteriaError` inline; identity/criteria/LLM/schedule/
  delivery validation errors re-render with submitted values and focus/aria
  markers on the relevant section.
- Dossier shows AI availability (`AI configured` / `AI not configured`) and
  per-profile usage; docs clarify env-only key support (no vault UI yet).
- Accounts page shows pending invites, absolute invite URLs, revoke action, and
  Active/Disabled status; setup no longer links to the bouncing login page.
- Scan forms announce a visible/live "Scanning sources…" state and set
  `aria-busy`; evidence salary has no `?` placeholders, caveats/provenance are
  under details with readable labels, and posted dates format via Intl.
- Focus moves on filter/search/sort and `/jobs/{id}`; retention inputs use
  real per-key bounds and reachable validation messages are translated.
- Operations restore runbook extracts env files into `~/.config/...` (not the
  repo) and `.gitignore` blocks `*.env`, `opencode-go.env`, `service.env`.

## Success Criteria

- Every `Flag` enum value appears in `FLAG_PRESENTATION` with en/id label and
  help keys; i18n parity/coverage tests pass.
- Every main page in the review loop renders the ordered flow rail with
  exactly one `aria-current="step"`; links follow the profile's route.
- Dashboard primary CTA changes by state (no scan / matches / no matches).
- Inbox shows the page-level badge legend for flags present; `age_weak`
  explanation is visible when a Greenhouse job is present; evidence sheet shows
  friendly label + raw code + explanation.
- Empty evidence state explains the next steps and can open the first match.
- Tracker shows the status guide; scan run detail shows stats help.
- `docs/user-flow.md` contains all flag codes and all five flow steps.
- `uv run ruff check .` and `uv run pytest` pass; no secrets/PII; no submission
  path added; templates contain no inline styles/scripts.

## Boundaries

- **Always:** keep dry-run/no-submission rules; keep `en`/`id` catalogs in
  parity; keep raw flag codes traceable alongside friendly labels; keep routes
  server-rendered, accessible (`aria-current`, native `<details>`, no
  color-only meaning), responsive, and reduced-motion safe; run tests + ruff
  before commits.
- **Ask first:** changing pipeline flag semantics/outputs, adding a frontend
  framework/build step, adding a remote asset/CDN, changing auth/privacy
  behavior.
- **Never:** show raw snake_case flags without an explanation; hide the
  aggregator-redirect or ATS-verification caveats; add an apply/submit action;
  commit secrets/PII.

## Out of Scope (Deferred)

- Auto-selecting the first match (deep links stay explicit; selection is the
  user's action).
- Interactive guided tour/coach marks requiring JS state or cookies.
- Per-source flag analytics or filtering by flag in the inbox query (V2).
- Hosting docs inside the web app (repo Markdown remains the source of truth).


## Non-technical clarity pass (2026-12-24, `docs/research/nontechnical-flow-ux-2026-12-23.md`)

- Primary vocabulary now uses job-seeker language (Home, job preferences, find jobs,
  review matches, check & prepare, my applications; draft lamaran; company application
  page instead of unexplained ATS; natural Indonesian pass on primary keys).
- Language switch available before login (`/locale/{en,id}` cookie) and new accounts
  persist the resolved/selected locale; setup/invite copy explains first user role and
  consent in plain terms.
- Profile page: essential identity/preferences first, optional/about/resume/AI
  limits/schedule details progressive; examples/placeholders for titles/skills/country/
  currency; criteria errors localized with corrective examples; schedule shows only
  relevant fields.
- Inbox default: Search + Status + Sort visible, "More filters" (job age/application
  link/direction/per page) collapsed, readable direction labels (no arrows-only),
  badge legend collapsed below list, "why matched" in rows/evidence, plain age text.
- Evidence/draft/tracker: "What to do next" 3-step block, primary "Open job page",
  neutral "I applied — record it" section, readable HTML draft (safe Markdown subset),
  missing-field links, tracker event labels without visible raw codes, status guide
  collapsed.
- Dashboard/run/digest/privacy/delivery: plain summaries, translated warning counts,
  technical diagnostics behind details, digest/localized labels, privacy summary-first
  with inventory/retention behind details, scan alerts framed as optional with collapsed
  technical setup forms.
- Tests updated/added for locale persistence, localized criteria errors, simplified
  inbox controls, evidence/draft structure, and docs tables; browser/axe re-run clean.


## Final non-technical follow-ups (2026-12-24)

- GOV.UK-style error recovery: summary title + links to fields, field-level error
  text with `aria-invalid`/`aria-describedby` on dossier forms, shared
  `partials/error_summary.html` across auth/form pages, focus moves to first
  invalid field; localized criteria errors map to their fields.
- Preference inputs: seniority and employment type use checkbox groups; preferences
  form handles repeated form values; mobile evidence renders before pagination via
  flex ordering and dossier nav becomes a horizontal scroll strip on narrow screens.
- Regression tests updated; browser/axe audit re-run clean (0 violations desktop/mobile).
