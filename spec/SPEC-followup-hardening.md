# Spec Delta: Follow-up Hardening — ISO Codes, Preference Summary, Safe Delete & Error Pages — V1.3

Status: implemented (2026-12-24; commits `c1595d4`, `8e98462`, `831e5aa`, `f9741a3`, `2b2a2d0`, `c24904c`, `ca108f8`, `ac3f338`)
Origin specs: `spec/SPEC-ui-polish.md`, `spec/SPEC-profiles.md`,
`spec/SPEC-review-tracker.md`, `spec/SPEC-privacy-data.md`.

## Objective

Close the non-human follow-ups left after the UI polish pass: strict ISO
membership for country/currency preferences, all region/source options visible
as accessible checkbox groups, a read-back “your preferences” summary, a
server-side typed confirmation for profile deletion, and error pages that never
echo unknown raw exception text. No submission path, secrets or PII are added.

## New Behavior

1. **Strict ISO membership.** Criteria v1/v2 reject country codes outside ISO
   3166-1 alpha-2 and currency codes outside ISO 4217, still normalizing case
   and whitespace. Valid codes outside the common UI shortlist are accepted.
   Error copy remains localized (EN/ID) and names the field.
2. **Regions and excluded sources as checkbox groups.** All 10 documented
   regions (`global`, `north_america`, `latam`, `eu`, `uk`, `mena`, `africa`,
   `apac`, `cis`, `none`) and all 5 source types (`ats`, `company`,
   `aggregator`, `social`, `unknown`) are visibly offered with localized
   labels; submitted values remain repeated form values and normalize like
   before.
3. **Preferences check-answers summary.** Dossier shows a compact localized
   summary of roles, skills, experience, countries, regions, job age, pay,
   employment type, excluded sources and schedule, each with a Change link to
   its field. Opening a Change link into a closed `<details>` opens that
   disclosure. Summary updates on reload after save.
4. **Server-side profile delete confirmation.** Deleting a profile requires
   typing `DELETE` in an explicit confirmation field; mismatch returns 400 on
   the dossier with a linked summary + inline field error and preserved value,
   and does not delete data. CSRF still required; the destructive action is not
   guarded by JS confirm alone.
5. **Safe error pages.** `_error_response` only displays `detail` when it is a
   known catalog key (localized); unknown raw exception/detail strings are
   omitted from HTML and JSON error bodies. Status/title/message keys and
   back-home behavior remain unchanged; no unhandled exception text leaks.

## Success Criteria

- `parse_criteria` accepts valid e.g. `AQ` / `CHF`, rejects `ZZ` / `ZZZ` with
  localized errors; existing invalid `USA`/`US` tests remain green.
- Dossier renders checkbox inputs for every region/source option in EN/ID and
  preserves selections on validation error; check-answers summary present in
  EN/ID and reflects saved criteria.
- Posting profile delete without exact `DELETE` returns 400 with
  `id="error-delete_confirm"`, `href="#delete_confirm"`, `aria-invalid`, focus
  and keeps the profile; exact `DELETE` deletes and redirects with notice.
- Raw unknown error detail (e.g. `locale is not supported` / arbitrary
  `ValidationError`) never appears in HTML or JSON error response; known
  catalog detail still localizes.
- `uv run ruff check .` and `uv run pytest` pass; browser/axe audit re-run clean;
  no secrets/PII/submit path added.

## Out of Scope (Deferred)

- Human usability/screen-reader/native Indonesian review, live external
  SMTP/webhook/TLS deployment, backup/restore drill, V2 submission workflow.
- Changing freehire's documented paid/native ATS limitations.
