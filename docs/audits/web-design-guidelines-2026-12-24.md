# Web Interface Guidelines review — 2026-12-24

> **Historical snapshot (2026-12-24).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

Fresh guidelines fetched from
`https://raw.githubusercontent.com/vercel-labs/web-interface-guidelines/main/command.md`
(191 lines) and applied to the header, flow rail, alerts, and login screenshot
feedback.

## Findings & fixes (file:line)

- `src/remote_jobs_agent/web/templates/partials/flow_rail.html:23` — current-step
  label was a bordered `.tag` that read as a button and wrapped onto its own line;
  replaced with plain bold `Now:` text + `.flow-hint-label` (`app.css`).
- `src/remote_jobs_agent/web/static/css/app.css` (`.danger-box` / `.warning-box` /
  `.notice`) — default `<ul>` margin/indent made single-message alerts look like a
  tall empty box; unified alert padding/border/list reset, added `.alert-title` +
  `.alert-body`; `auth/login.html` now renders "Could not sign in" + compact message
  instead of a lone bullet.
- `src/remote_jobs_agent/web/templates/review/dashboard.html` lane actions —
  button row touched the match list below; added `.lane-actions` bottom margin and
  match-list top margin (`app.css`).
- `src/remote_jobs_agent/web/auth_routes.py:187` `/locale/{locale}` — logged-in
  users saw no change because `resolve_locale` prioritizes account locale over the
  cookie; route now persists the selected locale on the session account as well.
- `src/remote_jobs_agent/web/templates/base.html` header — grouped language switch
  and account menu into `.header-actions`; removed duplicated `(Admin (owner))`
  parentheses with separate name/role lines; styled logout as a quiet ghost button;
  logout now redirects with a visible "You have been signed out." notice.
- `src/remote_jobs_agent/web/auth_routes.py` logout — plain redirect replaced with
  `redirect_with_notice("/login", "auth.logout.done")`.

## Verification

- `uv run ruff check .` → All checks passed
- `uv run pytest` → **190 passed, 2 skipped**
- Real Chromium checks: login error alert renders title+message; logged-in ID link
  switches page to Indonesian (`lang=id`, heading "Beranda"); logout lands on
  `/login?notice=auth.logout.done` with "You have been signed out."; dashboard
  spacing and flow hint visually verified.
- No `transition: all`, focus-visible preserved, targets remain ≥40/44px, no
  horizontal overflow at 390px (previous browser/axe audit still applies).


## Final error/mobile addendum

- `partials/error_summary.html` + `profiles/dossier.html` — error summary links
  to fields, field-level `.error-text` with `aria-invalid`/`aria-describedby`
  (resolves GOV.UK error-summary/error-message patterns).
- `profiles/dossier.html` seniority/employment_type — free-text replaced with
  checkbox groups with localized labels and unchanged server validation.
- `app.css` / `inbox.html` — on ≤900px the selected evidence sheet is ordered before
  pagination via flex order; dossier nav becomes a horizontal scroll strip.
