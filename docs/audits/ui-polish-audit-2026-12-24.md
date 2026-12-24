# UI polish audit — 2026-12-24

> **Historical snapshot (2026-12-24).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

Scope: final non-technical UI polish in `spec/SPEC-ui-polish.md` — server-side
validation without native bubbles, field-level errors everywhere, friendly
country/region/currency inputs, mobile back-to-results, structured localized
digests, Indonesian consistency pass. Research basis:
`docs/research/ui-polish-validation-i18n-2026-12-24.md`.

## Automated verification (fresh, 2026-12-24)

- `uv run ruff check .` → **All checks passed**
- `uv run pytest` → **200 passed, 2 skipped** (live network tests opt-in; summary via `uv run pytest -o addopts=""`, default `uv run pytest` exits 0)
  - New `tests/web/test_ui_polish.py` covers: every POST form has `novalidate`;
    setup/invite/account field errors and EN/ID wording; privacy retention
    required-field error + value preservation + open disclosure; export wrong
    password; delivery invalid port opens email details and links the field;
    profile create consent error links `#consent`; dossier countries/regions
    datalists, currency select, invalid criteria field errors; mobile back link
    preserves filters and targets `#matches-list`; digest structured matches and
    collapsed raw text; localized Indonesian dossier labels/placeholders.

## Browser + axe evidence (headless Chromium, synthetic fixture account)

Harness: `/tmp/rja_browser_server.py` (127.0.0.1:8891, synthetic owner, six
fixture matches, one digest) + `/tmp/rja_browser_audit.mjs` and
`/tmp/rja_polish_browser_check.mjs` (Playwright + axe-core, `bypassCSP` only for
axe injection; production CSP unchanged).

Standard pages (desktop 1440×960, mobile 390×844):

| Page | axe violations | Notes |
|---|---:|---|
| Dashboard | 0 | mobile overflow `false`; nav min height 44; brand 40; header static |
| Inbox | 0 | 6 matches; mobile overflow `false`; flow min height 44; pagination min 44 |
| Inbox + evidence | 0 | focus lands on `evidence-title` |
| Dossier | 0 | |
| Data & Privacy | 0 | |
| Delivery settings | 0 | |
| Digest detail | 0 | |

Console errors on standard pages: `[]`. Total axe violations: `[]`.

Polish checks (including deliberate server-validation submissions):

- All rendered POST forms report `noValidate: true`; privacy retention form
  `novalidate: true`.
- Retention error state: summary link `#retention_job_cache_days`, inline text
  “Enter a number of days.”, `aria-describedby="error-retention_job_cache_days"`,
  `aria-invalid="true"`, `<details open>`, focus on the input; axe 0.
- Delivery invalid-port error state: summary link `#email_port`, inline text
  “Email port is invalid.”, `aria-describedby="error-email_port"`, email
  `<details open>`, focus on the input; axe 0.
- Indonesian dossier (`<html lang="id">`): label “Mata uang (opsional)”,
  country help in Indonesian, `datalist#countries-list` present, currency is a
  `<select>`; axe 0.
- Mobile evidence (390×844): “Back to results” visible, href preserves
  `status=new&per_page=20` and targets `#matches-list`, no horizontal overflow;
  axe 0.
- Digest detail: structured heading “Matches in this digest (6)”, stats
  “Kept 6 · skipped 2 · removed 0 duplicates”, 6 match rows, friendly tag labels
  (“Redirect page”, “Age is approximate”, “Remote needs checking”, …), no raw
  flag codes in the primary card, raw text version collapsed; axe 0.
- Console errors after filtering expected intentional 400 validation responses:
  `[]`; axe violations across error/ID/digest states: `[]`.

## What this does not prove

- Headless Chromium + axe + scripted checks only: no real screen-reader
  pass (NVDA/VoiceOver), no human usability test with non-technical job seekers,
  no native Indonesian speaker sign-off.
- Synthetic fixture data and local HTTP; no live external SMTP/webhook/TLS test
  (separate `scripts/live_transport_smoke.py` covers SMTP STARTTLS + HTTPS
  webhook HMAC locally).
- ISO country/currency validation was later tightened to strict embedded ISO
  3166-1 alpha-2 / current ISO 4217 membership in follow-up hardening (below);
  the UI still offers a common country suggestion list/currency dropdown while
  the server accepts any valid ISO code and gives localized corrective errors.
- No auto-submission path added; raw digest text remains available for email
  copy, now collapsed and labeled accurately.
- At the time of the initial polish pass, profile deletion still relied on JS
  confirmation; that was replaced by server-side typed `DELETE` in follow-up
  hardening (below).

## Post-review fixes (2026-12-24)

Two-axis review of `7796019...071ce08` surfaced and the follow-up commit fixed:

- Account invite errors now map to `#invite_email` (not `#email`), with inline
  `id="error-invite_email"` + `aria-invalid`/`aria-describedby`; new test covers
  it. Login validation errors now use the same shared field-error macros;
  shared error-payload builder replaces duplicated route boilerplate
  (`web/form_errors.py`).
- Country datalist labels are localized (`profiles.country.*` EN/ID) instead of
  hard-coded English names; currency options are a route constant; the unused
  `review.draft.text_version` key was removed.
- Dossier/new templates now reuse `partials/form_macros.html` (context-aware)
  rather than keeping duplicate macros.
- Digest warnings are listed and translated via `warning_info()` (known keys
  localized; unknown warnings get a localized source-note label; raw text stays
  collapsed); `DigestDetail.matches` is a typed `DigestMatch` dataclass.
- Retention errors map all `DEFAULT_RETENTION` keys dynamically and fall back to
  a localized generic message instead of raw English; submitted retention
  values are preserved on error.
- Tests strengthened: primary digest card asserted free of raw flag codes in EN
  and ID; digest warning localization asserted; ID placeholder/datalist checks;
  privacy retention value preservation; ID datalist option localized; unknown
  digest warning fallback localized without raw code in the primary view; login
  validation summary/field test added.

Re-run at the post-review commit: `uv run ruff check .` → All checks passed;
`uv run pytest -o addopts=""` → **200 passed, 2 skipped** at that commit (final
follow-up baseline below is 206 passed, 2 skipped; final docs/repo verification with 210 passed is recorded in `docs-and-repo-verification-2026-12-24.md`); standard and polish
browser/axe scripts → **0 axe violations, 0 unexpected console errors** on all
listed pages/states.

Remaining follow-ups (not regressions at that commit): strict ISO-membership
validation and server-side profile-delete confirmation were completed in the
follow-up hardening section below. Still design/manual: action-level privacy
failures (rate limit, last-owner delete, consent withdraw) intentionally render a
localized summary alert without a field link because no single field is wrong
(see spec criterion); summary-vs-field initial focus convention is intentionally
first invalid field (documented in `docs/user-flow.md`); human
usability/screen-reader/native Indonesian review still manual.

## Follow-up hardening (2026-12-24, commits `c1595d4`, `8e98462`, `831e5aa`, `f9741a3`, `2b2a2d0`)

- **Strict ISO membership:** embedded ISO 3166-1 alpha-2 (249) and current ISO
  4217 List One codes from SIX Group (164 salary/currency codes; withdrawn old
  codes and non-currency metal/accounting/test/no-currency codes excluded;
  `ZWG`/`XCG` included); criteria v1/v2, criteria import and source query
  validation reject non-members (`ZZ`, `ZZZ`) while accepting valid
  non-shortlist codes (`AQ`, `CHF`). Import errors are localized and linked.
- **Preference controls:** all 10 regions and 5 excluded source types render as
  localized checkbox groups; `preferences-summary` check-answers card shows
  saved values with uniquely labelled Change links (`aria-label`); focusable
  targets (including `tabindex="-1"` group wrappers) open closed `<details>` and
  receive focus via `openDetailsForHash()`.
- **Server-side delete confirmation:** `/profiles/{id}/delete` requires exact
  typed `DELETE` (whitespace variants rejected); mismatch returns 400 with
  linked `#delete_confirm` field error and preserved value; exact match deletes.
  No `data-confirm` JS-only guard remains on the profile delete form.
- **Safe error responses:** `safe_error_detail()` only passes catalog keys to
  error templates/JSON; raw unknown exception detail is omitted; HTML and JSON
  messages are localized using cookie/account/Accept-Language locale. 404 page
  no longer echoes raw “Not Found”; known keys still localize (EN/ID tested).

Verification at this follow-up (fresh):

- `uv run ruff check .` → All checks passed
- `uv run pytest -o addopts=""` → **206 passed, 2 skipped** (at the follow-up code commit; final docs baseline: see `docs-and-repo-verification-2026-12-24.md`)
- Follow-up browser check (headless Chromium, synthetic fixture):
  - `dossier_followup`: summary present, 10 regions, 5 sources, delete confirm
    field present, salary details closed; summary `#salary_min` link opens
    details and focuses `salary_min`; summary `#regions` link focuses the
    region group; axe 0.
  - Delete mismatch: summary `#delete_confirm`, inline error, `aria-describedby`,
    value “delete”, focus `delete_confirm`; axe 0.
  - 404 page: status 404, generic page copy, raw “Not Found” absent; axe 0.
  - Indonesian dossier: `Ringkasan preferensi Anda`, region/source labels in
    Indonesian, `Ketik DELETE untuk mengonfirmasi`; axe 0.
  - `console_errors []`, `axe_violations []` across these states.
- Standard browser/axe audit re-run fresh separately: all pages desktop/mobile
  0 violations, `console_errors []`.

Remaining follow-ups (manual/deferred): human usability + screen-reader +
native Indonesian review; backup/restore drill; live external SMTP/webhook/TLS
deployment; HTTPS/reverse proxy option; V2 real submission remains blocked
pending explicit user approval/HITL/consent.
