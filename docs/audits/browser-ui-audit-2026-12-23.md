# Browser + axe UI audit — 2026-12-23

> **Historical snapshot (2026-12-23).** This file records research/planning/audit evidence
> as of that date/commit, not a current contract. Current guides: [docs index](../README.md),
> [architecture](../architecture.md), [user-flow](../user-flow.md); counts/labels may have
> changed since this snapshot.

**Scope:** real Chromium run against a temporary fixture-backed instance of the
local web app (synthetic owner/profile, freehire + zeroghostjobs fixtures, scan,
digest, draft), at desktop 1440×960 and mobile 390×844.

**Method:**
- `scripts`-external harness: uvicorn on `127.0.0.1:8891` with temp data dir; synthetic
  owner `owner-browser@example.invalid`; fixture adapters; 6 matches and a draft seeded.
- Playwright Chromium 159 (headless, existing local `ms-playwright/chromium-1255`),
  `axe-core` WCAG 2.0/2.1/2.2 A+AA tags injected with `bypassCSP` only for the audit
  script (production CSP remains `script-src 'self'`).
- Pages audited: login flow → dashboard, inbox, inbox + evidence (`?job=`), dossier,
  data & privacy, delivery settings; mobile dashboard and inbox.
- Manual checks in the script: logo image loads, favicon links, focus after `?job=`
  (`#evidence-title`), mobile header `position: static`, no horizontal overflow,
  nav/brand/flow/pagination touch sizes, console errors.

**Result after fixes:**
- **0 axe violations** on all audited pages/viewports (dashboard/inbox/evidence/dossier
  desktop, dashboard/inbox mobile, privacy, delivery).
- **0 console errors**; **no horizontal overflow** at 390px; mobile header is static;
  nav/flow/pagination ≥44px; brand target 40px; logo loaded 32×32; evidence focus lands
  on `evidence-title`; favicon/manifest links present.
- Issues found during the first run and fixed:
  1. `.flow-step-upcoming { opacity: 0.8 }` reduced muted-link contrast below AA
     (`color-contrast`, serious) on dashboard/inbox/dossier. Replaced with explicit
     muted color; re-run clean.
  2. Empty evidence orientation rendered double numbering (`ol` + `"1."` strings) and
     the open badge legend was tall; removed i18n number prefixes and made the legend
     two columns at ≥900px.
- Screenshots were captured to `/tmp/rja-browser-shots/` for review (not committed).

**Limits:** headless Chromium only (no Firefox/Safari), no screen-reader or human
usability test, no external network/LLM/SMTP/webhook calls, no screenshot diffing in CI.
This is a verification record for this machine/date, not a zero-risk claim.

**Reproduce (on this machine):** start a fixture-backed local server and run the
Playwright/axe harness against `http://127.0.0.1:8891`; see `docs/live-smoke.md` for
the related local TLS transport smoke and optional live checks.


## Re-run after non-technical copy & progressive-disclosure pass (2026-12-24 UTC)

After replacing engineering vocabulary in primary screens, collapsing optional
filters/legends/technical sections, localizing criteria errors, adding language
switching on auth screens, and adding the "What to do next" guidance, the same
Playwright + axe run was repeated against a fresh fixture-backed instance:

- 0 axe violations on dashboard, inbox, inbox+evidence, dossier, privacy, delivery
  (desktop) and dashboard/inbox (mobile); 0 console errors; no horizontal overflow;
  evidence focus lands on `evidence-title`; mobile header static; nav/flow/pagination
  targets ≥44px.
- Additional UI defects fixed in this pass: upcoming flow-step opacity contrast (fixed
  earlier) and double numbering in the evidence empty state (fixed), duplicate title
  on dashboard lanes removed, compact filter toolbar/legend collapsed, readable draft
  HTML instead of raw Markdown pre block.
