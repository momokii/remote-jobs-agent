# Spec Delta: Final UI Polish — Validation, Inputs, Mobile & Digest — V1.2

Status: implemented (2026-12-24)
Origin specs: `spec/SPEC-ui-flow-clarity.md`, `spec/SPEC-profiles.md`,
`spec/SPEC-scheduler-delivery.md`, `spec/SPEC-foundation.md`; research:
`docs/research/nontechnical-flow-ux-2026-12-23.md`,
`docs/research/ui-polish-validation-i18n-2026-12-24.md`.

## Objective

Finish the remaining non-technical polish after the 2026-12-24 UX pass so a
job seeker gets consistent, browser-localized recovery and readable data
everywhere in the main journey — not only on the Dossier/Inbox sample screens.

## Current Behavior

- Some forms still rely on native HTML `required`/`min`/`max` validation bubbles
  (inconsistent language, browser-note styling) and only the Dossier exposes
  inline field-level errors; auth/privacy/delivery forms have a summary/list
  without field messages everywhere and some lack `aria-describedby` wiring.
- Countries, regions, and salary currency are free-text inputs; seniority and
  employment type already use checkbox groups. ISO inputs are easy to mistype.
- On mobile the evidence sheet renders before pagination, but there is no
  explicit “Back to results” control.
- The digest detail page exposes flag/link-type legends but its main body is a
  raw Markdown/text block containing raw flag codes and generic English-ish
  structure; structured matches/warnings/stats already exist in the DB.
- Indonesian primary copy is natural, but secondary validation/criteria strings
  and flag/digest copy still need a consistency pass.

## New Behavior

1. **No native validation bubbles in normal forms.** Add `novalidate` to POST
   forms; all validation errors remain server-side, localized, and shown via
   the shared error-summary partial with field links.
2. **Field-level errors everywhere.**
   - Auth (setup/invite/login/account/accounts), profile create/rename/resume/
     criteria import, privacy (retention/export/delete), delivery settings, and
     Dossier all pass `field_errors`/`error_items`/`focus_field`; inputs get
     `aria-invalid="true"`, `aria-describedby="error-<field>"`, and inline
     `<p class="error-text" id="error-<field>">` with the same wording as the
     summary; summary entries link to `#<field>`.
   - Missing messages for fields in the i18n catalogs are added in EN/ID;
     dynamic field errors use catalog keys.
3. **Friendlier code inputs.**
   - Countries uses a `datalist` of common ISO 3166-1 alpha-2 codes while still
     allowing comma-separated codes; regions gets a datalist of documented
     regions; salary currency is a `<select>` with common ISO 4217 currencies
     plus blank/Any, preserving any existing custom value on render/error.
   - Server-side validation still rejects malformed codes (and out-of-range
     values) with localized corrective text; strict ISO-membership enforcement
     remains a deferred follow-up, so existing documented criteria contracts stay
     compatible.
4. **Mobile back-to-results.** Evidence sheet has a “Back to results” link
   (mobile only) that returns to the filtered list anchor `#matches-list`
   without losing query/page filters.
5. **Structured localized digest.**
   - `DeliveryService.DigestDetail` exposes structured matches (`title`,
     `company`, `location`, `age_days`, `flags`, `link_kind`), stats, and
     warnings queried for the digest’s run/profile.
   - Digest detail renders localized summary stats, translated warnings,
     readable match rows (plain age, friendly flag labels with help tooltips and
     link kind), and keeps raw text behind a collapsed “Show text version”
     disclosure; raw codes appear only in secondary/technical details.
   - Digest content remains deterministic and idempotent; no PII/secret added.
6. **Indonesian consistency pass.** Fill remaining reachable static validation
   strings/terms in the primary/secondary journey (retention/export/delete,
   delivery, criteria errors, digest labels) in `id.json`; preserve key parity.
   EN helper labels are aligned to the same plain vocabulary (`Notes`,
   `Back to home`, localized placeholders, criteria messages without raw code
   lists), and country datalist names are localized in both locales.

## Success Criteria

- No `<form method="post">` retains native browser validation in primary flows;
  templates include `novalidate`.
- Every field-validation failure path on auth/setup/invite/login/account,
  profile create/rename/resume/import, Dossier, privacy, and delivery returns
  field-level error markup with `id="error-<field>"` and matching summary links;
  action-level failures not tied to one field (rate limit, last-owner delete,
  consent state) use a localized summary alert without inventing a field link.
  Tests cover sample errors in EN and ID.
- Countries/regions have datalists and currency is a select; invalid values
  still return localized errors and preserve submitted values.
- Mobile evidence has a visible back link (hidden on desktop via CSS) targeting
  `#matches-list` while preserving filters.
- Digest detail shows structured localized matches/warnings/stats; raw text is
  collapsed; existing digest/idempotency tests still pass and a new test asserts
  no raw snake_case flag is the only displayed representation.
- `uv run ruff check .` and `uv run pytest` pass; browser/axe audit re-run clean;
  no submission path or secret/PII added.

## Boundaries (delta)

- **Always:** keep server-side validation authoritative; preserve entered values;
  keep EN/ID catalog parity; keep raw codes traceable only in secondary/technical
  details; keep no-auto-submit and local-first privacy.
- **Ask first:** changing schema/business rules for criteria/digest storage or
  adding frontend dependencies.
- **Never:** rely on browser-native bubbles as the only error feedback; render
  untrusted digest/profile text as raw HTML; leak PII/secrets into digest or logs.

## Out of Scope (Deferred)

- Automated human usability testing / native-speaker sign-off (recorded as manual
  verification).
- Full HTML email templates/localization outside the app (raw text version stays
  available for external delivery).
- Real external SMTP/TLS deployment and submission workflow (still blocked/deferred).
